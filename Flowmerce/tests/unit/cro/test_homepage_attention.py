"""CRO Homepage ideas, "Where our homepage visitors go" (cro/homepage_attention.py): GA4's next
pages matched to the parts of our homepage that link to them. Shapes follow Ridhi's homepage and
GA4 figures of 12 Dec 2026."""

from __future__ import annotations

from typing import Any

import pytest

from flowmerce.modules.cro import homepage_attention as ha

HOST = "ridhiblockprint.com"


def part(
    kind: str, *links: str, heads: tuple[str, ...] = (), role: str = "section"
) -> dict[str, Any]:
    return {
        "kind": kind,
        "role": role,
        "headings": list(heads),
        "buttons": [],
        "links": list(links),
    }


def nxt(*pages: tuple[str, float | None], views: int = 1000) -> dict[str, Any]:
    return {"views": views, "pages": [{"path": p, "share": s, "views": 1} for p, s in pages]}


@pytest.mark.parametrize(
    ("link", "page"),
    [
        ("/collections/quilts", "/collections/quilts"),
        ("/collections/Quilts/?page=2", "/collections/quilts"),
        ("https://www.ridhiblockprint.com/pages/our-story/", "/pages/our-story"),
        ("https://ridhiblockprint.com/collections/x", "/collections/x"),
        ("/collections/best-sellers/products/blue-quilt", "/products/blue-quilt"),
        ("/products/blue-quilt", "/products/blue-quilt"),
        ("https://www.instagram.com/ridhiblockprint/", None),
        ("https://ridhiblockprint.com.evil.example/x", None),
        ("https://ridhi-block-print.myshopify.com/collections/quilts", "/collections/quilts"),
        ("/en-us/collections/quilts", "/collections/quilts"),
        ("/en/products/x", "/products/x"),
        ("/us/about", "/us/about"),  # not a language folder before a store page
    ],
)
def test_a_link_is_read_as_the_page_ga4_reports(link: str, page: str | None) -> None:
    assert ha.page_of(link, HOST) == page


def test_an_outside_link_is_never_ours_when_our_address_is_unknown() -> None:
    assert ha.page_of("https://www.ridhiblockprint.com/x", "") is None
    assert ha.page_of("/x", "") == "/x"


def test_a_part_is_named_by_its_heading_then_button_then_kind() -> None:
    assert ha.part_name(part("categories", heads=("Shop by Categories",)), 4) == (
        "Shop by Categories"
    )
    assert ha.part_name({**part("hero"), "buttons": ["Shop quilts"]}, 2) == "Shop quilts"
    both = {**part("x", heads=("Best Sellers",)), "buttons": ["View all"]}
    assert ha.part_name(both, 5) == "Best Sellers"  # the heading names it, not its button
    assert ha.part_name(part("best_sellers"), 5) == "Best sellers"
    assert ha.part_name(part("hero"), 2) == "Main photo"
    assert ha.part_name(part("1773663127dc24ddf4"), 17) == "Part 17"  # a theme's random key
    assert ha.part_name(part(""), 3) == "Part 3"


def test_without_a_good_read_links_or_ga4_the_state_says_why() -> None:
    assert ha.onward(None, {"mobile": nxt()}, HOST)["state"] == "no_read"
    assert ha.onward([], {"mobile": nxt()}, HOST)["state"] == "no_read"
    old = [{k: v for k, v in part("hero", "/a").items() if k != "links"}]
    assert ha.onward(old, {"mobile": nxt()}, HOST)["state"] == "no_links"
    assert ha.onward([part("hero", "/a")], None, HOST)["state"] == "no_ga4"
    assert ha.onward([part("hero", "/a")], {}, HOST)["state"] == "no_ga4"


RIDHI = [
    part("announcement-bar", role="top_bar"),
    part("hero", "/collections/quilts", "/collections/rectangle-tablecloths"),
    part("trust"),  # nothing to press
    part(
        "categories",
        "/collections/quilts",
        "/collections/rectangle-tablecloths",
        "/collections/napkins",
        heads=("Shop by Categories",),
    ),
    part("best_sellers", "/collections/best-sellers/products/slate-blue-stripe", "/products/b"),
    part("colors", "/collections/dark-salmon-pink", heads=("Bring Color to the Table",)),
    part("journal", "/blogs/news", "https://www.instagram.com/ridhiblockprint/"),
]
NEXT = {
    "mobile": nxt(
        ("/collections/rectangle-tablecloths", 0.2121),
        ("/collections/quilts", 0.1728),
        ("/products/slate-blue-stripe", 0.0264),
        ("/search", 0.0221),
        ("/collections/odd", None),  # no share: left out
    ),
    "desktop": nxt(("/blogs/news", 0.1), views=50),
}


def test_each_next_page_names_the_parts_that_link_to_it() -> None:
    got = ha.onward(RIDHI, NEXT, HOST)
    assert got["state"] == "ok" and got["parts"] == 7
    phone = got["devices"]["mobile"]
    assert phone["views"] == 1000
    assert phone["covered"] == pytest.approx(0.4334)
    pages = [(p["path"], p["share"], [x["at"] for x in p["parts"]]) for p in phone["pages"]]
    assert pages == [
        ("/collections/rectangle-tablecloths", 0.2121, [2, 4]),  # hero and categories
        ("/collections/quilts", 0.1728, [2, 4]),
        ("/products/slate-blue-stripe", 0.0264, [5]),  # a product reached inside a collection
        ("/search", 0.0221, []),  # not linked from the page: menu or search
    ]
    assert phone["pages"][0]["parts"][1] == {
        "at": 4,
        "top_bar": False,
        "name": "Shop by Categories",
    }


def test_a_product_ga4_reports_inside_a_collection_still_matches_its_link() -> None:
    # reviewer, 12 Dec 2026: GA4 reports a product opened from a collection link at that path
    sections = [
        part("hero", "/collections/quilts"),
        part("best_picks", "/collections/best-sellers/products/slate-blue-stripe"),
        part("grid", "/products/oak-brown"),
    ]
    pages = nxt(
        ("/collections/best-sellers/products/slate-blue-stripe", 0.03),
        ("/collections/all/products/oak-brown", 0.02),
        ("/en-us/collections/quilts", 0.2),
    )
    got = ha.onward(sections, {"mobile": pages}, HOST)["devices"]["mobile"]
    assert [[x["at"] for x in p["parts"]] for p in got["pages"]] == [[2], [3], [1]]
    assert got["pages"][0]["path"] == "/collections/best-sellers/products/slate-blue-stripe"
    assert got["quiet"] == []


def test_a_device_with_no_figures_shows_no_pages() -> None:
    got = ha.onward([part("hero", "/a")], {"mobile": None}, HOST)["devices"]["mobile"]
    assert got["pages"] == [] and got["views"] is None and got["covered"] == 0


def test_the_parts_that_lead_to_none_of_the_pages_are_listed_apart() -> None:
    got = ha.onward(RIDHI, NEXT, HOST)
    quiet = got["devices"]["mobile"]["quiet"]
    # the trust strip has nothing to press and the top bar is not a part of the page's body
    assert [(q["at"], q["name"]) for q in quiet] == [
        (6, "Bring Color to the Table"),
        (7, "Journal"),
    ]
    computer = got["devices"]["desktop"]
    assert [p["parts"][0]["at"] for p in computer["pages"]] == [7]
    assert [q["at"] for q in computer["quiet"]] == [2, 4, 5, 6]


def test_a_top_bar_link_counts_and_the_homepage_itself_is_no_page() -> None:
    sections = [
        part("announcement-bar", "/collections/sale", "/", role="top_bar"),
        part("hero", "/"),
    ]
    got = ha.onward(sections, {"mobile": nxt(("/collections/sale", 0.3))}, HOST)
    phone = got["devices"]["mobile"]
    assert phone["pages"][0]["parts"] == [{"at": 1, "top_bar": True, "name": "Top bar"}]
    assert phone["quiet"] == []  # the hero only links home
    # a top bar whose link nobody opened is not one of the page's quiet parts
    other = ha.onward(sections, {"mobile": nxt(("/collections/new", 0.3))}, HOST)
    assert other["devices"]["mobile"]["quiet"] == []
