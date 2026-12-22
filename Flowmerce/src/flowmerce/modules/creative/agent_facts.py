"""The weekly agent's facts and the cleaning of its plan. No network, no Claude, no database.

Flowmerce works out every figure and writes it as a numbered fact ("F3: ..."). Claude plans from
the facts and answers with their numbers; the page prints the facts themselves, so a figure shown
as evidence is always Flowmerce's own. A piece of work that rests on no known fact is dropped.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from typing import Any
from urllib.parse import urlsplit

from .prompts import AGENT_KINDS, FUNNEL_STAGES

MAX_ITEMS = 5
NEEDS_AD = ("new_ad", "new_version")  # approved: saved as a concept, with a designer brief
ADS_EACH = 8
GROUPS_EACH = 3
GROUP_MIN_ADS = 3  # fewer ads say something about those ads, not about the print or hook
# Shops where a sale is not (fully) seen by the store's Meta pixel.
MARKETPLACES = {"Amazon": ("amazon", "amzn", "a.co"), "Etsy": ("etsy",)}
RUNNING_DAYS = 3  # an ad that delivered this recently counts as running
SEASON_AHEAD_DAYS = 60
# The last three are known only while CREATIVE_TAG_DETAILS is on (creative_groups.py).
DIMENSIONS = (
    "hook_type", "visual_style", "format", "print", "color", "category",
    "product_type", "offer", "audience",
)
CONCEPT_FIELDS = {"hook": 500, "angle": 500, "message": 1000, "offer": 500, "persona": 300}

Fact = dict[str, Any]


def _words(value: Any) -> str:
    return str(value or "").replace("_", " ")


def _figures(x: Mapping[str, Any], money: str) -> str:
    rates, sums = x.get("rates") or {}, x.get("sums") or {}
    out = [f"spend {float(sums.get('spend') or 0):,.0f} {money}"]
    if rates.get("roas") is not None:
        out.append(f"ROAS {rates['roas']}")
    if rates.get("ctr") is not None:
        out.append(f"CTR {rates['ctr']}%")
    out.append(f"{float(sums.get('purchases') or 0):,.0f} purchases")
    return ", ".join(out)


def marketplace(ad: Mapping[str, Any]) -> str | None:
    """The marketplace an ad sends people to, by its link; by its own words when the link is not
    known. Meta's purchases and ROAS miss sales made there."""
    link = str(ad.get("linkUrl") or "").strip().lower()
    if link:
        host = urlsplit(link if "//" in link else f"//{link}").hostname or ""
        for name, marks in MARKETPLACES.items():
            if any(host == m or m in host.split(".") for m in marks):
                return name
        return None
    tags = ad.get("tags") or {}
    words = f"{tags.get('hook_text')} {ad.get('headline')} {ad.get('primaryText')}".lower()
    return next((n for n in MARKETPLACES if re.search(rf"\b{n.lower()}\b", words)), None)


def last_days(rows: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """The last day each ad was shown, from the period's ad-day rows."""
    out: dict[str, str] = {}
    for r in rows:
        day, ad = str(r.get("day") or "")[:10], str(r.get("ad_id") or "")
        if ad and day and float(r.get("impressions") or 0) > 0 and day > out.get(ad, ""):
            out[ad] = day
    return out


def _season_facts(
    calendar: list[dict[str, str]], products: list[dict[str, Any]], today: date
) -> list[str]:
    """The season running now and those that start within SEASON_AHEAD_DAYS."""
    out: list[str] = []
    for s in calendar:
        fit = sum(1 for p in products if p.get("season_fit") == s["season"])
        tail = f"; {fit} products are tagged for it" if fit else ""
        for year in (today.year - 1, today.year, today.year + 1):
            start = _day(year, s["start"])
            end = _day(year + (s["end"] < s["start"]), s["end"])
            if start <= today <= end:
                out.append(
                    f"Season now: {s['season']}, until {end:%d %b %Y} "
                    f"({(end - today).days} days left){tail}"
                )
            elif today < start <= today + timedelta(days=SEASON_AHEAD_DAYS):
                out.append(
                    f"Coming season: {s['season']} starts {start:%d %b %Y}, in "
                    f"{(start - today).days} days{tail}"
                )
    return out


def _day(year: int, mmdd: str) -> date:
    month, day = (int(x) for x in mmdd.split("-"))
    if (month, day) == (2, 29):
        return date(year, 3, 1) - timedelta(days=1)
    return date(year, month, day)


def build(
    patterns: Mapping[str, Any],
    last: Mapping[str, str],
    findings: Iterable[Mapping[str, Any]],
    calendar: list[dict[str, str]],
    products: list[dict[str, Any]],
    today: date,
    results: Iterable[str] = (),
    videos: Iterable[tuple[str, str]] = (),
) -> list[Fact]:
    """Every fact the plan may rest on: [{id, text, adId, adName, canStop}]. Empty when no ad has
    enough data to be judged: then there is nothing to plan from. `results` says how the earlier
    ideas did (tracking.told), `videos` which parts of which videos hold people (watch.told)."""
    ads = [a for a in patterns.get("ads") or [] if a.get("verdict") != "insufficient_data"]
    if not ads:
        return []
    out: list[Fact] = []
    money = str(patterns.get("currency") or "")
    period = f"{patterns.get('from')} to {patterns.get('to')}"
    rule = patterns.get("rule") or {}
    newest = max(last.values(), default="")
    recent = (
        (date.fromisoformat(newest) - timedelta(days=RUNNING_DAYS)).isoformat() if newest else ""
    )
    running = {i for i, d in last.items() if recent and d >= recent}

    def add(text: str, ad: Mapping[str, Any] | None = None, can_stop: bool = False) -> None:
        out.append(
            {
                "id": f"F{len(out) + 1}",
                "text": text,
                "adId": str(ad["adId"]) if ad else None,
                "adName": str(ad.get("name") or "") if ad else None,
                "canStop": can_stop,
            }
        )

    verdicts = patterns.get("verdicts") or {}
    add(
        f"{period}: {verdicts.get('winner', 0)} winning, {verdicts.get('average', 0)} average and "
        f"{verdicts.get('loser', 0)} losing ads with enough data; target ROAS "
        f"{rule.get('target_roas')}, break-even {rule.get('breakeven_roas')}"
    )

    def describe(ad: Mapping[str, Any]) -> str:
        tags = ad.get("tags") or {}
        shown = [_words(tags[k]) for k in DIMENSIONS if tags.get(k)]
        state = (
            "running" if ad["adId"] in running else f"last shown {last.get(ad['adId'], 'unknown')}"
        )
        about = ad.get("productTitle") or ad.get("collectionTitle")
        opening = _cut(tags.get("hook_text") or ad.get("headline"), 120)
        return (
            f'"{str(ad.get("name") or "")[:120]}" ({state}'
            + (f"; {about}" if about else "")
            + f"): {_figures(ad, money)}"
            + (f"; {', '.join(shown)}" if shown else "")
            + (f'; opens with "{opening}"' if opening else "")
            + (
                f"; sells on {shop}: Meta misses sales made there, so its ROAS may be too low"
                if (shop := marketplace(ad))
                else ""
            )
        )

    winners = sorted(
        (a for a in ads if a["verdict"] == "winner"),
        key=lambda a: (a.get("sums") or {}).get("value") or 0,
        reverse=True,
    )
    sold = patterns.get("faded") or {}  # only while CREATIVE_FADED is on
    lost = [a for a in ads if a["verdict"] == "loser"]
    lost.sort(key=lambda a: (a.get("sums") or {}).get("spend") or 0, reverse=True)
    # A losing ad that is already off needs nothing done, unless its idea sold well before.
    losers = [a for a in lost if a["adId"] in running and a["adId"] not in sold]
    faded: dict[str, Mapping[str, Any]] = {}  # one per creative: of its copies, the most spent on
    for a in lost:
        if a["adId"] in sold:
            faded.setdefault(sold[a["adId"]]["lead"], a)
    for a in winners[:ADS_EACH]:
        add(f"Winning ad {describe(a)}", a)
    for a in losers[:ADS_EACH]:
        add(f"Losing ad {describe(a)}", a, can_stop=marketplace(a) is None)
    for a in list(faded.values())[:ADS_EACH]:
        before = sold[a["adId"]]
        add(
            f"Faded ad {describe(a)}. Before these dates it sold well: {before['purchases']} "
            f"purchases at ROAS {before['roas']}. The idea worked and the ad wore out: suggest a "
            "fresh version, do not drop the idea",
            a,
            can_stop=a["adId"] in running and marketplace(a) is None,
        )

    by_id = {a["adId"]: a for a in patterns.get("ads") or []}
    shown = 0
    for f in findings:
        entity = f.get("entity") or {}
        ad = by_id.get(str(entity.get("id") or ""))
        if (
            ad is None
            or entity.get("level") != "ad"
            or f.get("step") != "ad"
            or f.get("status", "open") != "open"
            or ad["adId"] not in running
            or shown >= ADS_EACH
        ):
            continue
        shown += 1
        proven = "proven" if f.get("severity") == "act" else "worse, not proven yet"
        evidence = "; ".join(str(e) for e in (f.get("evidence") or [])[:3])
        add(
            f'Ads diagnosis, "{str(ad.get("name") or "")[:120]}": {f.get("title")} ({proven})'
            + (f". {evidence}" if evidence else ""),
            ad,
            can_stop=ad["verdict"] != "winner" and marketplace(ad) is None,
        )

    for text in results:
        add(text)
    for text, ad_id in videos:
        add(text, by_id.get(ad_id))

    for dim in DIMENSIONS:
        groups = [
            g
            for g in (patterns.get("dimensions") or {}).get(dim) or []
            if g.get("verdict") != "insufficient_data"
            and int(g.get("ads") or 0) >= GROUP_MIN_ADS
            and g.get("value") not in ("untagged", "other", None)
        ]
        groups.sort(key=lambda g: (g.get("rates") or {}).get("roas") or 0, reverse=True)
        if len(groups) < 2:
            continue
        picked = groups[:GROUPS_EACH] + [g for g in groups[-1:] if g not in groups[:GROUPS_EACH]]
        for g in picked:
            add(
                f'{_words(dim).capitalize()} "{_words(g["value"])}" ({g.get("ads")} ads): '
                f"{_figures(g, money)}"
            )
    for text in _season_facts(calendar, products, today):
        add(text)
    return out


def _cut(value: Any, limit: int) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def clean_plan(data: Mapping[str, Any], facts: list[Fact]) -> dict[str, Any]:
    """Claude's plan, checked against the facts: at most MAX_ITEMS pieces of work, each on at least
    one real fact. "Stop this ad" must point at an ad whose own facts allow it, and a new version
    at the ad it replaces; anything else is left out rather than guessed."""
    known = {f["id"]: f for f in facts}
    items: list[dict[str, Any]] = []
    for raw in data.get("items") or []:
        if not isinstance(raw, dict) or len(items) >= MAX_ITEMS:
            continue
        kind, title = raw.get("kind"), _cut(raw.get("title"), 160)
        ids = [i for i in dict.fromkeys(raw.get("facts") or []) if i in known]
        about = known.get(str(raw.get("ad_fact") or ""))
        ad = about if about and about.get("adId") else None
        if kind not in AGENT_KINDS or not title or not ids:
            continue
        if kind in ("stop_ad", "new_version") and ad is None:
            continue
        if kind == "stop_ad" and not (ad and ad["canStop"]):
            continue
        item: dict[str, Any] = {
            "kind": kind,
            "title": title,
            "why": _cut(raw.get("why"), 500),
            "action": _cut(raw.get("action"), 500),
            "evidence": [known[i]["text"] for i in ids[:4]],
            "adId": ad["adId"] if ad else None,
            "adName": ad["adName"] if ad else None,
            "concept": None,
        }
        if kind in NEEDS_AD:
            given = raw.get("concept")
            concept: dict[str, Any] = given if isinstance(given, dict) else {}
            if not _cut(concept.get("hook"), 500):
                continue
            item["concept"] = {k: _cut(concept.get(k), n) for k, n in CONCEPT_FIELDS.items()}
            stage = concept.get("funnel_stage")
            item["concept"]["funnel_stage"] = stage if stage in FUNNEL_STAGES else "tof"
        items.append(item)
    return {"summary": _cut(data.get("summary"), 800), "items": items}


def item_words(item: Mapping[str, Any]) -> str:
    """Every word of one piece of work a person would pass on: its title, why, action and its new
    ad's hook, angle, message, offer and persona (for the claims guard, 17 Dec 2026)."""
    concept = item.get("concept") or {}
    parts = [item.get("title"), item.get("why"), item.get("action")]
    parts += [concept.get(k) for k in CONCEPT_FIELDS]
    return "\n".join(str(p) for p in parts if p)
