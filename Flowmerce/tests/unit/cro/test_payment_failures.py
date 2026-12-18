"""CRO "Why payments fail" (owner, 17 Dec 2026): Shopify's error codes on failed tries grouped into
plain reasons, the 30 complete days read, the reading limits, and reading at most once per store
day. No network: Shopify is a stand-in."""

from __future__ import annotations

from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from flowmerce.modules.cro import api as cro_api
from flowmerce.modules.cro import payment_failures as pf
from flowmerce.modules.cro import service as cro_service
from flowmerce.modules.seo.util import HttpError

NY = ZoneInfo("America/New_York")


PAID = ("SUCCESS", None)  # the try that went through


def order(*tries: tuple[str, str | None], kind: str = "AUTHORIZATION") -> dict[str, Any]:
    """An order with these (status, code) tries of one kind; paid when one try succeeded."""
    return {"transactions": [{"kind": kind, "status": s, "errorCode": c} for s, c in tries]}


@pytest.fixture(autouse=True)
def _nothing_kept() -> Any:
    pf.forget_kept()
    yield
    pf.forget_kept()


def test_each_code_lands_in_its_plain_reason_and_an_unknown_one_in_other() -> None:
    assert pf.reason_of("DO_NOT_HONOR") == "bank"
    assert pf.reason_of("insufficient_funds") == "bank"
    assert pf.reason_of(" FRAUD_SUSPECTED ") == "fraud"
    assert pf.reason_of("INCORRECT_CVC") == "details"
    assert pf.reason_of("INVALID_PAYMENT_METHOD") == "details"
    assert pf.reason_of("AUTHENTICATION_FAILED") == "verification"
    assert pf.reason_of("CONFIG_ERROR") == "setup"
    assert pf.reason_of("SOMETHING_NEW") == "other"
    assert pf.reason_of(None) == "other"
    assert pf.reason_of("") == "other"


def test_no_code_is_in_two_reasons() -> None:
    codes = [c for group in pf.REASONS.values() for c in group]
    assert len(codes) == len(set(codes))


def test_failed_and_errored_tries_are_counted_and_successful_ones_are_not() -> None:
    out = pf.summary(
        [
            order(("FAILURE", "DO_NOT_HONOR"), PAID),
            order(("ERROR", "FRAUD_SUSPECTED"), ("FAILURE", "DO_NOT_HONOR"), PAID, kind="SALE"),
            order(PAID),
            order(("FAILURE", None), PAID),
            order(("PENDING", "DO_NOT_HONOR"), PAID),
            {"transactions": None},
        ]
    )
    assert (out["orders_read"], out["orders_with_failed_try"], out["tries"]) == (6, 3, 4)
    assert [(r["key"], r["tries"], r["share"]) for r in out["reasons"]] == [
        ("bank", 2, 50.0),
        ("fraud", 1, 25.0),
        ("other", 1, 25.0),
    ]
    assert out["reasons"][0]["codes"] == [["DO_NOT_HONOR", 2]]
    assert out["reasons"][2]["codes"] == [["NONE_GIVEN", 1]]


def test_failed_refunds_captures_and_voids_are_not_payment_tries() -> None:
    paid_then_refund_failed = {
        "transactions": [
            {"kind": "SALE", "status": "SUCCESS", "errorCode": None},
            {"kind": "REFUND", "status": "FAILURE", "errorCode": "DO_NOT_HONOR"},
            {"kind": "CAPTURE", "status": "ERROR", "errorCode": "CONFIG_ERROR"},
            {"kind": "VOID", "status": "FAILURE", "errorCode": "CARD_DECLINED"},
        ]
    }
    out = pf.summary([paid_then_refund_failed])
    assert (out["orders_with_failed_try"], out["tries"], out["reasons"]) == (0, 0, [])


def test_an_order_whose_payment_never_went_through_is_not_counted() -> None:
    # only a successful capture or refund: no payment try succeeded, so it is not "paid later"
    unpaid = {
        "transactions": [
            {"kind": "AUTHORIZATION", "status": "FAILURE", "errorCode": "DO_NOT_HONOR"},
            {"kind": "CAPTURE", "status": "SUCCESS", "errorCode": None},
        ]
    }
    out = pf.summary([unpaid, order(("FAILURE", "FRAUD_SUSPECTED"))])
    assert (out["orders_read"], out["orders_with_failed_try"], out["tries"]) == (2, 0, 0)


def test_reasons_with_the_same_count_keep_a_fixed_order_and_codes_go_biggest_first() -> None:
    out = pf.summary(
        [
            order(("FAILURE", "INCORRECT_CVC"), ("FAILURE", "INSUFFICIENT_FUNDS"), PAID),
            order(("FAILURE", "INCORRECT_NUMBER"), ("FAILURE", "INCORRECT_NUMBER"), PAID),
            order(("FAILURE", "CARD_DECLINED"), ("FAILURE", "DO_NOT_HONOR"), PAID),
            order(("FAILURE", "FRAUD_SUSPECTED"), PAID),
            order(("FAILURE", "FRAUD_SUSPECTED"), ("ERROR", "FRAUD_SUSPECTED"), PAID),
        ]
    )
    assert [r["key"] for r in out["reasons"]] == ["bank", "details", "fraud"]  # 3 each: by name
    assert out["reasons"][1]["codes"] == [["INCORRECT_NUMBER", 2], ["INCORRECT_CVC", 1]]
    assert out["reasons"][0]["codes"] == [
        ["CARD_DECLINED", 1],
        ["DO_NOT_HONOR", 1],
        ["INSUFFICIENT_FUNDS", 1],
    ]


def test_the_biggest_reason_comes_first_whatever_its_name() -> None:
    out = pf.summary(
        [
            order(("FAILURE", "FRAUD_SUSPECTED"), ("FAILURE", "FRAUD_SUSPECTED"), PAID),
            order(("FAILURE", "FRAUD_SUSPECTED"), ("FAILURE", "DO_NOT_HONOR"), PAID),
        ]
    )
    assert [r["key"] for r in out["reasons"]] == ["fraud", "bank"]


def test_nothing_failed_gives_no_reasons_and_no_share() -> None:
    assert pf.summary([order(PAID)]) == {
        "orders_read": 1,
        "orders_with_failed_try": 0,
        "tries": 0,
        "reasons": [],
    }
    assert pf.summary([])["orders_read"] == 0


def pages(n: int, last_has_next: bool = False) -> Any:
    calls: list[Any] = []

    def gql(query: str, variables: dict[str, Any]) -> dict[str, Any]:
        calls.append(variables["after"])
        i = len(calls)
        return {
            "orders": {
                "nodes": [order(("FAILURE", "DO_NOT_HONOR"))],
                "pageInfo": {"hasNextPage": i < n or last_has_next, "endCursor": f"c{i}"},
            }
        }

    return gql, calls


def test_the_reader_follows_the_cursor_to_the_last_page() -> None:
    gql, calls = pages(3)
    got, stopped = pf.read_orders(gql, "q", clock=lambda: 0.0)
    assert (len(got), stopped, calls) == (3, "", [None, "c1", "c2"])


def test_the_reader_stops_at_the_page_limit_and_says_so() -> None:
    gql, calls = pages(pf.MAX_PAGES, last_has_next=True)
    got, stopped = pf.read_orders(gql, "q", clock=lambda: 0.0)
    assert (len(got), stopped, len(calls)) == (pf.MAX_PAGES, "pages", pf.MAX_PAGES)


def test_the_reader_stops_at_the_time_limit_but_always_reads_the_first_page() -> None:
    gql, calls = pages(5)
    times = iter([0.0, pf.TIME_LIMIT + 1, pf.TIME_LIMIT + 2])
    got, stopped = pf.read_orders(gql, "q", clock=lambda: next(times))
    assert (len(got), stopped) == (1, "time")


def test_a_later_page_failing_keeps_what_was_read_and_the_first_failing_raises() -> None:
    def gql(query: str, variables: dict[str, Any]) -> dict[str, Any]:
        if variables["after"]:
            raise RuntimeError("Shopify said no")
        return {
            "orders": {
                "nodes": [order()],
                "pageInfo": {"hasNextPage": True, "endCursor": "c1"},
            }
        }

    assert pf.read_orders(gql, "q", clock=lambda: 0.0) == ([order()], "failed")

    def broken(query: str, variables: dict[str, Any]) -> dict[str, Any]:
        raise RuntimeError("no token")

    with pytest.raises(RuntimeError):
        pf.read_orders(broken, "q", clock=lambda: 0.0)


def test_the_query_asks_for_no_customer_field() -> None:
    q = pf.FAILED_TRIES_QUERY.lower()
    for field in ("email", "phone", "customer", "address", "name", "note"):
        assert field not in q
    assert "kind status errorcode" in q
    assert "first: 100" in q


def test_the_last_30_complete_days_in_the_stores_time_are_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    searched: list[str] = []

    waiting_caller = object()  # gql_for waits when Shopify says slow down; report_gql_for does not

    def reader(gql: Any, search: str) -> tuple[list[dict[str, Any]], str]:
        assert gql is waiting_caller
        searched.append(search)
        return [order(("FAILURE", "FRAUD_SUSPECTED"), PAID)], ""

    monkeypatch.setattr(pf.shopify, "gql_for", lambda store: waiting_caller)
    monkeypatch.setattr(pf, "read_orders", reader)
    out = pf.failure_reasons("RBP", date(2026, 12, 17), NY)
    assert (out["from"], out["to"]) == ("2026-11-17", "2026-12-16")
    # midnight in New York, 17 Nov (still summer-time-free EST, UTC-5) to 17 Dec
    assert searched == ["created_at:>='2026-11-17T05:00:00Z' created_at:<'2026-12-17T05:00:00Z'"]
    assert (out["stopped"], out["missing"], out["tries"]) == ("", False, 1)


def test_the_window_crosses_the_clock_change_in_store_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    searched: list[str] = []
    monkeypatch.setattr(pf.shopify, "gql_for", lambda store: None)

    def reader(gql: Any, search: str) -> tuple[list[dict[str, Any]], str]:
        searched.append(search)
        return [], ""

    monkeypatch.setattr(pf, "read_orders", reader)
    pf.failure_reasons("RBP", date(2026, 11, 20), NY)  # 21 Oct (EDT) to 19 Nov (EST)
    assert searched == ["created_at:>='2026-10-21T04:00:00Z' created_at:<'2026-11-20T05:00:00Z'"]


def test_shopify_not_answering_gives_an_empty_answer_that_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_gql(store: str) -> Any:
        raise RuntimeError("no token")

    monkeypatch.setattr(pf.shopify, "gql_for", no_gql)
    out = pf.failure_reasons("RBP", date(2026, 12, 17), NY)
    assert (out["missing"], out["stopped"], out["tries"], out["reasons"]) == (
        True,
        "failed",
        0,
        [],
    )


def counting_reader(answers: list[dict[str, Any]]) -> tuple[Any, list[str]]:
    calls: list[str] = []

    def read(store: str, today: date, tz: ZoneInfo) -> dict[str, Any]:
        calls.append(f"{store} {today}")
        return answers[len(calls) - 1]

    return read, calls


FULL = {"stopped": "", "missing": False, "tries": 3}


def test_a_full_answer_is_read_once_per_store_day() -> None:
    read, calls = counting_reader([FULL, {**FULL, "tries": 4}, {**FULL, "tries": 5}])
    day = date(2026, 12, 17)
    assert pf.kept_failure_reasons("RBP", day, NY, read)["tries"] == 3
    assert pf.kept_failure_reasons("RBP", day, NY, read)["tries"] == 3
    assert pf.kept_failure_reasons("CPC", day, NY, read)["tries"] == 4  # each store its own
    assert pf.kept_failure_reasons("RBP", date(2026, 12, 18), NY, read)["tries"] == 5  # next day
    assert calls == ["RBP 2026-12-17", "CPC 2026-12-17", "RBP 2026-12-18"]


@pytest.mark.parametrize(
    "part",
    [
        {"stopped": "time", "missing": False},
        {"stopped": "failed", "missing": True},
        {"stopped": "", "missing": True},
    ],
)
def test_an_answer_cut_short_or_not_read_is_not_kept(part: dict[str, Any]) -> None:
    read, calls = counting_reader([{**FULL, **part}, FULL])
    day = date(2026, 12, 17)
    assert pf.kept_failure_reasons("RBP", day, NY, read)["stopped"] == part["stopped"]
    assert pf.kept_failure_reasons("RBP", day, NY, read)["stopped"] == ""
    assert len(calls) == 2


def test_the_service_reads_for_the_brands_store_and_its_today(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[Any] = []

    def kept(store: str, today: date, tz: ZoneInfo) -> dict[str, Any]:
        seen.append((store, today, tz))
        return dict(FULL)

    monkeypatch.setattr(cro_service.payment_failures, "kept_failure_reasons", kept)
    out = cro_service.checkout_payment_reasons("cpc")
    assert out["brand"] == "cpc" and out["tries"] == 3
    assert seen[0][0] == "CPC"


def test_switched_off_the_route_answers_404(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CRO_CHECKOUT_WHY", raising=False)
    monkeypatch.setattr(cro_api, "require_perm", lambda request, perm: None)
    with pytest.raises(HttpError) as e:
        cro_api.checkout_why_payments(None, "ridhi")  # type: ignore[arg-type]
    assert e.value.status == 404 and e.value.code == "switched_off"
