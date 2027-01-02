"""Which ads get a brief, and the groups of ads each winner stands for (owner, 10 Dec 2026, part B
of docs/plans/ads-work-lists.md, decision 6).

A creative is judged as a whole: all its copies added up, paused and archived copies included, with
MIN_PURCHASES or more purchases at the winning ROAS or more. A creative is its code (CR396; a code
with a number after a dash, such as CR43-3, is a creative of its own); an ad without a code, such
as a partnership or retargeting ad, is judged by its own name. Catalogue ads are never briefed.
The media buyer can also put any ad on the list by hand ("Brief this ad").

Pure functions: the ad rows come from the Ads module, the hand picks from the saved brief rows.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Iterable
from typing import Any

from .insights import hooks_tested

VIDEO, STATIC = "video", "static"
MIN_PURCHASES = 10
MOST_WINNERS = 30  # per kind and page
# A creative code as the team names ads: CR396, V6, DM153, CR43-3 (not a word such as 'Partnership',
# and not a version made from a brief such as CR396-C, which belongs to CR396).
CODE = re.compile(r"^[A-Za-z]{1,4}\d+(-\d+)?$")
VERSION = re.compile(r"^([A-Za-z]{1,4}\d+(?:-\d+)?)-[A-Za-z]$")
# Pictures and videos made for this year's sale, which need a live offer version (type "christmas";
# decision 9 and the static sheet): the words in the ad's name or its text.
SALE_MADE = re.compile(r"\bbfs\b|black\s*friday|thanksgiving|cyber\s*monday", re.I)


def kind_of(a: dict[str, Any]) -> str:
    """video or static, from the ad's format."""
    return VIDEO if a.get("format") == "video" else STATIC


def creative_key(a: dict[str, Any]) -> str:
    """The creative an ad belongs to: its code (a brief's version counts for the code it was made
    from), else its own name."""
    code = str(a.get("code") or "")
    version = VERSION.match(code)
    if version:
        return version.group(1).upper()
    return code.upper() if CODE.match(code) else str(a.get("name") or "").strip()


def creative_totals(every_ad: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per creative, its copies' lifetime totals added up (versions made from a brief count apart:
    they are new creatives being tested), and its copies' ids."""
    out: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"spend": 0.0, "purchases": 0.0, "value": 0.0, "ids": []}
    )
    for a in every_ad:
        if VERSION.match(str(a.get("code") or "")):
            continue
        t = out[creative_key(a)]
        life = a["lifetime"]
        t["spend"] += float(life.get("spend") or 0)
        t["purchases"] += float(life.get("purchases") or 0)
        # The 30-day rows give lifetime ROAS, not value: value = ROAS x spend.
        value = life.get("value")
        if value is None:
            value = float(life.get("roas") or 0) * float(life.get("spend") or 0)
        t["value"] += float(value)
        t["ids"].append(a["id"])
    for t in out.values():
        t["roas"] = round(t["value"] / t["spend"], 2) if t["spend"] else None
    return dict(out)


def is_creative_winner(total: dict[str, Any], win_roas: float) -> bool:
    """MIN_PURCHASES or more purchases at win_roas or more, all copies added up."""
    return total["purchases"] >= MIN_PURCHASES and (total["roas"] or 0) >= win_roas


def has_won(
    copies: set[str],
    every_ad: Iterable[dict[str, Any]],
    recent: Iterable[dict[str, Any]],
    win_roas: float,
) -> bool:
    """Whether an ad has won, its copies (their ids) added up: over their life, or over the last 30
    days (`recent`). An ad picked by hand, or opened from Winners, may have done neither."""
    life = [a["lifetime"] for a in every_ad if a["id"] in copies]
    last_30 = [a for a in recent if a["id"] in copies]
    return any(is_creative_winner(_added_up(found), win_roas) for found in (life, last_30))


def _added_up(figures: list[dict[str, Any]]) -> dict[str, Any]:
    spend = sum(float(f.get("spend") or 0) for f in figures)
    value = sum(float(f.get("roas") or 0) * float(f.get("spend") or 0) for f in figures)
    return {
        "purchases": sum(float(f.get("purchases") or 0) for f in figures),
        "roas": round(value / spend, 2) if spend else None,
    }


def pick(
    kind: str,
    every_ad: list[dict[str, Any]],
    recent: dict[str, dict[str, Any]],
    win_roas: float,
    picked: set[str],
) -> list[dict[str, Any]]:
    """The winners of one kind, one copy each: the creatives that win as a whole (at most
    MOST_WINNERS, most purchases first), then every ad picked by hand, outside that cut. A winner
    shows its live copy with the most purchases (else any copy); a hand pick shows the ad that was
    picked, so taking it off again names that ad. Each as the last 30 days' row when it has one
    (`recent`, by ad id), else its lifetime row."""
    totals = creative_totals(every_ad)
    hand = [a for a in every_ad if a["id"] in picked and pick_refusal(kind, a) is None]
    hand_keys = {creative_key(a) for a in hand}
    won = []
    for key, copies in _ads_by_creative(every_ad).items():
        if key in hand_keys or not is_creative_winner(totals[key], win_roas):
            continue
        best = _best(copies)
        if kind_of(best) == kind:
            won.append(_shown(best, recent, totals[key], picked=False))
    won.sort(key=lambda a: -a["creative_total"]["purchases"])
    empty: dict[str, Any] = {"spend": 0.0, "purchases": 0.0, "value": 0.0, "roas": None, "ids": []}
    return won[:MOST_WINNERS] + [
        _shown(a, recent, totals.get(creative_key(a), empty), picked=True) for a in hand
    ]


def _ads_by_creative(every_ad: Iterable[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """The ads a brief can show, by creative: no catalogue ad and no version made from a brief."""
    by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for a in every_ad:
        if a.get("campaign_type") == "catalog" or VERSION.match(str(a.get("code") or "")):
            continue
        by_key[creative_key(a)].append(a)
    return by_key


def _best(ads: list[dict[str, Any]]) -> dict[str, Any]:
    """The live ad with the most purchases, else any ad with the most."""
    return max(ads, key=lambda a: (a.get("status") == "ACTIVE", a["lifetime"]["purchases"]))


def winners_not_shown(
    every_ad: list[dict[str, Any]], win_roas: float, picked: set[str], won: Callable[[str], bool]
) -> set[str]:
    """The ads to show instead where `pick` shows an ad that did not win itself (`won`, by ad id)
    but another ad of its code did: the team reuses its codes (CR13 is two videos; owner, 22 Dec
    2026). An ad picked by hand is never replaced."""
    totals = creative_totals(every_ad)
    hand_keys = {creative_key(a) for a in every_ad if a["id"] in picked}
    out = set()
    for key, ads in _ads_by_creative(every_ad).items():
        if key in hand_keys or not is_creative_winner(totals[key], win_roas):
            continue
        if not won(_best(ads)["id"]) and (winners := [a for a in ads if won(a["id"])]):
            out.add(_best(winners)["id"])
    return out


def pick_refusal(kind: str, a: dict[str, Any]) -> str | None:
    """Why an ad cannot be briefed by hand on this kind's page, or None when it can."""
    if a.get("campaign_type") == "catalog":
        return "it is a catalogue ad, which shows the store's own product pictures"
    if kind_of(a) != kind:
        return f"it is a {kind_of(a)} ad: brief it on the {kind_of(a).capitalize()} briefs"
    return None


def _shown(
    a: dict[str, Any], recent: dict[str, dict[str, Any]], total: dict[str, Any], *, picked: bool
) -> dict[str, Any]:
    row = recent.get(a["id"]) or a
    return row | {"creative": creative_key(a), "creative_total": total, "picked": picked}


def sale_made(rows: Iterable[dict[str, Any]], extras: dict[str, dict[str, Any]]) -> list[str]:
    """The ids of ads (live, or that spent in the last 30 days) whose name or words say they were
    made for this year's sale, one per creative."""
    seen: dict[str, str] = {}
    for a in rows:
        x = extras.get(a["id"], {})
        words = f"{a.get('name') or ''}\n{x.get('headline') or ''}\n{x.get('primary_text') or ''}"
        if SALE_MADE.search(words):
            seen.setdefault(creative_key(a), a["id"])
    return list(seen.values())


def hooks_by_product(
    rows: Iterable[dict[str, Any]], extras: dict[str, dict[str, Any]]
) -> dict[str, int]:
    """Per product (see product_of), how many different hooks its ads that spent tried."""
    return hooks_by(
        rows, lambda a: product_of(extras.get(a["id"], {})), lambda a: a["lifetime"]["spend"]
    )


def hooks_by(
    rows: Iterable[dict[str, Any]],
    group_of: Callable[[dict[str, Any]], str | None],
    spent: Callable[[dict[str, Any]], float],
) -> dict[str, int]:
    """Per group (a creative, a product), how many different opening lines its ads that spent
    have tried. Ads with no group are left out."""
    openings: dict[str, list[str]] = defaultdict(list)
    for a in rows:
        group = group_of(a)
        if group and spent(a) > 0:
            openings[group].append(a.get("opening") or "")
    return {g: hooks_tested(found) for g, found in openings.items()}


def group_ids(
    a: dict[str, Any], rows: Iterable[dict[str, Any]], extras: dict[str, dict[str, Any]]
) -> dict[str, list[str]]:
    """The ads a winner's funnel can be read for: the creative (its copies and versions) and its
    product as Creative tags it."""
    key = creative_key(a)
    product = product_of(extras.get(a["id"], {}))
    rows = list(rows)
    return {
        "creative": [r["id"] for r in rows if creative_key(r) == key],
        "product": [
            r["id"] for r in rows if product and product_of(extras.get(r["id"], {})) == product
        ],
    }


def product_of(extra: dict[str, Any]) -> str | None:
    """The product an ad sells, for hooks tested and the product funnel: Creative's product tag,
    else the product or collection title it shows (many ads are tagged by collection only, seen
    on Ridhi 10 Dec 2026)."""
    return extra.get("product_handle") or extra.get("product_title") or None
