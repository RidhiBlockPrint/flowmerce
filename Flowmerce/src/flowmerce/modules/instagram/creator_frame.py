"""The frame and the Lists of Instagram > Creators and Collaborations (owner, 17 Dec 2026; plan:
docs/plans/instagram-creators.md): what every creator page needs besides its rows (the team's
creator lists, score weights, red-flag cut-offs, timings, message templates, days off, people and
today in team time), the Lists save for them, and the input helpers both pages share.

Errors: a bad input fails loudly (InputError, saying what to do); a Lists save from an older copy is
refused; stored settings that are missing or unsound fall back quietly to the starting values, and
the log says why.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any, Final, NoReturn

from ..shipping.supabase import SupabaseError
from . import collabs, data, service, vetting, workflow
from . import creator_data as cdata
from .checks import BRIEF_TEMPLATES, brief_gaps, confirmed_for, text_warnings
from .config import BRANDS, TEAM_TIMEZONE
from .service import InputError
from .side_by_side import together

log = logging.getLogger(__name__)

PAGE_SIZE: Final = service.PAGE_SIZE  # 15 rows a page, set once (owner, 21 Dec 2026)
LIST_KINDS: Final = ("niche", "found_via", "channel")
STARTING_LISTS: Final[dict[str, list[tuple[str, str]]]] = {
    "niche": [
        ("home_decor", "Home decor"),
        ("hosting", "Hosting and tablescapes"),
        ("interiors", "Interiors"),
        ("slow_living", "Slow living"),
        ("sustainable", "Sustainable living"),
        ("family", "Family life"),
        ("craft", "Textiles and craft"),
    ],
    "found_via": [
        ("customer", "Customer"),
        ("tagged_us", "Tagged us"),
        ("competitor_tags", "Competitor's tagged posts"),
        ("hashtag", "Hashtag search"),
        ("similar", "Similar accounts"),
        ("shopify_collabs", "Shopify Collabs"),
        ("other", "Other"),
    ],
    "channel": [("email", "Email"), ("dm", "Instagram DM")],
}

# The team's message templates (plan 2.4): fill-ins in braces, plain text only. Starting wording
# from the playbook's outreach chapter; the team rewrites them in Lists.
STARTING_TEMPLATES: Final[dict[str, str]] = {
    "first_message": (
        "Hi {name}, we loved {post you liked}. We make hand block-printed home textiles at "
        "{brand}, and we would love to send you {product} as a gift, with no obligation to "
        "post. Would you like one?"
    ),
    "follow_up": (
        "Hi {name}, just checking you saw our note about {product}. No pressure at all: we are "
        "happy to send it whenever suits you."
    ),
    "agreement": (
        "Thank you, {name}! Here is what we would love:\n"
        "- We send you {product} as a gift.\n"
        "- Posting is optional: only if you love it.\n"
        "- If you post, please disclose it in the post itself (#gifted) and switch on Instagram's "
        "Paid partnership label.\n"
        "- Your honest opinion is what matters to us.\n"
        "- May we reshare your post with credit?\n"
        "- Ads only through your partnership-ad code, for 3 months, at no fee, and only if you "
        "agree."
    ),
    "brief": (
        "Brief for {name}\n"
        "What we send: {product}, a gift.\n"
        "Posting is optional, no obligation.\n"
        "If you post: show the print in your own home, in natural light, in your own words.\n"
        "Disclose it in the post itself (#gifted) and switch on the Paid partnership label.\n"
        "Your honest opinion, always.\n"
        "We would love to reshare with credit.\n"
        "Ads only through your partnership-ad code, for 3 months, at no fee."
    ),
    "arrival_check": "Hi {name}, has {product} arrived safely? Tell us if anything is wrong.",
}

TEMPLATE_LIMIT: Final = 5000
THRESHOLD_LIMITS: Final[dict[str, tuple[float, float]]] = {
    "engagement_min": (0.0, 1.0),
    "engagement_min_followers": (0, 100_000_000),
    "views_min": (0.0, 10.0),
    "numbers_max_age_days": (1, 365),
    "sponsored_max": (0, 100),
}


def lists_page(now: datetime) -> dict[str, Any]:
    """Lists for creators: niches, where found, channels, score weights, red-flag cut-offs, timings
    and message templates, with the templates' warnings."""
    frame = page_frame(service._stores("all"), now)
    return {**frame, "template_warnings": _template_warnings(frame["templates"])}


def save_lists(body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Save the creator lists (each kind in full: an item left out is archived), score weights (they
    must add up to 100), red-flag cut-offs, timings and templates. The save carries the version it
    was read at, so a save from an older copy is refused."""
    frame = page_frame(service._stores("all"), now)
    workspace = frame["workspace_id"]
    rows = [
        r
        for kind in LIST_KINDS
        if kind in body
        for r in service._list_rows(kind, body[kind], frame, workspace, by)
    ]
    settings = _settings_to_save(body, frame)
    if not rows and not settings:
        raise InputError("Nothing to save: send a list, the weights, the timings or the templates.")
    version = as_int(body.get("creator_lists_version"), "Send the lists' version you read.")
    if not cdata.claim_setting_version(workspace, "creator_lists", version, by):
        raise SupabaseError(
            "conflict",
            "The creator lists were saved by someone a moment ago: reload, then try again.",
        )
    service._then_write(
        lambda: _write_lists(workspace, rows, settings, by),
        "The creator lists could not be stored (part may be saved). Reload, check and save again.",
    )
    saved = sorted(k for k in body if k != "creator_lists_version")
    data.add_history(workspace, "list", "creator_lists", {"saved": saved}, by)
    return lists_page(now)


def _write_lists(
    workspace: str, rows: list[dict[str, Any]], settings: dict[str, Any], by: str
) -> None:
    if rows:
        data.save_list_items(rows)
    for key, value in settings.items():
        data.save_setting(workspace, key, value, by)


def page_frame(stores: list[dict[str, Any]], now: datetime) -> dict[str, Any]:
    """What every creator page needs besides its rows, from two reads side by side (settings,
    lists) and the Team list."""
    workspace = stores[0]["workspace_id"]
    stored, rows = together(lambda: data.settings(workspace), lambda: data.list_items(workspace))
    scoring = _scoring(stored)
    return {
        "workspace_id": workspace,
        "today": workflow.team_today(now, TEAM_TIMEZONE).isoformat(),
        "team_timezone": TEAM_TIMEZONE,
        "brands": {service._brand_of(s["id"]): {"timezone": s["timezone"]} for s in stores},
        "people": data.team(workspace),
        "lists": {**service._lists(rows), **_creator_lists(rows)},
        "days_off": service._stored_days_off(stored.get("days_off", {}).get("value")),
        "weights": scoring["weights"],
        "thresholds": scoring["thresholds"],
        "timings": timings_of(stored),
        "templates": _templates(stored),
        "creator_lists_version": int(stored.get("creator_lists", {}).get("version") or 0),
        "gates": [{"key": g, "label": vetting.GATE_LABELS[g]} for g in vetting.GATES],
        "criteria": [{"key": k, "label": vetting.CRITERION_LABELS[k]} for k in vetting.CRITERIA],
        "flags": [{"key": k, "label": v} for k, v in vetting.TICKED_FLAGS.items()],
        "stages": [{"key": s, "label": collabs.STAGE_LABELS[s]} for s in collabs.STAGES],
        "groups": list(collabs.GROUPS),
    }


def _creator_lists(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Each creator list's live items: the team's own rows, else the starting list."""
    out: dict[str, list[dict[str, Any]]] = {}
    for kind, starting in STARTING_LISTS.items():
        own = sorted((r for r in rows if r["kind"] == kind), key=lambda r: r.get("sort") or 0)
        out[kind] = (
            [
                {"key": r["key"], "label": r["label"], "colour": r.get("colour")}
                for r in own
                if not r.get("archived")
            ]
            if own
            else [{"key": k, "label": label, "colour": None} for k, label in starting]
        )
    return out


def _scoring(stored: Mapping[str, Any]) -> dict[str, Any]:
    """The weights and cut-offs: the team's own when they are whole and sound, else the starting
    ones (logged)."""
    value = _stored(stored, "creator_scoring")
    weights = dict(vetting.STARTING_WEIGHTS)
    if "weights" in value:
        try:
            weights = vetting.check_weights(value["weights"])
        except ValueError, TypeError, AttributeError:
            log.warning("Instagram: stored creator weights are not sound; starting weights used.")
    thresholds = dict(vetting.STARTING_THRESHOLDS)
    for key, (low, high) in THRESHOLD_LIMITS.items():
        given = (
            (value.get("thresholds") or {}).get(key)
            if isinstance(value.get("thresholds"), dict)
            else None
        )
        if isinstance(given, (int, float)) and not isinstance(given, bool) and low <= given <= high:
            thresholds[key] = given
    return {"weights": weights, "thresholds": thresholds}


def timings_of(stored: Mapping[str, Any]) -> dict[str, int]:
    value = _stored(stored, "creator_timings")
    out = dict(collabs.STARTING_TIMINGS)
    for key in out:
        given = value.get(key)
        if (
            isinstance(given, int)
            and not isinstance(given, bool)
            and 0 <= given <= collabs.MAX_TIMING_DAYS
        ):
            out[key] = given
    return out


def _templates(stored: Mapping[str, Any]) -> dict[str, str]:
    value = _stored(stored, "creator_templates")
    return {
        k: str(value[k]) if isinstance(value.get(k), str) else t
        for k, t in STARTING_TEMPLATES.items()
    }


def _stored(stored: Mapping[str, Any], key: str) -> dict[str, Any]:
    value = stored.get(key, {}).get("value")
    if value is not None and not isinstance(value, dict):
        log.warning("Instagram: stored %s is not a set of values; starting values used.", key)
    return value if isinstance(value, dict) else {}


def _template_warnings(templates: Mapping[str, str]) -> dict[str, list[dict[str, str]]]:
    """Each template's warnings: the claims no brand has confirmed (templates serve both brands, so
    a claim counts as confirmed only when both confirmed it) and, for the agreement and the brief,
    the parts still missing."""
    confirmed = confirmed_for(BRANDS[0]) & confirmed_for(BRANDS[1])
    out = {}
    for key, text in templates.items():
        found = text_warnings(text, confirmed)
        if key in BRIEF_TEMPLATES:
            found += brief_gaps(text)
        out[key] = found
    return out


def _settings_to_save(body: dict[str, Any], frame: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if "weights" in body or "thresholds" in body:
        out["creator_scoring"] = {
            "weights": _weights(body.get("weights", frame["weights"])),
            "thresholds": _thresholds(body.get("thresholds", frame["thresholds"])),
        }
    if "timings" in body:
        out["creator_timings"] = _timings_in(body.get("timings"))
    if "templates" in body:
        out["creator_templates"] = _templates_in(body.get("templates"))
    return out


def _weights(value: Any) -> dict[str, int]:
    if not isinstance(value, dict):
        raise InputError("Give a weight for each of the seven criteria.")
    try:
        return vetting.check_weights(value)
    except ValueError as e:
        raise InputError(str(e)) from None


def _thresholds(value: Any) -> dict[str, float]:
    if not isinstance(value, dict) or set(value) != set(THRESHOLD_LIMITS):
        raise InputError("Give every red-flag cut-off.")
    out = {}
    for key, (low, high) in THRESHOLD_LIMITS.items():
        given = value[key]
        if (
            isinstance(given, bool)
            or not isinstance(given, (int, float))
            or not low <= given <= high
        ):
            raise InputError(f"The cut-off {key.replace('_', ' ')} must be from {low} to {high}.")
        out[key] = given
    return out


def _timings_in(value: Any) -> dict[str, int]:
    if not isinstance(value, dict) or set(value) != set(collabs.STARTING_TIMINGS):
        raise InputError("Give every timing in days.")
    out = {k: _days(value[k], k) for k in collabs.STARTING_TIMINGS}
    if out["code_window_days"] < 1:
        raise InputError("The code window must be at least 1 day.")
    return out


def _days(value: Any, key: str) -> int:
    what = key.replace("_days", "").replace("_", " ")
    days = whole(value, f"{what} timing", 0, collabs.MAX_TIMING_DAYS)
    if days is None:
        raise InputError(f"Give the {what} timing in days.")
    return days


def _templates_in(value: Any) -> dict[str, str]:
    if not isinstance(value, dict) or not set(value) <= set(STARTING_TEMPLATES):
        raise InputError("Templates: the five messages by name.")
    return {
        k: service._text(value.get(k, t), "template", TEMPLATE_LIMIT) or t
        for k, t in STARTING_TEMPLATES.items()
    }


def list_value(value: Any, kind: str, frame: dict[str, Any], kept: Any) -> str | None:
    """A key from the team's list, or the value the record already had (its item may since have
    been taken out of the list); None for nothing."""
    key = str(value or "")
    if not key:
        return None
    if key == kept or in_list(kind, key, frame):
        return key
    raise InputError(f"Choose the {kind.replace('_', ' ')} from the list.")


def in_list(kind: str, key: str, frame: dict[str, Any]) -> bool:
    return any(x["key"] == key for x in frame["lists"].get(kind, []))


def label_of(frame: dict[str, Any], kind: str, key: str) -> str:
    """A list item's name, or the key itself when the team has since taken it out."""
    return next((x["label"] for x in frame["lists"].get(kind, []) if x["key"] == key), key)


def typed_day(value: Any, what: str, today: str) -> str | None:
    """A date the team typed, as YYYY-MM-DD, or None when blank; refused when more than
    collabs.DATE_RANGE_YEARS from today (a year typed half-way, like 0002, never gets stored)."""
    if not value:
        return None
    day = service._day(value, what)
    if not collabs.in_date_range(day, date.fromisoformat(today)):
        raise InputError(
            f"The {what} {day.isoformat()} is more than {collabs.DATE_RANGE_YEARS} years from "
            "today: check the year."
        )
    return day.isoformat()


def whole(value: Any, what: str, low: int, high: int) -> int | None:
    if value is None or value == "":
        return None
    try:
        n = int(str(value).replace(",", ""))
    except ValueError:
        raise InputError(f"The {what} must be a whole number.") from None
    if not low <= n <= high:
        raise InputError(f"The {what} must be from {low:,} to {high:,}.")
    return n


def as_int(value: Any, message: str) -> int:
    try:
        return int(value)
    except TypeError, ValueError:
        raise InputError(message) from None


def conflict(who: str, fresh: Mapping[str, Any]) -> SupabaseError:
    by = fresh.get("updated_by") or "someone"
    return SupabaseError(
        "conflict", f"{who} was changed by {by} a moment ago: reload to see it, then try again."
    )


def missing(what: str, wanted: str) -> NoReturn:
    raise SupabaseError(
        "not_found", f"No {what} {wanted}: it may have been forgotten; reload the page."
    )


def creator_for_change(creator_id: str) -> dict[str, Any]:
    return cdata.creator(service._id(creator_id, "creator")) or missing("creator", creator_id)


def already(same: Mapping[str, Any]) -> str:
    if same.get("do_not_work"):
        why = same.get("do_not_work_reason") or "no reason given"
        return f"@{same['handle']} is marked Do not work with ({why})."
    return f"@{same['handle']} is already on the list: open them there."
