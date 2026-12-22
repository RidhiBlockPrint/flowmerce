"""Gift totals, Amazon links, the weekly report and the results by creator (gift_results.py,
gift_links.py; owner, 22 Dec 2026, part 4 of docs/plans/instagram-gift-go-live.md). Nothing here
reaches Amazon or a real database; every name, number and figure is made up."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from tests.unit.instagram.test_creator_work import (
    add_creator,
    change_round,
    code_sale,
    date_stages,
    start_round,
)
from tests.unit.instagram.test_gift_send import FakeAmazon, SendDb, amazon, send  # noqa: F401  (amazon is a fixture)
from tests.unit.instagram.test_gift_service import round_with_quilt
from tests.unit.instagram.test_service import ALICE, CFG, CPC, RIDHI

from flowmerce.modules.instagram import (
    api,
    checks,
    collab_service,
    creator_frame,
    data,
    gift_links,
    gift_results,
    gift_send,
)
from flowmerce.modules.instagram import gift_data as gdata
from flowmerce.modules.instagram import gift_result_data as rdata
from flowmerce.modules.instagram.config import gift_results_on, set_instagram_client
from flowmerce.modules.instagram.service import InputError
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
WEEK = ("2026-12-14", "2026-12-20")
HEAD = "Ad group,Clicks,Purchases,Units sold,Product sales"
TAGGED = "https://www.amazon.com/dp/B0TEST?maas=maas_adg_{}"
FIGURES = ("clicks", "purchases", "units", "sales_cents")


class ResultsDb(SendDb):
    """The gift fake with instagram_gift_results.sql run: links (one gift each), report rows, the
    two views added up from them, and the save function's promises."""

    KEYS = {**SendDb.KEYS, rdata.LINK: ("order_id",)}
    FILTERED = (*SendDb.FILTERED, "gift_cost_cents", "name", "first_day", "last_day")

    def __init__(self) -> None:
        super().__init__()
        self.tables["store"] = [{**s, "currency": "USD"} for s in (RIDHI, CPC)]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        table = request.url.path.rsplit("/", 1)[-1]
        with self.one_at_a_time:
            if table in self.missing:
                return super().__call__(request)
            if table == rdata.SAVE_REPORT:
                return self._save_report(json.loads(request.content))
            if table == rdata.TOTAL:
                self.tables[table] = self._totals()
            if table == rdata.REPORT:
                self.tables[table] = self._reports()
            if table == rdata.LINK and request.method == "POST" and self._link_taken(request):
                return httpx.Response(409, json={"code": "23505", "message": "duplicate"})
            return super().__call__(request)

    def _holds(self, row: dict[str, Any], key: str, value: str) -> bool:
        if value == "is.null":
            return row.get(key) is None
        if value.startswith("imatch."):
            return re.search(value[len("imatch.") :], str(row.get(key) or ""), re.I) is not None
        return super()._holds(row, key, value)

    def _shaped(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        out = super()._shaped(table, row)
        if table == gdata.GIFT and out["collab"]:
            out["collab"] |= {"creator_id": self.round(row["collab_id"])["creator_id"]}
        return out

    def _link_taken(self, request: httpx.Request) -> bool:
        (new,) = json.loads(request.content)
        kept = self.tables.get(rdata.LINK, [])
        return any(r["url"] == new["url"] and r["order_id"] != new["order_id"] for r in kept)

    def sales(self) -> list[dict[str, Any]]:
        return self.tables.setdefault(rdata.SALES, [])

    def _save_report(self, a: dict[str, Any]) -> httpx.Response:
        same = (a["p_store"], a["p_first"], a["p_last"])
        mine = [r for r in self.sales() if r["store_id"] == a["p_store"]]
        for r in mine:
            days = (r["store_id"], r["first_day"], r["last_day"])
            if days != same and r["first_day"] <= a["p_last"] and r["last_day"] >= a["p_first"]:
                clash = {"clash_first": r["first_day"], "clash_last": r["last_day"]}
                return httpx.Response(200, json=clash)
        by_hand = {r["name"]: r["order_id"] for r in mine if r["by_hand"]}
        rest = [r for r in self.sales() if (r["store_id"], r["first_day"], r["last_day"]) != same]
        new = [
            {
                "store_id": a["p_store"],
                "first_day": a["p_first"],
                "last_day": a["p_last"],
                **r,
                "order_id": r["order_id"] or by_hand.get(r["name"]),
                "by_hand": r["order_id"] is None and r["name"] in by_hand,
                "uploaded_by": a["p_by"],
                "uploaded_at": "2026-12-22T12:00:00+00:00",
            }
            for r in a["p_rows"]
        ]
        self.tables[rdata.SALES] = rest + new
        return httpx.Response(200, json={"saved": len(new)})

    def _totals(self) -> list[dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for r in self.sales():
            if r["order_id"]:
                t = out.setdefault(
                    r["order_id"],
                    {"order_id": r["order_id"], "store_id": r["store_id"], "last_day": ""}
                    | dict.fromkeys(FIGURES, 0),
                )
                t["last_day"] = max(t["last_day"], r["last_day"])
                for k in FIGURES:
                    t[k] += r[k]
        return list(out.values())

    def _reports(self) -> list[dict[str, Any]]:
        out: dict[Any, dict[str, Any]] = {}
        for r in self.sales():
            days = {k: r[k] for k in ("store_id", "first_day", "last_day")}
            t = out.setdefault(
                tuple(days.values()), {**days, "names": 0, "matched": 0, "sales_cents": 0}
            )
            t["names"] += 1
            t["matched"] += r["order_id"] is not None
            t["sales_cents"] += r["sales_cents"]
        return list(out.values())


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> Iterator[ResultsDb]:
    from cryptography.fernet import Fernet

    monkeypatch.setattr(checks, "confirmed_for", lambda brand: frozenset())
    monkeypatch.setattr(creator_frame, "confirmed_for", lambda brand: frozenset())
    names = ("CALENDAR", "CREATOR_WORK", "GIFT_ORDERS", "GIFT_AMAZON", "GIFT_SEND", "GIFT_RESULTS")
    for name in names:
        monkeypatch.setenv(f"INSTAGRAM_{name}", "on")
    monkeypatch.setenv("GIFT_ADDRESS_KEY", Fernet.generate_key().decode())
    fake = ResultsDb()
    set_instagram_client(SupabaseClient(CFG, transport=httpx.MockTransport(fake)))
    data.forget_stores()
    yield fake
    set_instagram_client(None)
    data.forget_stores()


def sent_gift(
    db: ResultsDb,
    n: int,
    *parcels: dict[str, Any],
    brand: str = "ridhi",
    round_: dict[str, Any] | None = None,
    day: str = "2026-12-20",
    **changes: Any,
) -> dict[str, Any]:
    """A real gift worth 99.00 + 8.45, taken by Amazon at noon UTC on `day`."""
    r = round_ or round_with_quilt(db, brand, f"home.{brand}.{n}")
    code = "RBP" if brand == "ridhi" else "CPC"
    price = {"quantity": 1, "price_cents": 9900, "currency": "USD"}
    row = {
        "id": str(uuid.UUID(int=n + (0 if brand == "ridhi" else 5000))),
        "store_id": (RIDHI if brand == "ridhi" else CPC)["id"],
        "order_ref": f"{code}-GIFT-{day.replace('-', '')}-{n:02d}",
        "workspace_id": RIDHI["workspace_id"],
        "collab_id": r["id"],
        "mode": "live",
        "state": "with_amazon",
        "items": [{"product": "Indigo Quilt", "size": "Queen", **price}],
        "fee_cents": 845,
        "currency": "USD",
        "accepted_at": f"{day}T12:00:00+00:00",
        "created_at": f"{day}T11:00:00+00:00",
        "version": 1,
        **changes,
    }
    db.tables.setdefault(gdata.GIFT, []).append(row)
    for p in parcels:
        db.tables.setdefault(gdata.PARCEL, []).append({"order_id": row["id"], **p})
    return row


def link(order: dict[str, Any], n: int = 1) -> None:
    gift_links.save_link(order["id"], {"url": TAGGED.format(n)}, ALICE)


def upload(*lines: str, brand: str = "ridhi", days: tuple[str, str] = WEEK) -> dict[str, Any]:
    text = "\n".join([HEAD, *lines]).encode()
    return gift_links.upload_report(brand, days, text, ALICE, NOW)


def totals(brand: str = "all", days: int = 90) -> dict[str, Any]:
    out: dict[str, Any] = gift_results.orders_page(brand, days, 0, NOW)["totals"]
    return out


def by_creator(brand: str = "all", days: int = 90) -> dict[str, dict[str, Any]]:
    return {x["handle"]: x for x in gift_results.results(brand, days, NOW)["creators"]}


# ------------------------------------------------------------------------------------- the switch
def test_switched_off_the_page_is_as_before_and_reads_nothing_new(
    db: ResultsDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent_gift(db, 1)
    monkeypatch.setenv("INSTAGRAM_GIFT_RESULTS", "")
    db.missing = (rdata.LINK, rdata.SALES, rdata.TOTAL, rdata.REPORT)
    db.calls.clear()

    page = gift_results.orders_page("all", 90, 0, NOW)

    assert "totals" not in page
    assert "link_missing" not in page["orders"][0]
    assert not [t for _, t in db.calls if t.startswith("ig_gift_link")]


def test_the_switch_needs_gifts_with_amazon(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_GIFT_RESULTS", "on")
    assert gift_results_on() is False


# ------------------------------------------------------------------------------------- the totals
def test_the_totals_count_the_gifts_sent_in_the_period_of_the_chosen_brand(db: ResultsDb) -> None:
    sent_gift(db, 1)
    sent_gift(db, 2, brand="cpc")
    sent_gift(db, 3, day="2026-06-01")
    sent_gift(db, 4, state="cancelled")
    sent_gift(db, 5, {"order_status": "UNFULFILLABLE"})

    both, ridhi, year = totals(), totals("ridhi"), totals(days=365)

    assert (both["gifts"], both["units"], both["worth_cents"]) == (2, 2, 2 * 10745)
    assert (ridhi["gifts"], ridhi["value_cents"], ridhi["fee_cents"]) == (1, 9900, 845)
    assert year["gifts"] == 3


def test_the_first_day_of_the_period_counts_and_the_day_before_does_not(db: ResultsDb) -> None:
    first = totals()["first"]
    sent_gift(db, 1, day=first)
    before = datetime.fromisoformat(first).toordinal() - 1
    sent_gift(db, 2, day=datetime.fromordinal(before).date().isoformat())

    assert totals()["gifts"] == 1


def test_a_cost_typed_by_hand_is_added_apart_until_it_is_the_same_gift(db: ResultsDb) -> None:
    r = date_stages(round_with_quilt(db), gift_sent="2026-12-10")
    change_round(r, gift_cost="60")
    before = totals()
    sent_gift(db, 1, round_=r)

    both = totals()
    gift_links.answer_typed_cost(r["id"], {"same": True}, ALICE)
    same = totals()

    assert (before["gifts"], before["typed_rounds"], before["typed_cents"]) == (0, 1, 6000)
    assert (both["gifts"], both["typed_cents"]) == (1, 6000)
    assert (same["gifts"], same["typed_rounds"], same["typed_cents"]) == (1, 0, 0)


def test_an_unknown_period_is_refused(db: ResultsDb) -> None:
    with pytest.raises(InputError, match="30, 90, 365"):
        gift_results.orders_page("all", 7, 0, NOW)


def test_the_list_still_opens_when_the_totals_cannot_be_read(db: ResultsDb) -> None:
    sent_gift(db, 1)
    db.missing = (rdata.LINK,)

    page = gift_results.orders_page("all", 90, 0, NOW)

    assert page["totals"] == {"state": "no_table", "days": 90}
    assert len(page["orders"]) == 1


def test_a_shipped_gift_without_a_link_is_marked(db: ResultsDb) -> None:
    left = {"shipped_at": "2026-12-20T15:00:00+00:00", "tracking_number": "9400A"}
    sent_gift(db, 1)
    linked, bare = sent_gift(db, 2, left), sent_gift(db, 3, left)
    link(linked)

    page = gift_results.orders_page("all", 90, 0, NOW)

    assert [o["order_ref"] for o in page["orders"] if o["link_missing"]] == [bare["order_ref"]]
    assert "links" not in page["totals"]


# --------------------------------------------------------------------------------------- the link
def test_one_link_belongs_to_one_gift(db: ResultsDb) -> None:
    first, second = sent_gift(db, 1), sent_gift(db, 2)
    link(first)
    link(first)  # the same click twice

    with pytest.raises(InputError, match=f"{second['order_ref']}: another gift already has"):
        link(second)
    assert rdata.links() == {first["id"]: TAGGED.format(1)}


def test_an_empty_link_takes_it_away_and_history_never_holds_it(db: ResultsDb) -> None:
    order = sent_gift(db, 1)
    link(order)

    gift_links.save_link(order["id"], {"url": " "}, ALICE)

    assert rdata.links() == {}
    changes = [h["change"] for h in db.lines(order["collab_id"])][-2:]
    assert [c["amazon_link"] for c in changes] == ["saved", "removed"]
    assert "maas" not in str(db.tables["ig_history"])


def test_a_test_gift_has_no_link(db: ResultsDb) -> None:
    test = sent_gift(db, 1, mode="test", state="test")

    with pytest.raises(SupabaseError):
        link(test)


# ------------------------------------------------------------------------------------- the report
def test_a_report_finds_its_gifts_by_their_number(db: ResultsDb) -> None:
    order = sent_gift(db, 1)

    out = upload(f"{order['order_ref']} linen,120,3,4,300.10", "Spring,1,0,0,0")

    assert (out["names"], out["matched"]) == (2, 1)
    (total,) = rdata.link_totals([order["id"]])
    assert (total["purchases"], total["sales_cents"]) == (3, 30010)


def test_the_same_report_twice_counts_once_and_a_new_week_is_added(db: ResultsDb) -> None:
    order = sent_gift(db, 1)
    upload(f"{order['order_ref']},1,1,1,100")
    upload(f"{order['order_ref']},2,2,2,250")

    upload(f"{order['order_ref']},1,0,0,-50", days=("2026-12-07", "2026-12-13"))

    (total,) = rdata.link_totals([order["id"]])
    assert (total["clicks"], total["sales_cents"], total["last_day"]) == (3, 20000, "2026-12-20")


def test_an_overlapping_period_saves_nothing_and_names_the_other(db: ResultsDb) -> None:
    order = sent_gift(db, 1)
    upload(f"{order['order_ref']},1,1,1,100")

    with pytest.raises(InputError, match="overlaps the report already saved for 2026-12-14 to"):
        upload(f"{order['order_ref']},1,1,1,100", days=("2026-12-20", "2026-12-22"))
    upload("Spring,1,1,1,5", brand="cpc", days=("2026-12-20", "2026-12-22"))  # another brand's own
    assert rdata.link_totals()[0]["sales_cents"] == 10000


def test_a_gift_of_the_other_brand_is_not_matched(db: ResultsDb) -> None:
    order = sent_gift(db, 1, brand="cpc")

    assert upload(f"{order['order_ref']},1,1,1,100", brand="ridhi")["matched"] == 0


@pytest.mark.parametrize(
    ("brand", "days", "why"),
    [
        ("all", WEEK, "Choose the report's brand"),
        ("ridhi", ("", ""), "first and last day"),
        ("ridhi", ("2026-12-20", "2026-12-14"), "before its first day"),
        ("ridhi", ("2026-12-14", "2026-12-23"), "in the future"),
        ("ridhi", ("2025-12-14", "2026-12-20"), "at most one year"),
    ],
)
def test_a_report_needs_its_brand_and_days(db: ResultsDb, brand: str, days: Any, why: str) -> None:
    with pytest.raises(InputError, match=why):
        upload("A,1,1,1,1", brand=brand, days=days)
    assert db.sales() == []


def test_a_name_linked_by_hand_stays_linked_in_later_reports(db: ResultsDb) -> None:
    order = sent_gift(db, 1)
    upload("Linen reel,1,1,1,100", "Spring,1,1,1,1")
    before = gift_links.reports_page("all", 0)["names"]

    gift_links.link_name({"brand": "ridhi", "name": "Linen reel", "gift": order["order_ref"]})
    upload("Linen reel,1,1,1,40", days=("2026-12-07", "2026-12-13"))
    upload("Linen reel,1,1,1,100")

    assert [(n["name"], n["gift"]) for n in before] == [("Linen reel", None), ("Spring", None)]
    assert rdata.link_totals()[0]["sales_cents"] == 14000
    after = gift_links.reports_page("all", 0)
    assert [n["name"] for n in after["names"]] == ["Linen reel"]
    assert after["names"][0]["gift"] == order["order_ref"]
    gift_links.link_name({"brand": "ridhi", "name": "Linen reel", "gift": ""})
    assert rdata.link_totals() == []


def test_a_name_with_its_own_gift_number_cannot_be_moved_to_another(db: ResultsDb) -> None:
    first, second = sent_gift(db, 1), sent_gift(db, 2)
    upload(f"{first['order_ref']},1,1,1,100")
    body = {"brand": "ridhi", "name": first["order_ref"], "gift": second["order_ref"]}

    with pytest.raises(SupabaseError):
        gift_links.link_name(body)
    assert rdata.link_totals()[0]["order_id"] == first["id"]


def test_an_unknown_gift_number_is_refused(db: ResultsDb) -> None:
    upload("Spring,1,1,1,1")

    with pytest.raises(InputError, match="no real gift of this brand"):
        gift_links.link_name({"brand": "ridhi", "name": "Spring", "gift": "RBP-GIFT-20261220-77"})


def test_a_report_with_the_wrong_days_can_be_removed(db: ResultsDb) -> None:
    upload("Spring,1,1,1,1")

    gift_links.remove_report("ridhi", WEEK, NOW)

    assert gift_links.reports_page("all", 0)["reports"] == []
    with pytest.raises(SupabaseError):
        gift_links.remove_report("ridhi", WEEK, NOW)


# --------------------------------------------------------------------------- the results by creator
def test_a_creators_line_adds_their_gifts_and_both_kinds_of_sales(db: ResultsDb) -> None:
    r = change_round(round_with_quilt(db), discount_code="LINEN15")
    r = date_stages(r, gift_sent="2026-12-10")
    order = sent_gift(db, 1, round_=r, day="2026-12-10")
    code_sale(db, "2026-12-15", 2, 80.0)
    upload(f"{order['order_ref']},120,3,3,300")

    out = gift_results.results("all", 90, NOW)

    (x,) = out["creators"]
    assert (x["handle"], x["brand"], x["gifts"]) == ("linen.home", "ridhi", 1)
    assert (x["amazon_cents"], x["code_cents"], x["worth_cents"]) == (30000, 8000, 10745)
    assert x["result_cents"] == 27255
    assert out["brands"]["ridhi"]["result_cents"] == out["total"]["result_cents"] == 27255
    assert x["profit_cents"] is None


def test_the_percentage_gives_an_estimated_profit(db: ResultsDb) -> None:
    order = sent_gift(db, 1)
    upload(f"{order['order_ref']},1,1,1,300")

    gift_links.save_margins({"ridhi": "40", "cpc": ""}, ALICE)

    out = gift_results.results("all", 90, NOW)
    assert out["left_percent"] == {"ridhi": 40}
    assert out["creators"][0]["profit_cents"] == 12000 - 10745
    assert out["total"]["profit_cents"] == 12000 - 10745  # no Cotton Print Club gifts to wait for


@pytest.mark.parametrize("typed", ["101", "-1", "4.5", "x", True])
def test_a_percentage_is_a_whole_number_up_to_100(db: ResultsDb, typed: Any) -> None:
    with pytest.raises(InputError, match="0 to 100"):
        gift_links.save_margins({"ridhi": typed}, ALICE)


def test_a_gift_nobody_can_follow_is_not_tracked_but_still_costs(db: ResultsDb) -> None:
    sent_gift(db, 1)
    linked = sent_gift(db, 2)
    link(linked)

    lines, out = by_creator(), gift_results.results("all", 90, NOW)

    bare = lines["home.ridhi.1"]
    assert (bare["tracked"], bare["result_cents"]) == (False, None)
    assert lines["home.ridhi.2"]["result_cents"] == -10745
    assert (out["total"]["untracked"], out["total"]["untracked_cents"]) == (1, 10745)
    assert out["total"]["result_cents"] == -2 * 10745


def test_code_sales_that_cannot_be_read_give_no_result(
    db: ResultsDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    r = change_round(round_with_quilt(db), discount_code="LINEN15")
    date_stages(r, gift_sent="2026-12-10")
    sent_gift(db, 1, round_=r, day="2026-12-10")
    monkeypatch.setattr(collab_service, "_period_sales", lambda *a: ([], False))

    out = gift_results.results("all", 90, NOW)

    assert out["code_read"] is False
    assert (out["creators"][0]["code_cents"], out["creators"][0]["result_cents"]) == (None, None)
    assert out["total"]["left_out"] == 1


def test_a_gifted_round_without_any_cost_is_not_called_free(db: ResultsDb) -> None:
    date_stages(start_round(add_creator()), agreed="2026-12-01", gift_sent="2026-12-10")

    x = by_creator()["linen.home"]

    assert (x["worth_cents"], x["result_cents"]) == (None, None)


def test_a_second_gift_counts_with_its_rounds_code_dated_before_the_period(db: ResultsDb) -> None:
    r = change_round(round_with_quilt(db), discount_code="LINEN15")
    r = date_stages(r, gift_sent="2026-11-20")
    sent_gift(db, 1, round_=r, day="2026-11-20")
    sent_gift(db, 2, round_=r, day="2026-12-10")
    code_sale(db, "2026-11-25", 2, 80.0)

    x = by_creator(days=30)["linen.home"]

    assert (x["gifts"], x["tracked"], x["code_cents"]) == (1, True, 8000)
    assert x["result_cents"] == 8000 - 10745


def test_a_round_whose_gift_went_before_the_period_brings_no_free_sales(db: ResultsDb) -> None:
    r = change_round(round_with_quilt(db), discount_code="LINEN15")
    r = date_stages(r, gift_sent="2026-12-10")
    sent_gift(db, 1, round_=r, day="2026-11-10")
    code_sale(db, "2026-12-15", 2, 200.0)

    assert by_creator(days=30) == {}
    assert by_creator(days=90)["linen.home"]["result_cents"] == 20000 - 10745


def test_a_changed_typed_cost_is_asked_about_again(db: ResultsDb) -> None:
    r = change_round(round_with_quilt(db), gift_cost="50")
    sent_gift(db, 1, round_=r)
    gift_links.answer_typed_cost(r["id"], {"same": True}, ALICE)
    assert totals()["typed_cents"] == 0

    r = change_round(rdata_round(db, r), notes="Same cost, other words", gift_cost="50")
    assert panel(r)["ask_same_gift"] is False
    r = change_round(rdata_round(db, r), gift_cost="70")

    assert (panel(r)["ask_same_gift"], panel(r)["same_gift"]) == (True, None)


def test_a_typed_cost_can_change_before_the_new_column_exists(
    db: ResultsDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    r = change_round(round_with_quilt(db), gift_cost="50")

    def no_column(*a: Any) -> Any:
        raise SupabaseError("not_found", "no column")

    monkeypatch.setattr(rdata, "typed_cost", no_column)
    monkeypatch.setattr(rdata, "not_set_up", lambda e: True)

    assert change_round(r, gift_cost="70")["gift_cost_cents"] == 7000


def rdata_round(db: ResultsDb, r: dict[str, Any]) -> dict[str, Any]:
    return next(x for x in db.tables["ig_collab"] if x["id"] == r["id"])


def test_forgotten_creators_share_one_line(db: ResultsDb) -> None:
    for n in (1, 2):
        sent_gift(db, n)
    for r in db.tables["ig_collab"]:
        r["creator_id"] = None

    (x,) = gift_results.results("all", 90, NOW)["creators"]

    assert (x["handle"], x["label"], x["gifts"]) == (None, "Removed creator", 2)


# -------------------------------------------------------------------------------- the round's panel
def panel(r: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = collab_service.collab_page(r["id"], NOW)["gifts"]
    return out


def test_the_rounds_panel_shows_its_gift_with_its_link_and_sales(db: ResultsDb) -> None:
    r = round_with_quilt(db)
    order = sent_gift(db, 1, {"shipped_at": "2026-12-20T15:00:00+00:00"}, round_=r)
    before = panel(r)
    link(order)
    upload(f"{order['order_ref']},9,1,1,200")

    after = panel(r)

    assert before["gifts"][0]["link_missing"] is True
    assert (after["gifts"][0]["link"], after["gifts"][0]["link_missing"]) == (
        TAGGED.format(1),
        False,
    )
    assert after["gifts"][0]["amazon"]["sales_cents"] == 20000
    assert after["result"]["result_cents"] == 20000 - 10745


def test_the_rounds_panel_opens_without_the_new_tables(db: ResultsDb) -> None:
    r = round_with_quilt(db)
    db.missing = (rdata.LINK,)
    sent_gift(db, 1, round_=r)

    assert panel(r) == {"state": "no_table"}


def test_the_panel_has_no_gift_section_while_switched_off(
    db: ResultsDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_GIFT_RESULTS", "")

    assert collab_service.collab_page(round_with_quilt(db)["id"], NOW)["gifts"] is None


# ----------------------------------------------------------------- the question about a typed cost
def test_a_typed_cost_must_be_explained_before_the_gift_is_sent(
    db: ResultsDb,
    amazon: FakeAmazon,  # noqa: F811
) -> None:
    r = change_round(round_with_quilt(db), gift_cost="60")

    with pytest.raises(InputError, match="whether it is this same gift"):
        send(r)
    assert (db.orders(), amazon.creates) == ([], [])
    send(r, typed_cost_same=True)

    assert len(amazon.creates) == 1
    assert db.round(r["id"])["gift_cost_same"] is True
    assert gift_links.typed_cost_question(r["id"]) is None


def test_without_a_typed_cost_nothing_is_asked(
    db: ResultsDb,
    amazon: FakeAmazon,  # noqa: F811
) -> None:
    send(round_with_quilt(db))

    assert len(amazon.creates) == 1
    assert db.tables["ig_collab"][0].get("gift_cost_same") is None


# ------------------------------------------------------------------------------- Forget a creator
def test_forget_deletes_links_and_empties_names_but_keeps_the_figures(db: ResultsDb) -> None:
    order, other = sent_gift(db, 1), sent_gift(db, 2)
    link(order)
    link(other, 2)
    upload(
        f"{order['order_ref']},1,1,1,100",
        "Home.Ridhi.1 reel,1,1,1,5",
        "home.ridhi.12 reel,1,1,1,5",
        f"{other['order_ref']},1,1,1,7",
    )

    gift_send.before_forget([order["collab_id"]], "home.ridhi.1")

    assert list(rdata.links()) == [other["id"]]
    assert [r["name"] for r in db.sales()] == [
        None,
        None,
        "home.ridhi.12 reel",
        other["order_ref"],
    ]
    assert sum(r["sales_cents"] for r in db.sales()) == 11700


def test_forget_works_before_the_new_tables_exist(db: ResultsDb) -> None:
    order = sent_gift(db, 1)
    db.missing = (rdata.LINK, rdata.SALES)

    gift_send.before_forget([order["collab_id"]], "home.ridhi.1")


# ------------------------------------------------------------------------------------- the routes
MONEY = ("value_cents", "fee_cents", "worth_cents", "typed_cents", "amazon_cents", "code_cents")
MONEY = (*MONEY, "sales_cents", "result_cents", "profit_cents", "price_cents", "untracked_cents")
MONEY = (*MONEY, "net_cents", "gift_cost_cents", "cost_cents", "net")


def web(monkeypatch: pytest.MonkeyPatch, level: str = "full") -> TestClient:
    """The Instagram routes for a team member with this access to the section."""
    monkeypatch.setattr(api, "audit", lambda *a, **k: None)
    monkeypatch.setattr(api, "_now", lambda: NOW)
    access = {"role": "member", "levels": {"instagram": level}}
    app = FastAPI()

    @app.middleware("http")
    async def person(request: Request, call_next: Any) -> Any:
        who = {"id": 1, "email": "a@b", "name": "Asha", "role": "viewer", "access": access}
        request.state.user = who
        return await call_next(request)

    @app.exception_handler(HttpError)
    async def refused(request: Request, e: Exception) -> Any:
        assert isinstance(e, HttpError)
        return JSONResponse({"error": e.message, "code": e.code}, status_code=e.status)

    app.include_router(api.instagram)
    return TestClient(app)


def amounts(answer: Any) -> list[Any]:
    """Every amount of money anywhere in an answer."""
    if isinstance(answer, dict):
        own = [v for k, v in answer.items() if k in MONEY and v is not None]
        return own + [a for v in answer.values() for a in amounts(v)]
    return [a for v in answer for a in amounts(v)] if isinstance(answer, list) else []


@pytest.mark.parametrize("path", ["", "/results", "/reports"])
def test_only_full_access_gets_amounts(
    db: ResultsDb, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    order = sent_gift(db, 1)
    upload(f"{order['order_ref']},1,1,1,100")
    gift_links.save_margins({"ridhi": 40}, ALICE)
    url = f"/api/instagram/gift-orders{path}"

    full, view = web(monkeypatch).get(url).json(), web(monkeypatch, "view").get(url).json()

    assert amounts(full)
    assert amounts(view) == []
    assert view.get("left_percent") is None


def test_a_view_person_sees_no_new_amounts_on_the_round(
    db: ResultsDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    r = change_round(round_with_quilt(db), gift_cost="50", discount_code="LINEN15")
    r = date_stages(r, gift_sent="2026-12-10")
    sent_gift(db, 1, round_=r)
    code_sale(db, "2026-12-15", 2, 80.0)
    work = "/api/instagram/creator-work"
    paths = (f"/collabs/{r['id']}", "/collabs?group=gifted", f"/creators/{r['creator_id']}")

    for path in paths:
        full = web(monkeypatch).get(work + path).json()
        view = web(monkeypatch, "view").get(work + path).json()
        assert amounts(full), path
        assert amounts(view) == [], path


def test_the_upload_takes_the_file_itself(db: ResultsDb, monkeypatch: pytest.MonkeyPatch) -> None:
    text = f"{HEAD}\nSpring,1,1,1,5".encode()
    url = "/api/instagram/gift-orders/reports?brand=ridhi&first=2026-12-14&last=2026-12-20"

    assert web(monkeypatch).post(url, content=text).json()["names"] == 1
    too_big = web(monkeypatch).post(url, content=b"a" * (5 * 1024 * 1024 + 1))
    assert too_big.status_code == 413
    unannounced = web(monkeypatch).post(url, content=(b"a" * 1024 * 1024 for _ in range(6)))
    assert unannounced.status_code == 413


def test_missing_tables_name_the_file_to_run(
    db: ResultsDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    db.missing = (rdata.LINK, rdata.SALES, rdata.TOTAL, rdata.REPORT)

    out = web(monkeypatch).get("/api/instagram/gift-orders/results")

    assert out.status_code == 503
    assert "instagram_gift_results.sql" in out.json()["error"]


def test_switched_off_the_results_are_not_there(
    db: ResultsDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_GIFT_RESULTS", "")

    assert web(monkeypatch).get("/api/instagram/gift-orders/results").status_code == 404
