"""Instagram > Creators and Collaborations (modules/instagram/creator_service.py, collab_service.py,
creator_frame.py and creator_data.py) against an in-memory PostgREST: adding a creator and the same
click saved twice, decisions the gates allow, Do not work with, two people saving at once, gift
rounds and their stages, gift costs, discount-code results and a missing sales table, a reshare in
the calendar, Forget, Today's Creators group, the Lists save and the switch. No network."""

from __future__ import annotations

import fnmatch
import json
import threading
import time
import uuid
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from tests.unit.instagram.test_service import ALICE, BEN, CFG, CPC, NOW, RIDHI, WORKSPACE, FakeDb

from flowmerce.modules.instagram import (
    api,
    checks,
    collab_service,
    creator_frame,
    creator_service,
    data,
    service,
)
from flowmerce.modules.instagram import creator_data as cdata
from flowmerce.modules.instagram.config import set_instagram_client
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError

SALES = cdata.SALES
NO_DATE_FILTERS = ("lt", "lte", "gte", "gt")


class CreatorDb(FakeDb):
    """Part 1's fake, also knowing part 2: the creator and round columns with the SQL's defaults, a
    handle used twice refused (409), neq./ilike. and or=(...) filters, booleans as PostgREST writes
    them, a round carrying its creator, history lines with ids, and DELETE."""

    FILTERED = (
        *FakeDb.FILTERED,
        "workspace_id",
        "handle",
        "archived",
        "decision",
        "do_not_work",
        "brands",
        "store_id",
        "stage",
        "creator_id",
        "recheck_on",
        "gift_sent_on",
        "entity",
        "entity_id",
        "change",
        "discount_code",
        "day",
    )
    MADE: dict[str, tuple[str, dict[str, Any]]] = {
        "ig_creator": (
            cdata.CREATOR_COLUMNS,
            {
                "brands": "both",
                "niche_tags": [],
                "follows_us": False,
                "is_customer": False,
                "gates": {},
                "ratings": {},
                "red_flag_ticks": [],
                "decision": "found",
                "do_not_work": False,
                "numbers_source": "typed",
                "archived": False,
                "version": 1,
            },
        ),
        "ig_collab": (
            cdata.COLLAB_COLUMNS,
            {
                "round": 1,
                "stage": "shortlisted",
                "stages": {},
                "products": [],
                "disclosure_ok": False,
                "partnership_label_ok": False,
                "ad_code_received": False,
                "archived": False,
                "version": 1,
            },
        ),
    }

    def __init__(self) -> None:
        super().__init__()
        self.next_line = 1
        self.params: list[tuple[str, str]] = []
        self.gift_count_lost = False  # the database leaves out the count of gifted rounds

    def __call__(self, request: httpx.Request) -> httpx.Response:
        table = request.url.path.rsplit("/", 1)[-1]
        params = list(request.url.params.multi_items())
        self.params = params
        if table in self.missing:
            return super().__call__(request)
        if request.method == "DELETE":
            rows = self.tables.setdefault(table, [])
            gone = [r for r in rows if self._matches(r, params)]
            self.tables[table] = [r for r in rows if r not in gone]
            self.calls.append(("DELETE", table))
            return httpx.Response(200, json=gone)
        if request.method == "POST" and table in self.MADE:
            body = json.loads(request.content)
            answers = [
                self._insert_made(table, b) for b in (body if isinstance(body, list) else [body])
            ]
            return next((a for a in answers if a.status_code != 201), answers[-1])
        if request.method == "POST" and table == "ig_history":
            line = json.loads(request.content)
            self.tables.setdefault(table, []).append(
                {"id": self.next_line, "at": f"2026-12-17T04:30:{self.next_line:02d}", **line}
            )
            self.next_line += 1
            return httpx.Response(201)
        return super().__call__(request)

    def _insert_made(self, table: str, body: dict[str, Any]) -> httpx.Response:
        rows = self.tables.setdefault(table, [])
        if any(r["id"] == body["id"] for r in rows):
            return httpx.Response(409, json={"code": "23505", "message": "duplicate"})
        if table == "ig_creator" and any(r["handle"] == body.get("handle") for r in rows):
            return httpx.Response(409, json={"code": "23505", "message": "duplicate handle"})
        columns, defaults = self.MADE[table]
        blank = dict.fromkeys(columns.split(","))
        rows.append({**blank, **defaults, "updated_at": "2026-12-17T04:30:00", **body})
        self.calls.append(("POST", table))
        return httpx.Response(201)

    def _matches(self, row: dict[str, Any], params: list[tuple[str, str]]) -> bool:
        for key, value in params:
            if key == "or":
                parts = [p.split(".", 1) for p in value.strip("()").split(",")]
                if not any(self._holds(row, k, v) for k, v in parts):
                    return False
            elif key.split("->>")[0] in self.FILTERED and not self._holds(row, key, value):
                return False
        return True

    def _holds(self, row: dict[str, Any], key: str, value: str) -> bool:
        op, _, wanted = value.partition(".")
        column, _, inner = key.partition("->>")
        have = (row.get(column) or {}).get(inner) if inner else row.get(key)
        text = str(have).lower() if isinstance(have, bool) else str(have)
        if op == "neq":
            return text != wanted
        if op == "ilike":
            return fnmatch.fnmatchcase(str(have or "").lower(), wanted.lower())
        if have is None and op in NO_DATE_FILTERS:
            return False
        return op not in self.OPS or bool(self.OPS[op](text, wanted))

    def _page(self, rows: list[dict[str, Any]], params: Any, request: httpx.Request) -> Any:
        """As the real database: at most 1,000 rows an answer, whatever Range asks."""
        return super()._page(rows, params, request)[:1000]

    def _shaped(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        counted = cdata.GIFTED_ROUNDS in self.select and not self.gift_count_lost
        if table == "ig_creator" and counted:
            return {**row, "gifted": [{"count": self._gifted_count(row["id"])}]}
        if table != "ig_collab":
            return super()._shaped(table, row)
        found = [c for c in self.tables.get("ig_creator", []) if c["id"] == row.get("creator_id")]
        shown = cdata.CREATOR_ON_COLLAB.split("(", 1)[1].rstrip(")").split(",")
        creator = {k: found[0][k] for k in shown} if found else None
        return {**row, "creator": creator}

    def _gifted_count(self, creator_id: str) -> int:
        """As PostgREST counts an embed: the creator's rounds, only those with a Gift sent date when
        the read asks for that (gifted.gift_sent_on=not.is.null)."""
        rounds = [r for r in self.tables.get("ig_collab", []) if r["creator_id"] == creator_id]
        if ("gifted.gift_sent_on", "not.is.null") in self.params:
            rounds = [r for r in rounds if r.get("gift_sent_on")]
        return len(rounds)

    def creator(self, creator_id: str) -> dict[str, Any] | None:
        return next((c for c in self.tables.get("ig_creator", []) if c["id"] == creator_id), None)

    def round(self, collab_id: str) -> dict[str, Any]:
        return next(r for r in self.tables["ig_collab"] if r["id"] == collab_id)

    def lines(self, entity_id: str) -> list[dict[str, Any]]:
        return [h for h in self.tables.get("ig_history", []) if h["entity_id"] == entity_id]


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> Iterator[CreatorDb]:
    monkeypatch.setattr(checks, "confirmed_for", lambda brand: frozenset())
    monkeypatch.setattr(creator_frame, "confirmed_for", lambda brand: frozenset())
    fake = CreatorDb()
    set_instagram_client(SupabaseClient(CFG, transport=httpx.MockTransport(fake)))
    data.forget_stores()
    yield fake
    set_instagram_client(None)
    data.forget_stores()


def new_id() -> str:
    return str(uuid.uuid4())


def add_creator(**changes: Any) -> dict[str, Any]:
    """A creator the team found, as the page sends it."""
    body = {"id": new_id(), "handle": "@Linen.Home", "brands": "both", **changes}
    return creator_service.create_creator(body, ALICE, NOW)["creator"]


def change_creator(c: dict[str, Any], by: str = ALICE, **changes: Any) -> dict[str, Any]:
    body = {"version": c["version"], **changes}
    return creator_service.update_creator(c["id"], body, by, NOW)["creator"]


def start_round(c: dict[str, Any], brand: str = "ridhi", **changes: Any) -> dict[str, Any]:
    body = {"id": new_id(), "creator_id": c["id"], "brand": brand, **changes}
    return collab_service.create_collab(body, ALICE, NOW)["collab"]


def date_stages(r: dict[str, Any], **stages: Any) -> dict[str, Any]:
    """Date stages ("2026-12-01"), skip them (True) or clear them (None)."""
    marks = {
        s: None if v is None else {"skipped": True} if v is True else {"on": v}
        for s, v in stages.items()
    }
    return change_round(r, stages=marks)


def change_round(r: dict[str, Any], **changes: Any) -> dict[str, Any]:
    body = {"version": r["version"], **changes}
    return collab_service.update_collab(r["id"], body, ALICE, NOW)["collab"]


def gifted_round(code: str = "LINEN15", sent: str = "2026-12-01") -> dict[str, Any]:
    """A Ridhi round whose gift was sent on `sent`, with the creator's code."""
    r = start_round(add_creator())
    r = change_round(r, discount_code=code)
    return date_stages(r, agreed="2026-11-28", gift_sent=sent)


def code_sale(db: CreatorDb, day: str, orders: int, net: float, **changes: Any) -> None:
    sale = {
        "store_id": RIDHI["id"],
        "day": day,
        "discount_code": "LINEN15",
        "orders": orders,
        "net_sales": net,
        "currency": "USD",
        **changes,
    }
    db.tables.setdefault(SALES, []).append(sale)


# ------------------------------------------------------------------------------- adding a creator
def test_a_handle_is_stored_without_at_and_in_small_letters(db: CreatorDb) -> None:
    c = add_creator()

    assert c["handle"] == "linen.home"
    assert c["decision"] == "found"
    assert [h["change"] for h in db.lines(c["id"])] == [{"created": True}]


def test_the_same_click_saved_twice_makes_one_creator(db: CreatorDb) -> None:
    body = {"id": new_id(), "handle": "linen.home"}
    creator_service.create_creator(body, ALICE, NOW)

    creator_service.create_creator(body, ALICE, NOW)

    assert len(db.tables["ig_creator"]) == 1
    assert len(db.lines(body["id"])) == 1


def test_a_handle_already_on_the_list_is_refused_naming_it(db: CreatorDb) -> None:
    add_creator()

    with pytest.raises(service.InputError, match="@linen.home is already on the list"):
        add_creator(handle="LINEN.HOME")


def test_a_creator_marked_do_not_work_with_is_refused_with_the_reason(db: CreatorDb) -> None:
    c = add_creator()
    change_creator(c, do_not_work=True, do_not_work_reason="Asked for a fee")

    with pytest.raises(service.InputError, match=r"Do not work with \(Asked for a fee\)"):
        add_creator(handle="linen.home")


def test_a_contact_email_must_look_like_one(db: CreatorDb) -> None:
    with pytest.raises(service.InputError, match="does not look like an email"):
        add_creator(contact_email="linen.home at mail")


# ------------------------------------------------------------------------- judging a creator
def test_numbers_typed_today_give_the_rates_and_the_date_read(db: CreatorDb) -> None:
    c = change_creator(
        add_creator(),
        followers="20,000",
        median_likes=380,
        median_comments=20,
        median_reel_views=300,
    )

    assert c["numbers_read_at"] == "2026-12-17"
    assert c["engagement"] == pytest.approx(0.02)
    assert [w["key"] for w in c["warnings"]] == ["low_views"]


def test_ratings_give_the_score_by_the_teams_weights(db: CreatorDb) -> None:
    c = change_creator(add_creator(), ratings={"look_fit": 5, "audience_fit": 5})

    assert c["score"] == 45


def test_proceed_with_a_gate_not_known_is_refused(db: CreatorDb) -> None:
    gates = {"public_account": "pass", "us_audience": "unknown"}

    with pytest.raises(service.InputError, match="conditional at most"):
        change_creator(add_creator(), gates=gates, decision="proceed")


def test_a_failed_gate_allows_only_drop(db: CreatorDb) -> None:
    gates = {"public_account": "pass", "us_audience": "fail"}

    with pytest.raises(service.InputError, match="can only be dropped"):
        change_creator(add_creator(), gates=gates, decision="conditional")


def test_proceed_sets_a_re_check_ninety_days_on(db: CreatorDb) -> None:
    gates = dict.fromkeys(
        ("public_account", "us_audience", "no_fake_growth", "recent_post"), "pass"
    )

    c = change_creator(add_creator(), gates=gates, decision="proceed")

    assert c["decision"] == "proceed"
    assert c["recheck_on"] == "2027-03-17"


def test_do_not_work_with_keeps_only_the_handle_the_flag_and_the_reason(db: CreatorDb) -> None:
    c = change_creator(
        add_creator(),
        display_name="Linen Home",
        contact_email="hello@linen.example",
        notes="Lovely table styling",
        followers=12000,
    )

    c = change_creator(c, do_not_work=True, do_not_work_reason="Bought followers")

    stored = db.creator(c["id"])
    assert stored is not None
    assert (stored["handle"], stored["do_not_work"], stored["do_not_work_reason"]) == (
        "linen.home",
        True,
        "Bought followers",
    )
    assert stored["display_name"] is stored["contact_email"] is stored["notes"] is None
    assert stored["followers"] is None


def test_do_not_work_with_needs_a_reason(db: CreatorDb) -> None:
    with pytest.raises(service.InputError, match="Say why"):
        change_creator(add_creator(), do_not_work=True)


def test_the_history_says_the_email_changed_but_never_shows_it(db: CreatorDb) -> None:
    c = change_creator(add_creator(), contact_email="hello@linen.example")

    assert "hello@linen.example" not in json.dumps(db.lines(c["id"]))
    assert db.lines(c["id"])[-1]["change"]["contact_email"] == "changed"


def test_a_save_from_an_older_copy_is_refused_naming_who_saved(db: CreatorDb) -> None:
    c = add_creator()
    change_creator(c, by=BEN, notes="Ben's note")

    with pytest.raises(SupabaseError, match="@?linen.home was changed by ben@example.com"):
        change_creator(c, notes="Alice's note")
    stored = db.creator(c["id"])
    assert stored is not None and stored["notes"] == "Ben's note"


def test_the_list_finds_a_creator_by_part_of_the_handle(db: CreatorDb) -> None:
    add_creator()
    add_creator(handle="cotton.table")

    found = creator_service.creators_page("all", "@LINEN", "", False, 0, NOW)["creators"]

    assert [c["handle"] for c in found] == ["linen.home"]


def test_the_brand_list_shows_that_brands_and_both_brands_creators(db: CreatorDb) -> None:
    add_creator(handle="both.brands")
    add_creator(handle="ridhi.only", brands="ridhi")
    add_creator(handle="cpc.only", brands="cpc")

    found = creator_service.creators_page("ridhi", "", "", False, 0, NOW)["creators"]

    assert sorted(c["handle"] for c in found) == ["both.brands", "ridhi.only"]


# ------------------------- the new look's creator ring (docs/plans/instagram-look.md, 21 Dec 2026)
def turn_on_new_look(monkeypatch: pytest.MonkeyPatch) -> None:
    """INSTAGRAM_NEW_LOOK on (it counts only with INSTAGRAM_CALENDAR on); conftest.py starts every
    test with it off."""
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_NEW_LOOK", "on")


def listed(handle: str) -> dict[str, Any]:
    found = creator_service.creators_page("all", "", "", False, 0, NOW)["creators"]
    return next(c for c in found if c["handle"] == handle)


def test_with_the_new_look_the_list_counts_each_creators_gifted_rounds(
    db: CreatorDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on_new_look(monkeypatch)
    gifted_round()  # linen.home: one gift sent
    start_round(add_creator(handle="cotton.table"))  # shortlisted only

    assert listed("linen.home")["gifted_rounds"] == 1
    assert listed("cotton.table")["gifted_rounds"] == 0, "a round still at Shortlisted is no gift"
    assert "gifted" not in listed("linen.home"), "the raw count stays on the server"


def test_every_round_with_a_gift_sent_counts_but_not_another_creators(
    db: CreatorDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on_new_look(monkeypatch)
    first = gifted_round()
    again = start_round(db.creator(first["creator_id"]) or {}, brand="cpc")
    date_stages(again, agreed="2026-12-02", gift_sent="2026-12-04")
    other = start_round(add_creator(handle="cotton.table"))
    date_stages(other, agreed="2026-12-02", gift_sent="2026-12-05")

    assert listed("linen.home")["gifted_rounds"] == 2
    assert listed("cotton.table")["gifted_rounds"] == 1


def test_without_the_new_look_the_list_does_not_read_the_count(db: CreatorDb) -> None:
    gifted_round()

    row = listed("linen.home")

    assert cdata.GIFTED_ROUNDS not in db.select
    assert ("gifted.gift_sent_on", "not.is.null") not in db.params
    assert "gifted_rounds" not in row


def test_a_count_that_did_not_come_back_gives_a_plain_ring_and_a_log_line(
    db: CreatorDb, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    turn_on_new_look(monkeypatch)
    c = add_creator()
    db.gift_count_lost = True

    assert listed("linen.home")["gifted_rounds"] is None
    assert f"creator {c['id']}: the count of gifted rounds did not come back" in caplog.text


# ------------------------------------------------------------------------------- gift rounds
def test_a_new_round_is_shortlisted_today_and_numbered_per_brand(db: CreatorDb) -> None:
    c = add_creator()
    first = start_round(c)
    second = start_round(c)
    other = start_round(c, brand="cpc")

    assert first["stage"] == "shortlisted"
    assert first["stages"] == {"shortlisted": {"on": "2026-12-17"}}
    assert [first["round"], second["round"], other["round"]] == [1, 2, 1]
    assert first["handle"] == "linen.home"


def test_the_same_start_saved_twice_makes_one_round(db: CreatorDb) -> None:
    c = add_creator()
    body = {"id": new_id(), "creator_id": c["id"], "brand": "ridhi"}
    collab_service.create_collab(body, ALICE, NOW)

    collab_service.create_collab(body, ALICE, NOW)

    assert len(db.tables["ig_collab"]) == 1


def test_a_creator_for_the_other_brand_only_cannot_get_a_round(db: CreatorDb) -> None:
    c = add_creator(brands="cpc")

    with pytest.raises(service.InputError, match="other brand only"):
        start_round(c, brand="ridhi")


def test_a_do_not_work_with_creator_gets_no_round(db: CreatorDb) -> None:
    c = change_creator(add_creator(), do_not_work=True, do_not_work_reason="No reply twice")

    with pytest.raises(service.InputError, match="Do not work with"):
        start_round(c)


def test_dating_stages_moves_the_round_and_records_gift_sent(db: CreatorDb) -> None:
    r = date_stages(start_round(add_creator()), contacted="2026-12-01", gift_sent="2026-12-08")

    assert r["stage"] == "gift_sent"
    assert db.round(r["id"])["gift_sent_on"] == "2026-12-08"
    assert r["content_due"] == "2027-01-05"
    assert [n["kind"] for n in r["next"]] == ["arrival_checked", "content_due"]


def test_a_skipped_stage_is_kept_and_a_cleared_one_removed(db: CreatorDb) -> None:
    r = date_stages(start_round(add_creator()), warming_up=True, contacted="2026-12-01")
    r = date_stages(r, contacted=None)

    assert r["stages"] == {"shortlisted": {"on": "2026-12-17"}, "warming_up": {"skipped": True}}
    assert r["stage"] == "shortlisted"


def test_clearing_gift_sent_clears_its_date(db: CreatorDb) -> None:
    r = date_stages(start_round(add_creator()), gift_sent="2026-12-08")
    date_stages(r, gift_sent=None)

    assert db.round(r["id"])["gift_sent_on"] is None


def test_a_gift_cost_is_stored_in_cents_rounded_once(db: CreatorDb) -> None:
    r = change_round(start_round(add_creator()), gift_cost="1,024.505")

    assert db.round(r["id"])["gift_cost_cents"] == 102451


@pytest.mark.parametrize("typed", ["twenty", "-1", "100000.01", "NaN", "Infinity", "1e400", "sNaN"])
def test_a_gift_cost_that_is_not_an_amount_is_refused(db: CreatorDb, typed: str) -> None:
    with pytest.raises(service.InputError, match="cost"):
        change_round(start_round(add_creator()), gift_cost=typed)


def test_a_discount_code_must_be_letters_digits_or_dashes(db: CreatorDb) -> None:
    with pytest.raises(service.InputError, match="discount code"):
        change_round(start_round(add_creator()), discount_code="LINEN 15%")


def test_a_round_save_from_an_older_copy_is_refused(db: CreatorDb) -> None:
    r = start_round(add_creator())
    change_round(r, notes="first")

    with pytest.raises(SupabaseError, match="@linen.home was changed"):
        change_round(r, notes="second")


# ---------------------------------------------------------------------------- code results
def test_a_round_shows_its_codes_orders_inside_its_window(db: CreatorDb) -> None:
    r = gifted_round()
    code_sale(db, "2026-11-30", 9, 900.0)  # before the gift: not counted
    code_sale(db, "2026-12-05", 2, 81.505)
    code_sale(db, "2026-12-09", 1, 40.0, discount_code="linen15")

    got = collab_service.collab_page(r["id"], NOW)["collab"]["code"]

    assert got["available"] is True
    assert (got["orders"], got["net_cents"], got["currency"]) == (3, 12151, "USD")
    assert got["window"] == ["2026-12-01", "2027-01-29"]


def test_another_stores_sales_of_the_same_code_do_not_count(db: CreatorDb) -> None:
    r = gifted_round()
    code_sale(db, "2026-12-05", 4, 100.0, store_id=CPC["id"])

    assert collab_service.collab_page(r["id"], NOW)["collab"]["code"]["orders"] == 0


def test_sales_that_cannot_be_read_show_not_available_and_the_round_still_opens(
    db: CreatorDb,
) -> None:
    r = gifted_round()
    db.missing = (SALES,)

    page = collab_service.collab_page(r["id"], NOW)

    assert page["collab"]["code"] == {"available": False}
    assert page["collab"]["stage"] == "gift_sent"


def test_a_round_without_a_code_has_no_code_results(db: CreatorDb) -> None:
    r = date_stages(start_round(add_creator()), gift_sent="2026-12-01")

    assert collab_service.collab_page(r["id"], NOW)["collab"]["code"] is None


def test_the_period_results_count_gifts_posts_orders_and_costs_per_brand(db: CreatorDb) -> None:
    r = gifted_round()
    r = change_round(r, gift_cost="24.50")
    date_stages(r, posted="2026-12-10")
    start_round(add_creator(handle="no.gift.yet"))
    code_sale(db, "2026-12-05", 2, 80.0)

    results = collab_service.collabs_page("all", "", 30, 0, NOW)["results"]

    assert results["brands"]["ridhi"] == {
        "gifts": 1,
        "posts": 1,
        "code_orders": 2,
        "net": {"USD": 8000},
        "cost_cents": 2450,
        "costed_posts": 1,
        "costed_rounds": 1,
    }
    assert results["brands"]["cpc"]["gifts"] == 0
    assert results["creators"][0]["handle"] == "linen.home"


def test_the_results_rank_creators_by_code_orders_then_posts_then_engagement(
    db: CreatorDb,
) -> None:
    lively = add_creator(
        handle="lively.home", followers=10_000, median_likes=400, median_comments=100
    )
    quiet = add_creator(handle="quiet.home", followers=10_000, median_likes=90, median_comments=10)
    unknown = add_creator(handle="no.numbers")
    for c in (quiet, unknown, lively):
        date_stages(start_round(c), gift_sent="2026-12-01")
    seller = gifted_round(sent="2026-12-02")
    code_sale(db, "2026-12-05", 1, 40.0)

    lines = collab_service.collabs_page("all", "", 30, 0, NOW)["results"]["creators"]

    assert [x["handle"] for x in lines] == ["linen.home", "lively.home", "quiet.home", "no.numbers"]
    assert [x["engagement"] for x in lines[1:]] == [0.05, 0.01, None]
    assert seller["handle"] == "linen.home"


def test_a_creator_who_posted_ranks_above_a_livelier_one_who_did_not(db: CreatorDb) -> None:
    lively = add_creator(
        handle="lively.home", followers=10_000, median_likes=900, median_comments=100
    )
    quiet = add_creator(handle="quiet.home", followers=10_000, median_likes=90, median_comments=10)
    date_stages(start_round(lively), gift_sent="2026-12-01")
    date_stages(start_round(quiet), gift_sent="2026-12-01", posted="2026-12-10")

    lines = collab_service.collabs_page("all", "", 30, 0, NOW)["results"]["creators"]

    assert [x["handle"] for x in lines] == ["quiet.home", "lively.home"]


def test_collaborations_reads_its_settings_lists_rounds_and_results_side_by_side(
    db: CreatorDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    gifted_round(sent="2026-12-01")
    in_flight, most = [0], [0]
    lock = threading.Lock()
    answer = CreatorDb.__call__

    def slow(self: CreatorDb, request: httpx.Request) -> httpx.Response:
        """Each read takes 0.1 s, as from the office; counts the reads waiting at once."""
        with lock:
            in_flight[0] += 1
            most[0] = max(most[0], in_flight[0])
        time.sleep(0.1)
        with lock:
            in_flight[0] -= 1
        return answer(self, request)

    monkeypatch.setattr(CreatorDb, "__call__", slow)

    results = collab_service.collabs_page("all", "", 30, 0, NOW)["results"]

    assert most[0] == 4  # settings, lists, the page of rounds and the period's rounds
    assert results["brands"]["ridhi"]["code_orders"] == 0


def test_one_stores_unreadable_code_sales_leave_the_others_counted(
    db: CreatorDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    gifted_round(sent="2026-12-01")
    cpc = start_round(add_creator(handle="cpc.home"), brand="cpc")
    date_stages(
        change_round(cpc, discount_code="CPC15"), agreed="2026-11-28", gift_sent="2026-12-01"
    )
    code_sale(db, "2026-12-03", 1, 40.0)
    code_sale(db, "2026-12-05", 2, 41.5)
    read = cdata.code_sales

    def cpc_down(store_id: str, *args: Any) -> list[dict[str, Any]]:
        if store_id == CPC["id"]:
            raise SupabaseError("unavailable", "timed out")
        return read(store_id, *args)

    monkeypatch.setattr(cdata, "code_sales", cpc_down)

    results = collab_service.collabs_page("all", "", 30, 0, NOW)["results"]

    assert results["sales_available"] is False
    assert results["brands"]["ridhi"]["code_orders"] == 3
    assert results["brands"]["ridhi"]["net"] == {"USD": 8150}


def test_the_results_read_more_than_one_page_of_rounds(db: CreatorDb) -> None:
    c = add_creator()
    db.tables["ig_collab"] = [
        {
            "id": f"r{i}",
            "creator_id": c["id"],
            "store_id": RIDHI["id"],
            "round": 1,
            "stage": "closed",
            "stages": {"gift_sent": {"on": "2026-12-01"}},
            "gift_sent_on": "2026-12-01",
            "discount_code": None,
            "gift_cost_cents": None,
            "kept_code_orders": None,
            "archived": False,
            "updated_at": "2026-12-17T04:30:00",
        }
        for i in range(1200)
    ]

    results = collab_service.collabs_page("all", "", 30, 0, NOW)["results"]

    assert results["brands"]["ridhi"]["gifts"] == 1200


def test_the_import_helpers_find_known_handles_and_rounds_and_add_many(db: CreatorDb) -> None:
    c = add_creator()
    r = start_round(c)
    new = {"id": new_id(), "workspace_id": WORKSPACE, "handle": "new.one", "brands": "ridhi"}

    cdata.add_creators([new])
    known, counts = cdata.known_collabs([r["id"], new_id()], [c["id"]])

    assert cdata.creator_ids_by_handle(WORKSPACE, ["linen.home", "new.one", "nobody"]) == {
        "linen.home": c["id"],
        "new.one": new["id"],
    }
    assert known == {r["id"]}
    assert counts == {(c["id"], RIDHI["id"]): 1}


def test_the_import_helpers_find_stored_and_forgotten_creators(db: CreatorDb) -> None:
    kept, gone = add_creator(), new_id()
    data.add_history(WORKSPACE, "creator", gone, {"forgotten": True}, ALICE)
    data.add_history(WORKSPACE, "creator", kept["id"], {"decision": "drop"}, ALICE)

    assert cdata.stored_creator_ids([kept["id"], gone]) == {kept["id"]}
    assert cdata.forgotten_creator_ids([kept["id"], gone]) == {gone}
    assert cdata.forgotten_count(WORKSPACE) == 1


def test_a_forgotten_creator_is_found_behind_many_other_history_lines(db: CreatorDb) -> None:
    kept, gone = add_creator(), new_id()
    for i in range(1100):
        data.add_history(WORKSPACE, "creator", kept["id"], {"notes": f"edit {i}"}, ALICE)
    data.add_history(WORKSPACE, "creator", gone, {"forgotten": True}, ALICE)

    assert cdata.forgotten_creator_ids([kept["id"], gone]) == {gone}


def test_a_gift_sent_today_is_counted(db: CreatorDb) -> None:
    gifted_round(sent="2026-12-17")  # NOW is 17 Dec in the team's time zone

    results = collab_service.collabs_page("all", "", 30, 0, NOW)["results"]

    assert results["brands"]["ridhi"]["gifts"] == 1


def test_a_gift_sent_before_the_period_is_not_counted(db: CreatorDb) -> None:
    gifted_round(sent="2026-11-17")  # 31 days before 17 Dec

    results = collab_service.collabs_page("all", "", 30, 0, NOW)["results"]

    assert results["first"] == "2026-11-18"
    assert results["brands"]["ridhi"]["gifts"] == 0


def test_the_round_list_shows_one_stage_group(db: CreatorDb) -> None:
    gifted_round()
    start_round(add_creator(handle="just.found"))

    page = collab_service.collabs_page("all", "gifted", 90, 0, NOW)

    assert [r["handle"] for r in page["collabs"]] == ["linen.home"]


# ------------------------------------------------------------------------------------ reshare
def test_a_reshare_puts_a_community_post_in_the_calendar(db: CreatorDb) -> None:
    r = date_stages(gifted_round(), posted="2026-12-10")
    post_id = new_id()
    body = {"post_id": post_id, "publish_day": "2027-01-14", "publish_time": "10:00"}

    r = collab_service.plan_reshare(r["id"], {**body, "version": r["version"]}, ALICE, NOW)[
        "collab"
    ]

    post = db.post_row(post_id)
    assert r["reshare_post_id"] == post_id
    assert post["purpose"] == "community"
    assert post["title"] == "Reshare @linen.home's Reel"
    assert len(db.steps(post_id)) == 6


def test_a_reshare_pressed_twice_makes_one_post(db: CreatorDb) -> None:
    r = gifted_round()
    body = {"post_id": new_id(), "publish_day": "2027-01-14", "publish_time": "10:00"}
    body["version"] = r["version"]
    collab_service.plan_reshare(r["id"], body, ALICE, NOW)

    collab_service.plan_reshare(r["id"], {**body, "version": r["version"] + 1}, ALICE, NOW)

    assert len(db.tables["ig_post"]) == 1


# ------------------------------------------------------------------------------------- forget
def forgettable(db: CreatorDb) -> tuple[dict[str, Any], dict[str, Any], str]:
    """A creator with an email, a gifted round with a code, sales and a planned reshare."""
    r = gifted_round()
    c = db.creator(r["creator_id"])
    assert c is not None
    change_creator(c, contact_email="hello@linen.example")
    r = change_round(
        r,
        notes="Loved the indigo",
        posted_url="https://www.instagram.com/p/AbC123/",
        content_file_url="https://www.dropbox.com/s/linen-home/reel.mp4",
    )
    code_sale(db, "2026-12-05", 2, 81.5)
    post_id = new_id()
    body = {"post_id": post_id, "publish_day": "2027-01-14", "publish_time": "10:00"}
    body["version"] = r["version"]
    r = collab_service.plan_reshare(r["id"], body, ALICE, NOW)["collab"]
    return c, r, post_id


def test_forget_needs_the_handle_typed(db: CreatorDb) -> None:
    c, _, _ = forgettable(db)

    with pytest.raises(service.InputError, match="Type the handle @linen.home"):
        creator_service.forget_creator(c["id"], {"handle": "linen"}, ALICE, NOW)
    assert db.creator(c["id"]) is not None


def test_forget_deletes_the_creator_and_their_history(db: CreatorDb) -> None:
    c, r, _ = forgettable(db)

    creator_service.forget_creator(c["id"], {"handle": "@Linen.Home"}, ALICE, NOW)

    assert db.creator(c["id"]) is None
    assert [h["change"] for h in db.lines(c["id"])] == [{"forgotten": True}]
    assert db.lines(r["id"]) == []
    assert "linen" not in json.dumps(db.tables["ig_history"]).lower()


def test_forget_keeps_the_round_for_results_without_the_creator(db: CreatorDb) -> None:
    c, r, _ = forgettable(db)

    creator_service.forget_creator(c["id"], {"handle": "linen.home"}, ALICE, NOW)

    kept = db.round(r["id"])
    gone = ("creator_id", "notes", "posted_url", "content_file_url", "discount_code", "channel")
    assert all(kept[f] is None for f in gone)
    assert (kept["kept_code_orders"], kept["kept_code_net_cents"]) == (2, 8150)
    assert kept["gift_sent_on"] == "2026-12-01"


def test_forget_renames_the_reshare_post_and_its_history(db: CreatorDb) -> None:
    c, _, post_id = forgettable(db)

    creator_service.forget_creator(c["id"], {"handle": "linen.home"}, ALICE, NOW)

    assert db.post_row(post_id)["title"] == creator_service.RESHARE_REMOVED
    assert "linen" not in json.dumps(db.lines(post_id)).lower()


def test_after_forget_the_results_still_count_the_round_as_removed_creator(
    db: CreatorDb,
) -> None:
    c, _, _ = forgettable(db)
    creator_service.forget_creator(c["id"], {"handle": "linen.home"}, ALICE, NOW)
    db.tables[SALES] = []  # the kept results are used, not the sales

    results = collab_service.collabs_page("all", "", 30, 0, NOW)["results"]

    assert results["creators"] == [
        {
            "creator_id": None,
            "handle": None,
            "label": "Removed creator",
            "rounds": 1,
            "posts": 1,  # the link to their post dates Posted (owner, 24 Dec 2026)
            "code_orders": 2,
            "net": {"USD": 8150},
            "rights_given": 0,
            "engagement": None,
        }
    ]


def test_forget_with_the_sales_table_missing_still_forgets(db: CreatorDb) -> None:
    c, r, _ = forgettable(db)
    db.missing = (SALES,)

    creator_service.forget_creator(c["id"], {"handle": "linen.home"}, ALICE, NOW)

    assert db.creator(c["id"]) is None
    assert db.round(r["id"])["kept_code_orders"] is None


# --------------------------------------------------------------------------------------- Today
def test_today_shows_the_creators_group_when_switched_on(
    db: CreatorDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "on")
    date_stages(start_round(add_creator()), contacted="2026-12-14")  # follow-up Fri 18 Dec
    change_creator(add_creator(handle="due.again"), recheck_on="2026-12-17")

    groups = service.today_page("all", "", NOW)["creators"]

    assert [(x["handle"], x["kind"]) for x in groups["today"]] == [("due.again", "recheck")]
    assert [(x["handle"], x["kind"], x["due_on"]) for x in groups["week"]] == [
        ("linen.home", "follow_up_1", "2026-12-18")
    ]


def test_today_leaves_creators_out_while_switched_off(
    db: CreatorDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "")

    assert service.today_page("all", "", NOW)["creators"] is None


def test_today_still_opens_while_the_creator_tables_are_missing(
    db: CreatorDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "on")
    db.missing = ("ig_collab", "ig_creator")

    page = service.today_page("all", "", NOW)

    assert page["creators"] is None
    assert "groups" in page


def test_today_reads_the_settings_once(db: CreatorDb, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "on")

    service.today_page("all", "", NOW)

    assert db.calls.count(("GET", "ig_setting")) == 1


# --------------------------------------------------------------------------------------- Lists
def test_weights_that_do_not_add_up_to_one_hundred_are_refused(db: CreatorDb) -> None:
    weights = {**creator_frame.page_frame(service._stores("all"), NOW)["weights"], "reels": 14}

    with pytest.raises(service.InputError, match="add up to 99"):
        creator_frame.save_lists({"weights": weights, "creator_lists_version": 0}, ALICE, NOW)


def test_saved_weights_re_score_every_creator(db: CreatorDb) -> None:
    c = change_creator(add_creator(), ratings={"look_fit": 5})
    weights = {**creator_frame.page_frame(service._stores("all"), NOW)["weights"]}
    weights |= {"look_fit": 40, "content": 0, "disclosure": 0}

    creator_frame.save_lists({"weights": weights, "creator_lists_version": 0}, ALICE, NOW)

    assert creator_service.creator_page(c["id"], NOW)["creator"]["score"] == 40


def test_a_lists_save_from_an_older_copy_is_refused(db: CreatorDb) -> None:
    timings = dict(creator_frame.page_frame(service._stores("all"), NOW)["timings"])
    creator_frame.save_lists({"timings": timings, "creator_lists_version": 0}, ALICE, NOW)

    with pytest.raises(SupabaseError, match="saved by someone a moment ago"):
        creator_frame.save_lists({"timings": timings, "creator_lists_version": 0}, BEN, NOW)


def test_new_timings_move_the_reminders(db: CreatorDb) -> None:
    timings = {**creator_frame.page_frame(service._stores("all"), NOW)["timings"]}
    creator_frame.save_lists(
        {"timings": {**timings, "follow_up_1_days": 2}, "creator_lists_version": 0}, ALICE, NOW
    )

    r = date_stages(start_round(add_creator()), contacted="2026-12-14")

    assert r["next"] == [{"kind": "follow_up_1", "label": "Follow up with", "due_on": "2026-12-16"}]


def test_a_blank_timing_is_refused(db: CreatorDb) -> None:
    timings = {**creator_frame.page_frame(service._stores("all"), NOW)["timings"]}

    with pytest.raises(service.InputError, match="warm up timing"):
        creator_frame.save_lists(
            {"timings": {**timings, "warm_up_days": ""}, "creator_lists_version": 0}, ALICE, NOW
        )


def test_the_starting_brief_lacks_nothing(db: CreatorDb) -> None:
    warnings = creator_frame.lists_page(NOW)["template_warnings"]

    assert warnings["brief"] == []
    assert warnings["agreement"] == []


def test_a_brief_without_disclosure_is_warned(db: CreatorDb) -> None:
    brief = "We are sending you {product} as a gift, no obligation. Paid partnership label please."
    creator_frame.save_lists(
        {"templates": {"brief": brief}, "creator_lists_version": 0}, ALICE, NOW
    )

    keys = [w["key"] for w in creator_frame.lists_page(NOW)["template_warnings"]["brief"]]

    assert "brief:disclosure" in keys


def test_a_new_niche_list_replaces_the_starting_one(db: CreatorDb) -> None:
    items = [{"key": "quilts", "label": "Quilt lovers"}]
    creator_frame.save_lists({"niche": items, "creator_lists_version": 0}, ALICE, NOW)

    assert creator_frame.lists_page(NOW)["lists"]["niche"] == [
        {"key": "quilts", "label": "Quilt lovers", "colour": None}
    ]


# ------------------------------------------------------------------------------------- switch
def test_every_creator_route_answers_not_found_while_switched_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "off")

    with pytest.raises(HttpError) as e:
        api._creator_call(lambda: "never")
    assert (e.value.status, e.value.code) == (404, "not_found")


def test_missing_creator_tables_name_the_file_to_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "on")

    def missing() -> None:
        raise SupabaseError("schema_missing", "no table")

    with pytest.raises(HttpError) as e:
        api._creator_call(missing)
    assert e.value.status == 503
    assert "instagram_creator_work.sql" in e.value.message


def test_a_bad_input_is_a_400_with_its_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "on")

    def bad() -> None:
        raise service.InputError("Type the handle @x to confirm Forget.")

    with pytest.raises(HttpError) as e:
        api._creator_call(bad)
    assert (e.value.status, e.value.message) == (400, "Type the handle @x to confirm Forget.")


def test_the_workspace_never_reaches_the_page(db: CreatorDb) -> None:
    c = add_creator()

    assert "workspace_id" not in creator_service.creator_page(c["id"], NOW)["creator"]
    assert WORKSPACE == db.creator(c["id"])["workspace_id"]  # type: ignore[index]


# ------------------------------------------------------------------- closing and do not work with
def test_closed_as_one_off_closes_the_round_today_and_ends_its_reminders(db: CreatorDb) -> None:
    r = date_stages(start_round(add_creator()), contacted="2026-12-14")
    assert r["next"]

    r = change_round(r, close_outcome="one_off")

    assert (r["stage"], r["stages"]["closed"], r["next"]) == ("closed", {"on": "2026-12-17"}, [])


def test_closed_as_keeps_a_closed_date_the_team_already_typed(db: CreatorDb) -> None:
    r = date_stages(start_round(add_creator()), closed="2026-12-10")

    r = change_round(r, close_outcome="repeat")

    assert r["stages"]["closed"] == {"on": "2026-12-10"}


def test_a_round_closed_as_do_not_work_with_stops_new_rounds(db: CreatorDb) -> None:
    c = add_creator()
    change_round(start_round(c), close_outcome="do_not_work")

    with pytest.raises(service.InputError, match="closed as Do not work with"):
        start_round(c, brand="cpc")


def test_a_do_not_work_with_creators_open_rounds_leave_today(
    db: CreatorDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "on")
    c = add_creator()
    r = date_stages(start_round(c), contacted="2026-12-14")
    change_creator(c, do_not_work=True, do_not_work_reason="Asked us to stop")

    groups = service.today_page("all", "", NOW)["creators"]

    assert [x for g in groups.values() for x in g] == []
    page = collab_service.collab_page(r["id"], NOW)
    assert page["collab"]["next"] == []


def test_do_not_work_with_clears_the_creators_earlier_history(db: CreatorDb) -> None:
    c = change_creator(add_creator(), display_name="Linen Home", notes="Lovely table styling")

    c = change_creator(c, do_not_work=True, do_not_work_reason="Bought followers")

    assert [h["change"] for h in data.history([c["id"]])] == [{"do_not_work": True}]
    assert "Linen Home" not in json.dumps(db.tables.get(data.HISTORY, []))


# --------------------------------------------------------------------------------- typed dates
@pytest.mark.parametrize("typed", ["0002-12-01", "9999-12-20", "2032-01-01"])
def test_a_stage_date_years_away_is_refused_naming_the_stage(db: CreatorDb, typed: str) -> None:
    with pytest.raises(service.InputError, match="Gift sent date .* check the year"):
        date_stages(start_round(add_creator()), gift_sent=typed)


def test_content_due_and_re_check_dates_years_away_are_refused(db: CreatorDb) -> None:
    with pytest.raises(service.InputError, match="content due date"):
        change_round(start_round(add_creator()), content_due_on="9999-12-20")
    with pytest.raises(service.InputError, match="re-check date"):
        change_creator(add_creator(handle="other.home"), recheck_on="0002-01-01")


# ------------------------------------------------------------------------------- Today, one person
def test_today_shows_only_the_chosen_persons_creator_reminders(
    db: CreatorDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "on")
    asha, ravi = new_id(), new_id()
    for handle, owner in (("asha.round", asha), ("ravi.round", ravi)):
        r = start_round(add_creator(handle=handle), owner_id=owner)
        date_stages(r, contacted="2026-12-14")
    for handle, owner in (("asha.check", asha), ("ravi.check", ravi)):
        change_creator(add_creator(handle=handle), owner_id=owner, recheck_on="2026-12-17")

    groups = service.today_page("all", asha, NOW)["creators"]

    assert sorted(x["handle"] for g in groups.values() for x in g) == ["asha.check", "asha.round"]


# ---------------------------------------------------------------------------- weekly outreach
def test_weekly_outreach_counts_each_brands_rounds_on_their_own(db: CreatorDb) -> None:
    c = add_creator()
    date_stages(start_round(c, "ridhi"), contacted="2026-12-14", agreed="2026-12-15")
    date_stages(start_round(c, "cpc"), contacted="2026-12-15")

    page = collab_service.outreach_weeks_page("all", NOW)

    ridhi, cpc = page["brands"]["ridhi"]["weeks"][0], page["brands"]["cpc"]["weeks"][0]
    assert page["today"] == "2026-12-17"
    assert (ridhi["first"], ridhi["outreach"], ridhi["agreed"], ridhi["conversion"]) == (
        "2026-12-14",
        1,
        1,
        1,
    )
    assert (cpc["outreach"], cpc["agreed"], cpc["conversion"]) == (1, 0, 0)


def test_weekly_outreach_for_one_brand_reads_that_brand_only(db: CreatorDb) -> None:
    c = add_creator()
    date_stages(start_round(c, "cpc"), contacted="2026-12-15")

    page = collab_service.outreach_weeks_page("ridhi", NOW)

    assert list(page["brands"]) == ["ridhi"]
    assert page["brands"]["ridhi"]["total"]["outreach"] == 0


def test_weekly_outreach_reads_rounds_changed_or_gifted_since_its_first_day(
    db: CreatorDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[Any] = []
    monkeypatch.setattr(
        cdata, "collabs_changed_since", lambda ids, first: asked.append(first) or []
    )

    collab_service.outreach_weeks_page("all", NOW)

    assert [str(d) for d in asked] == ["2026-10-26"]


def test_weekly_outreach_says_when_it_read_only_part_of_the_rounds(
    db: CreatorDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    many = [{"id": str(i), "store_id": "x", "round": 1, "stages": {}} for i in range(2000)]
    monkeypatch.setattr(cdata, "collabs_changed_since", lambda ids, first: many)
    assert collab_service.outreach_weeks_page("all", NOW)["read_all"] is False

    monkeypatch.setattr(cdata, "collabs_changed_since", lambda ids, first: many[:1999])
    assert collab_service.outreach_weeks_page("all", NOW)["read_all"] is True


def test_weekly_outreach_route_is_not_taken_for_a_round_id() -> None:
    paths = [getattr(r, "path", "") for r in api.instagram.routes]
    weeks = next(i for i, p in enumerate(paths) if p.endswith("/collabs/weeks"))
    one = next(i for i, p in enumerate(paths) if p.endswith("/collabs/{collab_id}"))
    assert weeks < one


# ------------------------------------------------------------------------------- content file
def test_a_round_keeps_its_content_file_link(db: CreatorDb) -> None:
    r = start_round(add_creator())

    r = change_round(r, content_file_url=" https://www.dropbox.com/s/abc/reel.mp4 ")

    assert db.round(r["id"])["content_file_url"] == "https://www.dropbox.com/s/abc/reel.mp4"
    assert change_round(r, content_file_url="")["content_file_url"] is None


def test_a_content_file_link_must_be_https(db: CreatorDb) -> None:
    r = start_round(add_creator())

    for bad in ("http://www.dropbox.com/s/abc", "dropbox.com/s/abc", "https://a b"):
        with pytest.raises(service.InputError, match="https://"):
            change_round(r, content_file_url=bad)
    with pytest.raises(service.InputError, match="500"):
        change_round(r, content_file_url="https://x.example/" + "a" * 500)
