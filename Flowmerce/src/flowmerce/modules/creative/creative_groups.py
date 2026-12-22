"""Which ads are copies of one creative, the tags those copies share, and what a person should look
at first (Creative redesign step 2, owner 22 Dec 2026; behind CREATIVE_TAG_DETAILS).

The team reuses its ad codes: CR491 is a quilt ad and a tablecloth ad, T59 a video and a picture. So
ads are copies only when their code, format, the product type in their name and their headline all
match. An ad whose headline Meta did not give is a copy only of one with the very same name: a tag
shown twice does less harm than a tag copied to another ad.

Between copies, what a person chose wins over what Claude suggested, and "other" never wins over a
real answer. When copies still disagree each keeps its own tag and the creative is put on the list.

Pure functions over the ads and tag rows the callers read. Nothing here fails: an ad that cannot be
matched stands alone, and a tag nobody knows stays empty.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

from ..ads import metrics
from . import patterns, taxonomy
from .brief_winners import CODE, VERSION

TOP_CREATIVES = 25  # the biggest spenders to check: about two thirds of each brand's ad spend
PRODUCT = "product_handle"
# What a person settles for a creative. The product is apart: an ad may show a range.
FIELDS = tuple(taxonomy.OWN_AD_FIELDS)
UNCLEAR = "other"
NOT_JUDGED = "unclear"  # the verdict of a group that says nothing about what works
UNCLEAR_GROUPS = (UNCLEAR, patterns.UNTAGGED)

Row = Mapping[str, Any]


# ---------------------------------------------------------------------------- which ads are copies
def creative_of(name: str, ad_format: str, headline: str | None) -> str:
    """The creative an ad is a copy of; two ads are copies when this is the same."""
    code = metrics.ad_code(name)
    known = CODE.match(code) or VERSION.match(code)
    words = _plain(headline)
    title = code.upper() if known and words else _plain(name)
    return "|".join((title, ad_format or "", metrics.product_line(name), words))


def _plain(text: str | None) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def creative_by_ad(rows: Iterable[Row]) -> dict[str, str]:
    """The creative of every ad in the ad-day rows, by ad id."""
    out: dict[str, str] = {}
    for r in rows:
        ad_id = str(r.get("ad_id") or "")
        if ad_id and ad_id not in out:
            out[ad_id] = creative_of(
                str(r.get("ad_name") or ""), str(r.get("ad_format") or ""), r.get("headline")
            )
    return out


def creative_by_store_ad(ads: Mapping[str, Row]) -> dict[str, str]:
    """The same for the store's ads by id (`tagging.store_ads`)."""
    return {
        i: creative_of(str(ad.get("name") or ""), str(ad.get("format") or ""), ad.get("headline"))
        for i, ad in ads.items()
    }


def copies_of(ad_id: str, creatives: Mapping[str, str]) -> list[str]:
    """The ids of an ad and all its copies."""
    return [i for i, creative in creatives.items() if creative == creatives[ad_id]]


# ------------------------------------------------------------------------- the tags copies share
def by_person(tag: Row) -> bool:
    """Whether a person set or confirmed this ad's tags."""
    return tag.get("source") == "manual" or bool(tag.get("confirmed"))


def _answers(tags: Iterable[Row], field: str) -> list[str]:
    """The different real answers the copies give for one tag, a person's before Claude's. A person
    who settled every tag and named no product said "a range" (the empty answer)."""
    rows = list(tags)
    chosen = {
        str(t.get(field) or "")
        for t in rows
        if (t.get("source") == "manual" and (t.get(field) or (field == PRODUCT and _settled(t))))
        or (t.get("confirmed") and _is_clear(t.get(field)))
    }
    return sorted(chosen or {str(t[field]) for t in rows if _is_clear(t.get(field))})


def _is_clear(value: Any) -> bool:
    return bool(value) and value != UNCLEAR


def _settled(tag: Row) -> bool:
    """Whether a person has chosen this ad's tags, or confirmed Claude's, and none is missing. An
    "other" of Claude's that was only confirmed is still an open question."""
    if tag.get("source") == "manual":
        return all(tag.get(f) for f in FIELDS)
    return bool(tag.get("confirmed")) and all(_is_clear(tag.get(f)) for f in FIELDS)


def share_tags(creatives: Mapping[str, str], tags: Mapping[str, Row]) -> dict[str, dict[str, Any]]:
    """Every ad's tags with what its copies know filled in; nothing is stored. An ad without tags of
    its own takes its copies' tags and their source. Tags of ads not in `creatives` are left out."""
    groups: dict[str, list[str]] = defaultdict(list)
    for ad_id, creative in creatives.items():
        groups[creative].append(ad_id)
    out: dict[str, dict[str, Any]] = {}
    for ad_ids in groups.values():
        known = [tags[i] for i in ad_ids if i in tags]
        if not known:
            continue
        lead = next((t for t in known if by_person(t)), known[0])
        hook = next((t["hook_text"] for t in (lead, *known) if t.get("hook_text")), None)
        agreed = {f: a[0] or None for f in (*FIELDS, PRODUCT) if len(a := _answers(known, f)) == 1}
        for ad_id in ad_ids:
            out[ad_id] = {**tags.get(ad_id, _borrowed(lead)), **agreed}
            out[ad_id]["hook_text"] = out[ad_id].get("hook_text") or hook
            out[ad_id]["source"], out[ad_id]["confirmed"] = lead["source"], by_person(lead)
    return out


def _borrowed(lead: Row) -> dict[str, Any]:
    return {k: lead.get(k) for k in (*FIELDS, PRODUCT)}


# ------------------------------------------------------------------ product type, offer, season
def product_type(ad: Row) -> str | None:
    """What an ad sells, in the words of Ads (Round tablecloth, Quilt), from its product's title,
    its name and its link; None when none of them says."""
    link = re.sub(r"[-_/]+", " ", str(ad.get("linkUrl") or "").split("?", 1)[0])
    line = metrics.product_line(f"{ad.get('productTitle') or ''} {ad.get('name') or ''} {link}")
    return None if line == "all" else metrics.LINE_LABEL[line]


def add_details(
    ads: list[dict[str, Any]],
    rows: Iterable[Row],
    shared: Mapping[str, Row],
    calendar: list[dict[str, str]],
) -> list[dict[str, Any]]:
    """The ads of `patterns.ad_performance` with their product type, offer and audience, the product
    somebody tagged (not the one the link points to), and the season they were made in. The first
    day in the dates viewed made every ad "holiday"."""
    made = {str(r.get("ad_id") or ""): r.get("created_at") for r in rows}
    out = []
    for ad in ads:
        tag = shared.get(ad["adId"]) or {}
        day = str(made.get(ad["adId"]) or ad.get("firstDay") or "")[:10]
        details = {
            "product_type": product_type(ad),
            "offer": tag.get("offer"),
            "audience": tag.get("audience"),
            "season": patterns.season_for(day, calendar),
            PRODUCT: tag.get(PRODUCT),
        }
        out.append({**ad, "tags": {**ad["tags"], **details}})
    return out


# --------------------------------------------------------------------------- what wins and loses
def what_wins(ads: list[dict[str, Any]], rule: dict[str, float]) -> dict[str, Any]:
    """Results grouped by each tag, the new ones included. Ads tagged "other" or not at all come
    last and get no verdict: they say nothing about what works."""
    dimensions = (*patterns.DIMENSIONS, *patterns.DETAIL_DIMENSIONS)
    return {d: _unclear_last(patterns.group_by(ads, d, rule)) for d in dimensions}


def _unclear_last(groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clear = [g for g in groups if g["value"] not in UNCLEAR_GROUPS]
    unclear = [g for g in groups if g["value"] in UNCLEAR_GROUPS]
    return clear + [{**g, "verdict": NOT_JUDGED} for g in unclear]


# ---------------------------------------------------------------------------------- fix first
def fix_first(
    ads: list[dict[str, Any]],
    creatives: Mapping[str, str],
    tags: Mapping[str, Row],
    shared: Mapping[str, Row],
) -> dict[str, Any]:
    """The creatives a person should check, highest spend first: those of the TOP_CREATIVES not
    settled yet, then any other whose copies disagree. `done` counts the settled top ones.
    `creatives` has all the store's ads: a copy that did not run in these dates counts too."""
    copies: dict[str, list[str]] = defaultdict(list)
    for ad_id, creative in creatives.items():
        copies[creative].append(ad_id)

    def check(group: list[dict[str, Any]]) -> dict[str, Any] | None:
        return _to_check(group, copies[creatives[group[0]["adId"]]], tags, shared)

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ad in ads:
        groups[creatives[ad["adId"]]].append(ad)
    ranked = sorted(groups.values(), key=_spend, reverse=True)
    top = [g for g in ranked[:TOP_CREATIVES] if _spend(g) > 0]
    todo = [c for g in top if (c := check(g))]
    rest = [c for g in ranked[len(top) :] if (c := check(g)) and c["disagree"]]
    return {"top": len(top), "done": len(top) - len(todo), "creatives": todo + rest}


def _spend(ads: list[dict[str, Any]]) -> float:
    return float(sum(a["sums"]["spend"] for a in ads))


def _to_check(
    ads: list[dict[str, Any]],
    copies: list[str],
    tags: Mapping[str, Row],
    shared: Mapping[str, Row],
) -> dict[str, Any] | None:
    """One creative for the list, or None when a person has settled it. `ads` are those that ran in
    these dates, `copies` the ids of all of them."""
    known = [tags[i] for i in copies if i in tags]
    answers = {f: _answers(known, f) for f in (*FIELDS, PRODUCT)}
    disagree = {f: a for f, a in answers.items() if len(a) > 1}
    lead = max(ads, key=lambda a: a["sums"]["spend"])
    tag = shared.get(lead["adId"]) or {}
    if not disagree and any(_settled(t) for t in known):
        return None
    sums = {k: round(sum(a["sums"][k] for a in ads), 2) for k in ("spend", "purchases", "value")}
    return {
        "adId": lead["adId"],
        "name": lead["name"],
        "names": [a["name"] for a in ads],
        "copies": len(copies),
        "thumbnailUrl": lead["thumbnailUrl"],
        "headline": lead["headline"],
        "primaryText": lead["primaryText"],
        "productType": lead["tags"]["product_type"],
        **sums,
        "roas": round(sums["value"] / sums["spend"], 2) if sums["spend"] else None,
        "tags": {
            f: None if f in disagree or not _is_clear(tag.get(f)) else tag[f]
            for f in (*FIELDS, PRODUCT)
        },
        "disagree": disagree,
    }
