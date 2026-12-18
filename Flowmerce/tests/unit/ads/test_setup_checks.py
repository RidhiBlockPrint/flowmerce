"""Ads > Checks' rules (team feedback, 12 Dec 2026): the page an ad opens, its offer and codes, a
new ABO ad set's budget and point 7's planned ads, vertical versions, video and still mix, ads per
scaling ad set, fresh creative and page loads. Pure rules: no database, no network, no clock."""

from datetime import date

import pytest

from flowmerce.modules.ads import setup_checks as sc
from flowmerce.modules.ads.setup_checks import Kind

TODAY = date(2026, 12, 12)
SHOP = "https://ridhihome.com"

PRODUCTS = {
    "blue-floral-square-tablecloth": {"title": "Blue Floral Square Tablecloth", "active": True},
    "blue-floral-tablecloth": {"title": "Blue Floral Tablecloth", "product_type": "Tablecloth"},
    "red-round-tablecloth": {"title": "Red Round Tablecloth", "active": True},
    "indigo-quilt": {"title": "Indigo Kantha Quilt", "product_type": "Quilt", "active": True},
    "old-runner": {"title": "Old Table Runner", "active": False},
}
COLLECTIONS = {
    "round-tablecloths": {
        "title": "Round Tablecloths",
        "product_handles": ["red-round-tablecloth"],
    },
    "tablecloths": {
        "title": "Tablecloths",
        "product_handles": ["blue-floral-square-tablecloth", "red-round-tablecloth"],
    },
    "quilts": {"title": "Quilts", "product_handles": ["indigo-quilt"]},
    "mixed": {
        "title": "Scallop Stripe",
        "product_handles": ["blue-floral-tablecloth", "red-round-tablecloth"],
    },
}


def page(path: str) -> sc.Page:
    return sc.page_of(f"{SHOP}{path}", PRODUCTS, COLLECTIONS)


def problem_for(ad_set: str, path: str | None, campaign: str = "ABO | Sales") -> dict | None:
    link = None if path is None else f"{SHOP}{path}"
    return sc.page_problem(sc.ad_kind(ad_set, campaign), sc.page_of(link, PRODUCTS, COLLECTIONS))


# ------------------------------------------------------------------ what a name is for
def test_the_ad_sets_name_wins_over_the_campaigns() -> None:
    assert sc.ad_kind("Round Tablecloth | USA", "ABO | Quilt") == Kind(
        frozenset({"tablecloth"}), frozenset({"round"})
    )


def test_the_campaigns_name_when_the_ad_set_names_no_product() -> None:
    assert sc.ad_kind("Broad | USA | 18-Nov", "CBO | Sales | Quilt | #4").categories == {"quilt"}


@pytest.mark.parametrize("name", ["Year-round sale", "Around the table", "Roundup"])
def test_round_inside_another_word_is_not_a_shape(name: str) -> None:
    assert sc.kind_of(name).shapes == frozenset()


def test_round_on_a_quilt_is_not_a_tablecloth_shape() -> None:
    assert sc.kind_of("Round quilt").shapes == frozenset()


def test_a_handle_splits_on_hyphens() -> None:
    assert sc.kind_of_handle("red-round-tablecloth").shapes == {"round"}


# ------------------------------------------------------------------ check 1: the page
def test_square_ad_to_a_rectangle_page_is_wrong() -> None:
    p = problem_for("Square Tablecloth | Broad", "/products/blue-floral-tablecloth")
    assert p and p["severity"] == "fix" and "square" in p["problem"]


def test_a_plain_tablecloth_page_is_the_rectangle_one() -> None:
    assert page("/products/blue-floral-tablecloth").what.shapes == {"rectangle"}
    assert problem_for("Rectangle Tablecloth", "/products/blue-floral-tablecloth") is None


def test_another_print_of_the_same_product_is_fine() -> None:
    assert problem_for("Square Tablecloth", "/products/blue-floral-square-tablecloth") is None


def test_quilt_ad_to_a_tablecloth_page_is_wrong() -> None:
    p = problem_for("Quilt Testing", "/products/red-round-tablecloth")
    assert p and p["severity"] == "fix" and "quilt" in p["problem"]


def test_quilt_ad_to_the_quilt_collection_is_fine() -> None:
    assert problem_for("Quilt Testing", "/collections/quilts") is None


def test_round_ad_to_the_round_collection_is_fine() -> None:
    assert problem_for("Round TC", "/collections/round-tablecloths") is None


def test_a_collection_with_several_shapes_but_not_the_ads_is_looked_at() -> None:
    p = problem_for("Oval Tablecloth", "/collections/tablecloths")
    assert p and p["severity"] == "look"


def test_a_collection_with_several_shapes_including_the_ads_is_fine() -> None:
    assert problem_for("Round Tablecloth", "/collections/tablecloths") is None


def test_the_home_page_is_looked_at() -> None:
    p = problem_for("Quilt", "/")
    assert p and p["severity"] == "look" and "home page" in p["problem"]


def test_no_saved_link_is_not_judged() -> None:
    # Ads made from an existing post keep their link in the post; the page counts them instead.
    assert problem_for("Quilt", None) is None


def test_a_collection_of_plain_tablecloths_and_a_round_one_has_both_shapes() -> None:
    # Live data, 12 Dec 2026: rectangle ads to such a collection were wrongly called wrong.
    assert page("/collections/mixed").what.shapes == {"rectangle", "round"}
    assert problem_for("Rectangle Tablecloth", "/collections/mixed") is None


def test_a_product_no_longer_on_sale_is_wrong_even_without_a_product_name() -> None:
    p = problem_for("Broad | USA", "/products/old-runner", campaign="ABO | Sales | Christmas")
    assert p and p["severity"] == "fix" and "no longer on sale" in p["problem"]


def test_a_product_flowmerce_has_not_read_is_looked_at() -> None:
    p = problem_for("Quilt", "/products/new-arrival")
    assert p and p["severity"] == "look"


def test_a_name_without_a_product_is_not_judged() -> None:
    assert problem_for("Broad | USA", "/products/indigo-quilt", campaign="ABO | XMAS") is None


def test_tracking_tags_on_the_link_do_not_matter() -> None:
    link = f"{SHOP}/products/indigo-quilt?utm_source=meta&utm_campaign=x"
    assert sc.page_of(link, PRODUCTS, COLLECTIONS).what.categories == {"quilt"}


# ------------------------------------------------------------------ check 2: offer and code
def offers(text: str, live: str | None = "Up to 50% off sitewide", codes=("XMAS20",)) -> list:
    return sc.offer_problems(text, live, codes, TODAY, 70)


def test_the_live_offer_is_fine() -> None:
    assert offers("Up to 50% off everything. Use code XMAS20.") == []


def test_a_bigger_discount_than_the_live_offer_is_wrong() -> None:
    (p,) = offers("Save up to 75% today")
    assert p["severity"] == "fix" and "75%" in p["problem"]


def test_a_smaller_discount_than_the_live_offer_is_looked_at() -> None:
    (p,) = offers("20% off quilts")
    assert p["severity"] == "look"


def test_100_percent_cotton_is_not_a_discount() -> None:
    assert offers("100% cotton, hand block printed") == []


def test_a_code_the_store_does_not_have_is_wrong() -> None:
    (p,) = offers("Use code BFS40 at checkout")
    assert p["severity"] == "fix" and "BFS40" in p["problem"]


def test_codes_are_compared_without_case() -> None:
    assert offers("Use code XMAS20", codes=("xmas20",)) == []


def test_a_code_named_in_the_live_offer_counts_as_live() -> None:
    assert offers("Use code GIFT10", live="10% off with code GIFT10", codes=()) == []


@pytest.mark.parametrize("text", ["Use code below at checkout", "promo code at checkout"])
def test_words_after_code_are_not_codes(text: str) -> None:
    assert sc.codes_in(text) == []


def test_codes_are_not_judged_when_shopify_could_not_be_read() -> None:
    assert offers("Use code ANYTHING1", codes=None) == []


def test_without_a_live_offer_the_old_limit_applies() -> None:
    (p,) = offers("Save up to 75%", live=None)
    assert "highest live discount is 70%" in p["problem"]
    assert offers("Save up to 50%", live=None) == []


def test_a_sale_that_is_over_is_wrong() -> None:
    (p,) = offers("Black Friday prices on every quilt")
    assert p["severity"] == "fix" and "Black Friday" in p["problem"]


# ------------------------------------------------------------------ check 3: budget
@pytest.mark.parametrize(
    ("budget", "age_days", "kind", "flagged"),
    [
        (25.0, 2, "abo", True),
        (20.0, 2, "abo", False),  # exactly the limit is fine
        (20.01, 0, "abo", True),
        (25.0, 7, "abo", False),  # a week old is no longer new
        (25.0, 6, "abo", True),
        (80.0, 1, "cbo", False),  # a CBO's budget is the campaign's (owner, 12 Dec 2026)
        (None, 1, "abo", False),
    ],
)
def test_a_new_abo_ad_set_starts_at_20_dollars_at_most(
    budget: float | None, age_days: int, kind: str, flagged: bool
) -> None:
    oldest = date.fromordinal(TODAY.toordinal() - age_days)
    assert (sc.budget_problem(kind, budget, oldest, TODAY) is not None) is flagged


def test_an_ad_set_of_unknown_age_is_not_judged() -> None:
    assert sc.budget_problem("abo", 50.0, None, TODAY) is None


# ------------------------------------------------------------------ the list
def test_wrong_comes_first_then_the_most_money() -> None:
    rows = [
        {"severity": "look", "spend_7d": 900, "name": "a"},
        {"severity": "fix", "spend_7d": 10, "name": "b"},
        {"severity": "fix", "spend_7d": 50, "name": "c"},
    ]
    assert [r["name"] for r in sc.ranked(rows)] == ["c", "b", "a"]


@pytest.mark.parametrize(
    "words",
    [
        "Use PROMO CODE XMAS20 today",
        "Promo code XMAS20",
        "Coupon code: XMAS20",
        "Discount code XMAS20",
    ],
)
def test_promo_code_wording_reads_the_code_not_the_word_code(words: str) -> None:
    assert sc.codes_in(words) == ["XMAS20"]


def test_a_test_round_number_is_not_a_round_tablecloth() -> None:
    assert sc.kind_of("Round 2 | Hooks test").shapes == frozenset()
    assert sc.ad_kind("Round 2 | Hooks test", "Square Tablecloth | Sales").shapes == {"square"}


# ------------------------------------------------------------------ point 7: planned ads
def made(days_ago: int) -> date:
    return date.fromordinal(TODAY.toordinal() - days_ago)


@pytest.mark.parametrize("status", ["PAUSED", "ADSET_PAUSED", "CAMPAIGN_PAUSED", "PENDING_REVIEW"])
def test_a_paused_or_reviewed_ad_that_never_spent_is_planned(status: str) -> None:
    assert sc.is_planned({"status": status, "lt_spend": 0}, made(3), TODAY)


def test_an_ad_that_has_spent_is_stopped_not_planned() -> None:
    assert not sc.is_planned({"status": "PAUSED", "lt_spend": 12.5}, made(3), TODAY)


def test_a_planned_ad_is_built_in_the_last_30_days() -> None:
    ad = {"status": "PAUSED", "lt_spend": None}
    assert sc.is_planned(ad, made(29), TODAY)
    assert not sc.is_planned(ad, made(30), TODAY)


@pytest.mark.parametrize("status", ["ACTIVE", "ARCHIVED", "DELETED", "DISAPPROVED", None])
def test_live_archived_or_rejected_ads_are_not_planned(status: str | None) -> None:
    assert not sc.is_planned({"status": status, "lt_spend": 0}, made(1), TODAY)


def test_an_ad_with_no_day_made_is_not_planned() -> None:
    assert not sc.is_planned({"status": "PAUSED", "lt_spend": 0}, None, TODAY)


# ------------------------------------------------------------------ point 7: a vertical version
def pic(width: int | None, height: int | None, kind: str = "image") -> dict[str, object]:
    return {"kind": kind, "width": width, "height": height}


def test_an_ad_with_a_vertical_video_is_fine() -> None:
    assert sc.vertical_problem([pic(1080, 1080), pic(1080, 1920, "video")]) is None


def test_a_square_image_only_ad_needs_a_vertical_version() -> None:
    p = sc.vertical_problem([pic(1080, 1080)])
    assert p == {
        "severity": "fix",
        "problem": "No vertical (9:16) version: its image is square.",
        "fix": "Add a 9:16 version for Stories and Reels; without one Meta crops this one to fit.",
    }


def test_several_pictures_none_vertical_are_named_by_shape() -> None:
    p = sc.vertical_problem([pic(1080, 1350), pic(1080, 1080, "video")])
    assert p is not None
    assert p["problem"] == "No vertical (9:16) version: its image and video are 4:5 or square."


def test_a_picture_of_unknown_size_leaves_the_ad_unjudged() -> None:
    assert sc.vertical_problem([pic(1080, 1080), pic(None, None, "video")]) is None


@pytest.mark.parametrize("media", [[], [{"kind": "none", "width": None, "height": None}]])
def test_an_ad_with_no_pictures_of_its_own_is_not_judged(media: list[dict[str, object]]) -> None:
    assert sc.vertical_problem(media) is None


@pytest.mark.parametrize(
    ("width", "height", "shape"),
    [
        (600, 1000, "9:16"),
        (601, 1000, "4:5"),
        (900, 1000, "4:5"),
        (1150, 1000, "square"),
        (1151, 1000, "wide"),
    ],
)
def test_shape_edges(width: int, height: int, shape: str) -> None:
    assert sc.shape_of(width, height) == shape


# ------------------------------------------------------------------ point 7: video and still mix
def test_a_scaling_campaign_of_videos_only_needs_stills() -> None:
    p = sc.mix_problem(["video", "video", "video"])
    assert p == {
        "severity": "fix",
        "problem": "All 3 live ads are videos.",
        "fix": "Add still images: Meta then shows each person the kind they respond to.",
    }


def test_a_scaling_campaign_of_stills_only_needs_videos() -> None:
    p = sc.mix_problem(["image", "image"])
    assert p is not None and p["fix"].startswith("Add videos")


@pytest.mark.parametrize("formats", [["video", "image"], ["image"], []])
def test_a_mixed_or_one_ad_campaign_is_fine(formats: list[str]) -> None:
    assert sc.mix_problem(formats) is None


# ------------------------------------------------------------------ point 7: ads per scaling ad set
def test_a_scaling_ad_set_with_two_ads_needs_one_more() -> None:
    p = sc.few_ads_problem(2, 3)
    assert p == {
        "severity": "fix",
        "problem": "2 live ads in a scaling ad set; the team runs at least 3.",
        "fix": "Add 1 more proven ad to it.",
    }


def test_one_ad_needs_two_more_ads() -> None:
    p = sc.few_ads_problem(1, 3)
    assert (
        p is not None
        and p["problem"].startswith("1 live ad in")
        and "Add 2 more proven ads" in p["fix"]
    )


@pytest.mark.parametrize("live", [0, 3, 4])
def test_enough_ads_or_none_live_is_fine(live: int) -> None:
    assert sc.few_ads_problem(live, 3) is None


# ------------------------------------------------------------------ point 7: fresh creative
def test_a_line_with_no_new_ad_in_30_days_is_listed() -> None:
    p = sc.stale_line_problem(date(2026, 11, 12), TODAY, 30)
    assert p == {
        "severity": "fix",
        "problem": "No new ad in 30 days; the newest was made on 12 Nov 2026.",
        "fix": "Launch new ads for it; the team adds new ones at least every 30 days.",
    }


def test_a_new_ad_29_days_ago_is_fresh_enough() -> None:
    assert sc.stale_line_problem(date(2026, 11, 13), TODAY, 30) is None


def test_a_line_with_no_known_ad_day_is_not_judged() -> None:
    assert sc.stale_line_problem(None, TODAY, 30) is None


# ------------------------------------------------------------------ point 7: page loads
RULES = {"page_load_min_clicks": 30, "page_load_min_pct": 70}


def test_an_ad_losing_a_third_of_its_clicks_is_looked_at() -> None:
    p = sc.page_load_problem(30, 20, RULES)
    assert p == {
        "severity": "look",
        "problem": "Only 20 of 30 clicks to the site in 7 days reached the page "
        "(66%; the team looks under 70%).",
        "fix": "Open the ad's link on a phone: a slow, broken or redirected page loses the click.",
    }


def test_just_under_70_percent_never_reads_as_70() -> None:
    p = sc.page_load_problem(300, 209, RULES)
    assert p is not None and "(69%; the team looks under 70%)" in p["problem"]


def test_exactly_70_percent_reaching_the_page_is_fine() -> None:
    assert sc.page_load_problem(30, 21, RULES) is None


def test_under_30_clicks_is_too_few_to_judge() -> None:
    assert sc.page_load_problem(29, 0, RULES) is None


def test_no_clicks_is_never_judged_even_with_no_minimum() -> None:
    assert sc.page_load_problem(0, 0, {**RULES, "page_load_min_clicks": 0}) is None


# --- a problem keeps its id when the words around it change (tester review, 18 Dec 2026) ------
def test_an_offer_problem_is_named_by_its_discount_not_the_live_offer_words() -> None:
    (before,) = offers("Save up to 75% today", live="Up to 50% off sitewide")
    (after,) = offers("Save up to 75% today", live="Winter sale: up to 50% off")
    assert before["key"] == after["key"] == "pct75"


def test_an_unknown_code_is_named_by_the_code() -> None:
    (p,) = offers("Use code BFS40 at checkout")
    assert p["key"] == "code-BFS40"
