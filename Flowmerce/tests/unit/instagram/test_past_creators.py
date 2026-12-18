"""The past-creators import rules (modules/instagram/past_creators.py): only the named columns
are read (no phones, emails or addresses), a handle comes only from a profile link, numbers come
from the latest outreach row, one round per creator, brand and ship day, Posted and Closed as the
sheet says, open only while content is not yet overdue, codes only from the owner's file, and the
same import twice adds nothing. Made-up creators; no database."""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

from flowmerce.modules.instagram import past_creators as pc

WORKSPACE = "d4073f80-2226-42a5-986b-189ff6bcebb5"
STORES = {"ridhi": "store-ridhi", "cpc": "store-cpc"}
TODAY = date(2026, 12, 18)
OPEN_DAYS = 42
LINK = "https://www.instagram.com/{}/?igsh=abc"

OUTREACH_HEAD = [
    (
        "profile link",
        "date",
        "name",
        "phone number",
        "email id",
        "address",
        "followers",
        443,
        351,
        351,
        "status",
        None,
        "country",
    ),
    (
        None,
        None,
        None,
        None,
        None,
        None,
        "Follower Count",
        "Engagement Rate",
        "Likes",
        "Comments",
        None,
        None,
        None,
    ),
]
GIFTS_HEAD = [
    (
        "profile link",
        "Influencer Name",
        "New/Old",
        "ASIN",
        "Sku",
        " product",
        "Color",
        "Size",
        " Contact No",
        "Email",
        "Address",
        "Order Id",
        "Ship Date",
        "status",
        "Country",
        "Delivery Stat",
    ),
]
CPC_HEAD = [
    (
        "Instagram ",
        "Influencer name ",
        "influencer status",
        "email id",
        "Date ",
        "Collaboration status ",
        "Order ID",
        "ASIN ",
        "Product Name ",
        "Shipping date ",
        "shipping address",
        "content recieved date ",
    ),
]
# The pillow-cover sheet as the team keeps it (CPC workbook, "Copy of Mwc Instagram influence").
PILLOW_HEAD = [
    (
        "Name",
        "Followers",
        "Instagram Id",
        "Address",
        "Contact Details",
        "Date Shipped",
        "Date Delivered",
        "Content Link",
        "Order Id",
        "Product",
        "Asin",
        "Product Image",
    ),
]
PILLOW = "Copy of Mwc Instagram influence"
REEL = "https://www.instagram.com/reel/AbC_12-x/?utm_source=ig_web_copy_link&jplx=MzRl"


def outreach(
    handle: str,
    *,
    day: str = "2026-06-01",
    followers: Any = 12000,
    likes: Any = 300,
    comments: Any = 50,
    status: str = "responded",
    name: Any = "Ana",
) -> tuple[Any, ...]:
    return (
        LINK.format(handle),
        datetime.fromisoformat(day),
        name,
        "555-0100",
        "ana@example.com",
        "1 Made Up Lane",
        followers,
        0.02,
        likes,
        comments,
        status,
        "instagram",
        "united states",
    )


def gift(
    handle: str,
    *,
    ship: Any = "2026-12-01",
    status: str = "collab done",
    product: str = "Tablecloth",
    color: str = "Blue",
    delivery: str = "delivered",
) -> tuple[Any, ...]:
    shipped = datetime.fromisoformat(ship) if ship else None
    return (
        LINK.format(handle),
        "Ana",
        "new",
        "B0TEST",
        "SKU1",
        product,
        color,
        "60x90",
        "555-0100",
        "ana@example.com",
        "1 Made Up Lane",
        "Ana Person",
        shipped,
        status,
        "united states",
        delivery,
    )


def cpc_row(
    handle: str,
    *,
    ship: str | None = "2026-11-01",
    content: str | None = None,
    status: str = "accepted",
) -> tuple[Any, ...]:
    return (
        LINK.format(handle),
        "Bea",
        "new",
        "bea@example.com",
        datetime(2026, 10, 20),
        status,
        "Bea Person",
        "B0CPC",
        "Desk organizer",
        datetime.fromisoformat(ship) if ship else None,
        "2 Made Up Road",
        datetime.fromisoformat(content) if content else None,
    )


def pillow(
    handle: str,
    *,
    shipped: Any = datetime(2026, 1, 12),
    content: Any = None,
    followers: Any = "35.2K followers",
) -> tuple[Any, ...]:
    """A pillow-cover gift; Excel's 12 January from "01-12-2026" by default (1 December)."""
    return (
        "Cy",
        followers,
        LINK.format(handle),
        "3 Made Up Street",
        "555-0199",
        shipped,
        datetime(2026, 12, 4),
        content,
        "Cy Person 114-0000000",
        "20x20",
        "B0PILLOW",
        None,
    )


def plan(
    outreach_rows: list[Any] = (),
    gift_rows: list[Any] = (),
    cpc_rows: list[Any] = (),
    codes: list[dict[str, str]] = (),
    pillow_rows: list[Any] = (),
) -> pc.ImportPlan:  # type: ignore[assignment]
    sheets = {
        "INF-Ridhi": [*OUTREACH_HEAD, *outreach_rows],
        "Orders Data": [*GIFTS_HEAD, *gift_rows],
        "CPC INFLUENCERS": [*CPC_HEAD, *cpc_rows],
        PILLOW: [*PILLOW_HEAD, *pillow_rows],
    }
    return pc.plan_import(
        sheets, codes, workspace_id=WORKSPACE, store_ids=STORES, today=TODAY, open_days=OPEN_DAYS
    )


def only_round(p: pc.ImportPlan) -> dict[str, Any]:
    assert len(p.rounds) == 1
    return p.rounds[0]


# --------------------------------------------------------------------------------- privacy, sheets
def test_phones_emails_addresses_and_order_ids_never_leave_the_sheet() -> None:
    p = plan([outreach("linen.home")], [gift("linen.home")])

    stored = json.dumps([*p.creators.values(), *p.rounds], default=str)

    for private in ("555-0100", "ana@example.com", "Made Up Lane", "Ana Person"):
        assert private not in stored


def test_the_field_names_may_sit_on_the_second_row() -> None:
    rows = pc.read_sheet(pc.SHEETS["INF-Ridhi"], [*OUTREACH_HEAD, outreach("linen.home")])

    assert rows[0]["followers"] == 12000
    assert (rows[0]["likes"], rows[0]["comments"]) == (300, 50)


def test_a_sheet_without_a_profile_link_column_gives_nothing() -> None:
    assert pc.read_sheet(pc.SHEETS["INF-Ridhi"], [("name", "followers"), ("Ana", 10)]) == []


def test_a_handle_comes_only_from_a_profile_link() -> None:
    assert pc.handle_from("https://www.instagram.com/Linen.Home/?hl=en") == "linen.home"
    assert pc.handle_from("instagram.com/linen_home.") == "linen_home"
    assert pc.handle_from("@Linen.Home") == "linen.home"
    assert pc.handle_from("https://www.instagram.com/p/DfDs8oeSclf/") == ""
    assert pc.handle_from("https://www.instagram.com/reel/DfDs8oeSclf/") == ""
    assert pc.handle_from("Ana Smith") == ""
    assert pc.handle_from(None) == ""


def test_rows_without_a_link_or_a_ship_date_are_counted_not_guessed() -> None:
    no_link = (None, *outreach("x")[1:])
    p = plan([no_link], [gift("linen.home", ship=None)])

    assert p.skipped == {
        "rows without an Instagram profile link": 1,
        "gift rows without a ship date": 1,
    }
    assert p.rounds == []


def test_counts_are_read_from_numbers_and_text() -> None:
    p = plan(
        [
            outreach("a.home", followers="12.6k", likes="1,349", comments="51"),
            outreach("b.home", followers="many", likes=None),
        ]
    )

    assert (p.creators["a.home"]["followers"], p.creators["a.home"]["median_likes"]) == (
        12600,
        1349,
    )
    assert p.creators["b.home"]["followers"] is None


# -------------------------------------------------------------------------------------- creators
def test_a_creators_numbers_come_from_the_latest_outreach_row() -> None:
    p = plan(
        [
            outreach("linen.home", day="2026-03-01", followers=9000),
            outreach("linen.home", day="2026-09-01", followers=15000),
        ]
    )

    c = p.creators["linen.home"]
    assert (c["followers"], c["numbers_read_at"], c["numbers_source"]) == (
        15000,
        "2026-09-01",
        "typed",
    )


def test_likes_without_comments_store_neither() -> None:
    c = plan([outreach("linen.home", comments=None)]).creators["linen.home"]

    assert (c["median_likes"], c["median_comments"]) == (None, None)


def test_a_name_that_is_not_text_is_left_out() -> None:
    c = plan([outreach("linen.home", name=datetime(2026, 1, 1))]).creators["linen.home"]

    assert c["display_name"] is None


def test_the_decision_follows_the_sheet_status() -> None:
    p = plan(
        [
            outreach("done.home", status="collab done"),
            outreach("no.home", status="not interested"),
            outreach("maybe.home", status="responded"),
            outreach("mixed.home", status="out of usa"),
            outreach("mixed.home", day="2026-07-01", status="responded"),
        ]
    )

    decisions = {h: c["decision"] for h, c in p.creators.items()}
    assert decisions == {
        "done.home": "conditional",
        "no.home": "drop",
        "maybe.home": "found",
        "mixed.home": "found",
    }


def test_a_creator_with_a_gift_on_its_way_or_an_accepted_offer_is_conditional() -> None:
    p = plan(
        [outreach("shipped.home", status="product shipped")],
        cpc_rows=[cpc_row("accepted.home", ship=None, status="accepted")],
    )

    assert p.creators["shipped.home"]["decision"] == "conditional"
    assert p.creators["accepted.home"]["decision"] == "conditional"


def test_a_creator_in_both_brands_sheets_is_for_both() -> None:
    p = plan([outreach("linen.home")], cpc_rows=[cpc_row("linen.home")])

    assert p.creators["linen.home"]["brands"] == "both"


def test_a_gifted_creator_missing_from_the_outreach_sheet_is_still_added() -> None:
    c = plan(gift_rows=[gift("linen.home")]).creators["linen.home"]

    assert (c["decision"], c["followers"]) == ("conditional", None)


# ---------------------------------------------------------------------------------------- rounds
def test_two_products_sent_the_same_day_are_one_round() -> None:
    r = only_round(
        plan(gift_rows=[gift("linen.home"), gift("linen.home", product="Napkins", color="Red")])
    )

    assert "Napkins Red" in r["notes"] and "Tablecloth Blue" in r["notes"]
    assert r["gift_sent_on"] == "2026-12-01"


def test_gifts_on_two_days_are_two_rounds() -> None:
    p = plan(gift_rows=[gift("linen.home"), gift("linen.home", ship="2026-12-05")])

    assert sorted(r["gift_sent_on"] for r in p.rounds) == ["2026-12-01", "2026-12-05"]


def test_a_done_collab_is_posted_on_the_gift_date_and_says_so() -> None:
    r = only_round(plan(gift_rows=[gift("linen.home", ship="2026-05-01")]))

    assert r["stages"]["posted"] == {"on": "2026-05-01"}
    assert "no post date" in r["notes"]
    assert (r["stage"], r["stages"]["closed"]) == ("closed", {"on": "2026-12-18"})


def test_a_cpc_round_is_posted_on_its_content_date() -> None:
    r = only_round(plan(cpc_rows=[cpc_row("bea.home", content="2026-11-20")]))

    assert r["stages"]["posted"] == {"on": "2026-11-20"}
    assert "no post date" not in r["notes"]


def test_a_round_waiting_for_content_stays_open_until_it_is_overdue() -> None:
    edge = plan(gift_rows=[gift("a.home", ship="2026-11-06", status="product shipped")])  # 42 days
    late = plan(gift_rows=[gift("b.home", ship="2026-11-05", status="product shipped")])  # 43 days

    assert only_round(edge)["stage"] == "gift_sent"
    assert "closed" not in only_round(edge)["stages"]
    assert only_round(late)["stage"] == "closed"


def test_a_round_closed_by_the_import_says_so() -> None:
    r = only_round(plan(gift_rows=[gift("a.home", ship="2026-05-01")]))

    assert "Closed by the import" in r["notes"]


def test_a_round_stays_open_for_content_due_plus_both_reminders() -> None:
    assert pc.open_days_of({"content_due_days": 28, "reminder_gap_days": 7}) == 42
    assert pc.open_days_of({"content_due_days": 10, "reminder_gap_days": 0}) == 10


def test_a_returned_gift_is_closed_and_noted() -> None:
    r = only_round(plan(gift_rows=[gift("a.home", status="other", delivery="rto")]))

    assert r["stage"] == "closed"
    assert "Returned to sender" in r["notes"]


# ------------------------------------------------------------------------------------------ codes
def test_a_confirmed_code_goes_on_every_round_of_that_creator_and_brand_only() -> None:
    p = plan(
        gift_rows=[gift("linen.home"), gift("linen.home", ship="2026-12-05")],
        cpc_rows=[cpc_row("linen.home")],
        codes=[{"handle": "@Linen.Home", "brand": "Ridhi", "code": "LINEN15"}],
    )

    codes = {(r["brand"], r["gift_sent_on"]): r["discount_code"] for r in p.rounds}
    assert codes == {
        ("ridhi", "2026-12-01"): "LINEN15",
        ("ridhi", "2026-12-05"): "LINEN15",
        ("cpc", "2026-11-01"): None,
    }
    assert p.codes_not_found == []


def test_a_code_for_a_creator_without_rounds_or_in_a_bad_shape_is_listed() -> None:
    p = plan(
        gift_rows=[gift("linen.home")],
        codes=[
            {"handle": "nobody", "brand": "ridhi", "code": "NOPE10"},
            {"handle": "linen.home", "brand": "ridhi", "code": "BAD CODE!"},
        ],
    )

    assert p.codes_not_found == ["nobody (ridhi)", "linen.home (ridhi)"]
    assert only_round(p)["discount_code"] is None


# ------------------------------------------------------------------------------- safe to repeat
def test_the_same_sheets_give_the_same_ids() -> None:
    first, second = (
        plan([outreach("a.home")], [gift("a.home")]),
        plan([outreach("a.home")], [gift("a.home")]),
    )

    assert first.creators["a.home"]["id"] == second.creators["a.home"]["id"]
    assert only_round(first)["id"] == only_round(second)["id"]


def test_what_is_already_there_is_not_added_again() -> None:
    p = plan([outreach("a.home"), outreach("b.home")], [gift("a.home"), gift("b.home")])
    a_round = next(r["id"] for r in p.rounds if r["handle"] == "a.home")

    adds = pc.rows_to_add(
        p, pc.Known(creator_ids={"b.home": "team-made-id"}, round_ids=frozenset([a_round]))
    )

    assert [c["handle"] for c in adds.creators] == ["a.home"]
    assert [(r["creator_id"], r["round"]) for r in adds.rounds] == [("team-made-id", 1)]
    assert all("handle" not in r and "brand" not in r for r in adds.rounds)


def test_a_creator_the_team_renamed_is_not_added_again_and_keeps_its_rounds() -> None:
    p = plan(gift_rows=[gift("a.home")])
    creator_id = p.creators["a.home"]["id"]

    adds = pc.rows_to_add(p, pc.Known(stored_ids=frozenset([creator_id])))

    assert adds.creators == []
    assert [r["creator_id"] for r in adds.rounds] == [creator_id]


def test_a_forgotten_creator_and_their_rounds_are_never_added_back() -> None:
    p = plan([outreach("gone.home"), outreach("b.home")], [gift("gone.home"), gift("b.home")])
    gone = p.creators["gone.home"]["id"]

    adds = pc.rows_to_add(p, pc.Known(forgotten_ids=frozenset([gone])))

    assert [c["handle"] for c in adds.creators] == ["b.home"]
    assert [r["creator_id"] for r in adds.rounds] == [p.creators["b.home"]["id"]]
    assert pc.summary(p, adds)["forgotten_creators_left_out"] == 1


def test_new_rounds_are_numbered_after_the_creators_earlier_ones() -> None:
    p = plan(gift_rows=[gift("a.home"), gift("a.home", ship="2026-12-05")])
    creator_id = p.creators["a.home"]["id"]

    adds = pc.rows_to_add(p, pc.Known(earlier_rounds={(creator_id, "store-ridhi"): 2}))

    assert [r["round"] for r in adds.rounds] == [3, 4]


def test_rounds_past_the_ninety_ninth_are_counted_not_added() -> None:
    p = plan(gift_rows=[gift("a.home"), gift("a.home", ship="2026-12-05")])
    creator_id = p.creators["a.home"]["id"]

    adds = pc.rows_to_add(p, pc.Known(earlier_rounds={(creator_id, "store-ridhi"): 98}))

    assert ([r["round"] for r in adds.rounds], adds.over_limit) == ([99], 1)


def test_the_summary_names_no_creator_from_the_sheets() -> None:
    p = plan([outreach("secret.handle", status="collab done")], [gift("secret.handle")])

    text = json.dumps(pc.summary(p, pc.rows_to_add(p, pc.Known())))

    assert "secret.handle" not in text and "Ana" not in text
    assert json.loads(text)["rounds_posted"] == 1


# ------------------------------------------------------------------------- the pillow-cover sheet
def test_a_pillow_date_excel_read_month_first_is_turned_back() -> None:
    r = only_round(plan(pillow_rows=[pillow("cy.home", shipped=datetime(2026, 1, 12))]))

    assert (r["brand"], r["gift_sent_on"]) == ("cpc", "2026-12-01")


def test_a_pillow_date_typed_as_text_is_read_day_first() -> None:
    r = only_round(plan(pillow_rows=[pillow("cy.home", shipped="15-12-2026")]))

    assert r["gift_sent_on"] == "2026-12-15"


def test_a_pillow_date_whose_day_is_past_the_twelfth_is_kept() -> None:
    r = only_round(plan(pillow_rows=[pillow("cy.home", shipped=datetime(2026, 12, 16))]))

    assert r["gift_sent_on"] == "2026-12-16"


def test_a_pillow_date_that_is_not_a_date_is_counted_not_guessed() -> None:
    p = plan(pillow_rows=[pillow("cy.home", shipped="31-02-2026"), pillow("dee.home", shipped="")])

    assert p.rounds == []
    assert p.skipped == {"gift rows without a ship date": 2}


def test_other_sheets_dates_are_still_read_month_first() -> None:
    r = only_round(plan(gift_rows=[gift("linen.home", ship="2026-01-12")]))

    assert r["gift_sent_on"] == "2026-01-12"


def test_a_link_to_their_reel_makes_the_round_posted_with_a_clean_link() -> None:
    r = only_round(plan(pillow_rows=[pillow("cy.home", content=REEL)]))

    assert r["posted_url"] == "https://www.instagram.com/reel/AbC_12-x/"
    assert r["stages"]["posted"] == {"on": "2026-12-01"}
    assert "no post date" in r["notes"]


def test_other_content_text_is_not_copied_and_a_recent_gift_stays_open() -> None:
    r = only_round(plan(pillow_rows=[pillow("cy.home", content="She will post next week")]))

    assert r["posted_url"] is None
    assert "posted" not in r["stages"] and "closed" not in r["stages"]
    assert "next week" not in json.dumps(r)


def test_a_profile_link_in_the_content_column_is_not_a_post() -> None:
    r = only_round(plan(pillow_rows=[pillow("cy.home", content=LINK.format("cy.home"))]))

    assert r["posted_url"] is None


def test_a_gifted_creator_is_worked_with_even_without_a_status() -> None:
    p = plan(pillow_rows=[pillow("cy.home")])

    assert p.creators["cy.home"]["decision"] == "conditional"
    assert p.creators["cy.home"]["followers"] == 35200
    assert p.creators["cy.home"]["brands"] == "cpc"


def test_on_sheets_with_a_status_the_status_still_decides_even_with_a_gift() -> None:
    p = plan(cpc_rows=[cpc_row("bea.home", status="declined")])

    assert p.creators["bea.home"]["decision"] == "drop"


def test_the_pillow_sheets_addresses_phones_and_order_ids_never_leave_it() -> None:
    p = plan(pillow_rows=[pillow("cy.home", content=REEL)])

    text = json.dumps([p.creators, p.rounds], default=str)
    for secret in ("Made Up Street", "555-0199", "114-0000000", "Cy Person"):
        assert secret not in text


def test_every_round_has_the_same_fields_so_they_are_added_together() -> None:
    p = plan(gift_rows=[gift("linen.home")], pillow_rows=[pillow("cy.home", content=REEL)])

    assert len({tuple(sorted(r)) for r in p.rounds}) == 1
