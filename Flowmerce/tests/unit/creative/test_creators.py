"""Creative > My creatives (creative/creators.py): each ad's figures for the people who made it,
the team's usual, the filters, and that no money ever reaches the page. No network."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from flowmerce.modules.creative import creators as c
from flowmerce.modules.creative.config import MIN_IMPRESSIONS

# Every word that would put money on the page (owner, 14 Dec 2026: "none of their use").
MONEY_WORDS = ("spend", "value", "roas", "cpa", "cost", "currency", "revenue", "price", "budget")
ASHA, RAVI = "a-1", "r-2"
PEOPLE = [
    {"id": ASHA, "name": "Asha", "active": True},
    {"id": RAVI, "name": "Ravi", "active": True},
]


def day_row(ad_id: str, day: str = "2026-12-10", **kw: Any) -> dict[str, Any]:
    """One ad-day row as service._rows gives it, money included (the page must leave it out)."""
    return {
        "ad_id": ad_id,
        "day": day,
        "ad_name": kw.pop("name", f"CR{ad_id} video"),
        "ad_format": kw.pop("format", "video"),
        "post_id": "111_222",
        "thumbnail_url": "https://pic.test/1.jpg",
        "created_at": "2026-12-01T10:00:00+00:00",
        "video_seconds": kw.pop("seconds", 20),
        "spend": 500.0,
        "purchase_value": 2_000.0,
        "impressions": 10_000,
        "link_clicks": 200,
        "purchases": 10,
        "add_to_cart": 40,
        "video_3s_views": 3_000,
        "video_plays": 4_000,
        "video_watch_seconds": 24_000,
        "video_p25": 2_000,
        "video_p50": 1_000,
        "video_p75": 600,
        "video_p95": 400,
        **kw,
    }


def team_of(n: int, **kw: Any) -> list[dict[str, Any]]:
    """n video ads whose hook rates rise from 19% (a point for every five ads)."""
    return [day_row(str(i), video_p25=1_900 + 20 * i, **kw) for i in range(n)]


def build(rows: list[dict[str, Any]], **kw: Any) -> dict[str, Any]:
    made = kw.pop("made_by", {})
    me = kw.pop("me", None)
    since = kw.pop("running_from", "2026-12-07")  # today 10 Dec, the newest test day
    return c.build(rows, kw.pop("tags", {}), made, PEOPLE, me, c.Ask(**kw), since)


def one(rows: list[dict[str, Any]], ad_id: str = "1") -> dict[str, Any]:
    return next(a for a in c.ad_figures(rows) if a["adId"] == ad_id)


# ---------------- the figures ----------------


def test_each_figure_is_worked_out_as_the_owner_approved() -> None:
    ad = one([day_row("1")])
    assert ad["hookRate"] == 20.0  # watched 25% ÷ impressions, not the 30% who saw 3 seconds
    assert ad["ctr"] == 2.0  # link clicks ÷ impressions
    assert ad["conversionRate"] == 5.0  # purchases ÷ link clicks, not ÷ impressions
    assert ad["cartRate"] == 20.0
    assert ad["avgWatch"] == 6.0  # seconds watched ÷ plays
    assert ad["endHold"] == 10.0  # reached 95% ÷ plays
    assert ad["postUrl"] == "https://www.facebook.com/111_222"


def test_days_are_added_up_before_dividing() -> None:
    ad = one([day_row("1"), day_row("1", day="2026-12-11", purchases=0, link_clicks=200)])
    assert ad["conversionRate"] == 2.5 and ad["purchases"] == 10 and ad["linkClicks"] == 400


def test_nothing_to_divide_by_is_none_never_zero() -> None:
    ad = one([day_row("1", link_clicks=0, video_plays=0, impressions=0)])
    assert ad["conversionRate"] is None and ad["cartRate"] is None and ad["ctr"] is None
    assert ad["avgWatch"] is None and ad["endHold"] is None and ad["hold"] == []


def test_an_image_has_no_video_figures() -> None:
    ad = one([day_row("1", format="image")])
    assert ad["format"] == "image"
    assert ad["hookRate"] is None and ad["avgWatch"] is None and ad["hold"] == []
    assert ad["ctr"] == 2.0 and ad["conversionRate"] == 5.0


def test_the_hold_line_starts_at_everyone_and_sits_on_the_videos_seconds() -> None:
    assert one([day_row("1")])["hold"] == [
        {"at": 0.0, "second": 0.0, "share": 100.0},
        {"at": 0.25, "second": 5.0, "share": 50.0},
        {"at": 0.5, "second": 10.0, "share": 25.0},
        {"at": 0.75, "second": 15.0, "share": 15.0},
        {"at": 0.95, "second": 19.0, "share": 10.0},
    ]


def test_without_the_videos_length_the_hold_line_has_no_seconds() -> None:
    hold = one([day_row("1", seconds=None)])["hold"]
    assert [p["second"] for p in hold] == [None] * 5 and hold[1]["share"] == 50.0


def test_a_point_never_shows_more_than_everyone() -> None:
    ad = one([day_row("1", video_p25=5_000, video_p95=9_000)])
    assert ad["hold"][1]["share"] == 100.0 and ad["endHold"] == 100.0


# ---------------- dates and running ----------------


def test_first_and_last_shown_count_only_days_with_impressions() -> None:
    rows = [
        day_row("1", day="2026-12-01", impressions=0),
        day_row("1", day="2026-12-02"),
        day_row("1", day="2026-12-09"),
        day_row("1", day="2026-12-12", impressions=0),
    ]
    ad = one(rows)
    assert (ad["firstShown"], ad["lastShown"], ad["createdAt"]) == (
        "2026-12-02",
        "2026-12-09",
        "2026-12-01",
    )


def test_running_means_shown_within_three_days_of_today() -> None:
    rows = [
        day_row("1", day="2026-12-10"),
        day_row("2", day="2026-12-07"),  # 3 days before today (10 Dec): still running
        day_row("3", day="2026-12-06"),  # 4 days before: stopped
    ]
    since = c.running_since(date(2026, 12, 10), today=date(2026, 12, 10))
    running = {a["adId"]: a["running"] for a in c.ad_figures(rows, since)}
    assert running == {"1": True, "2": True, "3": False}


def test_dates_ending_in_the_past_cannot_say_whether_an_ad_still_runs() -> None:
    # Reviewer, 16 Dec 2026: last month's ads showed "Running" weeks after they stopped.
    today = date(2026, 12, 16)
    assert c.running_since(date(2026, 12, 13), today) == "2026-12-13"  # ends 3 days ago: known
    assert c.running_since(date(2026, 12, 12), today) is None  # ends 4 days ago: not known
    assert c.running_since(date(2026, 11, 30), today) is None
    rows = [day_row("1", day="2026-11-30"), day_row("2", day="2026-11-10")]
    page = build(rows, running_from=None)
    assert page["statusKnown"] is False
    assert {a["adId"]: a["running"] for a in page["ads"]} == {"1": None, "2": None}
    # The Running / Stopped filter cannot pick on what is not known, so it keeps every ad.
    assert build(rows, running_from=None, status="running")["total"] == 2
    assert build(rows, running_from=None, status="stopped")["total"] == 2
    assert build(rows)["statusKnown"] is True


def test_lifetime_dates_come_from_days_with_impressions() -> None:
    days = [
        {"day": "2026-10-03", "impressions": 0},
        {"day": "2026-10-04", "impressions": 5},
        {"day": "2026-12-01", "impressions": 1},
    ]
    assert c.lifetime_dates(days) == {"firstShown": "2026-10-04", "lastShown": "2026-12-01"}
    assert c.lifetime_dates([]) == {"firstShown": None, "lastShown": None}


# ---------------- the team's usual ----------------


@pytest.mark.parametrize(
    ("shown", "judged"), [(MIN_IMPRESSIONS - 1, False), (MIN_IMPRESSIONS, True)]
)
def test_an_ad_is_judged_from_the_minimum_impressions(shown: int, judged: bool) -> None:
    assert one([day_row("1", impressions=shown)])["judged"] is judged


def test_the_team_has_no_usual_until_eight_judged_ads_have_the_figure() -> None:
    assert c.team_usual(c.ad_figures(team_of(c.MIN_ADS - 1)))["video"]["hookRate"] is None
    usual = c.team_usual(c.ad_figures(team_of(c.MIN_ADS)))["video"]
    assert usual["hookRate"] is not None and usual["ads"] == c.MIN_ADS
    assert usual["hold"][0] == {"at": 0.0, "share": 100.0}


def test_ads_not_judged_do_not_count_in_the_usual() -> None:
    rows = team_of(c.MIN_ADS - 1) + [day_row("x", impressions=10)]
    assert c.team_usual(c.ad_figures(rows))["video"]["hookRate"] is None


def test_hook_bands_against_the_teams_quarters() -> None:
    page = build(team_of(12), sort="hook")
    bands = {a["adId"]: a["band"] for a in page["ads"]}
    assert bands["11"] == "strong" and bands["0"] == "weak" and bands["6"] == "usual"


def test_no_band_for_images_or_before_the_team_has_a_usual() -> None:
    assert all(a["band"] is None for a in build(team_of(3))["ads"])
    images = [day_row(str(i), format="image") for i in range(12)]
    assert all(a["band"] is None for a in build(images)["ads"])


# ---------------- what to look at ----------------


def test_an_ad_seen_too_little_is_only_told_so() -> None:
    ad = build([day_row("1", impressions=10)])["ads"][0]
    assert ad["advice"] == ["Shown fewer than 1,000 times in these dates: too early to judge."]


def test_a_weak_opening_and_the_worst_drop_are_named_with_the_seconds() -> None:
    rows = team_of(12) + [day_row("w", video_p25=800)]
    ad = next(a for a in build(rows)["ads"] if a["adId"] == "w")
    assert ad["advice"][0].startswith("Few people stop for it")
    assert ad["advice"][1] == (
        "People leave most at 0:00-0:05: 20% are still watching there, "
        "the team usually keeps 50%. Look at that part."
    )


def test_a_drop_smaller_than_five_points_is_not_called_out() -> None:
    rows = team_of(12) + [day_row("w", video_p25=1_850)]  # 46% against the team's 50%
    ad = next(a for a in c.ad_figures(rows) if a["adId"] == "w")
    usual = c.team_usual(c.ad_figures(rows))["video"]
    assert c.worst_drop(ad["hold"], usual["hold"], 20) is None


def test_low_conversion_is_said_only_with_thirty_clicks_or_more() -> None:
    team = [day_row(str(i), format="image") for i in range(12)]
    few = day_row("few", format="image", link_clicks=29, purchases=0, impressions=1_450)
    many = day_row("many", format="image", link_clicks=200, purchases=0)
    ads = {a["adId"]: a["advice"] for a in build([*team, few, many])["ads"]}
    assert any("few buy" in s for s in ads["many"])
    assert not any("few buy" in s for s in ads["few"])


def test_at_most_two_sentences() -> None:
    rows = team_of(12) + [
        day_row("w", video_p25=800, link_clicks=40, purchases=0)
    ]
    ad = next(a for a in build(rows)["ads"] if a["adId"] == "w")
    assert len(ad["advice"]) == 2


# ---------------- filters, sort and pages ----------------


def test_filters_by_format_hook_status_and_words() -> None:
    rows = team_of(12) + [day_row("img", format="image", name="Static bedsheet")]
    rows.append(day_row("old", day="2026-12-01", name="Old one"))
    assert {a["adId"] for a in build(rows, format="image")["ads"]} == {"img"}
    assert {a["adId"] for a in build(rows, q="BEDSHEET")["ads"]} == {"img"}
    assert {a["adId"] for a in build(rows, status="stopped")["ads"]} == {"old"}
    assert "old" not in {a["adId"] for a in build(rows, status="running", page=0)["ads"]}
    strong = build(rows, hook="strong")
    assert strong["total"] and all(a["band"] == "strong" for a in strong["ads"])


def test_filters_by_maker_me_not_set_or_a_person() -> None:
    rows = [day_row("1"), day_row("2"), day_row("3")]
    made = {"1": ASHA, "2": RAVI}
    assert [a["adId"] for a in build(rows, made_by=made, maker="me", me=ASHA)["ads"]] == ["1"]
    assert [a["adId"] for a in build(rows, made_by=made, maker=RAVI)["ads"]] == ["2"]
    assert [a["adId"] for a in build(rows, made_by=made, maker="none")["ads"]] == ["3"]
    # "me" where nobody signs in (this computer) shows everyone's.
    assert build(rows, made_by=made, maker="me", me=None)["total"] == 3


def test_makers_are_named_and_counted_and_a_removed_person_is_said_so() -> None:
    page = build([day_row("1"), day_row("2"), day_row("3")], made_by={"1": ASHA, "2": "gone"})
    by_id = {a["adId"]: a["madeBy"] for a in page["ads"]}
    assert by_id == {
        "1": {"id": ASHA, "name": "Asha"},
        "2": {"id": "gone", "name": "Former team member"},
        "3": None,
    }
    assert page["makers"] == [
        {"id": ASHA, "name": "Asha", "ads": 1},
        {"id": RAVI, "name": "Ravi", "ads": 0},
        {"id": "none", "name": "Not set", "ads": 1},
    ]


def test_sorted_highest_first_and_ads_without_the_figure_last() -> None:
    rows = [
        day_row("a", video_p25=500),
        day_row("b", format="image"),
        day_row("c", video_p25=4_000),
    ]
    assert [a["adId"] for a in build(rows, sort="hook")["ads"]] == ["c", "a", "b"]


def test_newest_first_by_the_day_the_ad_was_made() -> None:
    rows = [
        day_row("old", created_at="2026-11-01"),
        day_row("new", created_at="2026-12-05"),
        day_row("none", created_at=None),
    ]
    assert [a["adId"] for a in build(rows)["ads"]] == ["new", "old", "none"]


def test_fifteen_ads_a_page_and_a_page_too_far_shows_the_last() -> None:
    rows = [day_row(str(i)) for i in range(16)]
    first, second = build(rows), build(rows, page=1)
    assert (first["total"], first["pages"], len(first["ads"]), len(second["ads"])) == (16, 2, 15, 1)
    assert build(rows, page=9)["page"] == 1
    assert build([], page=3)["page"] == 0 and build([])["ads"] == []


# ---------------- best and worst hooks ----------------


def test_best_and_worst_hook_types_need_three_judged_videos() -> None:
    rows, tags = [], {}
    for i, (kind, hook) in enumerate(
        [("question", 4_000)] * 3
        + [("offer_discount", 500)] * 3
        + [("gift_idea", 1_000)] * 3
        + [("social_proof", 3_000)] * 3
        + [("craft_story", 2_000)] * 2  # two videos: not ranked
    ):
        rows.append(day_row(str(i), video_p25=hook))
        tags[str(i)] = {"hook_type": kind}
    hooks = build(rows, tags=tags)["hooks"]
    assert [g["hookType"] for g in hooks["best"]] == ["question", "social_proof", "gift_idea"]
    assert hooks["best"][0] == {"hookType": "question", "ads": 3, "hookRate": 40.0, "avgWatch": 6.0}
    assert [g["hookType"] for g in hooks["worst"]] == ["offer_discount"]  # never in both lists


# ---------------- no money, anywhere ----------------


def money_keys(value: Any, path: str = "") -> list[str]:
    """Every key, at any depth, that names money, and every text with a currency sign."""
    found: list[str] = []
    if isinstance(value, dict):
        for k, v in value.items():
            if any(w in str(k).lower() for w in MONEY_WORDS):
                found.append(f"{path}.{k}")
            found += money_keys(v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            found += money_keys(v, f"{path}[{i}]")
    elif isinstance(value, str) and any(sign in value for sign in ("$", "₹", "€", "£")):
        found.append(f"{path}={value}")
    return found


def test_the_page_carries_no_money_even_when_the_rows_do() -> None:
    rows = team_of(12) + [day_row("w", video_p25=100, link_clicks=40, purchases=0)]
    page = build(rows, tags={"w": {"hook_type": "question", "spend": 1}})
    assert money_keys(page) == []


def test_the_money_check_has_teeth() -> None:
    assert money_keys({"ads": [{"roas": 2}]}) == [".ads[0].roas"]
    assert money_keys({"x": "$5"}) == [".x=$5"]


def test_no_sort_or_filter_uses_money() -> None:
    assert not any(w in v.lower() for v in c.SORTS.values() for w in MONEY_WORDS)
    assert c.FIGURES == ("hookRate", "ctr", "conversionRate", "cartRate", "avgWatch", "endHold")


# ---------------- pinned before "Fix this ad" reused these rules (31 Dec 2026) ----------------


def test_the_answers_are_the_ones_from_before_fix_this_ad() -> None:
    """Winners' verdicts (diagnosis.py) use these rules; the makers' page must not change for it."""
    images = [
        day_row(f"s{i}", format="image", link_clicks=100 + 20 * i, purchases=i) for i in range(10)
    ]
    ads = c.ad_figures(team_of(10) + images)
    usual = c.team_usual(ads)
    assert usual["video"]["hookRate"] == {"low": 19.35, "mid": 19.9, "high": 20.45}
    assert usual["video"]["hold"][1] == {"at": 0.25, "share": 49.8}
    assert usual["image"]["ctr"] == {"low": 1.35, "mid": 1.9, "high": 2.45}
    assert usual["image"]["conversionRate"] == {"low": 1.28, "mid": 2.36, "high": 2.96}
    shown = {
        a["adId"]: (a["ctr"], a["conversionRate"], c.hook_band(a, usual), c.advice(a, usual))
        for a in ads
    }
    few_click = "People see it but few click: show the product and the reason to click sooner."
    few_buy = (
        "People click but few buy: what the ad shows may not match the product page they land on."
    )
    opening = "Few people stop for it: the first 3 seconds need a stronger opening."
    assert shown["0"] == (2.0, 5.0, "weak", [opening, few_click])
    assert shown["s0"] == (1.0, 0.0, None, [few_click, few_buy])
    assert shown["s2"] == (1.4, 1.43, None, [])
    works = "Works better than most of the team's ads: reuse how it opens."
    assert shown["s9"] == (2.8, 3.21, None, [works])
