"""Ads > Audiences (team feedback, 12 Dec 2026, point 5; owner approved the same day): for each
product line, who buys it (Meta's age, gender, platform, placement and device split), where its
buyers live (US states from Shopify's sales report, in the store's own days) and which winning
ads of a related line to remake for it. Pure rules: service.audiences hands in the saved Meta read
(in US dollars), the Shopify rows and the ad rows; nothing here reads a database or the network.

Owner choices (12 Dec 2026):
- show the figures and flag a segment only when it has spent enough to judge (segment_spend_x
  times the line's cost per purchase) and either sold nothing or sold at under segment_weak_pct %
  of the line's ROAS. Suggestions only: Flowmerce changes nothing in Meta;
- states only (no cities), as counts and sales, never a name or an address;
- related lines: the table linen lines (rectangle, round, stripe tablecloths and table runners)
  belong together, and so do quilts and pillow covers; tree skirts stand alone.

Whole account (team feedback, 12 Dec 2026, point 6: "data-only change suggestions, e.g. tablets
with 1-2 orders -> drop the tablet placement"; owner chose the same rule as above, judged against
the whole account): device (tablets = iPad and Android tablets), placement, the full combination
and age and gender. The flagged device, placement and age rows also become Today cards; the full
combinations overlap them and are too thin, so they stay on the page.

Clearer page (owner, 18 Dec 2026): four answers first (best age group, best placement, biggest
waste and the best device, or a product's top buyer state), age and gender as a grid of women and
men by age coloured against the line, and names a manager reads without knowing Meta's terms
("Where ads show" for platform and placement). "Whole account" is called "All products".

Errors: nothing here fails. A segment or product Meta or Shopify leaves without a product line is
left out, and a line without purchases is shown without flags.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from . import metrics

# Product lines whose winning ads are worth remaking for each other (owner, 12 Dec 2026).
RELATED_GROUPS: tuple[tuple[str, ...], ...] = (
    ("rectangle", "round", "stripe", "runner"),
    ("quilt", "pillow"),
)
AUDIENCE_DAYS = 30  # Meta and Shopify read over a month, so smaller segments have some purchases
MOST_ROWS = 15  # owner rule: a list shows 15 rows
MOST_REMAKES = 3  # winners suggested per line: enough to pick from, few enough to test at once

SPLIT_LABEL = {"age_gender": "Who buys: age and gender", "placement": "Where ads show, by device"}
# The whole account's lists, in page order; "placement" is the saved full combination.
ACCOUNT_SPLITS = ("device", "position", "placement", "age_gender")
ACCOUNT_LABEL = {
    "device": "Device ads are seen on",
    "position": "Where ads show",
    "placement": "Where ads show, by device",
    "age_gender": "Who buys: age and gender",
}
# What one row of each list is, for its first column (owner, 18 Dec 2026: not "Segment").
SEGMENT_WORD = {
    "device": "Device",
    "position": "Placement",
    "placement": "Placement and device",
    "age_gender": "Age group",
}
# The grid's two columns: Meta's genders as the team buys them; other rows are told as one share.
GRID_GENDERS = ("female", "male")
# Lists whose flags become Today cards (owner, 12 Dec 2026): not the full combinations.
CARD_SPLITS = ("device", "position", "age_gender")
# Meta's devices as the team buys them: a tablet is a tablet, whoever made it.
DEVICE_GROUP = {
    "iphone": "phone",
    "android_smartphone": "phone",
    "ipod": "phone",
    "ipad": "tablet",
    "android_tablet": "tablet",
    "desktop": "desktop",
}
DEVICE_LABEL = {
    "phone": "Phones",
    "tablet": "Tablets",
    "desktop": "Desktop",
    "other": "Other devices",
}
# What the team can still do in Meta (research, 12 Dec 2026): placements can be excluded for the
# account or bid down with a value rule; with Advantage+ audience on, age and gender are only
# suggestions, so a value rule is the safe way to spend less on a segment.
WHAT_TO_DO = {
    "age_gender": "Lower its bid with a value rule. A strict age or gender limit needs Advantage+ "
    "audience turned off.",
    "placement": "Exclude this placement for the account, or lower its bid with a value rule.",
    "position": "Exclude this placement for the account, or lower its bid with a value rule.",
    "device": "Exclude this device for the account, or lower its bid with a value rule.",
}
# Meta's own words for platforms, placements and devices, as the team knows them in Ads Manager.
WORDS = {
    "facebook": "Facebook",
    "instagram": "Instagram",
    "audience_network": "Audience Network",
    "messenger": "Messenger",
    "threads": "Threads",
    "feed": "Feed",
    "facebook_reels": "Reels",
    "instagram_reels": "Reels",
    "facebook_stories": "Stories",
    "instagram_stories": "Stories",
    "instagram_explore": "Explore",
    "instagram_explore_grid_home": "Explore home",
    "instagram_profile_feed": "Profile feed",
    "marketplace": "Marketplace",
    "video_feeds": "Video feeds",
    "instream_video": "In-stream video",
    "right_hand_column": "Right column",
    "search": "Search results",
    "an_classic": "Native and banner",
    "rewarded_video": "Rewarded video",
    "iphone": "iPhone",
    "ipad": "iPad",
    "ipod": "iPod",
    "android_smartphone": "Android phone",
    "android_tablet": "Android tablet",
    "desktop": "Desktop",
    "female": "Women",
    "male": "Men",
}


def related(line: str) -> tuple[str, ...]:
    """The other lines whose winners may be remade for this one (empty when it stands alone)."""
    for group in RELATED_GROUPS:
        if line in group:
            return tuple(x for x in group if x != line)
    return ()


def segment_label(split: str, segment: str) -> str:
    """'65+|female' -> 'Women 65+'; 'instagram|feed|iphone' -> 'Instagram · Feed · iPhone'."""
    parts = segment.split("|")
    if split == "device":
        return DEVICE_LABEL.get(segment, segment)
    if split == "age_gender" and len(parts) == 2:
        age, gender = parts
        who = WORDS.get(gender, "Gender unknown")
        return f"{who} {age}" if age != "unknown" else f"{who}, age unknown"
    return " · ".join(WORDS.get(p, p.replace("_", " ").capitalize()) for p in parts)


# ------------------------------------------------------------------ who buys (Meta)
def by_line(rows: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, dict[str, metrics.Totals]]]:
    """{line: {split: {segment: totals}}} from the saved Meta read (money already in dollars). The
    line comes from the campaign's name, as everywhere in Ads; campaigns naming no product go under
    "all"."""
    out: dict[str, dict[str, dict[str, metrics.Totals]]] = defaultdict(lambda: defaultdict(dict))
    for r in rows:
        line = metrics.product_line(str(r.get("campaign_name") or ""))
        seg = out[line][str(r["split"])]
        was = seg.get(str(r["segment"]), metrics.Totals())
        seg[str(r["segment"])] = metrics.add_up([was, _totals(r)])
    return out


def _totals(r: Mapping[str, Any]) -> metrics.Totals:
    return metrics.Totals(
        spend=float(r.get("spend") or 0),
        purchases=float(r.get("purchases") or 0),
        value=float(r.get("purchase_value") or 0),
        impressions=int(r.get("impressions") or 0),
        clicks=int(r.get("link_clicks") or 0),
    )


def split_view(
    split: str,
    segments: Mapping[str, metrics.Totals],
    r: Mapping[str, float],
    against: str = "line",
) -> dict[str, Any]:
    """One split of one line (or of the whole account): its segments by spend (MOST_ROWS), each with
    a flag when it has spent enough to judge and sells nothing or far below the rest. `against` is
    only the word the reasons use for that rest ("line" or "account")."""
    line = metrics.add_up(segments.values())
    rows = [
        {
            "segment": seg,
            "label": segment_label(split, seg),
            "spend": round(t.spend, 2),
            "purchases": round(t.purchases, 1),
            "roas": round(t.roas, 2),
            "share_pct": round(100 * t.spend / line.spend, 1) if line.spend else 0.0,
            "tone": grid_tone(t, line, r) if can_change(split, seg) else "unjudged",
            "flag": flag(split, t, line, r, against) if can_change(split, seg) else None,
        }
        for seg, t in sorted(segments.items(), key=lambda kv: (-kv[1].spend, kv[0]))
    ]
    return {
        "split": split,
        "label": SPLIT_LABEL.get(split, split),
        "segment_word": SEGMENT_WORD.get(split, "Segment"),
        "spend": round(line.spend, 2),
        "purchases": round(line.purchases, 1),
        "roas": round(line.roas, 2),
        "segments": rows[:MOST_ROWS],
        "more": max(0, len(rows) - MOST_ROWS),
        **({"grid": age_grid(segments, r)} if split == "age_gender" else {}),
    }


def flag(
    split: str,
    seg: metrics.Totals,
    line: metrics.Totals,
    r: Mapping[str, float],
    against: str = "line",
) -> dict[str, str] | None:
    """A segment worth a look, with what to do; None while it has not spent enough to judge."""
    kind = verdict(seg, line, r)
    if kind is None:
        return None
    # In the page's own words: "All products" or the product line shown, not "the account"
    # (tester review, 18 Dec 2026).
    words = AGAINST_WORDS.get(against, against)
    if kind == "no_sale":
        cost = line.spend / line.purchases
        why = (
            f"No sale on ${seg.spend:,.0f}: {seg.spend / cost:.1f}× the cost per purchase of "
            f"{words} (${cost:,.0f})."
        )
    else:
        why = f"ROAS {seg.roas:.2f} against {line.roas:.2f} for {words}."
    return {"kind": kind, "why": why, "do": WHAT_TO_DO[split]}


AGAINST_WORDS = {"line": "this product line", "account": "all products"}


def verdict(seg: metrics.Totals, line: metrics.Totals, r: Mapping[str, float]) -> str | None:
    """The verdict, "no_sale" or "weak", for a segment that has spent enough to judge and
    sold nothing or under segment_weak_pct % of the line's ROAS; None otherwise. The one test
    behind the flags and the grid's colours, so the two never disagree."""
    if not has_spent_enough(seg, line, r):
        return None
    if seg.purchases <= 0:
        return "no_sale"
    if seg.roas < line.roas * r["segment_weak_pct"] / 100:
        return "weak"
    return None


def can_change(split: str, segment: str) -> bool:
    """Whether the team can act on a segment in Ads Manager. Rows Meta could not name (an unknown
    placement or gender, a device outside phones, tablets and desktop) are shown but never flagged:
    nobody can exclude or bid down "unknown" (live read, 12 Dec 2026: Ridhi's biggest no-sale rows
    were of this kind)."""
    if split == "device":
        return segment != "other"
    return "unknown" not in segment.split("|")


def has_spent_enough(seg: metrics.Totals, line: metrics.Totals, r: Mapping[str, float]) -> bool:
    """Enough spend to judge a segment: segment_spend_x times the line's cost per purchase (a line
    with no purchase has no cost per purchase, so nothing in it is judged)."""
    if line.purchases <= 0:
        return False
    return seg.spend >= r["segment_spend_x"] * line.spend / line.purchases


def age_grid(segments: Mapping[str, metrics.Totals], r: Mapping[str, float]) -> dict[str, Any]:
    """Age and gender as a grid (owner, 18 Dec 2026): one row per age, oldest first, a women's and
    a men's box each, coloured against the whole list. A box Meta has no spend for is None ("No
    spend"). Every segment counts, not only the listed biggest, so no box is empty by mistake;
    unknown ages and genders are one share under the grid."""
    line = metrics.add_up(segments.values())
    ages = sorted({seg.split("|")[0] for seg in segments if _in_grid(seg)}, reverse=True)
    rows = [{"age": age, "cells": _grid_cells(age, segments, line, r)} for age in ages]
    other = metrics.add_up(t for seg, t in segments.items() if not _in_grid(seg))
    return {"rows": rows, "other_share_pct": _share(other.spend, line.spend)}


def _grid_cells(
    age: str, segments: Mapping[str, metrics.Totals], line: metrics.Totals, r: Mapping[str, float]
) -> list[dict[str, Any] | None]:
    return [_grid_cell(segments.get(f"{age}|{g}"), line, r) for g in GRID_GENDERS]


def _in_grid(segment: str) -> bool:
    parts = segment.split("|")
    return len(parts) == 2 and parts[0] != "unknown" and parts[1] in GRID_GENDERS


def _grid_cell(
    t: metrics.Totals | None, line: metrics.Totals, r: Mapping[str, float]
) -> dict[str, Any] | None:
    if t is None or t.spend <= 0:
        return None
    return {
        "spend": round(t.spend, 2),
        "purchases": round(t.purchases, 1),
        "roas": round(t.roas, 2),
        "share_pct": _share(t.spend, line.spend),
        "tone": grid_tone(t, line, r),
    }


# A row that has spent enough to judge and is not flagged: the rows a best answer comes from.
JUDGED_WELL = ("above", "below")


def grid_tone(seg: metrics.Totals, line: metrics.Totals, r: Mapping[str, float]) -> str:
    """A row's or a box's colour: "no_sale" (red) and "weak" (amber) as the flags say; otherwise
    "above" (deep green) from the list's own ROAS and "below" (light green) under it; "unjudged"
    (grey) while it has not spent enough to judge, so a small box is never painted on luck."""
    if not has_spent_enough(seg, line, r):
        return "unjudged"
    return verdict(seg, line, r) or ("above" if seg.roas >= line.roas else "below")


def _share(part: float, whole: float) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


def highlights(
    views: Iterable[Mapping[str, Any]],
    look_at: Sequence[Mapping[str, Any]],
    states: Sequence[Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """The four answers at the top of the page (owner, 18 Dec 2026): the best age group and the
    best placement (highest ROAS among rows judged and not flagged), the biggest waste (the
    biggest-spend row to look at, a no-sale row before a low-ROAS one) and either the best device
    (All products) or, for one product, its top buyer state (states given). An answer with nothing
    to show has name None and a reason: "all_flagged" when every group that spent enough is
    flagged, "unjudged" when none has spent enough yet (reviewer, 18 Dec 2026)."""
    by = {v["split"]: v for v in views}
    fourth = (
        _best("best_device", "Best device", by.get("device"))
        if states is None
        else _top_state(states)
    )
    return [
        _best("best_age", "Best age group", by.get("age_gender")),
        _best("best_placement", "Best placement", by.get("position") or by.get("placement")),
        _biggest_waste(look_at, list(by.values())),
        fourth,
    ]


def _best(key: str, title: str, view: Mapping[str, Any] | None) -> dict[str, Any]:
    segments = (view or {}).get("segments", [])
    rows = [s for s in segments if s["tone"] in JUDGED_WELL]
    if not rows:
        flagged = any(s["tone"] in ("no_sale", "weak") for s in segments)
        reason = "all_flagged" if flagged else "unjudged"
        return {"key": key, "title": title, "name": None, "reason": reason}
    s = max(rows, key=lambda s: (s["roas"], s["spend"]))
    return {
        "key": key,
        "title": title,
        "name": s["label"],
        "roas": s["roas"],
        "share_pct": s["share_pct"],
    }


def _biggest_waste(
    look_at: Sequence[Mapping[str, Any]], views: Sequence[Mapping[str, Any]] = ()
) -> dict[str, Any]:
    """The flagged group with the most spend. With none flagged, a reason when that is not good
    news: "no_sales" (spend and not one purchase, so nothing could be judged) or "unjudged" (no
    group has spent enough yet). Both used to read "Nothing to fix" (tester review, 18 Dec
    2026)."""
    if not look_at:
        out: dict[str, Any] = {"key": "waste", "title": "Biggest waste", "name": None}
        first = views[0] if views else None
        if first and first["spend"] > 0 and first["purchases"] <= 0:
            return {**out, "reason": "no_sales", "spend": first["spend"]}
        if views and not any(s["tone"] != "unjudged" for v in views for s in v["segments"]):
            return {**out, "reason": "unjudged"}
        return out
    s = next((s for s in look_at if s["flag"]["kind"] == "no_sale"), look_at[0])
    return {
        "key": "waste",
        "title": "Biggest waste",
        "name": s["label"],
        "spend": s["spend"],
        "roas": s["roas"],
        "kind": s["flag"]["kind"],
    }


def _top_state(states: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if not states:
        return {"key": "top_state", "title": "Top buyer state", "name": None}
    s = states[0]
    return {
        "key": "top_state",
        "title": "Top buyer state",
        "name": s["state"],
        "share_pct": s["share_pct"],
        "sales": s["sales"],
    }


def to_look_at(views: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Every flagged segment of a line, biggest spend first (MOST_ROWS)."""
    found = [
        {**s, "split": v["split"], "split_label": v["label"]}
        for v in views
        for s in v["segments"]
        if s["flag"]
    ]
    return sorted(found, key=lambda s: -s["spend"])[:MOST_ROWS]


def whole_account(rows: Iterable[Mapping[str, Any]], r: Mapping[str, float]) -> dict[str, Any]:
    """Every campaign together (point 6): the ACCOUNT_SPLITS lists judged against the account,
    what to look at in them, biggest spend first, and the four answers."""
    splits = account_splits(rows)
    views = [
        {**split_view(s, splits[s], r, "account"), "label": ACCOUNT_LABEL[s]}
        for s in ACCOUNT_SPLITS
        if splits[s]
    ]
    look_at = to_look_at(views)
    return {"who": views, "look_at": look_at, "highlights": highlights(views, look_at)}


def account_splits(rows: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, metrics.Totals]]:
    """{split: {segment: totals}} over all campaigns. The saved placement rows
    (platform|position|device) also give the placement alone and the device group."""
    out: dict[str, dict[str, metrics.Totals]] = defaultdict(dict)
    for r in rows:
        t, seg = _totals(r), str(r["segment"])
        if r["split"] == "age_gender":
            _add(out["age_gender"], seg, t)
            continue
        parts = seg.split("|")
        _add(out["placement"], seg, t)
        _add(out["position"], "|".join(parts[:2]), t)
        _add(out["device"], DEVICE_GROUP.get(parts[-1] if len(parts) == 3 else "", "other"), t)
    return out


def _add(into: dict[str, metrics.Totals], seg: str, t: metrics.Totals) -> None:
    into[seg] = metrics.add_up([into.get(seg, metrics.Totals()), t])


def card_flags(account: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The whole account's flagged rows that become Today cards: CARD_SPLITS only, each list's
    biggest MOST_ROWS segments, biggest spend first and at most MOST_ROWS in all (Today shows at
    most MOST_PER_GROUP of them). Each carries its list's ROAS for the money at stake."""
    views = [v for v in account["who"] if v["split"] in CARD_SPLITS]
    roas = {v["split"]: v["roas"] for v in views}
    return [{**s, "account_roas": roas[s["split"]]} for s in to_look_at(views)]


# ------------------------------------------------------------------ where buyers live (Shopify)
def states_by_line(rows: Iterable[Mapping[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """{line: US states by items sold} from Shopify's sales rows (shipping_region, product_type,
    product_title, net_items_sold, net_sales). Products that belong to no ad line (napkins,
    placemats, kitchen towels) are left out (item_line)."""
    sums: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))
    for r in rows:
        state = str(r.get("shipping_region") or "").strip()
        line = item_line(str(r.get("product_type") or ""), str(r.get("product_title") or ""))
        if not state or line is None:
            continue
        s = sums[line][state]
        s[0] += float(r.get("net_items_sold") or 0)
        s[1] += float(r.get("net_sales") or 0)
    out: dict[str, list[dict[str, Any]]] = {}
    for line, states in sums.items():
        total = sum(v[0] for v in states.values())
        ranked = sorted(states.items(), key=lambda kv: (-kv[1][0], kv[0]))
        out[line] = [
            {
                "state": state,
                "items": int(items),
                "sales": round(sales, 2),
                "share_pct": round(100 * items / total, 1) if total else 0.0,
            }
            for state, (items, sales) in ranked[:MOST_ROWS]
            if items > 0
        ]
    return out


# What a store product is, from Shopify's product type and its title, in whole words (reviewer, 12
# Dec 2026: campaign names' substring rule put "Stripe ... Napkins", placemats and a stripe table
# runner into tablecloth lines on real titles). The item comes first; only a tablecloth then gets
# its shape. Anything else (napkins, placemats, coasters, bags) belongs to no ad line.
ITEMS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("skirt", re.compile(r"\btree skirts?\b")),
    ("quilt", re.compile(r"\bquilts?\b")),
    ("runner", re.compile(r"\b(table )?runners?\b")),
    ("pillow", re.compile(r"\b(pillow|cushion)s?\b")),
    ("tablecloth", re.compile(r"\b(tablecloths?|table cloths?)\b")),
)
SHAPES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("round", re.compile(r"\b(round|oval)\b")),
    ("stripe", re.compile(r"\b(stripes?|striped|scallops?|scalloped)\b")),
)


def item_line(product_type: str, title: str) -> str | None:
    """The ad line a store product belongs to ('Round Block Print Tablecloth' -> 'round'), or None
    for products no ad line sells (napkins, placemats). Shopify's product type decides the item
    when it names one; the title fills in when the type is empty or names none."""
    kind = _item(product_type.lower()) or _item(title.lower())
    if kind != "tablecloth":
        return kind
    low = title.lower()
    return next((line for line, words in SHAPES if words.search(low)), "rectangle")


def _item(text: str) -> str | None:
    return next((kind for kind, words in ITEMS if words.search(text)), None)


# ------------------------------------------------------------------ remakes for a related line
def remakes(line: str, ads: Iterable[Mapping[str, Any]], r: Mapping[str, float]) -> dict[str, Any]:
    """Proven winners of the related lines (Creatives' proven rule) not yet shown in this line's
    campaigns (no ad of this line uses their post), best lifetime ROAS first, and this line's own
    best live ad to test each remake against."""
    rows = list(ads)
    own = [a for a in rows if a["product_line"] == line]
    used_posts = {a.get("post_id") for a in own if a.get("post_id")}
    winners: dict[str, Mapping[str, Any]] = {}
    for a in rows:
        if a["product_line"] not in related(line) or not metrics.proven(a["_life"], dict(r)):
            continue
        if a.get("post_id") and a["post_id"] in used_posts:
            continue
        key = str(a.get("post_id") or a["id"])
        if key not in winners or a["_life"].roas > winners[key]["_life"].roas:
            winners[key] = a
    ranked = sorted(winners.values(), key=lambda a: (-a["_life"].roas, str(a["name"])))
    return {
        "related": [{"key": k, "label": metrics.LINE_LABEL[k]} for k in related(line)],
        "winners": [_remake(a) for a in ranked[:MOST_REMAKES]],
        "control": _control(own, r),
    }


def _remake(a: Mapping[str, Any]) -> dict[str, Any]:
    life = a["_life"]
    return {
        "id": a["id"],
        "name": a["name"],
        "code": a.get("code"),
        "line": metrics.LINE_LABEL.get(a["product_line"], a["product_line"]),
        "post_id": a.get("post_id"),
        "spend": round(life.spend, 2),
        "purchases": round(life.purchases, 1),
        "roas": round(life.roas, 2),
    }


def _control(own: list[Mapping[str, Any]], r: Mapping[str, float]) -> dict[str, Any] | None:
    """The line's best running ad with enough purchases to compare with (None: no such ad yet)."""
    live = [
        a
        for a in own
        if a.get("status") == "ACTIVE" and a["_life"].purchases >= r["graduate_min_purchases"]
    ]
    if not live:
        return None
    return _remake(max(live, key=lambda a: (a["_life"].roas, str(a["name"]))))
