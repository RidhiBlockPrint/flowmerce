"""Promo code health (managers' request 10 Dec 2026, CRO_CODE_HEALTH): revenue and trend per code,
stopped codes, and live campaign codes with no orders. No network: Shopify is a fake function."""

from __future__ import annotations

from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import products, promo_codes, shopify
from flowmerce.modules.cro.promo_codes import CodeReport, LiveCode, LiveCodes

LAST_DAY = date(2026, 11, 30)  # the last day of a month
PHOENIX = ZoneInfo("America/Phoenix")  # Cotton Print Club's time zone, UTC-7 all year
NO_LIVE = LiveCodes()


@pytest.fixture(autouse=True)
def _forget_live() -> Any:
    shopify.forget_live_discounts()
    yield
    shopify.forget_live_discounts()


def code_row(code: str | None, orders: int, net: str) -> dict[str, Any]:
    return {"discount_code": code, "orders": str(orders), "net_sales": net}


def total_row(orders: int, net: str) -> list[dict[str, Any]]:
    return [{"orders": str(orders), "net_sales": net}]


def report(codes: list[dict[str, Any]], total: list[dict[str, Any]], **more: Any) -> CodeReport:
    """The card's report; it lists every code used now unless `shown` says otherwise."""
    shown = more.pop("shown", tuple(promo_codes.code_key(r["discount_code"]) for r in codes))
    return CodeReport(codes=codes, total=total, last_day=LAST_DAY, shown=shown, **more)


def live(code: str, *, since: str = "2026-10-01", uses: int = 0) -> LiveCode:
    return LiveCode(code=code, title=f"{code} campaign", live_since=since, lifetime_uses=uses)


def raw_discount(
    code: str | None, *, limit: int | None = None, count: int = 1, start: str = "2026-10-01T17:00Z"
) -> dict[str, Any]:
    return {
        "code": code,
        "title": "t",
        "starts_at": start,
        "usage_limit": limit,
        "uses": 3,
        "codes_count": count,
    }


# ------------------------------------------------------------------------- revenue and trend
def test_revenue_share_is_the_codes_net_sales_out_of_all_net_sales() -> None:
    rows = [code_row("SAVE10", 3, "333.40"), code_row(None, 7, "666.60")]
    out = promo_codes.health(report(rows, total_row(10, "1000.00")), NO_LIVE)
    assert out["codes"]["SAVE10"]["revenue"] == 333.40
    assert out["codes"]["SAVE10"]["revenue_share"] == 33.3
    assert out["total_net_sales"] == 1000.0


def test_each_rows_money_becomes_whole_cents_once_then_is_added() -> None:
    rows = [code_row("vip", 1, "0.105"), code_row("VIP", 1, "0.105")]  # two spellings, one code
    out = promo_codes.health(report(rows, total_row(2, "0.21"), shown=("VIP",)), NO_LIVE)
    assert out["codes"]["VIP"]["revenue"] == 0.2  # each 10.5 cents rounds once to 10


def test_only_the_codes_the_card_lists_get_figures() -> None:
    rows = [code_row("SAVE10", 5, "500"), code_row("WB-ABCDE-123", 1, "60")]
    out = promo_codes.health(report(rows, total_row(6, "560"), shown=("SAVE10",)), NO_LIVE)
    assert list(out["codes"]) == ["SAVE10"]


def test_no_orders_at_all_gives_no_shares_and_no_lists() -> None:
    out = promo_codes.health(report([], [], base_codes=[], base_total=[]), NO_LIVE)
    assert out["codes"] == {} and out["stopped"] == [] and out["unused_live"] == []
    assert out["total_net_sales"] == 0


def test_zero_net_sales_leaves_the_share_empty_not_divided_by_zero() -> None:
    out = promo_codes.health(report([code_row("FREE", 1, "0")], total_row(1, "0")), NO_LIVE)
    assert out["codes"]["FREE"]["revenue_share"] is None


def test_trend_against_the_same_code_in_the_comparison_period() -> None:
    r = report(
        [code_row("SAVE10", 6, "600")],
        total_row(10, "1000"),
        base_codes=[code_row("SAVE10", 4, "500")],
        base_total=total_row(10, "1000"),
    )
    c = promo_codes.health(r, NO_LIVE)["codes"]["SAVE10"]
    assert c["previous_orders"] == 4 and c["orders_change_pct"] == 50.0
    assert c["revenue_change_pct"] == 20.0 and c["is_new"] is False


def test_a_code_not_used_in_the_comparison_period_is_new() -> None:
    r = report([code_row("XMAS", 1, "80")], total_row(1, "80"), base_codes=[], base_total=[])
    c = promo_codes.health(r, NO_LIVE)["codes"]["XMAS"]
    assert c["is_new"] is True and c["previous_orders"] == 0 and c["orders_change_pct"] is None


def test_without_a_comparison_period_there_is_no_trend_and_nothing_is_new() -> None:
    out = promo_codes.health(report([code_row("XMAS", 1, "80")], total_row(1, "80")), NO_LIVE)
    c = out["codes"]["XMAS"]
    assert c["previous_orders"] is None and c["is_new"] is False
    assert out["has_comparison"] is False and out["comparison_failed"] is False


# ------------------------------------------------------------------------------ stopped codes
def test_a_code_used_twice_before_and_not_now_has_stopped() -> None:
    base = [code_row("SPRING", 2, "150"), code_row("ONCE", 1, "50")]
    out = promo_codes.health(report([], total_row(0, "0"), base_codes=base), NO_LIVE)
    assert [s["code"] for s in out["stopped"]] == ["SPRING"]  # used once before is chance
    assert out["stopped"][0] == {"code": "SPRING", "previous_orders": 2, "previous_revenue": 150.0}


def test_stopped_list_shows_fifteen_and_counts_the_rest() -> None:
    base = [code_row(f"C{i:02}", 2, "10") for i in range(20)]
    out = promo_codes.health(report([], [], base_codes=base), NO_LIVE)
    assert len(out["stopped"]) == 15 and out["stopped_count"] == 20


def test_a_comparison_shopify_did_not_answer_is_said_not_treated_as_none_chosen() -> None:
    out = promo_codes.health(report([], [], base_failed=True), NO_LIVE)
    assert out["comparison_failed"] is True and out["has_comparison"] is False


# --------------------------------------------------------------------------- live, not used
def test_a_live_campaign_code_without_orders_is_listed_most_used_first() -> None:
    codes = LiveCodes([live("SAVE10"), live("OLD5", uses=40), live("NEVER", uses=0)])
    out = promo_codes.health(report([code_row("SAVE10", 3, "300")], total_row(3, "300")), codes)
    assert [u["code"] for u in out["unused_live"]] == ["OLD5", "NEVER"]
    assert out["live_check"] == {"state": "ready"}


def test_a_code_needs_a_whole_day_live_before_the_last_day_to_count_as_unused() -> None:
    codes = LiveCodes(
        [
            live("DAYBEFORE", since="2026-11-29"),
            live("LASTDAY", since="2026-11-30"),
            live("NOSTART", since=""),
        ]
    )
    out = promo_codes.health(report([], []), codes)
    assert [u["code"] for u in out["unused_live"]] == ["DAYBEFORE", "NOSTART"]


def test_live_codes_match_the_report_whatever_the_case() -> None:
    out = promo_codes.health(
        report([code_row("save10", 1, "90")], total_row(1, "90")), LiveCodes([live("SAVE10")])
    )
    assert out["unused_live"] == []


def test_campaign_codes_leave_out_one_use_codes_and_code_batches() -> None:
    got = promo_codes.campaign_codes(
        [
            raw_discount("welcome10"),
            raw_discount("WB-ABCDE-123", limit=1),
            raw_discount("WB-ABCDE-456", limit=1),
            raw_discount("BATCH-1", count=370),
            raw_discount(None),
        ],
        PHOENIX,
    )
    assert [c.code for c in got.codes] == ["WELCOME10"] and got.one_use_left_out == 2
    assert got.codes[0].live_since == "2026-10-01" and got.codes[0].lifetime_uses == 3


def test_live_since_is_the_stores_own_day_not_utc() -> None:
    # 1 Dec 02:00 UTC is still 30 Nov, 7 PM in Phoenix
    got = promo_codes.campaign_codes([raw_discount("EVE", start="2026-12-01T02:00:00Z")], PHOENIX)
    assert got.codes[0].live_since == "2026-11-30"
    unreadable = promo_codes.campaign_codes([raw_discount("X", start="soon")], PHOENIX)
    assert unreadable.codes[0].live_since == ""


def test_an_unreadable_live_list_is_reported_and_the_rest_still_shows() -> None:
    def refuse(store: str) -> list[dict[str, Any]]:
        raise RuntimeError("Shopify: Access denied for codeDiscountNodes")

    codes = promo_codes.read_live("RBP", PHOENIX, refuse)
    out = promo_codes.health(report([code_row("SAVE10", 1, "90")], total_row(1, "90")), codes)
    assert out["live_check"]["state"] == "error" and "Access denied" in out["live_check"]["message"]
    assert out["codes"]["SAVE10"]["revenue"] == 90.0 and out["unused_live"] == []


# ------------------------------------------------------------------------- Shopify read
def page(nodes: list[dict[str, Any]], more: bool, cursor: str) -> dict[str, Any]:
    info = {"hasNextPage": more, "endCursor": cursor}
    return {"codeDiscountNodes": {"nodes": nodes, "pageInfo": info}}


def node(code: str, limit: int | None = None) -> dict[str, Any]:
    discount = {
        "title": code,
        "startsAt": "2026-10-01T00:00:00Z",
        "usageLimit": limit,
        "asyncUsageCount": 2,
        "codesCount": {"count": 1},
        "codes": {"nodes": [{"code": code}]},
    }
    return {"codeDiscount": discount}


def test_live_discounts_reads_every_page_once_an_hour() -> None:
    asked: list[Any] = []

    def gql(query: str, variables: dict[str, Any] | None) -> dict[str, Any]:
        asked.append((variables or {}).get("after"))
        return page([node("A")], True, "p2") if len(asked) == 1 else page([node("B", 1)], False, "")

    got = shopify.live_discounts("RBP", gql)
    assert [d["code"] for d in got] == ["A", "B"] and got[1]["usage_limit"] == 1
    assert asked == [None, "p2"]
    shopify.live_discounts("RBP", gql)
    assert len(asked) == 2  # kept: no second read within the hour


def test_a_failed_live_read_is_not_tried_again_on_every_open() -> None:
    calls: list[int] = []

    def down(query: str, variables: dict[str, Any] | None) -> dict[str, Any]:
        calls.append(1)
        raise RuntimeError("Shopify 503")

    for _ in range(3):
        with pytest.raises(RuntimeError, match="Shopify 503"):
            shopify.live_discounts("CPC", down)
    assert len(calls) == 1


class CodeShop:
    """Shopify's code list as the reader sees it: each read answers the next list, or fails."""

    def __init__(self, *lists: list[str] | Exception) -> None:
        self.lists = list(lists)
        self.reads = 0

    def gql(self, query: str, variables: dict[str, Any] | None) -> dict[str, Any]:
        self.reads += 1
        answer = self.lists.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return page([node(c) for c in answer], False, "")


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> dict[str, float]:
    """The reader's time in seconds; background reads are queued and run by `run_behind`."""
    now = {"t": 1_000.0}
    monkeypatch.setattr(shopify, "_clock", lambda: now["t"])
    return now


@pytest.fixture
def behind(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    queued: list[Any] = []
    monkeypatch.setattr(shopify, "_run_behind", lambda store, read: queued.append(read))
    return queued


def run_behind(queued: list[Any]) -> None:
    while queued:
        queued.pop(0)()


def codes(store: str, shop: CodeShop) -> list[str]:
    return [d["code"] for d in shopify.live_discounts(store, shop.gql)]


HOUR = shopify.LIVE_CODES_SECONDS


def test_within_the_hour_the_kept_list_is_answered_and_nothing_is_read(
    clock: dict[str, float], behind: list[Any]
) -> None:
    shop = CodeShop(["A"])
    codes("RBP", shop)
    clock["t"] += HOUR - 1
    assert codes("RBP", shop) == ["A"]
    assert shop.reads == 1 and behind == []


def test_after_the_hour_the_old_list_answers_at_once_and_a_fresh_one_is_read_behind(
    clock: dict[str, float], behind: list[Any]
) -> None:
    shop = CodeShop(["A"], ["A", "NEW10"])
    codes("RBP", shop)
    clock["t"] += HOUR  # exactly the hour: due
    assert codes("RBP", shop) == ["A"]  # the page does not wait for Shopify
    assert shop.reads == 1 and len(behind) == 1
    run_behind(behind)
    assert codes("RBP", shop) == ["A", "NEW10"]
    assert shop.reads == 2 and behind == []


def test_only_one_background_read_runs_per_store_at_a_time(
    clock: dict[str, float], behind: list[Any]
) -> None:
    shop = CodeShop(["A"], ["B"], ["C"])
    codes("RBP", shop)
    codes("CPC", shop)
    clock["t"] += HOUR + 5
    for _ in range(3):
        codes("RBP", shop)
    codes("CPC", shop)
    assert len(behind) == 2  # one for each store, not one per open


def test_a_failed_background_read_keeps_the_old_list_and_waits_ten_minutes(
    clock: dict[str, float], behind: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    shop = CodeShop(["A"], RuntimeError("Shopify 503"), ["B"])
    codes("CPC", shop)
    clock["t"] += HOUR
    codes("CPC", shop)
    run_behind(behind)
    assert "CPC live discounts not refreshed" in caplog.text
    clock["t"] += shopify.LIVE_RETRY_SECONDS - 1
    assert codes("CPC", shop) == ["A"] and behind == []  # no new try within 10 minutes
    clock["t"] += 1
    assert codes("CPC", shop) == ["A"] and len(behind) == 1
    run_behind(behind)
    assert codes("CPC", shop) == ["B"] and shop.reads == 3


def test_a_background_read_that_cannot_start_leaves_the_store_free_to_try_again(
    clock: dict[str, float], monkeypatch: pytest.MonkeyPatch
) -> None:
    shop = CodeShop(["A"], ["B"])
    codes("RBP", shop)
    clock["t"] += HOUR

    def no_thread(store: str, read: Any) -> None:
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(shopify, "_run_behind", no_thread)
    assert codes("RBP", shop) == ["A"]  # the kept list still answers
    queued: list[Any] = []
    monkeypatch.setattr(shopify, "_run_behind", lambda store, read: queued.append(read))
    codes("RBP", shop)
    run_behind(queued)
    assert codes("RBP", shop) == ["B"]


def test_a_list_just_under_three_hours_old_is_still_answered(
    clock: dict[str, float], behind: list[Any]
) -> None:
    shop = CodeShop(["A"], ["B"])
    codes("RBP", shop)
    clock["t"] += shopify.LIVE_KEEP_OLD_SECONDS - 1
    assert codes("RBP", shop) == ["A"] and shop.reads == 1


def test_a_list_three_hours_old_is_not_answered_the_page_waits_for_shopify(
    clock: dict[str, float], behind: list[Any]
) -> None:
    shop = CodeShop(["A"], ["B"])
    codes("RBP", shop)
    clock["t"] += shopify.LIVE_KEEP_OLD_SECONDS  # exactly three hours: too old
    assert codes("RBP", shop) == ["B"]
    assert shop.reads == 2 and behind == []


def test_a_too_old_list_with_shopify_down_raises_instead_of_answering_old_codes(
    clock: dict[str, float], behind: list[Any]
) -> None:
    shop = CodeShop(["A"], RuntimeError("Shopify 503"))
    codes("RBP", shop)
    clock["t"] += shopify.LIVE_KEEP_OLD_SECONDS
    with pytest.raises(RuntimeError, match="Shopify 503"):
        codes("RBP", shop)


def test_live_discounts_ask_for_active_codes_only() -> None:
    assert 'query: "status:active"' in shopify.LIVE_CODES_QUERY
    for kind in ("DiscountCodeBasic", "DiscountCodeBxgy", "DiscountCodeFreeShipping"):
        assert f"... on {kind} {{" in shopify.LIVE_CODES_QUERY


# --------------------------------------------------------------------------- report wiring
DAYS, BEFORE = (date(2026, 11, 1), LAST_DAY), (date(2026, 10, 2), date(2026, 10, 31))


def fake_reports(monkeypatch: pytest.MonkeyPatch, answers: dict[str, Any]) -> None:
    """Shopify's sales report answers by query name; a missing name is a query that failed."""

    def fake_run_many(store: str, queries: dict[str, str], gql: Any = None) -> Any:
        failed = {k: "no answer" for k in queries if answers.get(k) is None}
        return {k: answers.get(k) for k in queries}, failed

    monkeypatch.setattr(products, "run_many", fake_run_many)


def test_discount_codes_adds_health_only_when_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_reports(
        monkeypatch,
        {
            "codes": [code_row("SAVE10", 2, "180"), code_row(None, 8, "800")],
            "total": total_row(10, "980"),
            "base_codes": [code_row("SAVE10", 1, "90")],
            "base_total": total_row(5, "450"),
        },
    )
    assert "health" not in products.discount_codes("RBP", DAYS, BEFORE)
    out = products.discount_codes("RBP", DAYS, BEFORE, live=lambda store: NO_LIVE)
    assert out["health"]["codes"]["SAVE10"]["orders_change_pct"] == 100.0


def test_discount_codes_says_when_the_comparison_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = {"codes": [code_row("SAVE10", 2, "180")], "total": total_row(2, "180")}
    fake_reports(monkeypatch, answers)
    out = products.discount_codes("RBP", DAYS, BEFORE, live=lambda store: NO_LIVE)
    assert out["health"]["comparison_failed"] is True
    assert out["health"]["codes"]["SAVE10"]["previous_orders"] is None
