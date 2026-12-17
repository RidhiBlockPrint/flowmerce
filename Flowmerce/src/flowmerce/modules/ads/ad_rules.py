"""Rules for specific ads (owner, 17 Dec 2026; docs/plans/ads-ad-rules.md): besides the brand's
rules on Ads > Rules, the team keeps rules for one ad, an ad set, a campaign or a product line.

A rule holds its own numbers (the brand rules that judge an ad, with other values), its own
conditions ("spend over the last 3 days above $50 and no purchase") with an action, or both.

Which numbers an ad uses: the brand's, then a product line rule's, a campaign rule's, an ad set
rule's and an ad rule's, each more specific one winning key by key. Two switched-on rules on the
same ads may not set the same number: the save is refused and names the other rule, so there is
never a silent guess. Conditions never clash: every switched-on rule covering an ad is checked.

Pure: records are plain dicts, nothing here reads the database or Meta. Flowmerce only suggests.

Errors: a rule that cannot be saved raises ValueError with a sentence for the person (the page
shows it and keeps the form). A stored rule this version cannot read is skipped, never guessed.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final

from . import metrics
from .metrics import Totals

# Most specific last: an ad rule's number beats an ad set rule's, and so on up to the brand.
SCOPES: Final = ("line", "campaign", "ad_set", "ad")
SCOPE_LABEL: Final = {
    "line": "Product line",
    "campaign": "Campaign",
    "ad_set": "Ad set",
    "ad": "Ad",
}
# The ad row's field that names its ad set, campaign or product line.
_SCOPE_FIELD: Final = {
    "line": "product_line",
    "campaign": "campaign_id",
    "ad_set": "ad_set_id",
    "ad": "id",
}

# Numbers that judge one ad, so any rule may set them.
AD_NUMBERS: Final = (
    "test_spend",
    "proven_spend",
    "stop_roas",
    "scale_roas",
    "scale_3d_roas",
    "scale_min_purchases",
    "graduate_min_purchases",
    "win_roas",
    "extend_roas",
    "extend_days",
    "move_cbo_purchases",
    "move_cbo_roas",
    "page_load_min_clicks",
    "page_load_min_pct",
    "max_offer_pct",
)
# Numbers that judge a CBO campaign's budget and size, so only campaign and product line rules.
CAMPAIGN_NUMBERS: Final = (
    "budget_up_7d",
    "budget_up_3d",
    "budget_down_7d",
    "budget_down_3d",
    "budget_step_pct",
    "cbo_min_ads",
    "cbo_max_ads",
)
CAMPAIGN_SCOPES: Final = frozenset({"line", "campaign"})

# What a condition can measure, in which windows ("3d", "7d", "life"), and its label. The whole
# life of an ad is stored as spend, purchases and sales only, so rates are for 3 or 7 days.
WINDOWS: Final = {"3d": "last 3 days", "7d": "last 7 days", "life": "since it started"}
MEASURES: Final = {
    "spend": ("Spend", ("3d", "7d", "life")),
    "purchases": ("Purchases", ("3d", "7d", "life")),
    "roas": ("ROAS", ("3d", "7d", "life")),
    "cpa": ("Cost per purchase", ("3d", "7d", "life")),
    "ctr": ("CTR %", ("3d", "7d")),
    "cpc": ("Cost per click", ("3d", "7d")),
    "hook_rate": ("Hook rate %", ("3d", "7d")),
    "days_live": ("Days live", ()),
}
OPS: Final = {"above": "above", "below": "below"}
ACTIONS: Final = {
    "stop": ("Stop the ad", "fix"),
    "lower": ("Lower the budget", "fix"),
    "raise": ("Raise the budget", "fix"),
    "fix": ("Fix the ad", "fix"),
    "look": ("Look at the ad", "look"),
}
MAX_CONDITIONS: Final = 3
MAX_NAME: Final = 80
MAX_NOTE: Final = 300
_MONEY: Final = frozenset({"spend", "cpa", "cpc"})


# ------------------------------------------------------------------ which numbers an ad uses
def numbers_for_ad(
    brand_rules: Mapping[str, float], rules: Iterable[Mapping[str, Any]], ad: Mapping[str, Any]
) -> tuple[dict[str, float], list[dict[str, str]]]:
    """The numbers that judge this ad, and the rules that changed any of them (id, name)."""
    return _layered(brand_rules, (r for r in rules if covers(r, ad)), AD_NUMBERS)


def numbers_for_campaign(
    brand_rules: Mapping[str, float],
    rules: Iterable[Mapping[str, Any]],
    campaign_id: str,
    line: str,
) -> tuple[dict[str, float], list[dict[str, str]]]:
    """The numbers that judge a campaign's budget and size (campaign and product line rules)."""
    target = {"campaign_id": campaign_id, "product_line": line}
    mine = (r for r in rules if r["scope_kind"] in CAMPAIGN_SCOPES and covers(r, target))
    return _layered(brand_rules, mine, CAMPAIGN_NUMBERS)


def covers(rule: Mapping[str, Any], ad: Mapping[str, Any]) -> bool:
    """Whether a switched-on rule applies to this ad (or campaign)."""
    field = _SCOPE_FIELD.get(str(rule.get("scope_kind")))
    return (
        bool(rule.get("enabled")) and field is not None and str(ad.get(field)) == rule["scope_id"]
    )


def _layered(
    brand_rules: Mapping[str, float], rules: Iterable[Mapping[str, Any]], keys: Sequence[str]
) -> tuple[dict[str, float], list[dict[str, str]]]:
    out = dict(brand_rules)
    used: list[dict[str, str]] = []
    for r in sorted(rules, key=lambda r: SCOPES.index(r["scope_kind"])):
        mine = {k: float(v) for k, v in (r.get("numbers") or {}).items() if k in keys}
        if mine:
            out.update(mine)
            used.append({"id": str(r["id"]), "name": str(r["name"])})
    return out, used


# ------------------------------------------------------------------ conditions
def condition_hits(
    rules: Iterable[Mapping[str, Any]], ad: Mapping[str, Any]
) -> list[dict[str, str]]:
    """One finding per switched-on rule whose conditions all hold for this ad: the rule, what was
    found, the action and the note."""
    out = []
    for r in rules:
        conds = r.get("conditions") or []
        if not conds or not r.get("action") or not covers(r, ad):
            continue
        found = [_holds(c, ad) for c in conds]
        if all(f is not None for f in found):
            label, severity = ACTIONS[r["action"]]
            out.append(
                {
                    "rule_id": str(r["id"]),
                    "rule": str(r["name"]),
                    "severity": severity,
                    "problem": f"Rule “{r['name']}”: " + "; ".join(f for f in found if f),
                    "fix": f"{label}." + (f" {r['note']}" if r.get("note") else ""),
                }
            )
    return out


def _holds(cond: Mapping[str, Any], ad: Mapping[str, Any]) -> str | None:
    """The words for a condition that holds ("spend last 3 days $62, above $50"), else None."""
    value = measure(ad, cond["measure"], cond.get("window"))
    limit = float(cond["value"])
    if value is None and cond["op"] == "above":
        return _nothing_bought_yet(cond, ad, limit)
    if value is None:
        return None
    hit = value > limit if cond["op"] == "above" else value < limit
    if not hit:
        return None
    label = MEASURES[cond["measure"]][0]
    when = f" {WINDOWS[cond['window']]}" if cond.get("window") else ""
    name = cond["measure"]
    return f"{label}{when} {_shown(name, value)}, {cond['op']} {_shown(name, limit)}"


def _nothing_bought_yet(cond: Mapping[str, Any], ad: Mapping[str, Any], limit: float) -> str | None:
    """A cost per purchase (or click) "above" limit for an ad with none yet: each will cost at
    least what was spent, so the condition holds once the spend passes the limit. These are the
    ads a cost-per-purchase stop rule is meant to catch (reviewer, 17 Dec 2026)."""
    if cond["measure"] not in _COST_OF_ONE:
        return None
    spend = measure(ad, "spend", cond.get("window"))
    if spend is None or spend <= limit:
        return None
    label = MEASURES[cond["measure"]][0]
    none_yet = _COST_OF_ONE[cond["measure"]]
    return (
        f"{label} {WINDOWS[cond['window']]}: {none_yet} after {_shown('spend', spend)}, "
        f"above {_shown('spend', limit)}"
    )


# The costs that cannot be worked out before the first purchase or click.
_COST_OF_ONE: Final = {"cpa": "no purchase", "cpc": "no click"}


def measure(ad: Mapping[str, Any], name: str, window: str | None) -> float | None:
    """One figure of an ad row, or None when it cannot be worked out (no clicks for a cost per
    click, no purchase for a cost per purchase, a still picture for a hook rate)."""
    if name == "days_live":
        days = ad.get("days_live")
        return float(days) if days is not None else None
    t = ad.get({"3d": "_d3", "7d": "_d7", "life": "_life"}.get(str(window), ""))
    if not isinstance(t, Totals):
        return None
    if name == "spend":
        return t.spend
    if name == "purchases":
        return t.purchases
    if name == "roas":
        return t.roas
    if name == "cpa":
        return metrics.div(t.spend, t.purchases)
    if name == "ctr":
        return metrics.div(t.clicks * 100, t.impressions)
    if name == "cpc":
        return metrics.div(t.spend, t.clicks)
    if name == "hook_rate":
        return metrics.div(t.v3 * 100, t.vimp)
    return None


def _shown(name: str, v: float) -> str:
    if name in _MONEY:
        return f"${v:,.2f}" if v < 100 else f"${v:,.0f}"
    if name in ("purchases", "days_live"):
        return f"{v:g}"
    return f"{v:.2f}"


# ------------------------------------------------------------------ checking a rule before a save
def checked(
    raw: Any, brand_rules: Mapping[str, float], others: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """The rule to save from what the page sent, or ValueError naming what to change. `others`
    are the brand's other rules (the one being edited left out)."""
    if not isinstance(raw, dict):
        raise ValueError("Send the rule as its fields.")
    name = _text(raw.get("name"), "Give the rule a name.", MAX_NAME)
    kind = raw.get("scope_kind")
    if kind not in SCOPES:
        raise ValueError(
            "Choose what the rule is for: an ad, an ad set, a campaign or a product line."
        )
    scope_id = _text(raw.get("scope_id"), "Choose which ads the rule is for.", 100)
    if kind == "line" and scope_id not in metrics.LINE_LABEL:
        raise ValueError(f"Unknown product line: {scope_id}.")
    numbers = _checked_numbers(raw.get("numbers") or {}, kind, brand_rules)
    conditions = _checked_conditions(raw.get("conditions") or [])
    action = raw.get("action") or None
    if conditions and action not in ACTIONS:
        raise ValueError("Choose what to do when the conditions hold.")
    if not conditions:
        action = None
    if not numbers and not conditions:
        raise ValueError("Give the rule at least one number or one condition.")
    note = raw.get("note") or None
    if note is not None:
        note = _text(note, "", MAX_NOTE)
    enabled = raw.get("enabled", True)
    if not isinstance(enabled, bool):
        raise ValueError("Switched on must be yes or no.")
    rule = {
        "name": name,
        "scope_kind": kind,
        "scope_id": scope_id,
        "scope_label": str(raw.get("scope_label") or "")[:300] or None,
        "numbers": numbers,
        "conditions": conditions,
        "action": action,
        "note": note,
        "enabled": enabled,
    }
    if enabled:
        _no_clash(rule, others)
    return rule


def _text(v: Any, missing: str, most: int) -> str:
    s = str(v or "").strip()
    if not s:
        raise ValueError(missing)
    if len(s) > most:
        raise ValueError(f"Keep it to {most} characters (it has {len(s)}).")
    return s


def _checked_numbers(raw: Any, kind: str, brand_rules: Mapping[str, float]) -> dict[str, float]:
    if not isinstance(raw, dict):
        raise ValueError("Send the rule's numbers as a list of settings.")
    allowed = AD_NUMBERS + (CAMPAIGN_NUMBERS if kind in CAMPAIGN_SCOPES else ())
    for k in raw:
        if k in CAMPAIGN_NUMBERS and k not in allowed:
            raise ValueError(
                "Budget and CBO size numbers judge a whole campaign: give them to a campaign or a "
                "product line rule."
            )
        if k not in allowed:
            raise ValueError(f"{k} cannot be set for specific ads; change it on the brand rules.")
    # The brand rules' own limits and combinations (cbo sizes, test spend under proven spend).
    return metrics.check_rule_changes(dict(raw), dict(brand_rules))


def _checked_conditions(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        raise ValueError("Send the conditions as a list.")
    if len(raw) > MAX_CONDITIONS:
        raise ValueError(f"A rule holds at most {MAX_CONDITIONS} conditions.")
    return [_checked_condition(c, n) for n, c in enumerate(raw, 1)]


def _checked_condition(c: Any, n: int) -> dict[str, Any]:
    if not isinstance(c, dict) or c.get("measure") not in MEASURES:
        raise ValueError(f"Condition {n}: choose what to measure.")
    label, windows = MEASURES[c["measure"]]
    window = c.get("window") if windows else None
    if windows and window not in windows:
        names = " or ".join(WINDOWS[w] for w in windows)
        raise ValueError(f"Condition {n}: {label} can be judged over the {names}.")
    if c.get("op") not in OPS:
        raise ValueError(f"Condition {n}: choose above or below.")
    v = c.get("value")
    if isinstance(v, bool) or not isinstance(v, int | float) or not 0 <= float(v) <= 1e7:
        raise ValueError(f"Condition {n}: give a number of 0 or more.")
    return {"measure": c["measure"], "window": window, "op": c["op"], "value": float(v)}


def _no_clash(rule: Mapping[str, Any], others: Sequence[Mapping[str, Any]]) -> None:
    """Refuse a second switched-on rule on the same ads that sets the same number."""
    mine = set(rule["numbers"])
    for o in others:
        same_ads = o["scope_kind"] == rule["scope_kind"] and o["scope_id"] == rule["scope_id"]
        both = mine & set(o.get("numbers") or {})
        if o.get("enabled") and same_ads and both:
            raise ValueError(
                f"“{o['name']}” already sets {', '.join(sorted(both))} for these ads: "
                "change that rule, switch it off, or leave those numbers out of this one."
            )


def readable(row: Mapping[str, Any]) -> dict[str, Any] | None:
    """A stored row as a rule, or None when this version cannot read it (skipped, never
    guessed)."""
    if row.get("scope_kind") not in SCOPES or not row.get("id"):
        return None
    action = row.get("action")
    return {
        "id": str(row["id"]),
        "name": str(row.get("name") or ""),
        "scope_kind": row["scope_kind"],
        "scope_id": str(row.get("scope_id") or ""),
        "scope_label": row.get("scope_label"),
        "numbers": {
            k: float(v)
            for k, v in (row.get("numbers") or {}).items()
            if k in AD_NUMBERS + CAMPAIGN_NUMBERS and isinstance(v, int | float)
        },
        "conditions": [
            c
            for c in (row.get("conditions") or [])
            if isinstance(c, dict) and c.get("measure") in MEASURES
        ],
        "action": action if action in ACTIONS else None,
        "note": row.get("note"),
        "enabled": bool(row.get("enabled")),
        "updated_by": row.get("updated_by"),
        "updated_at": row.get("updated_at"),
    }
