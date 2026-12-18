"""Ads routes, mounted under /api/ads. Every route checks the `view` permission like the rest of
Flowmerce; every change (rules, a suggestion marked, a manual sync) is written to the shared
audit log.

Errors the page can explain come back with a `code`:
  400 bad_request, 404 not_found, 503 not_configured (no Meta keys) / not_synced (first read not
  finished) / google_not_connected (phase 3), 503 schema_missing / permission_denied /
  connection_failed (Supabase). `brand` is 'ridhi' or 'cpc' on every route.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Body, Request

from ..seo.audit import audit
from ..seo.auth import require_perm
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import check_fix_service, scheduler, service, today_service
from .config import NEW_DB_SCHEMA, ads_schema

ads = APIRouter(prefix="/api/ads")

_BODY: Any = Body(default={})
_SUPABASE_STATUS = {
    "not_configured": 503,
    "schema_missing": 503,
    "permission_denied": 503,
    "connection_failed": 503,
    "bad_request": 400,
    "not_found": 404,
    "conflict": 409,
}


def _call[T](fn: Callable[[], T]) -> T:
    """Run a service call and turn its known failures into explained HTTP errors."""
    try:
        return fn()
    except service.InputError as e:
        raise HttpError(400, str(e), "bad_request") from None
    except LookupError as e:
        raise HttpError(404, str(e), "not_found") from None
    except service.NotReadyError as e:
        raise HttpError(503, e.message, e.code) from None
    except service.GoogleNotConnectedError as e:
        raise HttpError(503, e.message, "google_not_connected") from None
    except SupabaseError as e:
        message = e.message
        if e.state == "schema_missing" and ads_schema() == NEW_DB_SCHEMA:
            message = (
                "The Ads functions are missing in the new database (schema `flowmerce`): run "
                "new-database-sql/ads_functions.sql in Supabase first."
            )
        elif e.state == "schema_missing":
            message = (
                "The Ads tables are missing, or the `ads` schema is not exposed in Supabase "
                "(Project Settings "
                "-> Data API -> Exposed schemas). Run db/central/115_ads.sql (and "
                "117_ads_google.sql for Google) first."
            )
        raise HttpError(_SUPABASE_STATUS.get(e.state, 502), message, e.state) from None


def _who(user: dict[str, Any]) -> str:
    return str(user.get("email") or user.get("name") or "team")


def _range(request: Request) -> tuple[str | None, str | None, str | None, str | None]:
    """from, to, compare and cfrom (a custom comparison's first day) from the address."""
    return tuple(_q(request, k) for k in ("from", "to", "compare", "cfrom"))  # type: ignore[return-value]


def _q(request: Request, key: str) -> str | None:
    v = request.query_params.get(key)
    return v[:20] if v else None


@ads.get("/settings")
def settings(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The accounts the page reads, when each was last read, and the account's today."""
    require_perm(request, "view")
    return _call(lambda: service.settings(brand))


@ads.get("/overview")
def overview(request: Request, brand: str = "ridhi", platform: str = "all") -> dict[str, Any]:
    """Store sales against ad spend, the scaling gate, the goal and the day strip."""
    require_perm(request, "view")
    return _call(
        lambda: service.overview(
            brand,
            platform,
            _q(request, "from"),
            _q(request, "to"),
            _q(request, "compare"),
            _q(request, "cfrom"),
        )
    )


@ads.get("/days")
def days(request: Request, brand: str = "ridhi", platform: str = "all") -> dict[str, Any]:
    """Daily spend, store sales and MER for up to 366 days: the Overview strip by week or month."""
    require_perm(request, "view")
    return _call(lambda: service.days(brand, platform, _q(request, "from"), _q(request, "to")))


@ads.get("/company")
def company(request: Request) -> dict[str, Any]:
    """Both brands together (the company view): spend, store sales, MER, each brand's spend call."""
    require_perm(request, "view")
    return _call(
        lambda: service.company(
            _q(request, "from"), _q(request, "to"), _q(request, "compare"), _q(request, "cfrom")
        )
    )


@ads.get("/company-days")
def company_days(request: Request) -> dict[str, Any]:
    """Both brands' daily spend, store sales and MER (up to 366 days): the company strip."""
    require_perm(request, "view")
    return _call(lambda: service.company_days(_q(request, "from"), _q(request, "to")))


@ads.get("/campaigns")
def campaigns(request: Request, brand: str = "ridhi", platform: str = "all") -> dict[str, Any]:
    """Every campaign with CBO health and its ad sets."""
    require_perm(request, "view")
    return _call(lambda: service.campaigns(brand, platform, *_range(request)))


@ads.get("/creatives")
def creatives(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Every Meta ad with its verdict, figures and video drop-off."""
    require_perm(request, "view")
    return _call(lambda: service.creatives(brand, *_range(request)))


@ads.get("/funnel")
def funnel(request: Request, brand: str = "ridhi", platform: str = "all") -> dict[str, Any]:
    """From impression to purchase, against the comparison."""
    require_perm(request, "view")
    return _call(
        lambda: service.funnel(
            brand,
            platform,
            _q(request, "from"),
            _q(request, "to"),
            _q(request, "compare"),
            _q(request, "cfrom"),
        )
    )


@ads.get("/diagnosis")
def diagnosis(request: Request, brand: str = "ridhi", days: int = 7) -> dict[str, Any]:
    """Why the Meta ads lose money: broken journey steps, their cause, actions and money at
    stake. `days`: 7, 14 or 28 settled days, unless from / to are given."""
    require_perm(request, "view")
    return _call(lambda: service.diagnosis(brand, _q(request, "from"), _q(request, "to"), days))


@ads.get("/diagnosis/store")
def diagnosis_store(request: Request, brand: str = "ridhi", days: int = 7) -> dict[str, Any]:
    """The Diagnosis advice fitted to the store: payments, order values, codes, products, page
    speed and ad landing pages for the same settled days, by finding code."""
    require_perm(request, "view")
    return _call(lambda: service.diagnosis_store(brand, days))


@ads.patch("/diagnosis/{finding_id}")
def mark_diagnosis(
    request: Request,
    finding_id: str,
    brand: str = "ridhi",
    days: int = 7,
    body: dict[str, Any] = _BODY,
) -> dict[str, Any]:
    """Mark a finding done, skipped or open again (in Flowmerce only)."""
    user = require_perm(request, "view")
    status = str((body or {}).get("status") or "")
    out = _call(
        lambda: service.mark_diagnosis(
            brand,
            finding_id[:200],
            status,
            _who(user),
            _q(request, "from"),
            _q(request, "to"),
            days,
        )
    )
    audit(
        user,
        "ads.diagnosis_marked",
        "ads_action",
        finding_id[:200],
        brand,
        f"Marked {status}: {out.get('title', '')}",
    )
    return out


@ads.get("/gap")
def gap(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Proven test ads missing from the scaling campaign."""
    require_perm(request, "view")
    return _call(lambda: service.gap(brand))


@ads.get("/audiences")
def audiences(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Ads > Audiences: who buys each product line, where they live, winners to remake."""
    require_perm(request, "view")
    return _call(lambda: service.audiences(brand))


@ads.get("/checks")
def checks(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Ads > Checks: live ads and new ad sets with a set-up mistake (team feedback, 12 Dec 2026)."""
    require_perm(request, "view")
    return _call(lambda: service.checks(brand))


@ads.post("/checks/fixed")
def mark_check(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Mark a Checks problem fixed ({id, fixed: true}) or take the mark back (fixed: false). The id
    is in the body: ids hold colons. Flowmerce only: nothing changes in Meta (ADS_CHECK_FIX)."""
    user = require_perm(request, "view")
    problem_id = str((body or {}).get("id") or "")[:300]
    fixed = (body or {}).get("fixed") is not False
    mark = check_fix_service.mark_fixed if fixed else check_fix_service.mark_not_fixed
    out = _call(lambda: mark(brand, problem_id, _who(user)))
    verb = "Marked fixed" if fixed else "Marked not fixed"
    audit(user, "ads.check_marked", "ads_check", problem_id, brand, f"{verb}: {out['name']}")
    return out


@ads.post("/checks/read-again")
def read_check_again(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Read one ad from Meta now ({ad_id}) and check it again (ADS_CHECK_FIX; the live copy only).
    Read-only toward Meta."""
    user = require_perm(request, "view")
    ad_id = str((body or {}).get("ad_id") or "")
    if not ad_id.isdigit():
        raise HttpError(400, "Unknown ad: reload the page.", "bad_request")
    out = _call(lambda: check_fix_service.read_again(brand, ad_id, _who(user)))
    audit(
        user,
        "ads.check_read_again",
        "ads_ad",
        ad_id,
        brand,
        f"Read again from Meta: {out['name']} ({len(out['still'])} still found)",
    )
    return out


@ads.get("/today")
def today(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Ads > Today: the media buyer's ranked list for the brand (owner, 11 Dec 2026)."""
    require_perm(request, "view")
    return _call(lambda: today_service.today(brand))


@ads.post("/today/mark")
def mark_today(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Mark a Today card done, dismissed (with a reason), later (with a look-again day) or open
    again. The card's id is in the body: ids hold colons, spaces and quotes. Flowmerce only:
    nothing changes in Meta or Google."""
    user = require_perm(request, "view")
    change = body or {}
    out = _call(lambda: today_service.mark(brand, change, _who(user)))
    audit(
        user,
        "ads.today_marked",
        "ads_action",
        str(out["id"])[:200],
        brand,
        f"Marked {out['state']}: {out.get('title', '')}"
        + (f" ({out['reason']})" if out.get("reason") else "")
        + (f" until {out['look_again']}" if out.get("look_again") else ""),
    )
    return out


@ads.get("/plan/funnel")
def plan_funnel(
    request: Request, brand: str = "ridhi", days: int = 7, ad_set: str | None = None
) -> dict[str, Any]:
    """The funnel of one of Creative's version briefs, read when its row is opened: an ad set
    (`ad_set`) or a group of ads (`ads`, comma-separated ids), over the last `days` (7 or 30). The
    address keeps the name of the media buyer's plan it was built for (10 Dec 2026)."""
    require_perm(request, "view")
    listed = (request.query_params.get("ads") or "")[:8000]
    ids = tuple(sorted({i.strip() for i in listed.split(",") if i.strip()}))
    return _call(lambda: service.group_funnel(brand, days, ad_set, ids))


@ads.get("/rules")
def rules(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Every threshold for the brand, the rupee rate, the defaults and the glossary."""
    require_perm(request, "view")
    return _call(lambda: service.rules(brand))


@ads.patch("/rules")
def save_rules(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Change thresholds (and the rupee rate, from today on)."""
    user = require_perm(request, "view")
    out = _call(lambda: service.save_rules(brand, body, _who(user)))
    audit(user, "ads.rules_changed", "ads_rules", brand, brand, "Changed Ads rules", details=body)
    return out


@ads.patch("/rules/offer")
def save_live_offer(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Save the brand's live offer, which Creative's version briefs write into new versions."""
    user = require_perm(request, "view")
    out = _call(lambda: service.save_live_offer(brand, body, _who(user)))
    audit(
        user,
        "ads.live_offer_saved",
        "ads_offer_facts",
        brand,
        brand,
        "Saved the live offer",
        details=body,
    )
    return out


@ads.patch("/rules/claims")
def save_claims(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Confirm or un-confirm claims the brand's ads may make ({claim key: true/false}); the audit
    log keeps who changed which (owner, 17 Dec 2026)."""
    user = require_perm(request, "view")
    out = _call(lambda: service.save_claims(brand, body, _who(user)))
    audit(
        user,
        "ads.claims_changed",
        "ads_offer_facts",
        brand,
        brand,
        "Changed the confirmed ad claims",
        details=body,
    )
    return out


# Rules for specific ads (owner, 17 Dec 2026; ADS_AD_RULES). Changing one needs Full access to
# Ads (section_access refuses every change under /api/ads to View only); each change is audited.
@ads.get("/rules/ad-choices")
def ad_rule_choices(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The campaigns, ad sets and ads a rule can be for (read when the rule form opens)."""
    require_perm(request, "view")
    return _call(lambda: service.ad_rule_choices(brand))


@ads.post("/rules/ad-rules")
def add_ad_rule(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Add a rule for specific ads."""
    user = require_perm(request, "view")
    out = _call(lambda: service.save_ad_rule(brand, None, body, _who(user)))
    rule = out["rule"] or {}
    audit(
        user,
        "ads.ad_rule_added",
        "ads_ad_rule",
        str(rule.get("id")),
        brand,
        f"Added the ad rule \u201c{rule.get('name')}\u201d",
        details=body,
    )
    return out


@ads.patch("/rules/ad-rules/{rule_id}")
def change_ad_rule(
    request: Request, rule_id: str, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Change a rule for specific ads (the whole rule is sent)."""
    user = require_perm(request, "view")
    out = _call(lambda: service.save_ad_rule(brand, _rule_id(rule_id), body, _who(user)))
    audit(
        user,
        "ads.ad_rule_changed",
        "ads_ad_rule",
        rule_id,
        brand,
        f"Changed the ad rule \u201c{(out['rule'] or {}).get('name')}\u201d",
        details=body,
    )
    return out


@ads.delete("/rules/ad-rules/{rule_id}")
def delete_ad_rule(request: Request, rule_id: str, brand: str = "ridhi") -> dict[str, Any]:
    """Delete a rule for specific ads; the audit line keeps what it was."""
    user = require_perm(request, "view")
    out = _call(lambda: service.delete_ad_rule(brand, _rule_id(rule_id)))
    audit(
        user,
        "ads.ad_rule_deleted",
        "ads_ad_rule",
        rule_id,
        brand,
        f"Deleted the ad rule \u201c{(out['rule'] or {}).get('name')}\u201d",
        details=out["rule"],
    )
    return out


def _rule_id(raw: str) -> str:
    """A rule id is a UUID; anything else is refused before it reaches the database."""
    try:
        return str(uuid.UUID(raw))
    except ValueError:
        raise HttpError(400, "Unknown rule: reload the page.", "bad_request") from None


@ads.post("/sync")
def sync_now(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Read the brand's Meta account now (it also runs in the background every ADS_SYNC_MINUTES)."""
    user = require_perm(request, "view")
    out = _call(lambda: scheduler.sync_one(brand))
    audit(
        user,
        "ads.sync",
        "ads_account",
        brand,
        brand,
        f"Read the Meta account now: {out.get('state')}",
    )
    return out
