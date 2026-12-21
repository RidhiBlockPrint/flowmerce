"""Sales from our own links (sales_links.py): which orders count, the tags as the page shows them,
and the ranking by format and by link (owner, 21 Dec 2026)."""

from __future__ import annotations

from typing import Any

from flowmerce.modules.instagram import sales_links


def row(**changes: Any) -> dict[str, Any]:
    """One grouped row of ig_visit_links: one order from a Reel's tracked link, 50.00 net."""
    base = {
        "store_id": "s1",
        "day": "2026-12-18",
        "utm_source": "instagram",
        "utm_medium": "social",
        "utm_campaign": "quilt-reel",
        "utm_content": "reel",
        "is_test": False,
        "cancelled": False,
        "fully_refunded": False,
        "currency": "USD",
        "orders": 1,
        "total": "50.00",
        "refunded": "0",
    }
    return base | changes


def counted(*rows: dict[str, Any]) -> list[dict[str, Any]]:
    return sales_links.counted_links(rows)[0]


# ------------------------------------------------------------------------------- which count
def test_only_our_own_links_count() -> None:
    kept = counted(
        row(),
        row(utm_source="ig"),  # someone else's tag
        row(utm_medium="paid"),  # an ad
        row(utm_source=None, utm_medium=None),
    )
    assert [r["campaign"] for r in kept] == ["quilt-reel"]


def test_test_cancelled_and_fully_refunded_orders_do_not_count() -> None:
    kept = counted(row(is_test=True), row(cancelled=True), row(fully_refunded=True), row())
    assert len(kept) == 1


def test_net_sales_are_the_total_less_refunds_rounded_once() -> None:
    assert counted(row(total="80.005", refunded="30"))[0]["net_cents"] == 5001


def test_an_unreadable_amount_is_left_out_and_named_for_the_log() -> None:
    kept, unreadable = sales_links.counted_links([row(total="n/a"), row()])
    assert len(kept) == 1
    assert unreadable == [("s1", "2026-12-18")]


# --------------------------------------------------------------------------------------- tags
def test_tags_keep_small_letters_digits_and_single_dashes() -> None:
    assert sales_links.tag("Quilt  Reel!!") == "quilt-reel"
    assert sales_links.tag("--story--") == "story"
    assert sales_links.tag("<b>x</b>") == "b-x-b"
    assert sales_links.tag(None) == ""
    assert sales_links.tag("!!!") == ""


def test_a_tag_is_cut_at_forty_without_a_closing_dash() -> None:
    assert sales_links.tag("a" * 39 + "-b") == "a" * 39
    assert len(sales_links.tag("x" * 80)) == sales_links.TAG_LIMIT


def test_bio_and_story_links_have_no_format() -> None:
    assert counted(row(utm_campaign="bio", utm_content=None))[0]["format"] == sales_links.NO_FORMAT


# -------------------------------------------------------------------------------------- ranks
def test_formats_are_added_and_ranked_by_orders_then_net_sales() -> None:
    kept = counted(
        row(orders=2, total="100"),
        row(utm_campaign="table-reel", total="30"),
        row(utm_content="carousel", orders=3, total="60"),
        row(utm_content="image", orders=3, total="90"),
        row(utm_campaign="bio", utm_content=None, total="10"),
        row(utm_content="story", orders=4, total="20"),  # most orders, little money: first
    )
    assert sales_links.by_format(kept) == [
        {"format": "story", "orders": 4, "net_cents": 2000},
        {"format": "reel", "orders": 3, "net_cents": 13000},
        {"format": "image", "orders": 3, "net_cents": 9000},
        {"format": "carousel", "orders": 3, "net_cents": 6000},
        {"format": "", "orders": 1, "net_cents": 1000},
    ]


def test_no_rows_give_no_formats_and_no_links() -> None:
    assert sales_links.by_format([]) == []
    assert sales_links.top_links([]) == []


def test_the_top_links_stop_at_five_with_ties_in_a_fixed_order() -> None:
    kept = counted(*(row(utm_campaign=f"post-{n}") for n in range(7)))
    top = sales_links.top_links(kept)
    assert len(top) == sales_links.TOP_LINKS
    assert [t["campaign"] for t in top] == [f"post-{n}" for n in range(5)]


def test_the_same_post_name_in_two_formats_is_two_links() -> None:
    kept = counted(row(), row(utm_content="story"))
    assert {(t["campaign"], t["format"]) for t in sales_links.top_links(kept)} == {
        ("quilt-reel", "reel"),
        ("quilt-reel", "story"),
    }
