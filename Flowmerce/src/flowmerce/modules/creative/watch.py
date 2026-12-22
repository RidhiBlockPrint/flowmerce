"""Where video ads keep and lose people, and which videos the editors should make next (owner, 4 Dec
2026). Arithmetic only: no Claude call, no network, no database.

A video has four parts. The figure of a part is the share of the people who were there at its start
that were still watching at its end: 0-25 of everybody who started the video, 25-50 of those who
reached 25%, and so on. Flowmerce keeps Meta's 95% figure rather than the last second, so the
fourth part is 75-95.

A part is strong or weak only against the store's own video ads: in their best or worst quarter,
and further from their middle than chance explains. Watching longer is not selling, so nothing is
suggested from an ad that does not at least earn its money back.

Meta does not give this token a video's length, and people finish a short video more easily: the
page says so.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from statistics import median, quantiles
from typing import Any

from .agent_facts import RUNNING_DAYS, last_days, marketplace

# (key, its name, people at its start, people at its end), as sums of the ad-day rows.
PARTS = (
    ("p1", "0-25%", "video_plays", "video_p25"),
    ("p2", "25-50%", "video_p25", "video_p50"),
    ("p3", "50-75%", "video_p50", "video_p75"),
    ("p4", "75-95%", "video_p75", "video_p95"),
)
NAME = {key: name for key, name, _, _ in PARTS}
# What a video does in each part, for the editors. A habit of the trade, not a finding.
JOB = {"p1": "the opening", "p2": "the second quarter", "p3": "the middle", "p4": "the ending"}
MIN_PEOPLE = 100  # at the start of a part, before its share says anything
MIN_VIDEOS = 8  # videos with that many people, before a store has a "usual"
CHANCE = 1.64  # standard errors from the usual share
GROUP_MIN_ADS = 3
GROUP_TAGS = ("hook_type", "visual_style")
FIX = 3  # suggestions to rebuild one part, and
REPEAT = 2  # to make more of a video that works
SOLD = ("winner", "average")
# A sale or day an ad names: its words may be out of date when the video is used again.
EVENTS = (
    ("Black Friday", r"black friday|\bBFS\b"),
    ("Cyber Monday", r"cyber monday|\bCMS\b"),
    ("Thanksgiving", r"thanksgiving"),
    ("Christmas", r"christmas|\bxmas\b"),
)


def _usual(shares: list[float]) -> dict[str, float] | None:
    if len(shares) < MIN_VIDEOS:
        return None
    low, _, high = quantiles(shares, n=4)
    return {"low": low, "usual": median(shares), "high": high}


def _level(share: float, people: float, usual: Mapping[str, float] | None) -> str:
    """strong, normal or weak against the store's other videos."""
    if usual is None:
        return "normal"
    mid = usual["usual"]
    off = CHANCE * math.sqrt(mid * (1 - mid) / people)
    if share >= usual["high"] and share - mid > off:
        return "strong"
    if share <= usual["low"] and mid - share > off:
        return "weak"
    return "normal"


def _pct(share: float) -> float:
    return round(share * 100, 1)


def _idea(name: str) -> str:
    """What an ad's name says the creative is: copies of one video ("CR155", "CR155-03") count as
    one when choosing what to make."""
    hit = re.match(r"\s*(CR\s*\d+)", name, re.IGNORECASE)
    return (hit.group(1) if hit else name.split("|")[0]).replace(" ", "").lower()


def _event(ad: Mapping[str, Any]) -> str | None:
    text = f"{ad.get('name')} {ad.get('headline')} {ad.get('primaryText')}"
    return next((n for n, words in EVENTS if re.search(words, text, re.IGNORECASE)), None)


def post_url(post_id: Any) -> str | None:
    """Where the ad itself can be watched: its Facebook post (Meta's "<page>_<post>")."""
    return f"https://www.facebook.com/{post_id}" if re.fullmatch(r"\d+_\d+", str(post_id)) else None


def running_ads(rows: Iterable[Mapping[str, Any]]) -> set[str]:
    """The ads shown within RUNNING_DAYS of the newest day in the rows."""
    last = last_days(rows)
    if not last:
        return set()
    recent = date.fromisoformat(max(last.values())) - timedelta(days=RUNNING_DAYS)
    return {ad_id for ad_id, day in last.items() if day >= recent.isoformat()}


def _sums(
    rows: Iterable[Mapping[str, Any]], creatives: Mapping[str, str]
) -> dict[str, dict[str, float]]:
    """How many people reached each quarter of every video, by ad; by creative for the ads in
    `creatives`."""
    sums: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in rows:
        if str(r.get("ad_format") or "") == "video":
            ad_id = str(r.get("ad_id") or "")
            ad_sums = sums[creatives.get(ad_id, ad_id)]
            for k in ("video_plays", "video_p25", "video_p50", "video_p75", "video_p95"):
                ad_sums[k] += float(r.get(k) or 0)
    return sums


def _shares(sums: Mapping[str, float]) -> dict[str, float]:
    return {
        key: min(1.0, sums[end] / sums[start])
        for key, _, start, end in PARTS
        if sums[start] >= MIN_PEOPLE
    }


def _usual_parts(
    shares: Mapping[str, Mapping[str, float]],
) -> dict[str, dict[str, float] | None]:
    return {key: _usual([x[key] for x in shares.values() if key in x]) for key, _, _, _ in PARTS}


def _parts(
    shares: Mapping[str, float],
    sums: Mapping[str, float],
    usual: Mapping[str, Mapping[str, float] | None],
) -> dict[str, dict[str, Any]]:
    return {
        key: {"share": _pct(shares[key]), "level": _level(shares[key], sums[start], usual[key])}
        for key, _, start, _ in PARTS
        if key in shares
    }


def by_creative(
    rows: Iterable[Mapping[str, Any]], creatives: Mapping[str, str]
) -> dict[str, Any]:
    """The same viewer figures per creative, its copies added up (winners.py). The usual share is
    the one of `build`, so Winners and Video hooks compare a video with the same thing."""
    rows = list(rows)
    usual = _usual_parts({i: _shares(s) for i, s in _sums(rows, {}).items()})
    videos: dict[str, dict[str, Any]] = {}
    for creative, sums in _sums(rows, creatives).items():
        parts = _parts(_shares(sums), sums, usual)
        if parts:
            videos[creative] = {"parts": parts, "gap": _gap(parts, usual)}
    return {
        "usual": {k: _pct(u["usual"]) if u else None for k, u in usual.items()},
        "videos": videos,
    }


def build(patterns: Mapping[str, Any], rows: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """The Video hooks page, from the ads of `service.creative_patterns` and the same period's
    ad-day rows (`service._rows`)."""
    rows = list(rows)
    sums = _sums(rows, {})
    posts = {str(r.get("ad_id") or ""): r.get("post_id") for r in rows}
    running = running_ads(rows)
    shares = {ad_id: _shares(s) for ad_id, s in sums.items()}
    usual = _usual_parts(shares)

    videos: list[dict[str, Any]] = []
    for ad in patterns.get("ads") or []:
        ad_id = str(ad["adId"])
        if not shares.get(ad_id) or ad["verdict"] == "insufficient_data":
            continue
        parts = _parts(shares[ad_id], sums[ad_id], usual)
        tags = ad.get("tags") or {}
        videos.append(
            {
                "adId": ad_id,
                "name": ad.get("name") or "",
                "thumbnailUrl": ad.get("thumbnailUrl"),
                "postUrl": post_url(posts.get(ad_id)),
                "category": tags.get("category"),
                "verdict": ad["verdict"],
                "marketplace": marketplace(ad),
                "event": _event(ad),
                "running": ad_id in running,
                "spend": ad["sums"]["spend"],
                "value": ad["sums"]["value"],
                "roas": ad["rates"]["roas"],
                "hookRate": ad["rates"].get("hookRate"),
                "parts": parts,
                "gap": _gap(parts, usual),
            }
        )
    chosen = suggest(videos)
    shown = {i for s in chosen for i in (s["adId"], s["learnFrom"])}
    for v in videos:  # pictures only where they are shown: their addresses are most of the answer
        if v["adId"] not in shown:
            v["thumbnailUrl"] = None
    return {
        "usual": {k: _pct(u["usual"]) if u else None for k, u in usual.items()},
        "videos": videos,
        "groups": _groups(patterns.get("ads") or [], shares, usual),
        "next": chosen,
    }


def _gap(
    parts: Mapping[str, Mapping[str, Any]], usual: Mapping[str, Mapping[str, float] | None]
) -> dict[str, Any] | None:
    """The part that is furthest below the store's usual share, when it is weak; `more` is how many
    more people in a hundred would stay to its end at the usual share."""
    weak = [
        (float(u["usual"] * 100 - x["share"]) / (u["usual"] * 100), k, u)
        for k, x in parts.items()
        if x["level"] == "weak" and (u := usual[k])
    ]
    if not weak:
        return None
    size, key, u = max(weak, key=lambda w: w[0])
    more = round(u["usual"] * 100 - parts[key]["share"])
    return {"part": key, "size": round(size, 3), "more": more}


def _groups(
    ads: Iterable[Mapping[str, Any]],
    shares: Mapping[str, Mapping[str, float]],
    usual: Mapping[str, Mapping[str, float] | None],
) -> list[dict[str, Any]]:
    """For each part, the hook type and the visual style whose ads keep people best: the middle of
    their shares, when at least GROUP_MIN_ADS ads have it and it beats the store's usual share."""
    by: dict[tuple[str, str], list[str]] = defaultdict(list)
    for ad in ads:
        for dim in GROUP_TAGS:
            value = (ad.get("tags") or {}).get(dim)
            if value and value != "other":
                by[dim, str(value)].append(str(ad["adId"]))
    out: list[dict[str, Any]] = []
    for key, _, _, _ in PARTS:
        u = usual[key]
        if u is None:
            continue
        for dim in GROUP_TAGS:
            best: tuple[float, str, int] | None = None
            for (d, value), ids in by.items():
                found = [shares[i][key] for i in ids if key in shares.get(i, {})]
                if d == dim and len(found) >= GROUP_MIN_ADS:
                    best = max(best or (0.0, "", 0), (median(found), value, len(found)))
            if best and _pct(best[0]) >= _pct(u["usual"]) + 2:
                share, value, ads_n = best
                out.append(
                    {"part": key, "tag": dim, "value": value, "share": _pct(share), "ads": ads_n}
                )
    return out


def suggest(videos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What the editors should make next, the most valuable first.

    fix     a running video that sells and has a weak part: keep the rest, rebuild that part, and
            look at how another selling video holds people there (the same category when there is
            one).
    repeat  a running winner that is strong in two parts and weak in none: the same build with
            another product, colour or first line.

    The order is the sales behind the video times how far its weak part is below the usual share:
    that is where a better cut reaches the most buyers. An ad that sells on a marketplace is left
    out: Meta does not see what it earns.
    """
    sells = [v for v in videos if v["verdict"] in SOLD and not v["marketplace"] and v["value"] > 0]
    live = [v for v in sells if v["running"]]
    used: set[str] = set()
    out: list[dict[str, Any]] = []

    def strong(v: Mapping[str, Any]) -> list[str]:
        return [k for k, x in v["parts"].items() if x["level"] == "strong"]

    def take(v: dict[str, Any], kind: str, part: str | None, model: str | None) -> None:
        used.add(_idea(v["name"]))
        also = [k for k, x in v["parts"].items() if x["level"] == "weak" and k != part]
        out.append(
            {
                "kind": kind,
                "adId": v["adId"],
                "keep": strong(v),
                "part": part,
                "then": also,
                "learnFrom": model,
            }
        )

    fixes = sorted(
        (v for v in live if v["gap"]), key=lambda v: v["value"] * v["gap"]["size"], reverse=True
    )
    for v in fixes:
        if len(out) >= FIX:
            break
        if _idea(v["name"]) in used:
            continue
        part = v["gap"]["part"]
        models = [
            m for m in sells if part in strong(m) and _idea(m["name"]) != _idea(v["name"])
        ]
        models.sort(
            key=lambda m: (
                bool(m["category"]) and m["category"] == v["category"],
                m["verdict"] == "winner",
                m["parts"][part]["share"],
            ),
            reverse=True,
        )
        take(v, "fix", part, models[0]["adId"] if models else None)
    repeats = sorted(
        (v for v in live if v["verdict"] == "winner" and not v["gap"] and len(strong(v)) >= 2),
        key=lambda v: v["value"],
        reverse=True,
    )
    for v in repeats:
        if len(out) >= FIX + REPEAT:
            break
        if _idea(v["name"]) not in used:
            take(v, "repeat", None, None)
    return out


def told(seen: Mapping[str, Any]) -> list[tuple[str, str]]:
    """The suggestions as facts for Claude's plans: (text, ad id)."""
    by_id = {v["adId"]: v for v in seen["videos"]}
    usual = seen["usual"]
    out: list[tuple[str, str]] = []
    for s in seen["next"]:
        v = by_id[s["adId"]]
        kept = ", ".join(
            f"{NAME[k]} {x['share']:.0f}% ({x['level']}, usual {usual[k]:.0f}%)"
            for k, x in v["parts"].items()
            if x["level"] != "normal"
        )
        text = f'Video "{v["name"][:120]}" (ROAS {v["roas"]}), people who stay: {kept}'
        model = by_id.get(s["learnFrom"] or "")
        if s["kind"] == "fix":
            text += f". Rebuild {JOB[s['part']]} ({NAME[s['part']]}) first"
            if model:
                text += (
                    f'; "{model["name"][:120]}" keeps {model["parts"][s["part"]]["share"]:.0f}% '
                    f"there and sells (ROAS {model['roas']})"
                )
        else:
            text += ". No weak part: the same build can be used for another product or first line"
        if v["event"]:
            text += f". Its words name {v['event']}: change them when that is over"
        out.append((text, s["adId"]))
    return out
