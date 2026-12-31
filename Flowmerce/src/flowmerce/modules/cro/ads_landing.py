"""Ads x landing pages: what Meta ads spend on each landing page, joined with how that page converts
in Shopify (owner request 2026-11-30: "kaunsa ad kis landing page pe paisa jala raha hai").

Shopify knows how a page converts but not what the visits cost; Meta knows what an ad costs but
not how the page it links to behaves for every visitor. Joined per page (the ad's link, normalised
like the Landing pages tab):

* spend, Meta landing page views (lpv), Meta purchases and value, and the ads behind the page;
* the page's Shopify visits, bounce, add to cart, conversion and revenue per visit (all sources);
* cost per ad visit = spend / lpv, and "left per ad visit" = the page's revenue per visit - the cost
  per ad visit: what an ad visit brings in before product costs (the research's "profit per visitor"
  idea, Convertify 2026). Negative = each paid visit costs more than such a visit brings in.
* a verdict: `fix_page` (paid traffic lands on a page converting well below the store), `scale`
  (well above the store, worth more budget), `ok`, or `no_page_data` (Shopify has too few visits on
  that path, or the link goes elsewhere).

Shopify's figures are for every visit to the page, not only the ad's: a page that converts badly
for everyone is the page's problem whoever sends the traffic. Pure functions, no I/O.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from .landing import norm_path
from .recommendations import fair_rate

MIN_SPEND = 50.0  # a page with less ad spend in the window is listed but never flagged
FIX_BELOW = 0.7  # converts under 70% of the store rate: fix the page (or point the ads elsewhere)
SCALE_ABOVE = 1.3  # converts 30%+ above the store rate: worth more budget
MIN_VISITS = 200  # Shopify visits a page needs before its rate is trusted


def by_page(ads: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Ad rows added up per landing path (pure)."""
    acc: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "spend": 0.0,
            "lpv": 0,
            "impressions": 0,
            "purchases": 0.0,
            "value": 0.0,
            "ads": [],
        }
    )
    for a in ads:
        p = acc[norm_path(a.get("link_url"))]
        p["spend"] += float(a.get("spend") or 0)
        p["lpv"] += int(a.get("lpv") or 0)
        p["impressions"] += int(a.get("impressions") or 0)
        p["purchases"] += float(a.get("purchases") or 0)
        p["value"] += float(a.get("value") or 0)
        p["ads"].append(
            {
                "name": a.get("name") or "",
                "spend": float(a.get("spend") or 0),
                "lpv": int(a.get("lpv") or 0),
            }
        )
    for p in acc.values():
        p["ads"].sort(key=lambda x: -x["spend"])
    return dict(acc)


def _r(v: float | None, n: int = 2) -> float | None:
    return round(v, n) if v is not None else None


def join(
    ads: list[dict[str, Any]],
    pages: list[dict[str, Any]],
    store_cvr: float | None,
    aov: float | None,
    values: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    """One row per landing page that ads paid for, biggest spend first (pure). `pages` are the
    Landing pages tab's rows (rates in %), `store_cvr` in %. `values` (order value per page, for the
    Action plan) judges a page with dearer orders on sales per visit, like its own check."""
    shop = {norm_path(p.get("path")): p for p in pages}
    best = max(
        (p for p in pages if (p.get("sessions") or 0) >= MIN_VISITS and p.get("conversion_rate")),
        key=lambda p: p["conversion_rate"],
        default=None,
    )
    out = []
    for path, a in by_page(ads).items():
        p = shop.get(path)
        visits = int(p.get("sessions") or 0) if p else 0
        cvr = p.get("conversion_rate") if p else None
        rpv = p.get("revenue_per_session") if p else None
        cost_per_visit = a["spend"] / a["lpv"] if a["lpv"] else None
        trusted = p is not None and visits >= MIN_VISITS and cvr is not None and store_cvr
        verdict, impact, formula = "ok", None, ""
        value = (values or {}).get(str(p["path"]), aov) if p else aov
        fair = fair_rate(store_cvr, aov, value) if store_cvr and aov and value else store_cvr
        if not trusted:
            verdict = "no_page_data"
        elif a["spend"] >= MIN_SPEND and cvr < store_cvr * FIX_BELOW:  # type: ignore[operator]
            gap = (fair or 0) - cvr  # type: ignore[operator]
            verdict = "fix_page" if gap > 0 else "ok"
            if gap > 0 and value and a["lpv"]:
                impact = a["lpv"] * gap / 100 * value
                formula = (
                    f"{a['lpv']:,} ad visits x {gap:.2f} pts conversion gap x ${value:,.0f} "
                    "average order"
                )
        elif a["spend"] >= MIN_SPEND and cvr >= store_cvr * SCALE_ABOVE:  # type: ignore[operator]
            verdict = "scale"
            gap = cvr - store_cvr  # type: ignore[operator]
            if aov and a["lpv"]:
                impact = a["lpv"] * gap / 100 * aov
                formula = (
                    f"{a['lpv']:,} ad visits x {gap:.2f} pts above the store x ${aov:,.0f} "
                    "average order (extra these visits already earn)"
                )
        out.append(
            {
                "path": path,
                "spend": round(a["spend"], 2),
                "ad_visits": a["lpv"],
                "meta_purchases": round(a["purchases"], 1),
                "meta_value": round(a["value"], 2),
                "meta_roas": _r(a["value"] / a["spend"]) if a["spend"] else None,
                "ads": a["ads"][:5],
                "ad_count": len(a["ads"]),
                "visits": visits,
                "bounce_rate": p.get("bounce_rate") if p else None,
                "added_to_cart_rate": p.get("added_to_cart_rate") if p else None,
                "conversion_rate": cvr,
                "fair_rate": fair,
                "revenue_per_visit": rpv,
                "cost_per_ad_visit": _r(cost_per_visit),
                "left_per_ad_visit": _r(rpv - cost_per_visit)
                if rpv is not None and cost_per_visit is not None
                else None,
                "verdict": verdict,
                "impact": _r(impact),
                "impact_formula": formula,
                "better_page": best["path"]
                if verdict == "fix_page" and best and norm_path(best["path"]) != path
                else None,
                "better_page_cvr": best["conversion_rate"]
                if verdict == "fix_page" and best and norm_path(best["path"]) != path
                else None,
            }
        )
    out.sort(key=lambda r: -r["spend"])
    return out


def items(rows: list[dict[str, Any]], store_cvr: float | None) -> list[dict[str, Any]]:
    """Recommendations from the joined rows (pure): fix a page ads pay for, or scale one that
    converts well. Same shape as recommendations._rec (key, action, impact, diagnosis, steps,
    measure)."""
    out = []
    for r in rows:
        if r["verdict"] not in ("fix_page", "scale") or r["impact"] is None:
            continue
        top = ", ".join(f"'{a['name']}'" for a in r["ads"][:3]) or "the ads"
        line = (
            f"${r['spend']:,.0f} Meta spend, {r['ad_visits']:,} ad visits to {r['path']} "
            f"({r['ad_count']} ads)"
        )
        page_line = (
            f"Page converts {r['conversion_rate']:.2f}% vs store {store_cvr:.2f}% "
            f"on {r['visits']:,} visits, bounce {r['bounce_rate'] or 0:.1f}%"
        )
        money_line = (
            f"Each ad visit costs ${r['cost_per_ad_visit']:.2f} and such a visit brings in "
            f"${r['revenue_per_visit']:.2f}"
            if r["cost_per_ad_visit"] is not None and r["revenue_per_visit"] is not None
            else ""
        )
        evidence = [x for x in (line, page_line, money_line) if x]
        if r["verdict"] == "fix_page":
            steps = [
                f"Open {r['path']} on a phone as an ad visitor would and check what they see: "
                "the product the ad shows, the price, delivery promise and the add-to-cart button.",
                f"Make the page match the ads ({top}): same product, same offer, same words.",
            ]
            if r["better_page"]:
                steps.append(
                    f"Or point these ads to {r['better_page']} for now (converts "
                    f"{r['better_page_cvr']:.2f}%) while the page is fixed."
                )
            out.append(
                {
                    "key": f"ads_page_fix:{r['path']}",
                    "sample": (int(r["visits"]), r["conversion_rate"], r["fair_rate"] or 0.0, None),
                    "kind": "ads_page_fix",
                    "action": "fix",
                    "effort": "Medium",
                    "area": "Ads x landing pages",
                    "segment": f"Ads landing page · {r['path']}",
                    "title": f"Ads pay for {r['path']}, but few of its visitors buy",
                    "diagnosis": f"Paid traffic lands on a page that converts well below the "
                    f"store: {page_line.lower()}.",
                    "steps": steps,
                    "evidence": evidence[0],
                    "evidence_list": evidence,
                    "explanation": evidence[0],
                    "priority": "High",
                    "suggested_action": steps[1],
                    "affected_metric": "Ads x landing pages",
                    "impact": r["impact"],
                    "impact_formula": r["impact_formula"],
                    "measure": {
                        "metric": "Conversion rate on this page",
                        "baseline": f"{r['conversion_rate']:.2f}%",
                        "goal": f"{r['fair_rate']:.2f}%",
                        "check_after_days": 14,
                    },
                    "experiment_metric": "conversion_rate",
                    "page_path": r["path"],
                }
            )
        else:
            out.append(
                {
                    "key": f"ads_page_scale:{r['path']}",
                    "kind": "ads_page_scale",
                    "action": "promote",
                    "effort": "Low",
                    "area": "Ads x landing pages",
                    "segment": f"Ads landing page · {r['path']}",
                    "title": f"Put more ad budget on {r['path']}: it converts "
                    f"{r['conversion_rate']:.2f}% vs {store_cvr:.2f}% store",
                    "diagnosis": f"Ads sending people here get more back than average: "
                    f"{page_line.lower()}.",
                    "steps": [
                        f"Raise the budget of the ads that link here ({top}) step by step "
                        "(about 20% every few days) while the page keeps converting.",
                        "Use this page for new ads about the same products.",
                    ],
                    "evidence": evidence[0],
                    "evidence_list": evidence,
                    "explanation": evidence[0],
                    "priority": "Medium",
                    "suggested_action": "Raise the budget of the ads that link here",
                    "affected_metric": "Ads x landing pages",
                    "impact": r["impact"],
                    "impact_formula": r["impact_formula"],
                    "measure": {
                        "metric": "Conversion rate on this page",
                        "baseline": f"{r['conversion_rate']:.2f}%",
                        "goal": f"{r['conversion_rate']:.2f}% or more at higher spend",
                        "check_after_days": 14,
                    },
                    "experiment_metric": "conversion_rate",
                    "page_path": r["path"],
                }
            )
    return out


def merge(recs: list[dict[str, Any]], ad_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add the ads x landing items to the other recommendations (pure). When a page already has
    its own "fix this landing page" item, the ad figures join that item instead of a second one:
    both count the same lost orders, so two items would add them up twice."""
    by_key = {r["key"]: r for r in recs}
    out = list(recs)
    for a in ad_items:
        page = by_key.get(f"landing_fix:{a['page_path']}")
        if a["kind"] == "ads_page_fix" and page is not None:
            page["evidence_list"] = [*(page.get("evidence_list") or []), *a["evidence_list"]]
            page["steps"] = [*(page.get("steps") or []), *a["steps"][2:]]
            page["segment"] = f"{page.get('segment') or ''} · paid by Meta ads".strip(" ·")
            continue
        out.append(a)
    return out
