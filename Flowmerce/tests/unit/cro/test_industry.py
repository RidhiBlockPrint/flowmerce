"""Published industry figures beside Drop points' cards (owner, 8 Dec 2026). No network."""

from __future__ import annotations

from tests.unit.cro.test_drop_funnel import W, counts, page, sources

from flowmerce.modules.cro import drop_funnel, industry

# 2,000 visits, 400 product views, 160 carts, 100 checkouts, 60 orders
STORE = counts(2000, 400, 160, 100, 60)


def test_all_devices_get_three_lines() -> None:
    assert set(industry.lines(STORE, "all")) == {"visits", "added_to_cart", "completed_checkout"}


def test_our_share_is_counted_the_way_the_published_figure_is() -> None:
    got = industry.lines(STORE, "all")
    assert got["visits"]["ours"] == 3.0  # 60 orders of 2,000 visits
    assert got["added_to_cart"]["ours"] == 8.0  # 160 carts of 2,000 visits, not of product viewers
    assert got["completed_checkout"]["ours"] == 60.0  # 60 orders of 100 checkouts


def test_the_published_medians_and_best_fifth() -> None:
    got = industry.lines(STORE, "all")
    assert (got["visits"]["industry"], got["visits"]["top_fifth"]) == (1.0, 1.9)
    assert (got["added_to_cart"]["industry"], got["added_to_cart"]["top_fifth"]) == (5.9, 9.6)
    assert got["completed_checkout"]["industry"] == 44.0


def test_mobile_and_desktop_only_get_the_visits_line() -> None:
    mobile, desktop = industry.lines(STORE, "mobile"), industry.lines(STORE, "desktop")
    assert list(mobile) == ["visits"] and mobile["visits"]["industry"] == 1.1
    assert desktop["visits"]["industry"] == 1.3


def test_one_device_has_no_best_fifth() -> None:
    assert industry.lines(STORE, "mobile")["visits"]["top_fifth"] is None


def test_tablet_has_no_published_figure() -> None:
    assert industry.lines(STORE, "tablet") == {}


def test_no_visits_gives_no_share_of_ours() -> None:
    got = industry.lines(counts(0, 0, 0, 0, 0), "all")
    assert got["visits"]["ours"] is None and got["completed_checkout"]["ours"] is None


def test_only_the_whole_store_gets_industry_lines_with_the_source() -> None:
    d = drop_funnel.build(sources({"/p/busy": page(1000, 10)}, {}), W, "all")
    assert set(d["store"]["industry"]) == {"visits", "added_to_cart", "completed_checkout"}
    assert "industry" not in d["pages"][0]
    assert "Littledata" in d["industry_source"]["label"]
    assert d["industry_source"]["url"].startswith("https://www.littledata.io/")
