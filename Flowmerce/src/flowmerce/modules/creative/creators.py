"""Creative Strategist > My creatives: each ad's figures for the people who made it, beside the
team's usual (owner, 14 Dec 2026). Arithmetic only: no Claude call, no network, no database.

No money, anywhere (owner: "it's none of their use"): no spend, sales value, ROAS, cost per
purchase or currency in what this file returns, nor in its sorting or filters. The tests check
every answer for it.

The figures (plan approved by the owner, 14 Dec 2026):
  hookRate        watched 25% ÷ impressions, videos only (the media buyer's sheet, as every
                  Creative page since 22 Dec 2026)
  ctr             link clicks ÷ impressions
  conversionRate  purchases ÷ link clicks (Meta's purchases): of the people who reached the shop
  cartRate        add to carts ÷ link clicks
  avgWatch        seconds watched ÷ plays, videos only
  endHold         plays that reached 95% of the video ÷ plays
  hold            the share of plays still watching at 0/25/50/75/95% of the video, on the video's
                  own seconds when Meta gave its length
Against the team: the quarters and middle of the ads of the same format seen at least
MIN_IMPRESSIONS times in the same dates, once MIN_ADS of them have the figure. An ad seen fewer
times shows its figures but is not judged.

Errors: none of its own. A figure with nothing to divide by is None, never 0.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median, quantiles
from typing import Any

from .agent_facts import RUNNING_DAYS
from .config import MIN_IMPRESSIONS
from .watch import post_url

PAGE_ROWS = 15  # rows per page (owner's rule for lists, 2 Dec 2026)
MIN_ADS = 8  # judged ads of a format before the team has a "usual" for a figure
MIN_CLICKS = 30  # link clicks before a low conversion rate is worth a sentence
GROUP_MIN_ADS = 3  # ads with a hook type before it is ranked
GROUPS_SHOWN = 3  # best and worst hook types shown
FAR = 5.0  # percentage points below the team's hold at a point before it is called out
POINTS = (  # (share of the video, the ad-day column of the people still watching there)
    (0.25, "video_p25"),
    (0.50, "video_p50"),
    (0.75, "video_p75"),
    (0.95, "video_p95"),
)
COUNTS = (
    "impressions",
    "link_clicks",
    "purchases",
    "add_to_cart",
    "video_plays",
    "video_watch_seconds",
    *(column for _, column in POINTS),
)
FIGURES = ("hookRate", "ctr", "conversionRate", "cartRate", "avgWatch", "endHold")
SORTS = {  # the figure each sort orders by, highest first (newest: the day the ad was made)
    "newest": "createdAt",
    "hook": "hookRate",
    "conversion": "conversionRate",
    "watch": "avgWatch",
    "reach": "impressions",
}
FORMATS = ("", "video", "image")
HOOK_BANDS = ("", "strong", "usual", "weak")
STATUSES = ("", "running", "stopped")
ME, NOT_SET = "me", "none"

Ad = dict[str, Any]


@dataclass(frozen=True)
class Ask:
    """What the page asks for: filters, sort and page. Unknown values mean "all" / the default."""

    format: str = ""
    hook: str = ""
    status: str = ""
    maker: str = ""  # "", "me", "none" or a person's id
    q: str = ""
    sort: str = "newest"
    page: int = 0


def build(
    rows: Iterable[Mapping[str, Any]],
    tags: Mapping[str, Mapping[str, Any]],
    made_by: Mapping[str, str],
    people: Sequence[Mapping[str, Any]],
    me: str | None,
    ask: Ask,
    running_from: str | None = None,
) -> dict[str, Any]:
    """The My creatives page: one page of ads, with what the team usually does and which hooks
    work best and worst. `made_by` maps an ad to its maker's id; `me` is the person asking (None
    on this computer, where nobody signs in); `running_from` as `running_since` gives it."""
    ads = ad_figures(rows, running_from)
    usual = team_usual(ads)
    names = {str(p["id"]): str(p["name"]) for p in people}
    for ad in ads:
        ad["band"] = hook_band(ad, usual)
        ad["advice"] = advice(ad, usual)
        ad["tags"] = tag_values(tags.get(ad["adId"]))
        ad["madeBy"] = maker_of(made_by.get(ad["adId"]), names)
    shown = sort_ads(chosen(ads, ask, me), ask.sort)
    last = max(0, (len(shown) - 1) // PAGE_ROWS)
    page = min(max(ask.page, 0), last)
    return {
        "total": len(shown),
        "page": page,
        "pages": last + 1,
        "pageRows": PAGE_ROWS,
        "minImpressions": MIN_IMPRESSIONS,
        "ads": shown[page * PAGE_ROWS : (page + 1) * PAGE_ROWS],
        "usual": usual,
        "hooks": hook_groups(ads),
        "makers": maker_counts(ads, people),
        "me": me,
        "statusKnown": running_from is not None,
    }


def running_since(until: date, today: date) -> str | None:
    """The day an ad must have been shown on, or after, to count as running now: RUNNING_DAYS
    before today (Meta's figures arrive a day or two late). None when the chosen dates end before
    that day: their rows cannot tell whether an ad still runs (reviewer, 16 Dec 2026: last month's
    ads showed "Running" weeks after they stopped)."""
    cut = today - timedelta(days=RUNNING_DAYS)
    return cut.isoformat() if until >= cut else None


# ---------------------------------------------------------------- one ad's figures
def ad_figures(rows: Iterable[Mapping[str, Any]], running_from: str | None = None) -> list[Ad]:
    """Every ad of the rows with its counts added up and its figures worked out. `running` is None
    without `running_from` (not known for these dates)."""
    sums: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    about: dict[str, Mapping[str, Any]] = {}
    days: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        ad_id = str(r.get("ad_id") or "")
        if not ad_id:
            continue
        about.setdefault(ad_id, r)
        for key in COUNTS:
            sums[ad_id][key] += float(r.get(key) or 0)
        if float(r.get("impressions") or 0) > 0 and r.get("day"):
            days[ad_id].append(str(r["day"])[:10])
    out: list[Ad] = []
    for ad_id, s in sums.items():
        a = about[ad_id]
        shown = sorted(days.get(ad_id, []))
        video = str(a.get("ad_format") or "") == "video"
        out.append(
            {
                "adId": ad_id,
                "name": str(a.get("ad_name") or ""),
                "format": "video" if video else "image",
                "thumbnailUrl": a.get("thumbnail_url"),
                "postUrl": post_url(a.get("post_id")),
                "createdAt": str(a.get("created_at") or "")[:10] or None,
                "firstShown": shown[0] if shown else None,
                "lastShown": shown[-1] if shown else None,
                "running": is_running(shown, running_from),
                "impressions": round(s["impressions"]),
                "linkClicks": round(s["link_clicks"]),
                "purchases": round(s["purchases"]),
                "judged": s["impressions"] >= MIN_IMPRESSIONS,
                **figures(s, video),
                "videoSeconds": video_seconds(a) if video else None,
                "hold": hold(s, video_seconds(a)) if video else [],
            }
        )
    return out


def is_running(shown: list[str], running_from: str | None) -> bool | None:
    """Shown on or after `running_from`; None when that is not known for these dates."""
    if running_from is None:
        return None
    return bool(shown) and shown[-1] >= running_from


def figures(s: Mapping[str, float], video: bool) -> dict[str, float | None]:
    """The ad's rates, in percent, and its average watch in seconds (see the module docstring)."""
    return {
        "hookRate": pct(s["video_p25"], s["impressions"]) if video else None,
        "ctr": pct(s["link_clicks"], s["impressions"]),
        "conversionRate": pct(s["purchases"], s["link_clicks"]),
        "cartRate": pct(s["add_to_cart"], s["link_clicks"]),
        "avgWatch": per(s["video_watch_seconds"], s["video_plays"]) if video else None,
        "endHold": pct(min(s["video_p95"], s["video_plays"]), s["video_plays"]) if video else None,
    }


def hold(s: Mapping[str, float], seconds: float | None) -> list[dict[str, float | None]]:
    """The share of plays still watching along the video: 100% at the start, then Meta's points.
    Empty without plays. `second` is None when Meta did not give the video's length."""
    plays = s["video_plays"]
    if plays <= 0:
        return []
    points = [{"at": 0.0, "second": 0.0 if seconds else None, "share": 100.0}]
    for at, column in POINTS:
        share = round(min(s[column], plays) / plays * 100, 1)
        points.append(
            {"at": at, "second": round(at * seconds, 1) if seconds else None, "share": share}
        )
    return points


def video_seconds(row: Mapping[str, Any]) -> float | None:
    """The video's length in seconds when Meta gave one."""
    value = float(row.get("video_seconds") or 0)
    return value if value > 0 else None


def pct(part: float, whole: float) -> float | None:
    return round(part / whole * 100, 2) if whole > 0 else None


def per(total: float, count: float) -> float | None:
    return round(total / count, 1) if count > 0 else None


# ---------------------------------------------------------------- the team's usual
def team_usual(ads: list[Ad]) -> dict[str, dict[str, Any]]:
    """For each format: each figure's low quarter, middle and high quarter over the judged ads
    (None until MIN_ADS have it), and the middle of the videos' hold at each point."""
    out: dict[str, dict[str, Any]] = {}
    for fmt in ("video", "image"):
        judged = [a for a in ads if a["format"] == fmt and a["judged"]]
        out[fmt] = {"ads": len(judged), **{f: spread(a[f] for a in judged) for f in FIGURES}}
        if fmt == "video":
            out[fmt]["hold"] = usual_hold(judged)
    return out


def spread(values: Iterable[float | None]) -> dict[str, float] | None:
    given = [v for v in values if v is not None]
    if len(given) < MIN_ADS:
        return None
    low, mid, high = quantiles(given, n=4)
    return {"low": round(low, 2), "mid": round(mid, 2), "high": round(high, 2)}


def usual_hold(videos: list[Ad]) -> list[dict[str, float]]:
    """The middle share still watching at each point, over the videos that have a hold."""
    held = [v["hold"] for v in videos if v["hold"]]
    if len(held) < MIN_ADS:
        return []
    return [
        {"at": held[0][i]["at"], "share": round(median(h[i]["share"] for h in held), 1)}
        for i in range(len(held[0]))
    ]


def hook_band(ad: Ad, usual: Mapping[str, Mapping[str, Any]]) -> str | None:
    """strong, usual or weak against the team's videos; None for an image, an ad not judged yet,
    or while the team has no usual."""
    u = usual["video"]["hookRate"] if ad["format"] == "video" else None
    if u is None or not ad["judged"] or ad["hookRate"] is None:
        return None
    if ad["hookRate"] >= u["high"]:
        return "strong"
    if ad["hookRate"] <= u["low"]:
        return "weak"
    return "usual"


# ---------------------------------------------------------------- what to look at
def advice(ad: Ad, usual: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """Up to two plain sentences on what to look at, from fixed rules (no Claude)."""
    if not ad["judged"]:
        return [f"Shown fewer than {MIN_IMPRESSIONS:,} times in these dates: too early to judge."]
    u = usual[ad["format"]]
    out: list[str] = []
    if ad["format"] == "video":
        if is_low(ad["hookRate"], u["hookRate"]):
            out.append("Few people stop for it: the first 3 seconds need a stronger opening.")
        drop = worst_drop(ad["hold"], u.get("hold") or [], ad["videoSeconds"])
        if drop:
            out.append(drop)
    if is_low(ad["ctr"], u["ctr"]):
        out.append("People see it but few click: show the product and the reason to click sooner.")
    if ad["linkClicks"] >= MIN_CLICKS and is_low(ad["conversionRate"], u["conversionRate"]):
        out.append(
            "People click but few buy: what the ad shows may not match the product page "
            "they land on."
        )
    best_at = "hookRate" if ad["format"] == "video" else "ctr"
    if not out and is_high(ad[best_at], u[best_at]):
        out.append("Works better than most of the team's ads: reuse how it opens.")
    return out[:2]


def is_low(value: float | None, u: Mapping[str, float] | None) -> bool:
    return value is not None and u is not None and value <= u["low"]


def is_high(value: float | None, u: Mapping[str, float] | None) -> bool:
    return value is not None and u is not None and value >= u["high"]


def worst_drop(
    mine: list[dict[str, Any]], team: list[dict[str, Any]], seconds: float | None
) -> str | None:
    """Where the video falls furthest below the team's hold, when that is at least FAR points."""
    if not mine or len(mine) != len(team):
        return None
    gaps = [(t["share"] - m["share"], i) for i, (m, t) in enumerate(zip(mine, team, strict=True))]
    gap, i = max(gaps)
    if gap < FAR or i == 0:
        return None
    start, end = mine[i - 1], mine[i]
    where = (
        f"{clock(start['second'])}-{clock(end['second'])}"
        if seconds
        else f"{round(start['at'] * 100)}-{round(end['at'] * 100)}% of the video"
    )
    return (
        f"People leave most at {where}: {end['share']:.0f}% are still watching there, "
        f"the team usually keeps {team[i]['share']:.0f}%. Look at that part."
    )


def clock(second: float) -> str:
    whole = round(second)
    return f"{whole // 60}:{whole % 60:02d}"


# ---------------------------------------------------------------- filters, sort and lists
def chosen(ads: list[Ad], ask: Ask, me: str | None) -> list[Ad]:
    """The ads the filters keep."""
    words = ask.q.strip().lower()
    maker = me if ask.maker == ME else ask.maker

    def kept(ad: Ad) -> bool:
        made = (ad["madeBy"] or {}).get("id")
        return (
            (ask.format not in ("video", "image") or ad["format"] == ask.format)
            and (ask.hook not in ("strong", "usual", "weak") or ad["band"] == ask.hook)
            and (ad["running"] is None or ask.status != "running" or ad["running"])
            and (ad["running"] is None or ask.status != "stopped" or not ad["running"])
            and (not maker or (made is None if maker == NOT_SET else made == maker))
            and (not words or words in ad["name"].lower())
        )

    return [a for a in ads if kept(a)]


def sort_ads(ads: list[Ad], sort: str) -> list[Ad]:
    """Highest first by the sort's figure; ads without it last, then by name."""
    key = SORTS.get(sort, SORTS["newest"])
    by_name = sorted(ads, key=lambda a: a["name"].lower())
    has = [a for a in by_name if a[key] is not None]
    return sorted(has, key=lambda a: a[key], reverse=True) + [a for a in by_name if a[key] is None]


def tag_values(tag: Mapping[str, Any] | None) -> dict[str, Any]:
    """The ad's hook and visual tags, the only tags this page shows."""
    tag = tag or {}
    return {k: tag.get(k) for k in ("hook_type", "hook_text", "visual_style")}


def maker_of(person_id: str | None, names: Mapping[str, str]) -> dict[str, str] | None:
    """The ad's maker by name; a person no longer in the team list is named as such."""
    if not person_id:
        return None
    return {"id": person_id, "name": names.get(person_id, "Former team member")}


def maker_counts(ads: list[Ad], people: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Every person in the team with how many of these ads they made, for the Made by filter; a
    deleted person only while they have ads here."""
    made: dict[str, int] = defaultdict(int)
    for ad in ads:
        if ad["madeBy"]:
            made[ad["madeBy"]["id"]] += 1
    return [
        {"id": str(p["id"]), "name": str(p["name"]), "ads": made.get(str(p["id"]), 0)}
        for p in people
        if not p.get("deleted") or made.get(str(p["id"]))
    ] + [{"id": NOT_SET, "name": "Not set", "ads": sum(1 for a in ads if not a["madeBy"])}]


def hook_groups(ads: list[Ad]) -> dict[str, list[dict[str, Any]]]:
    """The hook types whose judged videos stop the most and the fewest people (the middle hook
    rate of at least GROUP_MIN_ADS videos), with how long they keep them."""
    by: dict[str, list[Ad]] = defaultdict(list)
    for ad in ads:
        kind = ad["tags"]["hook_type"]
        if ad["format"] == "video" and ad["judged"] and ad["hookRate"] is not None and kind:
            if kind != "other":
                by[str(kind)].append(ad)
    groups = [
        {
            "hookType": kind,
            "ads": len(group),
            "hookRate": round(median(a["hookRate"] for a in group), 2),
            "avgWatch": middle(a["avgWatch"] for a in group),
        }
        for kind, group in by.items()
        if len(group) >= GROUP_MIN_ADS
    ]
    groups.sort(key=lambda g: g["hookRate"], reverse=True)
    best = groups[:GROUPS_SHOWN]
    worst = [g for g in reversed(groups) if g not in best][:GROUPS_SHOWN]
    return {"best": best, "worst": worst}


def middle(values: Iterable[float | None]) -> float | None:
    given = [v for v in values if v is not None]
    return round(median(given), 1) if given else None


def lifetime_dates(days: Iterable[Mapping[str, Any]]) -> dict[str, str | None]:
    """The first and last day an ad was shown over its whole life, from its ad-day rows."""
    shown = sorted(
        str(d["day"])[:10] for d in days if float(d.get("impressions") or 0) > 0 and d.get("day")
    )
    return {"firstShown": shown[0] if shown else None, "lastShown": shown[-1] if shown else None}
