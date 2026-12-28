"""Instagram > Sales page (sales_service.py, sales_data.py and the two routes) against the in-memory
database: each brand on its own store's days, All added, creator codes by order day, the views
missing, money hidden from View only, and the switch."""

from __future__ import annotations

import fnmatch
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from tests.unit.instagram.test_creator_work import CreatorDb, code_sale, gifted_round
from tests.unit.instagram.test_service import CFG, CPC, RIDHI

from flowmerce.modules.instagram import api, checks, creator_frame, data, sales_data, sales_service
from flowmerce.modules.instagram.config import set_instagram_client
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError

# Saturday 19 Dec 2026, 06:00 UTC: 01:00 on 19 Dec in New York (Ridhi), 23:00 on 18 Dec in Phoenix.
NOW = datetime(2026, 12, 19, 6, 0, tzinfo=UTC)


class SalesDb(CreatorDb):
    """Part 2's fake, also knowing the two counting views and PostgREST's like. filter."""

    FILTERED = (*CreatorDb.FILTERED, "kind")

    def _matches(self, row: dict[str, Any], params: list[tuple[str, str]]) -> bool:
        """As part 2's fake, but or=(...) is split only on commas outside an in.(...) list."""
        ors = [v for k, v in params if k == "or"]
        rest = [(k, v) for k, v in params if k != "or"]
        return super()._matches(row, rest) and all(
            any(self._holds(row, *part.split(".", 1)) for part in _outer_parts(v)) for v in ors
        )

    def _holds(self, row: dict[str, Any], key: str, value: str) -> bool:
        op, _, wanted = value.partition(".")
        if op == "like":
            return fnmatch.fnmatchcase(str(row.get(key) or ""), wanted)
        return super()._holds(row, key, value)

    def visit(self, store: dict[str, Any], day: str, **changes: Any) -> None:
        row = {
            "store_id": store["id"],
            "day": day,
            "kind": "visit",
            "referrer_host": "instagram.com",
            "utm_source": None,
            "utm_medium": None,
            "source_name": "web",
            "is_test": False,
            "cancelled": False,
            "fully_refunded": False,
            "currency": "USD",
            "orders": 1,
            "total": "50.00",
            "refunded": "0",
        }
        self.tables.setdefault(sales_data.VISITS, []).append(row | changes)

    def link(self, store: dict[str, Any], day: str, **changes: Any) -> None:
        """One order from our own tracked link (a Reel's, unless changed) in ig_visit_links."""
        row = {
            "store_id": store["id"],
            "day": day,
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
        self.tables.setdefault(sales_data.LINKS, []).append(row | changes)

    def every_order(self, store: dict[str, Any], day: str, orders: int) -> None:
        self.visit(store, day, kind="all", referrer_host=None, orders=orders, total="999")

    def page(self, store: dict[str, Any], day: str, path: str, **changes: Any) -> None:
        self.visit(store, day, landing_path=path, **changes)
        self.tables[sales_data.PAGES] = self.tables.setdefault(sales_data.PAGES, [])
        self.tables[sales_data.PAGES].append(self.tables[sales_data.VISITS].pop())


def _outer_parts(value: str) -> list[str]:
    """The conditions of or=(a,b.in.(x,y)): split on commas at the outer level only."""
    parts, depth, word = [], 0, ""
    for ch in value[1:-1]:
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if ch == "," and depth == 0:
            parts.append(word)
            word = ""
        else:
            word += ch
    return [*parts, word]


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> Iterator[SalesDb]:
    monkeypatch.setattr(checks, "confirmed_for", lambda brand: frozenset())
    monkeypatch.setattr(creator_frame, "confirmed_for", lambda brand: frozenset())
    monkeypatch.setattr(api, "_now", lambda: NOW)  # the orders are of that week
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "")
    monkeypatch.setenv("INSTAGRAM_SALES", "on")
    fake = SalesDb()
    fake.tables["store"] = [RIDHI | {"currency": "USD"}, CPC | {"currency": "USD"}]
    set_instagram_client(SupabaseClient(CFG, transport=httpx.MockTransport(fake)))
    data.forget_stores()
    yield fake
    set_instagram_client(None)
    data.forget_stores()


def page_of(brand: str = "all", period: str = "7") -> dict[str, Any]:
    return sales_service.sales_page(brand, period, NOW)


# ----------------------------------------------------------------------------------- the page
def test_a_brand_gets_its_figures_the_period_before_and_the_change(db: SalesDb) -> None:
    db.every_order(RIDHI, "2026-12-18", 8)
    db.visit(RIDHI, "2026-12-18", orders=2, total="120.00")
    db.visit(RIDHI, "2026-12-13", utm_source="facebook", utm_medium="paid")
    db.visit(RIDHI, "2026-12-10")  # the week before
    out = page_of("ridhi")
    ridhi = out["brands"]["ridhi"]
    assert (ridhi["first"], ridhi["last"], ridhi["currency"]) == ("2026-12-13", "2026-12-19", "USD")
    assert (ridhi["now"]["orders"], ridhi["now"]["net_cents"], ridhi["now"]["share"]) == (
        3,
        17000,
        38,
    )
    assert ridhi["now"]["lines"]["ads"]["orders"] == 1
    assert (ridhi["before"]["orders"], ridhi["change"]) == (1, 200)
    assert list(out["brands"]) == ["ridhi"]
    assert len(out["weeks"]) == 13 and out["weeks"][-1]["own"] == 2


def test_each_brand_counts_on_its_own_stores_today(db: SalesDb) -> None:
    # 19 Dec has begun in New York but not in Phoenix: CPC's period still ends on 18 Dec.
    db.visit(CPC, "2026-12-18")
    db.visit(CPC, "2026-12-11")  # the day before CPC's 7 days (12-18 Dec)
    db.visit(RIDHI, "2026-12-12")  # the day before Ridhi's 7 days (13-19 Dec)
    out = page_of()
    assert out["brands"]["cpc"]["first"] == "2026-12-12"
    assert out["brands"]["cpc"]["now"]["orders"] == 1
    assert out["brands"]["ridhi"]["now"]["orders"] == 0
    assert out["total"]["now"]["orders"] == 1
    assert out["total"]["before"]["orders"] == 2


def test_all_adds_the_brands_and_their_money_in_one_currency(db: SalesDb) -> None:
    db.every_order(RIDHI, "2026-12-18", 6)
    db.every_order(CPC, "2026-12-18", 4)
    db.visit(RIDHI, "2026-12-18")
    db.visit(CPC, "2026-12-18", total="25.50")
    total = page_of()["total"]
    assert (total["currency"], total["now"]["orders"], total["now"]["net_cents"]) == (
        "USD",
        2,
        7550,
    )
    assert total["now"]["share"] == 20


def test_brands_in_two_currencies_are_never_added_in_money(db: SalesDb) -> None:
    db.tables["store"][1] = CPC | {"currency": "CAD"}
    db.visit(RIDHI, "2026-12-18")
    db.visit(CPC, "2026-12-18")
    out = page_of()
    assert out["total"]["currency"] is None
    assert out["total"]["now"]["net_cents"] is None and out["total"]["now"]["orders"] == 2
    assert out["brands"]["cpc"]["now"]["net_cents"] == 5000


def test_rows_that_are_not_instagram_are_not_read(db: SalesDb) -> None:
    db.visit(RIDHI, "2026-12-18", referrer_host="google.com", orders=40)
    db.every_order(RIDHI, "2026-12-18", 40)
    out = page_of("ridhi")
    assert out["brands"]["ridhi"]["now"]["orders"] == 0
    assert out["brands"]["ridhi"]["now"]["all_orders"] == 40


def test_more_rows_than_one_read_are_read_in_pages(
    db: SalesDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sales_data, "READ_SIZE", 2)
    for _ in range(5):
        db.visit(RIDHI, "2026-12-18")
    assert page_of("ridhi")["brands"]["ridhi"]["now"]["orders"] == 5


def test_reading_stops_at_the_last_allowed_read_and_says_so(
    db: SalesDb, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(sales_data, "READ_SIZE", 1)
    monkeypatch.setattr(sales_data, "MAX_READS", 2)
    for _ in range(3):
        db.visit(RIDHI, "2026-12-18")
    assert page_of("ridhi")["brands"]["ridhi"]["now"]["orders"] == 2
    assert "reached 2 rows" in caplog.text


def test_a_row_with_an_unreadable_amount_is_logged_without_customer_data(
    db: SalesDb, caplog: pytest.LogCaptureFixture
) -> None:
    db.visit(RIDHI, "2026-12-18", total=None)
    assert page_of("ridhi")["brands"]["ridhi"]["now"]["orders"] == 0
    assert f"('{RIDHI['id']}', '2026-12-18')" in caplog.text


# -------------------------------------------------------------------------------- quiet failures
def test_missing_views_say_which_file_to_run(db: SalesDb) -> None:
    db.missing = (sales_data.VISITS, sales_data.PAGES)
    out = page_of()
    assert out["available"] is False
    assert "instagram_sales.sql" in out["why"]
    pages = sales_service.landing_pages("all", "7", NOW)
    assert pages["available"] is False and "instagram_sales.sql" in pages["why"]


def test_a_failed_read_asks_to_reload_and_is_logged(
    db: SalesDb, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def down(*args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        raise SupabaseError("connection_failed", "timed out")

    monkeypatch.setattr(sales_data, "visits", down)
    out = page_of()
    assert out == {
        "available": False,
        "why": sales_service.NOT_READ,
        "period": 7,
        "periods": [7, 30, 90],
    }
    assert "timed out" in caplog.text


# --------------------------------------------------------------------------------- creator codes
def test_creator_codes_are_off_while_creator_work_is_off(db: SalesDb) -> None:
    out = page_of()
    assert out["creator_codes"] == "off"
    assert out["brands"]["ridhi"]["creator_codes"] is None
    assert out["total"]["creator_codes"] is None


def test_creator_codes_count_orders_placed_in_the_period_from_rounds_gifted_before_it(
    db: SalesDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "on")
    gifted_round(code="LINEN15", sent="2026-11-20")
    code_sale(db, "2026-12-15", 2, 80.0)
    code_sale(db, "2026-12-01", 5, 200.0)  # placed before the 7 days
    out = page_of()
    assert out["creator_codes"] == "ok"
    assert out["brands"]["ridhi"]["creator_codes"] == {"orders": 2, "net_cents": 8000}
    assert out["brands"]["cpc"]["creator_codes"] == {"orders": 0, "net_cents": 0}
    assert out["total"]["creator_codes"] == {"orders": 2, "net_cents": 8000}
    assert out["total"]["now"]["orders"] == 0, "creator codes are never added to the total"


def test_creator_codes_that_cannot_be_read_leave_the_rest_of_the_page(
    db: SalesDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "on")
    db.missing = ("ig_collab",)
    db.visit(RIDHI, "2026-12-18")
    out = page_of()
    assert out["creator_codes"] == "unavailable"
    assert out["total"]["now"]["orders"] == 1


# --------------------------------------------------------------------------------- landing pages
def test_landing_pages_rank_the_periods_pages_on_each_stores_own_days(db: SalesDb) -> None:
    db.page(RIDHI, "2026-12-19", "/products/quilt", orders=2)
    db.page(CPC, "2026-12-18", "/products/quilt")
    db.page(CPC, "2026-12-19", "/products/runner")  # not yet a day in Phoenix
    db.page(RIDHI, "2026-12-12", "/old")  # before Ridhi's 7 days
    out = sales_service.landing_pages("all", "7", NOW)
    # Each grouped row's total is the sum of its orders: 50.00 for Ridhi's two, 50.00 for CPC's one.
    assert out["pages"] == [{"path": "/products/quilt", "orders": 3, "net_cents": 10000}]
    assert out["currency"] == "USD"


def test_landing_pages_of_brands_in_two_currencies_show_no_money(db: SalesDb) -> None:
    db.tables["store"][1] = CPC | {"currency": "CAD"}
    db.page(RIDHI, "2026-12-18", "/")
    db.page(CPC, "2026-12-18", "/")
    out = sales_service.landing_pages("all", "7", NOW)
    assert out["currency"] is None
    assert out["pages"] == [{"path": "/", "orders": 2, "net_cents": None}]


# ------------------------------------------------------------------------- sales from our own links
def test_link_sales_count_each_store_on_its_own_days_by_format_and_link(db: SalesDb) -> None:
    db.link(RIDHI, "2026-12-19", orders=2, total="100")
    db.link(CPC, "2026-12-18", utm_campaign="table-story", utm_content="story")
    db.link(CPC, "2026-12-19")  # not yet a day in Phoenix
    db.link(RIDHI, "2026-12-12")  # before Ridhi's 7 days
    db.link(RIDHI, "2026-12-18", utm_campaign="bio", utm_content=None, total="20")
    out = sales_service.link_sales("all", "7", NOW)
    assert out["available"] is True and out["currency"] == "USD"
    assert out["orders"] == 4
    assert out["formats"] == [
        {"format": "reel", "orders": 2, "net_cents": 10000},
        {"format": "story", "orders": 1, "net_cents": 5000},
        {"format": "", "orders": 1, "net_cents": 2000},
    ]
    assert [(lk["campaign"], lk["format"]) for lk in out["links"]] == [
        ("quilt-reel", "reel"),
        ("table-story", "story"),
        ("bio", ""),
    ]


def test_link_sales_read_only_our_own_links(db: SalesDb) -> None:
    db.link(RIDHI, "2026-12-18", utm_source="ig")
    db.link(RIDHI, "2026-12-18", utm_medium="paid")
    out = sales_service.link_sales("ridhi", "7", NOW)
    assert out["orders"] == 0 and out["formats"] == [] and out["links"] == []


def test_link_sales_of_brands_in_two_currencies_show_no_money(db: SalesDb) -> None:
    db.tables["store"][1] = CPC | {"currency": "CAD"}
    db.link(RIDHI, "2026-12-18")
    db.link(CPC, "2026-12-18")
    out = sales_service.link_sales("all", "7", NOW)
    assert out["currency"] is None
    assert out["formats"] == [{"format": "reel", "orders": 2, "net_cents": None}]
    assert out["links"][0]["net_cents"] is None


def test_a_missing_links_view_names_its_own_file_and_leaves_the_page(db: SalesDb) -> None:
    db.missing = (sales_data.LINKS,)
    db.visit(RIDHI, "2026-12-18")
    out = sales_service.link_sales("all", "7", NOW)
    assert out["available"] is False
    assert "instagram_sales_links.sql" in out["why"]
    assert page_of()["total"]["now"]["orders"] == 1, "the rest of Sales still reads"


def test_a_failed_links_read_asks_to_reload(
    db: SalesDb, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def down(*args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        raise SupabaseError("connection_failed", "timed out")

    monkeypatch.setattr(sales_data, "links", down)
    out = sales_service.link_sales("all", "7", NOW)
    assert out == {"available": False, "why": sales_service.NOT_READ}
    assert "sales from our own links" in caplog.text


def test_an_unreadable_link_amount_is_logged_without_customer_data(
    db: SalesDb, caplog: pytest.LogCaptureFixture
) -> None:
    db.link(RIDHI, "2026-12-18", total="n/a")
    out = sales_service.link_sales("ridhi", "7", NOW)
    assert out["orders"] == 0
    assert f"('{RIDHI['id']}', '2026-12-18')" in caplog.text


# ------------------------------------------------------------------------------------ the routes
def as_person(monkeypatch: pytest.MonkeyPatch, levels: dict[str, str]) -> None:
    person = {"email": "viewer@example.com", "access": {"role": "viewer", "levels": levels}}
    monkeypatch.setattr(api, "require_perm", lambda request, perm: person)


def test_view_only_on_instagram_sees_counts_but_no_money(
    db: SalesDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    db.visit(RIDHI, "2026-12-18")
    db.page(RIDHI, "2026-12-18", "/")
    as_person(monkeypatch, {"instagram": "view"})
    out = api.sales_figures(None, "ridhi", "7")  # type: ignore[arg-type]
    assert out["brands"]["ridhi"]["now"]["orders"] == 1
    assert out["brands"]["ridhi"]["now"]["net_cents"] is None
    pages = api.sales_pages(None, "ridhi", "7")  # type: ignore[arg-type]
    assert pages["pages"][0]["net_cents"] is None


def test_link_sales_come_only_with_the_new_look_and_hide_money_from_view_only(
    db: SalesDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    db.link(RIDHI, "2026-12-18")
    as_person(monkeypatch, {"instagram": "view"})
    with pytest.raises(HttpError) as e:
        api.sales_links(None, "ridhi", "7")  # type: ignore[arg-type]
    assert e.value.status == 404 and "INSTAGRAM_NEW_LOOK" in str(e.value)
    monkeypatch.setenv("INSTAGRAM_NEW_LOOK", "on")
    out = api.sales_links(None, "ridhi", "7")  # type: ignore[arg-type]
    assert out["formats"] == [{"format": "reel", "orders": 1, "net_cents": None}]
    assert out["links"][0]["net_cents"] is None


def test_link_sales_are_off_with_instagram_sales(
    db: SalesDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_NEW_LOOK", "on")
    monkeypatch.setenv("INSTAGRAM_SALES", "")
    as_person(monkeypatch, {"instagram": "full"})
    with pytest.raises(HttpError) as e:
        api.sales_links(None, "ridhi", "7")  # type: ignore[arg-type]
    assert "INSTAGRAM_SALES" in str(e.value)


def test_full_access_on_instagram_sees_money(db: SalesDb, monkeypatch: pytest.MonkeyPatch) -> None:
    db.visit(RIDHI, "2026-12-18")
    as_person(monkeypatch, {"instagram": "full"})
    out = api.sales_figures(None, "ridhi", "7")  # type: ignore[arg-type]
    assert out["brands"]["ridhi"]["now"]["net_cents"] == 5000


def test_the_page_is_off_until_instagram_sales_is_switched_on(
    db: SalesDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_SALES", "")
    as_person(monkeypatch, {"instagram": "full"})
    with pytest.raises(HttpError) as e:
        api.sales_figures(None, "ridhi", "7")  # type: ignore[arg-type]
    assert e.value.status == 404 and "INSTAGRAM_SALES" in str(e.value)


def test_the_shop_address_reaches_the_instagram_pages(db: SalesDb) -> None:
    from flowmerce.modules.instagram import service

    brands = service.lists_page(NOW)["brands"]
    assert brands["ridhi"]["storefront"] == "ridhiblockprint.com"
    assert brands["cpc"]["storefront"] == "cottonprintclub.com"
