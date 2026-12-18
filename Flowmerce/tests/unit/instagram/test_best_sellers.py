"""A brand's best-sellers for a post (owner, 18 Dec 2026: "Build both"; best_sellers.py). The
database function is answered by a fake; the time is a test input. Product names are made up."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

import httpx
import pytest
from tests.unit.instagram.test_service import CFG, CPC, RIDHI, FakeDb

from flowmerce.modules.instagram import best_sellers, data
from flowmerce.modules.instagram.config import set_instagram_client
from flowmerce.modules.instagram.service import InputError
from flowmerce.modules.shipping.supabase import SupabaseClient

NOON_IN_NEW_YORK = datetime(2026, 12, 18, 17, 0, tzinfo=UTC)


class Shop:
    """The store table and the ig_best_sellers function; `asked` holds each call's arguments."""

    def __init__(self, rows: list[dict[str, Any]] | None = None, missing: bool = False) -> None:
        self.stores = FakeDb()
        self.rows = rows or []
        self.missing = missing
        self.asked: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if not request.url.path.endswith("/rpc/ig_best_sellers"):
            return self.stores(request)
        if self.missing:
            return httpx.Response(404, json={"code": "PGRST202", "message": "no function"})
        self.asked.append(json.loads(request.content))
        return httpx.Response(200, json=self.rows)


@pytest.fixture
def shop() -> Iterator[Shop]:
    fake = Shop([{"handle": "quilt-a", "title": "Quilt A", "units": 12, "orders": 10}])
    use(fake)
    yield fake
    set_instagram_client(None)
    data.forget_stores()


def use(fake: Shop) -> None:
    set_instagram_client(SupabaseClient(CFG, transport=httpx.MockTransport(fake)))
    data.forget_stores()


def test_this_year_runs_from_1_january_to_today() -> None:
    assert best_sellers.period_days("year", date(2026, 12, 18)) == (
        date(2026, 1, 1),
        date(2026, 12, 18),
    )


def test_on_1_january_this_year_is_one_day() -> None:
    assert best_sellers.period_days("year", date(2027, 1, 1)) == (
        date(2027, 1, 1),
        date(2027, 1, 1),
    )


def test_the_last_30_days_include_today() -> None:
    assert best_sellers.period_days("30", date(2026, 12, 18)) == (
        date(2026, 11, 19),
        date(2026, 12, 18),
    )


def test_the_last_90_days_cross_into_the_month_before() -> None:
    assert best_sellers.period_days("90", date(2026, 3, 1))[0] == date(2025, 12, 2)


def test_the_list_asks_for_the_brands_store_and_its_days(shop: Shop) -> None:
    answer = best_sellers.best_sellers_page("ridhi", "year", NOON_IN_NEW_YORK)

    assert shop.asked == [
        {"p_store": RIDHI["id"], "p_first": "2026-01-01", "p_last": "2026-12-18", "p_limit": 10}
    ]
    assert answer["products"] == [{"id": "quilt-a", "title": "Quilt A", "units": 12, "orders": 10}]
    assert answer["available"] is True


def test_the_year_is_the_stores_own_year(shop: Shop) -> None:
    # 03:00 UTC on 1 Jan 2027 is still 31 Dec 2026 in New York and 20:00 on 31 Dec in Phoenix.
    late_new_years_eve = datetime(2027, 1, 1, 3, 0, tzinfo=UTC)

    answer = best_sellers.best_sellers_page("cpc", "year", late_new_years_eve)

    assert (answer["first"], answer["last"]) == ("2026-01-01", "2026-12-31")
    assert shop.asked[0]["p_store"] == CPC["id"]


def test_a_product_no_longer_in_the_store_is_shown_without_an_id() -> None:
    use(Shop([{"handle": None, "title": "Old quilt", "units": 3, "orders": 3}]))

    product = best_sellers.best_sellers_page("ridhi", "30", NOON_IN_NEW_YORK)["products"][0]

    assert product == {"id": "", "title": "Old quilt", "units": 3, "orders": 3}


def test_no_sales_gives_an_empty_list() -> None:
    use(Shop([]))

    assert best_sellers.best_sellers_page("ridhi", "30", NOON_IN_NEW_YORK)["products"] == []


def test_before_the_sql_is_run_the_answer_names_the_file(caplog: pytest.LogCaptureFixture) -> None:
    use(Shop(missing=True))

    answer = best_sellers.best_sellers_page("ridhi", "year", NOON_IN_NEW_YORK)

    assert (answer["available"], answer["products"]) == (False, [])
    assert "instagram_series_best_sellers.sql" in answer["why"]
    assert "not set up yet" in caplog.text


@pytest.mark.parametrize(("brand", "period"), [("all", "year"), ("", "year"), ("ridhi", "7")])
def test_a_brand_and_a_period_from_the_list_are_needed(brand: str, period: str) -> None:
    with pytest.raises(InputError):
        best_sellers.best_sellers_page(brand, period, NOON_IN_NEW_YORK)
