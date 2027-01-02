"""What became of every saved idea: Idea -> Brief -> Ad live -> Result (owner, 4 Dec 2026).

A person says which Meta ads were made from an idea; everything else is worked out. The result is
the linked ads' own figures since they were made, judged together by the store's winner / loser
rule. No Claude call, and nothing is changed in Meta.

Which ads belong to an idea, and which ideas were dropped, is kept in app_settings under
`creative_tracking:<brand>`, so no table is added:
{"links": {"<concept id>": [{"id", "name", "by", "at"}]}, "dropped": {"<concept id>": {"by", "at"}}}
"""

from __future__ import annotations

import math
import re
import threading
from collections import Counter
from collections.abc import Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from ..seo.db import now
from . import dollars, generate, products, service, tagging
from . import patterns as p
from .agent_facts import marketplace
from .config import creative_config, is_new_db

STAGES = ("to_brief", "to_make", "live", "result", "dropped")
MAX_ADS = 20  # linked to one idea: the same ad is often copied into several ad sets
CHOICES = 30  # ads offered at a time when linking
ID_CHUNK = 100  # ids in one Supabase address
MAX_RESULTS = 10  # ideas whose result the weekly agent reads
_AD_ID = re.compile(r"^[0-9]{1,40}$")
_WORD = re.compile(r"[a-z]{3,}")

_lock = threading.Lock()  # around every read-change-write of a brand's links


def _key(brand: str) -> str:
    return f"creative_tracking:{brand}"


def _saved(brand: str) -> dict[str, dict[str, Any]]:
    kept = generate._read(_key(brand))
    return {"links": kept.get("links") or {}, "dropped": kept.get("dropped") or {}}


def _chunks(ids: list[str]) -> Iterable[str]:
    for i in range(0, len(ids), ID_CHUNK):
        yield ",".join(ids[i : i + ID_CHUNK])


# ------------------------------------------------------------------------------------- reading
def _briefed(concept_ids: list[str]) -> set[str]:
    """The ideas that have a designer brief."""
    out: set[str] = set()
    for part in _chunks(concept_ids):
        rows = service.select_all(
            products.client(),
            "brief",
            [("select", "id,concept_id"), ("concept_id", f"in.({part})")],
            "id.asc",
        )
        out.update(str(r["concept_id"]) for r in rows)
    return out


def _ad_rows(brand: str, ad_ids: list[str]) -> list[dict[str, Any]]:
    """The ad-day rows of these ads since they were made, in the shape of `service._rows`, after one
    row per ad with its name, picture and link. An ad deleted in Meta keeps its figures."""
    from ..ads.config import ads_client
    from ..ads.data import read_all, store_of

    ads: Any = ads_client()
    new_db = is_new_db(ads)
    out: list[dict[str, Any]] = []
    for part in _chunks(ad_ids):
        details = tagging.store_ads(brand, ad_ids=part.split(","))
        out += [
            {**a, "ad_id": i, "ad_name": a.get("name"), "ad_format": a.get("format")}
            for i, a in details.items()
        ]
        if new_db:
            by_key = {str(a["key"]): i for i, a in details.items()}
            rows = (
                read_all(
                    ads,
                    "ads_daily",
                    [
                        (
                            "select",
                            "entity_id,day,spend,impressions,clicks,purchases,purchase_value,"
                            "video_p25,video_thruplays",
                        ),
                        ("store_id", f"eq.{store_of(brand, ads)['id']}"),
                        ("level", "eq.ad"),
                        ("entity_id", f"in.({','.join(by_key)})"),
                        ("order", "day.asc,entity_id.asc"),
                    ],
                )
                if by_key
                else []
            )
            found = [{**r, "ad_id": by_key[str(r["entity_id"])]} for r in rows]
        else:
            rows = service.select_all(
                ads,
                "daily",
                [
                    ("select", "ad_id,day,spend,impressions,clicks,purchases,value,p25"),
                    ("ad_id", f"in.({part})"),
                ],
                "ad_id.asc,day.asc",
            )
            found = [
                {**r, "purchase_value": r.get("value"), "video_p25": r.get("p25")} for r in rows
            ]
        # A day's video figures count only on a video's row (patterns.ad_performance).
        formats = {i: a.get("format") for i, a in details.items()}
        out += [{**r, "ad_format": formats.get(str(r["ad_id"]))} for r in found]
    return out


def _figures(brand: str, ad_ids: list[str]) -> list[dict[str, Any]]:
    """`_ad_rows`, kept like the other ad reads (5 minutes, cleared by every Ads sync)."""
    from ..ads import data as ads_data

    if not ad_ids:
        return []
    return ads_data.answer(
        ("creative_idea_ads", brand, tuple(ad_ids)), lambda: _ad_rows(brand, ad_ids)
    )


def added_up(ads: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Several ads (`patterns.ad_performance`) as one: their sums and rates, the first day any of
    them was shown, and the marketplace one of them sells on."""
    ads = list(ads)
    total = dict.fromkeys(p.SUM_FIELDS, 0.0)
    for ad in ads:
        for k in total:
            total[k] += float((ad.get("sums") or {}).get(k) or 0)
    return {
        "sums": total,
        "rates": p.rates(total),
        "firstDay": min((a["firstDay"] for a in ads if a.get("firstDay")), default=None),
        "marketplace": next((shop for a in ads if (shop := marketplace(a))), None),
    }


def judge(
    links: list[Mapping[str, Any]],
    by_id: Mapping[str, Mapping[str, Any]],
    rule: dict[str, float],
) -> dict[str, Any]:
    """The linked ads with their own figures, and their result together. An idea that earns too
    little by Meta's count while it sells on a marketplace is "unclear": Meta misses sales there."""
    ads: list[dict[str, Any]] = []
    together = added_up(by_id.get(str(link["id"])) or {} for link in links)
    total, shop = together["sums"], together["marketplace"]
    for link in links:
        ad = by_id.get(str(link["id"])) or {}
        sums = ad.get("sums") or {}
        ads.append(
            {
                "adId": str(link["id"]),
                "name": ad.get("name") or link.get("name") or "",
                "thumbnailUrl": ad.get("thumbnailUrl"),
                "firstDay": ad.get("firstDay"),
                "spend": round(float(sums.get("spend") or 0), 2),
                "roas": (ad.get("rates") or {}).get("roas"),
            }
        )
    verdict = p.verdict(total, rule)
    if shop and verdict in ("loser", "average"):
        verdict = "unclear"
    return {
        "ads": ads,
        "result": {
            "verdict": verdict,
            "marketplace": shop,
            "spend": round(total["spend"], 2),
            "purchases": round(total["purchases"]),
            "value": round(total["value"], 2),
            "roas": together["rates"]["roas"],
            "ctr": together["rates"]["ctr"],
            "firstDay": together["firstDay"],
        }
        if links
        else None,
    }


def stage_of(dropped: bool, briefed: bool, result: Mapping[str, Any] | None) -> str:
    """Where an idea stands; one of STAGES."""
    if dropped:
        return "dropped"
    if result:
        return "live" if result["verdict"] == "insufficient_data" else "result"
    return "to_make" if briefed else "to_brief"


def overview(brand: str) -> dict[str, Any]:
    """The Concepts page: every saved idea, newest first, with its stage, linked ads and result."""
    listed = service.concepts(brand)
    concepts = listed["concepts"]
    if creative_config().demo:
        rows: list[dict[str, Any]] = [
            {**c, "stage": "to_brief", "ads": [], "result": None} for c in concepts
        ]
        return {**listed, "concepts": rows, "currency": "USD", "minSpend": None}
    saved = _saved(brand)
    ids = [str(c["id"]) for c in concepts]
    linked = sorted({str(a["id"]) for i in ids for a in saved["links"].get(i, [])})
    with ThreadPoolExecutor(max_workers=3) as pool:
        briefs = pool.submit(_briefed, ids)
        figures = pool.submit(_figures, brand, linked)
        rules = pool.submit(service.judging_rule, brand)
        briefed, rows, rule = briefs.result(), figures.result(), rules.result()
    per_dollar = dollars.rate(brand)
    if per_dollar is not None:  # CREATIVE_IN_DOLLARS (dollars.py)
        rows = dollars.rows_in_dollars(rows, per_dollar)
    by_id = {a["adId"]: a for a in p.ad_performance(rows, {}, {}, [], rule, keep_idle=True)}
    out = []
    for c in concepts:
        cid = str(c["id"])
        judged = judge(saved["links"].get(cid, []), by_id, rule)
        stage = stage_of(cid in saved["dropped"], cid in briefed, judged["result"])
        out.append({**c, "stage": stage, "briefed": cid in briefed, **judged})
    return {
        **listed,
        "concepts": out,
        "currency": dollars.USD if per_dollar else dollars.account_currency(brand),
        "minSpend": rule["min_spend"],
    }


# ------------------------------------------------------------------------------ choosing the ads
def _words(*texts: Any) -> set[str]:
    """Words compared between an idea and an ad, without a plural's "s"."""
    return {w.rstrip("s") for w in _WORD.findall(" ".join(str(t or "") for t in texts).lower())}


def rank(
    concept: Mapping[str, Any], ads: Iterable[Mapping[str, Any]], search: str
) -> list[Mapping[str, Any]]:
    """The ads to offer for an idea: those made since it was saved first, the most alike on top. A
    word that few ads use says more than one they all use, and one in the ad's name counts twice.
    A search keeps only the ads whose name or text has every word of it."""
    wanted = [w for w in search.lower().split() if w]
    found = [
        a
        for a in ads
        if all(
            w in f"{a.get('name')} {a.get('headline')} {a.get('primary_text')}".lower()
            for w in wanted
        )
    ]
    idea = _words(*(concept.get(k) for k in ("title", "hook", "angle", "message", "offer")))
    shared = [
        idea & _words(a.get("name"), a.get("headline"), a.get("primary_text")) for a in found
    ]
    named = [idea & _words(a.get("name")) for a in found]
    used = Counter(w for words in shared for w in words)
    saved_on = str(concept.get("created_at") or "")[:10]

    def order(n: int) -> tuple[bool, float, str]:
        made = str(found[n].get("created_time") or "")
        alike = sum(
            math.log(1 + len(found) / used[w]) * (2 if w in named[n] else 1) for w in shared[n]
        )
        return made[:10] >= saved_on, round(alike, 3), made

    return [found[n] for n in sorted(range(len(found)), key=order, reverse=True)]


def choices(brand: str, concept_id: str, search: str = "") -> dict[str, Any]:
    """The ads that can be linked to an idea, the likeliest first (read when somebody links)."""
    from ..ads import data as ads_data

    products.require_live("Linking an ad")
    concept = service.concept_row(brand, concept_id)
    made = ads_data.answer(("creative_all_ads", brand), lambda: tagging.store_ads(brand))
    taken = {str(a["id"]) for ads in _saved(brand)["links"].values() for a in ads}
    ranked = rank(concept, (a for i, a in made.items() if i not in taken), search[:100])
    saved_on = str(concept.get("created_at") or "")[:10]
    return {
        "total": len(ranked),
        "ads": [
            {
                "adId": str(a["id"]),
                "name": a.get("name") or "",
                "thumbnailUrl": a.get("thumbnail_url"),
                "createdAt": a.get("created_time"),
                "after": str(a.get("created_time") or "")[:10] >= saved_on,
            }
            for a in ranked[:CHOICES]
        ],
    }


# ------------------------------------------------------------------------------------- changing
def link(brand: str, concept_id: str, ad_ids: Any, by: str) -> dict[str, Any]:
    """Say that these ads were made from this idea. An ad belongs to one idea only: its sales would
    otherwise count twice."""
    products.require_live("Linking an ad")
    if not isinstance(ad_ids, list) or not ad_ids or len(ad_ids) > MAX_ADS:
        raise service.InputError(f"Choose 1 to {MAX_ADS} ads.")
    ids = list(dict.fromkeys(str(i) for i in ad_ids))
    if not all(_AD_ID.match(i) for i in ids):
        raise service.InputError("Not an ad id.")
    cid = str(service.concept_row(brand, concept_id)["id"])
    known = tagging.store_ads(brand, ad_ids=ids)
    if len(known) < len(ids):
        raise products.NotFoundError("One of these ads is not in this store's Meta account.")
    with _lock:
        saved = _saved(brand)
        taken = {str(a["id"]) for c, ads in saved["links"].items() if c != cid for a in ads}
        if taken & set(ids):
            raise service.InputError("One of these ads is already linked to another idea.")
        mine = list(saved["links"].get(cid, []))
        have = {str(a["id"]) for a in mine}
        stamp = now()
        mine += [
            {"id": i, "name": str(known[i].get("name") or "")[:300], "by": by, "at": stamp}
            for i in ids
            if i not in have
        ]
        if len(mine) > MAX_ADS:
            raise service.InputError(f"An idea can have at most {MAX_ADS} ads.")
        saved["links"][cid] = mine
        saved["dropped"].pop(cid, None)  # an ad was made from it after all
        generate._write(_key(brand), saved)
    return overview(brand)


def unlink(brand: str, concept_id: str, ad_id: str) -> dict[str, Any]:
    """Take a wrongly linked ad off an idea."""
    products.require_live("Removing an ad")
    cid = str(service.concept_row(brand, concept_id)["id"])
    with _lock:
        saved = _saved(brand)
        left = [a for a in saved["links"].get(cid, []) if str(a["id"]) != str(ad_id)]
        if left:
            saved["links"][cid] = left
        else:
            saved["links"].pop(cid, None)
        generate._write(_key(brand), saved)
    return overview(brand)


def drop(brand: str, concept_id: str, dropped: bool, by: str) -> dict[str, Any]:
    """Put an idea aside that will not be made, or bring it back. Nothing is deleted."""
    products.require_live("Dropping an idea")
    cid = str(service.concept_row(brand, concept_id)["id"])
    with _lock:
        saved = _saved(brand)
        if dropped:
            saved["dropped"][cid] = {"by": by, "at": now()}
        else:
            saved["dropped"].pop(cid, None)
        generate._write(_key(brand), saved)
    return overview(brand)


# ------------------------------------------------------------------------------ the weekly agent
_TOLD = {
    "winner": "won",
    "average": "was average",
    "loser": "lost",
    "unclear": "is unclear",
}


def told(seen: Mapping[str, Any]) -> list[str]:
    """How the ideas that became ads did, newest first, as facts for the weekly agent."""
    money = seen.get("currency") or ""
    out = []
    for c in seen["concepts"]:
        r = c.get("result")
        if c["stage"] != "result" or not r:
            continue
        text = (
            f'Saved idea "{str(c.get("title") or "")[:160]}" became {len(c["ads"])} ad(s) and '
            f"{_TOLD[r['verdict']]}: spend {r['spend']:,.0f} {money}, ROAS {r['roas']}, "
            f"{r['purchases']} purchases"
        )
        if c.get("hook"):
            text += f'; hook "{str(c["hook"])[:120]}"'
        if r["marketplace"]:
            text += (
                f"; sells on {r['marketplace']}: Meta misses sales made there, so its ROAS may be "
                "too low"
            )
        out.append(text)
    return out[:MAX_RESULTS]
