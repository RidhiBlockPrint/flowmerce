"""Creative Strategist > Video briefs and Static briefs (owner, 9 Dec 2026, Phase 2): which winners
get a brief, which versions in which order, where viewers leave, the claims guard on Claude's words,
the weekly cap, and saving and approving one row. No network: the ads, Claude, the budget and
Supabase are fakes."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from typing import Any

import pytest

from flowmerce.modules.ads import service as ads_service
from flowmerce.modules.creative import brief_winners, tagging, versions
from flowmerce.modules.creative import version_briefs as vb
from flowmerce.modules.creative import version_words as vw
from flowmerce.modules.creative.service import InputError
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import Page, SupabaseError

TODAY = date(2026, 12, 9)
WIN = 2.2


def ad(code: str, purchases: float = 40, roas: float | None = 2.8, **extra: Any) -> dict[str, Any]:
    """One live video ad row as the Ads module's Creatives answer gives it."""
    row: dict[str, Any] = {
        "id": f"id-{code}",
        "code": code,
        "name": f"{code} | Hook | Scallop Tablecloth",
        "format": "video",
        "status": "ACTIVE",
        "campaign": "ABO | Sales | Scallop Testing",
        "campaign_type": "abo",
        "product_line": "stripe",
        "ad_set": "V1 | Broad",
        "impressions": 5000,
        "purchases": 30,
        "roas": 2.6,
        "purchases_7d": 8,
        "roas_7d": 2.5,
        "lifetime": {"spend": 1000.0, "purchases": purchases, "roas": roas},
        "video": {
            "hook_rate": 40.0,
            "hook_25": 30.0,
            "to_50": 50.0,
            "to_75": 65.0,
            "to_95": 63.0,
            "avg_watch_s": 6,
            "length_s": 20.0,
        },
    }
    row.update(extra)
    return row


CONTEXT = {
    "win_roas": WIN,
    "stamp": "09-Dec-26",
    "launch": {
        "stripe": {
            "test_campaign": "ABO | Sales | Scallop Testing",
            "scale_campaign": "CBO | #5 | Scallop",
        }
    },
}
EXTRA = {
    "headline": "46% Off • Now $36.99",
    "primary_text": "Hand block printed. Now $36.99.",
    "product_title": "Scallop Stripe Tablecloth",
    "swaps": ["Green Stripe", "Grey Stripe", "Red"],
}


def sheet(kind: str = vb.VIDEO, ads: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    rows = ads if ads is not None else [ad("CR396")]
    return vb.build(kind, rows, {a["id"]: EXTRA for a in rows}, CONTEXT)


def rows_of(block: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["version_id"]: r for r in block["rows"]}


# ------------------------------------------------------------------ which winners
def test_a_winner_needs_ten_purchases_at_the_win_roas() -> None:
    found = vb.pick_winners(
        vb.VIDEO, [ad("CR1", 10, 2.2), ad("CR2", 9, 5.0), ad("CR3", 90, 2.19)], WIN
    )
    assert [a["code"] for a in found] == ["CR1"]


@pytest.mark.parametrize(
    "row",
    [
        ad("CR1", campaign_type="catalog"),
        ad("CR1", format="image"),
        ad("CR396-C"),  # a version made from a brief is not a winner of its own
    ],
)
def test_catalogue_other_format_and_brief_versions_get_no_brief(row: dict[str, Any]) -> None:
    assert vb.pick_winners(vb.VIDEO, [row], WIN) == []


@pytest.mark.parametrize(
    "row",
    [ad("CR1", status="PAUSED"), ad("Partnership"), ad("CR43-3")],
)
def test_paused_winners_and_ads_without_a_code_are_briefed(row: dict[str, Any]) -> None:
    """Work-lists decision 6 (owner, 10 Dec 2026): paused copies count, an ad without a code is
    judged by its own name, and CR43-3 is a creative of its own."""
    assert [a["id"] for a in vb.pick_winners(vb.VIDEO, [row], WIN)] == [row["id"]]


def test_one_brief_per_creative_from_its_best_copy_p1_first() -> None:
    rows = [
        ad("CR1", 80, purchases_7d=0),
        ad("CR2", 20, id="abo"),
        ad("CR2", 30, id="cbo"),
    ]
    found = vb.pick_winners(vb.VIDEO, rows, WIN)
    assert [(a["code"], a["id"]) for a in found] == [("CR2", "cbo"), ("CR1", "id-CR1")]


def test_at_most_thirty_winners() -> None:
    assert len(vb.pick_winners(vb.VIDEO, [ad(f"CR{n}") for n in range(35)], WIN)) == 30


@pytest.mark.parametrize(
    ("figures", "p"),
    [
        ({"purchases_7d": 5, "roas_7d": 2.2}, 1),
        ({"purchases_7d": 4, "roas_7d": 3.0, "roas": 2.2}, 2),
        ({"purchases_7d": 9, "roas_7d": 2.19, "roas": 2.19}, 3),
    ],
)
def test_priority_follows_this_week_then_the_last_30_days(figures: dict[str, Any], p: int) -> None:
    assert vb.priority({**ad("CR1"), **figures}, WIN) == p


# ------------------------------------------------------------------ video order and drop-off
def test_a_weak_hook_puts_the_hook_versions_first() -> None:
    # The sheet's hook rate (watched 25% of impressions), not the 3-second one.
    rows = [ad("CR1"), ad("CR2"), ad("CR9", video={**ad("x")["video"], "hook_25": 10.0})]
    block = next(b for b in sheet(ads=rows)["winners"] if b["code"] == "CR9")
    assert block["weak"] == ["hook"]
    order = {r["type"]: r["order"] for r in block["rows"]}
    assert order["hook_text"] == order["hook_voiceover"] == order["hook_first_shot"] == 1
    assert order["scene_change"] == order["short_cut"] == 2
    assert order["print_swap"] == order["gift_voiceover"] == 3
    assert [r["order"] for r in block["rows"]] == sorted(r["order"] for r in block["rows"])


def test_fewer_viewers_to_the_end_puts_the_scene_change_first() -> None:
    weak = {**ad("x")["video"], "to_95": 10.0}
    rows = [ad("CR1"), ad("CR2"), ad("CR9", video=weak)]
    block = next(b for b in sheet(ads=rows)["winners"] if b["code"] == "CR9")
    assert block["weak"] == ["hold"]
    assert rows_of(block)["CR9-G"]["order"] == rows_of(block)["CR9-H"]["order"] == 1
    assert rows_of(block)["CR9-C"]["order"] == 2


def test_where_viewers_leave_is_the_biggest_step_in_seconds() -> None:
    out = vb.where_viewers_leave(ad("CR1"))
    assert out is not None
    assert (out["leave_pct"], out["seconds"]) == (50, "5–10 sec")
    assert out["words"].startswith("5–10 sec: 50% leave between 25% and 50%")


def test_without_the_length_the_step_is_named_in_percent() -> None:
    row = ad("CR1", video={**ad("x")["video"], "length_s": None})
    out = vb.where_viewers_leave(row)
    assert out is not None and out["seconds"] is None and out["words"].startswith("50% leave")


def test_the_end_rate_multiplies_each_step() -> None:
    assert vb.end_rate(ad("CR1")) == pytest.approx(30 * 0.5 * 0.65 * 0.63, abs=0.01)
    assert vb.end_rate(ad("CR1", video={"hook_25": 30.0})) is None


# ------------------------------------------------------------------ the rows
def test_every_video_version_is_a_row_with_two_print_swaps() -> None:
    block = sheet()["winners"][0]
    assert sorted(rows_of(block)) == [f"CR396-{x}" for x in "ABCDEFGH"]
    assert rows_of(block)["CR396-A"]["words"] == "Print to use: Green Stripe"
    assert rows_of(block)["CR396-B"]["words"] == "Print to use: Grey Stripe"
    assert rows_of(block)["CR396-C"]["file_name"] == "CR396-C_9x16.mp4"


def test_no_other_print_in_the_collection_means_no_swap_rows() -> None:
    rows = [ad("CR396")]
    out = vb.build(vb.VIDEO, rows, {"id-CR396": {**EXTRA, "swaps": []}}, CONTEXT)
    assert not [r for r in out["winners"][0]["rows"] if r["type"] == "print_swap"]


def test_only_the_changed_cells_say_change() -> None:
    cells = rows_of(sheet()["winners"][0])["CR396-D"]["cells"]
    assert [k for k, c in cells.items() if c["change"]] == ["voiceover", "text"]
    gift = rows_of(sheet()["winners"][0])["CR396-F"]["cells"]
    assert gift["music"] == {"change": False, "text": "KEEP, but lower under the voice"}


def test_a_version_already_in_meta_is_marked() -> None:
    block = sheet(ads=[ad("CR396"), ad("CR396-C", 0, None)])["winners"][0]
    assert block["made"] == ["CR396-C"]
    assert rows_of(block)["CR396-C"]["in_meta"] and not rows_of(block)["CR396-D"]["in_meta"]


def test_where_to_test_comes_from_the_launch_map() -> None:
    w = sheet()["winners"][0]["where_to_test"]
    assert w == {
        "campaign": "ABO | Sales | Scallop Testing",
        "ad_set": "CR396 | video tests | 09-Dec-26",
        "graduates_to": "CBO | #5 | Scallop",
    }


def test_a_static_winner_gets_headline_and_carousel_first() -> None:
    block = sheet(vb.STATIC, [ad("CR349", format="image", video=None)])["winners"][0]
    assert [(r["version_id"], r["order"]) for r in block["rows"]][:2] == [
        ("CR349-C", 1),
        ("CR349-F", 2),
    ]
    assert rows_of(block)["CR349-E"]["file_name"] == "CR349-E_9x16.jpg"
    assert rows_of(block)["CR349-C"]["file_name"] == "CR349-C_4x5.jpg"
    assert block["leave"] is None and block["video"] is None


# ------------------------------------------------------------------ the claims guard
BLOCK = {"headline": "46% Off • Now $36.99", "primary_text": "Now $36.99", "name": "CR396 | x"}


@pytest.mark.parametrize(
    ("words", "found"),
    [
        ("Hand-quilted for your table", "hand-quilted"),
        ("Order by Dec 15 for Christmas", "order-by"),
        ("It arrives in time for Christmas", "order-by"),
        ("Free US shipping on every order", "free shipping"),
        ("Loved by 10,000+ customers", "customer count"),
        ("Rated 4.9/5 by our shoppers", "review"),
        ("Rated 4.9 stars", "review"),
        ("Our customers say it is soft", "review"),
        ("Delivered before Christmas", "order-by"),
        ("Get it in time for the holidays", "order-by"),
        ("Ships by Dec 20", "order-by"),
        ("Ships free to the US", "free shipping"),
        ("Free delivery on every quilt", "free shipping"),
        ("Loved by thousands of happy customers", "customer count"),
        ("Black Friday prices are back", "Black Friday"),
        ("Now only $29.99", "$29.99"),
        ("Save 60% today", "60%"),
        ("A $1,299 table for $36.99", "$1,299"),
    ],
)
def test_unconfirmed_claims_old_sales_and_new_prices_are_caught(words: str, found: str) -> None:
    assert any(found.lower() in p.lower() for p in vw.problems(words, BLOCK, TODAY))


@pytest.mark.parametrize(
    "words",
    [
        "100% cotton, hand block printed in Jaipur, and now $36.99",
        "Your Christmas table, under one print",
        "Card 4/5: how to care for it",
        "Ships from Jaipur, made to order",
        # 10 Dec 2026: a comma after the price is not part of it.
        "Now $36.99, hand block printed",
        "Only $36, machine washable",
    ],
)
def test_confirmed_claims_and_the_winner_s_own_price_pass(words: str) -> None:
    assert vw.problems(words, BLOCK, TODAY) == []


def test_a_46_percent_discount_is_a_claim_until_the_owner_confirms_it() -> None:
    # Owner's notes (17 Dec 2026): the 46% / 45% per-product discounts are not confirmed, even
    # when the winner's own headline says 46% off.
    words = "A 46% off scallop tablecloth that washes like a towel"
    assert vw.problems(words, BLOCK, TODAY) == ["Says 46% or 45% off a product: not confirmed."]
    assert vw.problems(words, {**BLOCK, "confirmed_claims": ["discount_46_45"]}, TODAY) == []
    assert vw.problems(words, {**BLOCK, "live_offer": "46% off sitewide"}, TODAY) == []


def test_a_confirmed_claim_passes_the_briefs_and_leaves_the_never_list() -> None:
    block = {**BLOCK, "confirmed_claims": ["free_shipping"]}
    assert vw.problems("Free US shipping on every order", block, TODAY) == []
    assert "Free shipping" not in vw.system(frozenset({"free_shipping"})).split("Never write")[1]
    assert "Free shipping" in vw.system().split("Never write")[1]


def test_a_date_promise_stays_a_problem_even_if_marked_confirmed() -> None:
    block = {**BLOCK, "confirmed_claims": ["date_promise"]}
    assert vw.problems("Arrives before Christmas", block, TODAY)


def test_stopping_problems_are_claims_and_old_sales_not_prices() -> None:
    assert vw.stopping("Now only $29.99", BLOCK, TODAY) == []
    assert vw.stopping("Hand-quilted, Black Friday price", BLOCK, TODAY) == [
        "Says hand-quilted or hand-stitched: not confirmed.",
        'Says "Black Friday", which is over.',
    ]


def test_the_prompt_asks_only_for_the_rows_given() -> None:
    block = {**sheet()["winners"][0], "primary_text": "Now $36.99"}
    asked = [r for r in block["rows"] if r["version_id"] in ("CR396-C", "CR396-F")]
    text = vw.prompt("ridhi", block, asked)
    assert "- CR396-C:" in text and "- CR396-F:" in text and "- CR396-D:" not in text
    assert "Brand: Ridhi." in text and "Now $36.99" in text


def test_claude_s_answer_keeps_only_asked_rows_with_words() -> None:
    def fake(*_a: Any, **_k: Any) -> tuple[dict[str, Any], str]:
        return {
            "rows": [
                {"version_id": "CR396-C", "words": " Hand-quilted magic "},
                {"version_id": "CR396-D", "words": ""},
                {"version_id": "CR999-Z", "words": "not asked"},
            ]
        }, "m"

    block = sheet()["winners"][0]
    asked = [r for r in block["rows"] if r["version_id"] in ("CR396-C", "CR396-D")]
    out = vw.draft("ridhi", {**BLOCK, **block}, asked, TODAY, fake)
    assert list(out) == ["CR396-C"]
    assert out["CR396-C"]["words"] == "Hand-quilted magic" and out["CR396-C"]["problems"]


# ------------------------------------------------------------------ the page, saving and drafting
class FakeDb:
    """The two version tables, honouring the filters the code sends; `missing` makes every call
    fail as a missing table, `history_down` makes only the history table fail."""

    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.history: list[dict[str, Any]] = []
        self.missing = False
        self.history_down = False
        self.sent: list[dict[str, Any]] = []
        self.asked: list[list[tuple[str, str]]] = []

    def _check(self) -> None:
        if self.missing:
            raise SupabaseError("schema_missing", "creative_version is missing")

    @staticmethod
    def _matches(row: dict[str, Any], filters: list[tuple[str, str]]) -> bool:
        for k, v in filters:
            if k == "select":
                continue
            if v == "is.null" and row.get(k) is not None:
                return False
            if v == "not.is.null" and row.get(k) is None:
                return False
            if v.startswith("eq.") and k != "store" and str(row.get(k)) != v[3:]:
                return False
            if v.startswith("in.(") and row.get(k) not in v[4:-1].split(","):
                return False
        return True

    def select(self, table: str, params: Any, **_k: Any) -> Page:
        self._check()
        self.asked.append(params)
        return Page(rows=[r for r in self.rows.values() if self._matches(r, params)], total=None)

    def upsert_returning(
        self, table: str, rows: list[dict[str, Any]], on_conflict: str
    ) -> list[Any]:
        self._check()
        (row,) = rows
        self.sent.append(row)
        kept = {"words_status": "none", **self.rows.get(row["item_id"], {}), **row}
        self.rows[row["item_id"]] = kept
        return [dict(kept)]

    def insert_returning(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        self._check()
        if row["item_id"] in self.rows:
            raise SupabaseError("conflict", "exists")
        self.sent.append(row)
        self.rows[row["item_id"]] = {"words_status": "none", **row}
        return dict(self.rows[row["item_id"]])

    def update_returning(
        self, table: str, filters: list[tuple[str, str]], values: dict[str, Any]
    ) -> list[dict[str, Any]]:
        self._check()
        hit = [r for r in self.rows.values() if self._matches(r, filters)]
        for r in hit:
            r.update(values)
            self.sent.append(values)
        return [dict(r) for r in hit]

    def delete_returning(self, table: str, filters: list[tuple[str, str]]) -> list[dict[str, Any]]:
        self._check()
        hit = [k for k, r in self.rows.items() if self._matches(r, filters)]
        return [self.rows.pop(k) for k in hit]

    def insert(self, table: str, row: dict[str, Any]) -> None:
        if self.history_down:
            raise SupabaseError("schema_missing", "history is missing")
        self.history.append(row)


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> FakeDb:
    fake = FakeDb()
    monkeypatch.setenv("CREATIVE_VERSION_BRIEFS", "on")
    monkeypatch.setattr(versions.products, "client", lambda: fake)
    monkeypatch.setattr(versions, "store_for", lambda brand: "RBP")
    monkeypatch.setattr(versions, "_sheet", lambda brand, kind, today: sheet(kind))
    monkeypatch.setattr(versions, "_today", lambda brand: TODAY)
    monkeypatch.setattr(versions.agent_budget, "spent", lambda kinds, brand=None: 0.4)
    monkeypatch.setattr(versions.claude, "configured", lambda: True)
    return fake


def page_rows(kind: str = "video") -> dict[str, dict[str, Any]]:
    return rows_of(versions.briefs("ridhi", kind, TODAY)["winners"][0])


def test_the_page_is_switched_off_by_default(db: FakeDb, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CREATIVE_VERSION_BRIEFS")
    out = versions.briefs("ridhi", "video", TODAY)
    assert out["enabled"] is False and "CREATIVE_VERSION_BRIEFS" in out["note"]
    with pytest.raises(versions.NotReadyError):
        versions.save("ridhi", "video:CR396-C", {"status": "done"}, "x")


def test_the_page_shows_every_row_before_the_table_exists(db: FakeDb) -> None:
    db.missing = True
    out = versions.briefs("ridhi", "video", TODAY)
    assert out["saving_ready"] is False and "creative_versions.sql" in out["saving_note"]
    rows = rows_of(out["winners"][0])
    assert rows["CR396-C"]["status"] == "todo" and rows["CR396-C"]["words_status"] == "none"
    assert rows["CR396-A"]["words_status"] == "approved"  # Flowmerce's own words
    assert out["winners"][0]["drafting"] is True
    assert out["cap"] == {"week_usd": 0.4, "limit_usd": 6.0}  # 9 Dec: the first week's $6


def test_only_this_sheet_s_saved_rows_are_read(db: FakeDb) -> None:
    db.rows["video:CR1-C"] = {"item_id": "video:CR1-C", "owner": "old winner"}
    versions.briefs("ridhi", "video", TODAY)
    (asked,) = db.asked
    ids = dict(asked)["item_id"]
    assert ids.startswith("in.(") and "video:CR396-C" in ids and "CR1-C" not in ids


def test_a_database_that_does_not_answer_does_not_ask_for_the_sql_file(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(brand: str, ids: list[str]) -> dict[str, Any]:
        raise SupabaseError("timeout", "no answer")

    monkeypatch.setattr(versions, "_saved", down)
    note = versions.briefs("ridhi", "video", TODAY)["saving_note"]
    assert "reload the page" in note and "sql" not in note


def test_old_sale_words_in_the_winner_are_flagged(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert versions.briefs("ridhi", "video", TODAY)["winners"][0]["warnings"] == []
    rows = [ad("CR396")]
    old = {"id-CR396": {**EXTRA, "headline": "Black Friday: 46% off"}}
    monkeypatch.setattr(versions, "_sheet", lambda b, k, t: vb.build(k, rows, old, CONTEXT))
    assert versions.briefs("ridhi", "video", TODAY)["winners"][0]["warnings"]


def test_a_save_sends_and_returns_only_the_changed_fields(db: FakeDb) -> None:
    out = versions.save("ridhi", "video:CR396-C", {"owner": "Asha"}, "x")
    assert set(out) == {"item_id", "updated_at", "owner"} and out["owner"] == "Asha"
    assert set(db.sent[0]) == {"store", "item_id", "kind", "owner", "updated_by", "updated_at"}
    assert db.history[0]["owner"] == "Asha" and db.history[0]["by_user"] == "x"


def test_a_version_already_in_meta_stays_uploaded_after_a_save(db: FakeDb) -> None:
    rows = [ad("CR396"), ad("CR396-C", 0, None)]
    versions._sheet = lambda b, k, t: sheet(k, rows)  # type: ignore[assignment]
    versions.save("ridhi", "video:CR396-C", {"owner": "Asha"}, "x")
    assert page_rows()["CR396-C"]["status"] == "uploaded"


def test_flowmerce_s_own_words_survive_a_save(db: FakeDb) -> None:
    versions.save("ridhi", "video:CR396-A", {"note": "Use the red one"}, "x")
    row = page_rows()["CR396-A"]
    assert row["words"] == "Print to use: Green Stripe" and row["words_status"] == "approved"
    assert row["note"] == "Use the red one"


def test_typed_words_are_a_draft_until_approved_as_seen(db: FakeDb) -> None:
    out = versions.save("ridhi", "video:CR396-C", {"words": "A new hook"}, "asha")
    assert (out["words_status"], out["words_by"]) == ("draft", "asha")
    seen = page_rows()["CR396-C"]["updated_at"]
    out = versions.save("ridhi", "video:CR396-C", {"approve": True, "seen": seen}, "owner")
    assert out["words_status"] == "approved" and out["approved_by"] == "owner"
    assert page_rows()["CR396-C"]["words_status"] == "approved"
    out = versions.save("ridhi", "video:CR396-C", {"words": "Changed again"}, "asha")
    assert out["words_status"] == "draft" and out["approved_by"] is None


def test_words_changed_since_the_page_opened_are_not_approved(db: FakeDb) -> None:
    versions.save("ridhi", "video:CR396-C", {"words": "First"}, "asha")
    seen = page_rows()["CR396-C"]["updated_at"]
    db.rows["video:CR396-C"].update(words="Someone else's", updated_at="later")
    with pytest.raises(versions.InputError, match="changed since this page opened"):
        versions.save("ridhi", "video:CR396-C", {"approve": True, "seen": seen}, "owner")
    assert db.rows["video:CR396-C"]["words_status"] == "draft"


def test_with_the_claims_guard_an_unconfirmed_claim_cannot_be_approved(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ADS_CLAIMS_GUARD", "on")
    monkeypatch.setattr(versions, "_confirmed_claims", lambda brand: frozenset())
    monkeypatch.setattr(versions, "_live_offer_quietly", lambda brand: None)
    versions.save("ridhi", "video:CR396-C", {"words": "Free US shipping, now $36.99"}, "asha")
    seen = page_rows()["CR396-C"]["updated_at"]
    with pytest.raises(versions.InputError, match="CR396-C cannot be approved yet: Says free"):
        versions.save("ridhi", "video:CR396-C", {"approve": True, "seen": seen}, "owner")
    assert db.rows["video:CR396-C"]["words_status"] == "draft"
    # Once the owner confirms free shipping for the brand, the same words can be approved.
    monkeypatch.setattr(versions, "_confirmed_claims", lambda brand: frozenset({"free_shipping"}))
    out = versions.save("ridhi", "video:CR396-C", {"approve": True, "seen": seen}, "owner")
    assert out["words_status"] == "approved"


def test_the_same_moment_written_another_way_is_refused_not_passed(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ADS_CLAIMS_GUARD", "on")
    monkeypatch.setattr(versions, "_confirmed_claims", lambda brand: frozenset())
    monkeypatch.setattr(versions, "_live_offer_quietly", lambda brand: None)
    versions.save("ridhi", "video:CR396-C", {"words": "Free US shipping"}, "asha")
    seen = page_rows()["CR396-C"]["updated_at"] + " "  # a hand-made request
    with pytest.raises(versions.InputError, match="changed since this page opened"):
        versions.save("ridhi", "video:CR396-C", {"approve": True, "seen": seen}, "owner")


def test_a_video_brief_and_its_approval_judge_the_live_offer_alike(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ADS_CLAIMS_GUARD", "on")
    monkeypatch.setattr(versions, "_confirmed_claims", lambda brand: frozenset())
    monkeypatch.setattr(versions, "_live_offer_quietly", lambda brand: "45% off sitewide")
    versions.save("ridhi", "video:CR396-C", {"words": "Now 45% off"}, "asha")
    row = page_rows()["CR396-C"]
    assert not any("45%" in p and "product" in p for p in row["problems"])
    out = versions.save("ridhi", "video:CR396-C", {"approve": True, "seen": row["updated_at"]}, "o")
    assert out["words_status"] == "approved"


def test_without_the_claims_guard_a_claim_is_only_a_warning(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ADS_CLAIMS_GUARD", raising=False)  # whatever the local .env says
    versions.save("ridhi", "video:CR396-C", {"words": "Free US shipping"}, "asha")
    row = page_rows()["CR396-C"]
    assert row["problems"]
    out = versions.save("ridhi", "video:CR396-C", {"approve": True, "seen": row["updated_at"]}, "o")
    assert out["words_status"] == "approved"


def test_cleared_words_cannot_be_approved(db: FakeDb) -> None:
    versions.save("ridhi", "video:CR396-C", {"words": "First"}, "asha")
    versions.save("ridhi", "video:CR396-C", {"words": ""}, "asha")
    seen = page_rows()["CR396-C"]["updated_at"]
    with pytest.raises(versions.InputError, match="or there are none"):
        versions.save("ridhi", "video:CR396-C", {"approve": True, "seen": seen}, "owner")


@pytest.mark.parametrize(
    ("item_id", "change", "words"),
    [
        ("launch:1", {"status": "done"}, "Unknown brief row"),
        ("video:CR396 C", {"status": "done"}, "Unknown brief row"),
        ("video:CR396-C", {"status": "finished"}, "status must be one of"),
        ("video:CR396-C", {"due_date": "12/12/2026"}, "YYYY-MM-DD"),
        ("video:CR396-C", {"owner": "x" * 101}, "longer than 100"),
        ("video:CR396-C", {"approve": "yes", "seen": "t"}, "Approve on its own"),
        ("video:CR396-C", {"approve": True, "words": "x"}, "Approve on its own"),
        ("video:CR396-C", {"approve": True}, "no words to approve"),
        ("video:CR396-C", {"colour": "red"}, "Unknown field"),
        ("video:CR396-C", {}, "Send what to change"),
    ],
)
def test_bad_saves_are_refused(
    db: FakeDb, item_id: str, change: dict[str, Any], words: str
) -> None:
    with pytest.raises(versions.InputError, match=words):
        versions.save("ridhi", item_id, change, "x")


def test_saving_before_the_table_exists_names_the_file(db: FakeDb) -> None:
    db.missing = True
    with pytest.raises(versions.NotReadyError, match="creative_versions.sql"):
        versions.save("ridhi", "video:CR396-C", {"status": "done"}, "x")


def test_a_missing_history_line_does_not_undo_a_stored_save(db: FakeDb) -> None:
    db.history_down = True
    out = versions.save("ridhi", "video:CR396-C", {"status": "done"}, "x")
    assert out["status"] == "done" and db.rows["video:CR396-C"]["status"] == "done"


class Calls:
    def __init__(self) -> None:
        self.n = 0
        self.asked: list[str] = []
        self.recorded: list[str] = []


@pytest.fixture
def claude_calls(db: FakeDb, monkeypatch: pytest.MonkeyPatch) -> Calls:
    calls = Calls()

    def fake(system: str, prompt: str, *_a: Any, **_k: Any) -> tuple[dict[str, Any], str]:
        calls.n += 1
        asked = [line[2:].split(":")[0] for line in prompt.splitlines() if line.startswith("- CR")]
        calls.asked = asked
        return {"rows": [{"version_id": v, "words": f"Words for {v}"} for v in asked]}, "m"

    monkeypatch.setattr(versions.claude, "_structured", fake)
    monkeypatch.setattr(versions.claude, "take_usage", lambda: {"model": "m"})
    monkeypatch.setattr(versions.ai_budget, "check", lambda kind: None)
    monkeypatch.setattr(
        versions.ai_budget,
        "record",
        lambda usage, brand, kind, job_id=None: calls.recorded.append(kind) or 0.1,
    )
    return calls


def test_drafting_fills_only_rows_with_no_words(db: FakeDb, claude_calls: Calls) -> None:
    versions.save("ridhi", "video:CR396-D", {"words": "Typed by Asha"}, "asha")
    versions.save("ridhi", "video:CR396-E", {"owner": "Ravi"}, "x")  # a row, but no words
    block = versions.draft("ridhi", "video", "CR396", "asha", TODAY)
    assert sorted(claude_calls.asked) == ["CR396-C", "CR396-E", "CR396-F", "CR396-H"]
    rows = rows_of(block)
    assert rows["CR396-D"]["words"] == "Typed by Asha"  # a person's draft is never replaced
    assert rows["CR396-C"]["words_status"] == "draft" and rows["CR396-C"]["words_from"] == "claude"
    assert rows["CR396-E"]["owner"] == "Ravi" and rows["CR396-E"]["words"] == "Words for CR396-E"
    assert block["drafting"] is False
    assert claude_calls.recorded == [vw.WORDS_KIND]


def test_a_second_press_spends_nothing(db: FakeDb, claude_calls: Calls) -> None:
    versions.draft("ridhi", "video", "CR396", "asha", TODAY)
    versions.draft("ridhi", "video", "CR396", "asha", TODAY)
    assert claude_calls.n == 1 and claude_calls.recorded == [vw.WORDS_KIND]


def test_words_typed_while_claude_works_are_kept(
    db: FakeDb, claude_calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = versions.draft_words

    def slow(brand: str, block: dict[str, Any], rows: list[dict[str, Any]], today: date) -> Any:
        out = original(brand, block, rows, today)
        db.rows["video:CR396-C"] = {
            "item_id": "video:CR396-C",
            "words": "Asha's",
            "updated_at": "t",
        }
        return out

    monkeypatch.setattr(versions, "draft_words", slow)
    versions.draft("ridhi", "video", "CR396", "asha", TODAY)
    assert db.rows["video:CR396-C"]["words"] == "Asha's"


def test_nothing_is_spent_when_saving_is_not_ready(db: FakeDb, claude_calls: Calls) -> None:
    db.missing = True
    with pytest.raises(versions.NotReadyError):
        versions.draft("ridhi", "video", "CR396", "asha", TODAY)
    assert claude_calls.n == 0


def test_the_weekly_cap_stops_drafting(
    db: FakeDb, claude_calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(versions.agent_budget, "spent", lambda kinds, brand=None: 6.0)
    with pytest.raises(HttpError) as e:
        versions.draft("ridhi", "video", "CR396", "asha", TODAY)
    assert e.value.status == 429 and claude_calls.n == 0


@pytest.mark.parametrize(
    ("today", "cap"),
    [(date(2026, 12, 7), 6.0), (date(2026, 12, 13), 6.0), (date(2026, 12, 14), 3.0)],
)
def test_the_first_week_has_six_dollars_then_three(today: date, cap: float) -> None:
    """Work-lists decision 7: Monday 7 to Sunday 13 Dec writes the whole list once."""
    assert vw.weekly_cap(today) == cap


def test_a_failed_call_is_still_recorded(
    db: FakeDb, claude_calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_a: Any, **_k: Any) -> tuple[dict[str, Any], str]:
        raise versions.claude.ClaudeError("overloaded", "server")

    monkeypatch.setattr(versions.claude, "_structured", broken)
    with pytest.raises(versions.claude.ClaudeError):
        versions.draft("ridhi", "video", "CR396", "asha", TODAY)
    assert claude_calls.recorded == [vw.WORDS_KIND] and db.sent == []


def test_an_unknown_winner_is_refused(db: FakeDb, claude_calls: Calls) -> None:
    with pytest.raises(versions.InputError, match="not on the video briefs"):
        versions.draft("ridhi", "video", "CR1", "asha", TODAY)


def test_print_swaps_are_other_active_prints_of_the_collection_at_most_two() -> None:
    collection = {"product_handles": ["winner", "off", "green", "grey", "red"]}
    by_handle = {
        "winner": {"title": "Winner", "active": True},
        "off": {"title": "Retired", "active": False},
        "green": {"title": "Green Stripe", "active": True},
        "grey": {"title": "Grey Stripe"},
        "red": {"title": "Red Stripe", "active": True},
    }
    assert versions._swaps("winner", collection, by_handle) == ["Green Stripe", "Grey Stripe"]
    assert versions._swaps("winner", None, by_handle) == []


def test_words_typed_into_an_existing_row_while_claude_works_are_kept(
    db: FakeDb, claude_calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    versions.save("ridhi", "video:CR396-C", {"owner": "Asha"}, "x")
    original = versions.draft_words

    def slow(brand: str, block: dict[str, Any], rows: list[dict[str, Any]], today: date) -> Any:
        out = original(brand, block, rows, today)
        versions.save("ridhi", "video:CR396-C", {"words": "Asha's"}, "asha")
        return out

    monkeypatch.setattr(versions, "draft_words", slow)
    versions.draft("ridhi", "video", "CR396", "asha", TODAY)
    assert db.rows["video:CR396-C"]["words"] == "Asha's"
    assert db.rows["video:CR396-D"]["words"] == "Words for CR396-D"


# ------------------------------------------------------------------ part B (owner, 10 Dec 2026)
def every_ad(
    code: str, purchases: float, roas: float, spend: float = 1000.0, **extra: Any
) -> dict[str, Any]:
    """One ad as Ads' every_ad_lifetime gives it: any status, lifetime totals with value."""
    row = ad(code, **extra)
    row["lifetime"] = {"spend": spend, "purchases": purchases, "value": spend * roas, "roas": roas}
    return row


def sheet_with(kind: str, ads: list[dict[str, Any]], **context: Any) -> dict[str, Any]:
    extras = {a["id"]: EXTRA | {"product_handle": "scallop"} for a in ads}
    return vb.build(kind, ads, extras, CONTEXT | context)


def test_a_creative_wins_with_its_paused_copies_added_up() -> None:
    """CR155: its live copy alone (6 at 1.80) loses, its paused testing copy (138 at 2.55) wins;
    added up (6 + 138 purchases, $5,700 of sales for $2,300) they win, and the brief shows the
    live copy."""
    live = ad("CR155", 6, 1.8, id="live")
    every = [
        every_ad("CR155", 6, 1.8, spend=500.0, id="live"),
        every_ad("CR155", 138, 2.55, spend=1800.0, id="old", status="PAUSED"),
    ]
    (block,) = sheet_with(vb.VIDEO, [live], every_ad=every)["winners"]
    assert block["ad_id"] == "live"
    assert block["results"]["creative"] == {"purchases": 144, "roas": 2.39}
    assert block["results"]["lifetime"] == {"purchases": 6, "roas": 1.8}


def test_copies_that_lose_added_up_get_no_brief_unless_picked_by_hand() -> None:
    every = [every_ad("CR420", 704, 1.71)]
    assert sheet_with(vb.VIDEO, [ad("CR420", 704, 1.71)], every_ad=every)["winners"] == []
    picked = sheet_with(vb.VIDEO, [ad("CR420", 704, 1.71)], every_ad=every, picked={"id-CR420"})
    (block,) = picked["winners"]
    assert block["picked"] is True


def figures(ad_id: str, purchases: float, roas: float | None, spend: float = 100) -> dict[str, Any]:
    """An ad's last 30 days and, the same, its life."""
    sold = {"purchases": purchases, "roas": roas, "spend": spend}
    return {"id": ad_id, "lifetime": sold, **sold}


@pytest.mark.parametrize(
    ("life", "last_30", "won"),
    [
        ([(10, WIN)], [], True),
        ([(9, WIN)], [], False),
        ([(10, WIN - 0.01)], [], False),
        ([(244, WIN - 0.01)], [(169, WIN)], True),  # CR420: under the target over its life
        ([(40, 1.5)], [(8, 3.0), (8, 3.0)], True),  # its copies win added up
        ([(10, 0.86)], [(1, 9.0)], False),  # one lucky sale is not a win
        ([(0, None)], [], False),
        ([], [], False),
    ],
)
def test_an_ad_has_won_over_its_life_or_the_last_30_days(
    life: list[Any], last_30: list[Any], won: bool
) -> None:
    every = [figures(str(n), *f) for n, f in enumerate(life)]
    recent = [figures(str(n), *f) for n, f in enumerate(last_30)]
    copies = {"0", "1"}
    others = [figures("other", 500, 9.0)]
    assert brief_winners.has_won(copies, every + others, recent + others, WIN) is won


def test_the_board_judges_an_ad_with_its_copies_as_winners_does(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sold = {  # id: the ad's name, its headline, purchases, ROAS
        "parent": ("CR396 | Stripe Tablecloth", "Stripes", 300, 3.0),
        "remake": ("CR396-C | Stripe Tablecloth", "Stripes", 12, 0.5),
        "copy1": ("CR9 | Round Tablecloth", "Round", 8, 3.0),
        "copy2": ("CR9 | Round Tablecloth | 01-Dec-26", "Round", 8, 3.0),
        "quilt": ("CR491 | Quilt", "Warm", 50, 4.0),
        "cloth": ("CR491 | Tablecloth", "Table", 12, 0.6),
        "gone": ("CR77 | Tablecloth", "Not in the store's list", 12, 3.0),
        "nameless": ("", "", 200, 4.0),
        "nameless2": ("", "", 12, 0.5),
    }
    ads = [
        ad(name.split(" ")[0], purchases, roas)
        | {"id": i, "name": name, "purchases": purchases, "roas": roas, "spend": 100.0}
        for i, (name, _, purchases, roas) in sold.items()
    ]
    store = {
        i: {"name": name, "format": "video", "headline": headline}
        for i, (name, headline, _, _) in sold.items()
        if i != "gone"
    }
    context = CONTEXT | {"every_ad": ads, "win_roas": WIN, "live_offer": None}
    monkeypatch.setattr(versions, "_facts", lambda *_: (ads, {}, context))
    monkeypatch.setattr(versions, "_confirmed_claims", lambda _: frozenset())
    monkeypatch.setattr(tagging, "store_ads", lambda _: store)
    won = {
        i: b["won"]
        for i in sold
        for b in versions._blocks("ridhi", date(2026, 12, 22), {i})
        if b["ad_id"] == i
    }
    assert won == {
        "parent": True,
        "remake": False,  # a remake that loses is not saved by the ad it was made from
        "copy1": True,  # 8 + 8 purchases
        "copy2": True,
        "quilt": True,
        "cloth": False,  # the same code, another product
        "gone": True,
        "nameless": True,
        "nameless2": False,  # two ads without a name are not copies
    }


def board_of(
    monkeypatch: pytest.MonkeyPatch, sold: dict[str, tuple[str, int, float]], picked: set[str]
) -> dict[str, tuple[str, bool]]:
    """The ad the board shows per code, and whether it won. `sold`: id -> name, purchases, ROAS."""
    ads = [
        ad(name.split(" ")[0], n, roas)
        | {"id": i, "name": name, "purchases": 0, "roas": None, "spend": 0.0}
        for i, (name, n, roas) in sold.items()
    ]
    for a in ads:
        a["lifetime"]["spend"] = 100.0 * a["lifetime"]["purchases"]
    store = {i: {"name": s[0], "format": "video", "headline": "Same"} for i, s in sold.items()}
    context = CONTEXT | {"every_ad": ads, "win_roas": WIN, "live_offer": None}
    monkeypatch.setattr(versions, "_facts", lambda *_: (ads, {}, context))
    monkeypatch.setattr(versions, "_confirmed_claims", lambda _: frozenset())
    monkeypatch.setattr(versions, "_picked_quietly", lambda *_: picked)
    monkeypatch.setattr(tagging, "store_ads", lambda _: store)
    found = [b for b in versions._blocks("ridhi", TODAY, None) if not b.get("cross")]
    assert len({b["creative"] for b in found}) == len(found), "one ad per code"
    return {b["creative"]: (b["ad_id"], b["won"]) for b in found}


# As on Ridhi, 22 Dec 2026: the ad of CR13 with the most sales is under the target, another won.
CR13 = {
    "blue": ("CR13 | Mix Blue Reel", 44, 2.07),
    "review": ("CR13 | Review | Rectangle Tablecloth", 39, 2.78),
    "small": ("CR13 | Square Tablecloth", 12, 2.9),
}


def test_the_board_shows_the_ad_of_a_code_that_won(monkeypatch: pytest.MonkeyPatch) -> None:
    good = {"best": ("CR5 | Quilt", 50, 3.0), "less": ("CR5 | Tablecloth", 20, 4.0)}
    found = board_of(monkeypatch, CR13 | good, set())
    assert found == {"CR13": ("review", True), "CR5": ("best", True)}


def test_a_code_that_wins_only_added_up_shows_no_winner(monkeypatch: pytest.MonkeyPatch) -> None:
    sold = {"round": ("CR58 | Round Tablecloth", 9, 2.79), "other": ("CR58 | Quilt", 3, 2.8)}
    assert board_of(monkeypatch, sold, set()) == {"CR58": ("round", False)}


def test_an_ad_picked_by_hand_is_not_replaced(monkeypatch: pytest.MonkeyPatch) -> None:
    assert board_of(monkeypatch, CR13, {"blue"}) == {"CR13": ("blue", False)}


@pytest.mark.parametrize(
    ("ad_id", "words"),
    [
        ("blue", "For the blue reel"),  # the ad the brief page shows
        ("copy", "For the blue reel"),  # the same video, another ad
        ("review", None),  # the same code, another video
    ],
)
def test_words_saved_for_one_ad_do_not_start_the_card_of_another(
    monkeypatch: pytest.MonkeyPatch, ad_id: str, words: str | None
) -> None:
    copy = {"copy": ("CR13 | Mix Blue Reel | 29-July-26", 1, 1.0)}
    ids = {"blue": "1", "copy": "2", "review": "3", "small": "4"}
    board_of(monkeypatch, {ids[k]: v for k, v in (CR13 | copy).items()}, set())
    monkeypatch.setattr(versions, "_today", lambda _: TODAY)
    saved = {"words": "For the blue reel", "words_status": "approved", "words_by": "asha"}
    monkeypatch.setattr(versions, "_saved_quietly", lambda _b, i: ({i[0]: saved}, "ready"))
    (block,) = [b for b in versions.blocks_of("ridhi", ids[ad_id]) if not b.get("cross")]
    item = next(r["item_id"] for r in block["rows"] if r["type"] == "hook_text")
    _block, row = versions.one_version("ridhi", item, ids[ad_id])
    assert row["words"] == words
    assert row["words_status"] == ("approved" if words else "none")


def test_the_only_ad_of_a_code_keeps_its_words_once_it_left_the_briefs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sold = {"1": ("CR700 | Quilt", 20, 1.9), "2": ("CR700 | Quilt | Copy of 1", 1, 1.0)}
    sold["9"] = ("CR701 | Quilt", 50, 3.0)
    assert "CR700" not in board_of(monkeypatch, sold, set()), "not on the briefs"
    monkeypatch.setattr(versions, "_today", lambda _: TODAY)
    saved = {"words": "For the quilt", "words_status": "approved", "words_by": "asha"}
    monkeypatch.setattr(versions, "_saved_quietly", lambda _b, i: ({i[0]: saved}, "ready"))
    _block, row = versions.one_version("ridhi", "video:CR700-C", "1")
    assert row["words"] == "For the quilt"


def test_every_static_row_changes_its_offer_to_the_live_offer() -> None:
    rows = [ad("CR7", format="image", video=None)]
    out = sheet_with(vb.STATIC, rows, live_offer="Up to 50% off with code XMAS")
    cells = [r["cells"]["offer"] for b in out["winners"] for r in b["rows"]]
    assert cells and all(c["change"] for c in cells)
    assert all(c["text"] == "CHANGE → the live offer: Up to 50% off with code XMAS" for c in cells)


def test_without_a_live_offer_a_static_says_where_to_fill_it_in() -> None:
    out = sheet_with(vb.STATIC, [ad("CR7", format="image", video=None)])
    (block,) = out["winners"]
    assert block["live_offer"] is None
    assert all("Ads > Rules" in r["cells"]["offer"]["text"] for r in block["rows"])


def test_each_page_gets_one_row_from_the_other_kind_s_winners() -> None:
    rows = [ad("CR1"), ad("CR7", format="image", video=None)]
    video = {b["code"]: b for b in sheet_with(vb.VIDEO, rows)["winners"]}
    static = {b["code"]: b for b in sheet_with(vb.STATIC, rows)["winners"]}
    assert video["CR7"]["cross"] and [r["version_id"] for r in video["CR7"]["rows"]] == ["CR7-M"]
    assert static["CR1"]["cross"] and [r["version_id"] for r in static["CR1"]["rows"]] == ["CR1-V"]
    assert not video["CR1"].get("cross") and len(video["CR1"]["rows"]) > 1


def test_an_ad_made_for_the_sale_gets_a_live_offer_version_first() -> None:
    sale = ad("CR445", 2, 0.9, name="CR445 | BFS | Quilt")  # not a winner: a block of its own
    winner = ad("CR1", name="CR1 | Black Friday 40% | Quilt")
    out = {b["code"]: b for b in sheet_with(vb.VIDEO, [sale, winner])["winners"]}
    assert out["CR445"]["sale_only"] and [r["version_id"] for r in out["CR445"]["rows"]] == [
        "CR445-X"
    ]
    assert out["CR1"]["rows"][0]["version_id"] == "CR1-X"
    assert out["CR1"]["rows"][0]["words_by"] == "claude"
    assert sum(r["type"] == "christmas" for r in out["CR1"]["rows"]) == 1


def test_the_sale_row_is_named_for_the_live_offer_on_both_pages() -> None:
    """Owner, 29 Dec 2026: the row was called "Christmas version", which was out of date once
    Christmas had passed. Its type stays "christmas": the board's rule is keyed by it."""
    video = sheet_with(vb.VIDEO, [ad("CR445", name="CR445 | BFS | Quilt")])["winners"]
    picture = ad("CR449", format="image", video=None, name="CR449 | Cyber Monday | Quilt")
    static = sheet_with(vb.STATIC, [picture])["winners"]
    for blocks in (video, static):
        (row,) = [r for b in blocks for r in b["rows"] if r["type"] == "christmas"]
        assert row["label"] == "Live offer version (the sale it was made for is over)"
        assert row["version_id"].endswith("-X"), "the file's code is unchanged"


def test_no_row_on_the_brief_pages_is_named_after_christmas() -> None:
    sale_video = ad("CR445", name="CR445 | Black Friday | Quilt")
    sale_picture = ad("CR449", format="image", video=None, name="CR449 | Thanksgiving | Quilt")
    for kind in (vb.VIDEO, vb.STATIC):
        blocks = sheet_with(kind, [sale_video, sale_picture, ad("CR1")])["winners"]
        labels = [r["label"] for b in blocks for r in b["rows"]]
        assert labels, "the pages list rows"
        assert not [name for name in labels if "christmas" in name.lower()]


def test_the_winner_header_carries_ad_id_links_hooks_tested_and_its_funnel_groups() -> None:
    rows = [ad("CR1"), ad("CR1-C", id="v1"), ad("CR2", 3, 1.0, id="other")]
    out = sheet_with(
        vb.VIDEO, rows, account_id="123", links={"id-CR1": "https://ridhi.example/p/scallop"}
    )
    block = next(b for b in out["winners"] if b["code"] == "CR1")
    assert block["ads_manager"].endswith("act=123&selected_ad_ids=id-CR1")
    assert block["landing_page"] == "https://ridhi.example/p/scallop"
    assert sorted(block["funnel_ads"]["creative"]) == ["id-CR1", "v1"]
    assert sorted(block["funnel_ads"]["product"]) == ["id-CR1", "other", "v1"]
    assert block["hooks_tested"] == 0  # the rows carry no opening words


def test_hooks_tested_counts_the_product_s_different_openings() -> None:
    rows = [
        ad("CR1", opening="soft as a cloud"),
        ad("CR2", 3, 1.0, id="b", opening="made in jaipur"),
        ad("CR3", 3, 1.0, id="c", opening="soft as a cloud"),
    ]
    block = next(b for b in sheet_with(vb.VIDEO, rows)["winners"] if b["code"] == "CR1")
    assert block["hooks_tested"] == 2


def test_a_carousel_of_videos_shows_its_video_figures_on_the_static_page() -> None:
    carousel = ad("CR8", format="image", video={**ad("x")["video"], "sheet_hook_rate": 31.0})
    (block,) = sheet_with(vb.STATIC, [carousel])["winners"]
    assert block["video"]["hook_rate"] == 31.0


def test_an_image_ad_has_no_video_figures() -> None:
    (block,) = sheet_with(vb.STATIC, [ad("CR7", format="image", video=None)])["winners"]
    assert block["video"] is None and block["weak"] == []


def test_the_hold_rate_is_the_sheet_s_when_thruplays_are_there() -> None:
    v = ad("x")["video"]
    rows = [
        ad("CR1", video=v | {"hold_rate": 12.0}),
        ad("CR2", video=v | {"hold_rate": 12.0}),
        ad("CR9", video=v | {"hold_rate": 4.0}),
    ]
    block = next(b for b in sheet(ads=rows)["winners"] if b["code"] == "CR9")
    assert "hold" in block["weak"] and block["video"]["hold_rate"] == 4.0
    assert block["video"]["usual_hold_rate"] == 12.0


def test_a_static_cannot_be_drafted_before_the_live_offer_is_filled_in(
    db: FakeDb, claude_calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(versions, "_live_offer_quietly", lambda brand: None)
    page = versions.briefs("ridhi", "static", TODAY)
    assert all(not b["drafting"] for b in page["winners"])


def test_ads_tagged_by_collection_only_group_by_the_title_they_show() -> None:
    """Many Ridhi ads carry a collection, not a product tag (10 Dec 2026): they still count."""
    from flowmerce.modules.creative import brief_winners

    product_of = brief_winners.product_of
    assert product_of({"product_handle": "scallop", "product_title": "X"}) == "scallop"
    assert product_of({"product_title": "Piping Scallop Stripe"}) == "Piping Scallop Stripe"
    assert product_of({}) is None
    rows = [ad("CR1", opening="soft"), ad("CR2", 3, 1.0, id="b", opening="gift")]
    extras = {"id-CR1": {"product_title": "Scallop"}, "b": {"product_title": "Scallop"}}
    assert brief_winners.hooks_by_product(rows, extras) == {"Scallop": 2}
    assert sorted(brief_winners.group_ids(rows[0], rows, extras)["product"]) == ["b", "id-CR1"]


# ------------------------------------------------------------------ hand picks ("Brief this ad")
def test_hand_picks_stay_outside_the_thirty_winner_cut() -> None:
    every = [every_ad(f"CR{n}", 50, 3.0, id=f"w{n}") for n in range(35)]
    every.append(every_ad("CR999", 1, 0.5, id="mine"))  # far too few sales to win
    found = vb.pick_winners(vb.VIDEO, every, WIN)
    assert len(found) == 30
    shown = brief_winners.pick(vb.VIDEO, every, {}, WIN, {"mine"})
    assert len(shown) == 31 and shown[-1]["id"] == "mine" and shown[-1]["picked"] is True


def test_a_hand_pick_shows_the_ad_that_was_picked_so_take_off_names_it() -> None:
    every = [
        every_ad("CR5", 40, 3.0, id="live"),
        every_ad("CR5", 2, 1.0, id="old", status="PAUSED"),
    ]
    (row,) = brief_winners.pick(vb.VIDEO, every, {}, WIN, {"old"})
    assert (row["id"], row["picked"], row["creative_total"]["purchases"]) == ("old", True, 42)


@pytest.mark.parametrize(
    ("extra", "why"),
    [({"format": "image"}, "static ad"), ({"campaign_type": "catalog"}, "catalogue ad")],
)
def test_a_pick_this_page_could_never_show_is_refused_with_the_reason(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch, extra: dict[str, Any], why: str
) -> None:
    every = [every_ad("CR7", 1, 1.0, id="123", **extra)]
    monkeypatch.setattr(ads_service, "every_ad_lifetime", lambda brand: {"ads": every})
    with pytest.raises(InputError, match=why):
        versions.pick("ridhi", "video", "123", True, "asha")
    assert db.rows == {}


@pytest.mark.parametrize("ad_id", ["999", "abc", "12 34", ""])
def test_an_unknown_or_badly_typed_ad_id_is_refused(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch, ad_id: str
) -> None:
    monkeypatch.setattr(ads_service, "every_ad_lifetime", lambda brand: {"ads": []})
    with pytest.raises(InputError, match="Ad"):
        versions.pick("ridhi", "video", ad_id, True, "asha")
    assert db.rows == {}


def test_a_pick_saved_twice_is_one_row_and_taking_it_off_removes_it(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    every = [every_ad("CR7", 1, 1.0, id="123")]
    monkeypatch.setattr(ads_service, "every_ad_lifetime", lambda brand: {"ads": every})
    for _ in range(2):
        assert versions.pick("ridhi", "video", "123", True, "asha")["picked"] is True
    assert list(db.rows) == ["video:pick-123"]
    assert versions.pick("ridhi", "video", "123", False, "asha")["picked"] is False
    assert db.rows == {}
    versions.pick("ridhi", "video", "123", False, "asha")  # taking it off twice is harmless


def test_picking_before_the_table_exists_says_what_to_run(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    db.missing = True
    every = [every_ad("CR7", 1, 1.0, id="123")]
    monkeypatch.setattr(ads_service, "every_ad_lifetime", lambda brand: {"ads": every})
    with pytest.raises(versions.NotReadyError):
        versions.pick("ridhi", "video", "123", True, "asha")


def test_picking_is_refused_while_the_briefs_are_switched_off(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CREATIVE_VERSION_BRIEFS", "off")
    with pytest.raises(versions.NotReadyError):
        versions.pick("ridhi", "video", "123", True, "asha")


def test_with_creative_in_dollars_the_briefs_show_no_rupee_bracket(
    db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Creative Strategist in US dollars (owner, 11 Dec 2026): "$120", not "$120 (₹…)".
    monkeypatch.setattr(versions, "_rupees", lambda today: 88.0)
    monkeypatch.setenv("CREATIVE_IN_DOLLARS", "on")
    assert versions.briefs("ridhi", "video", TODAY)["inr_rate"] is None
    monkeypatch.setenv("CREATIVE_IN_DOLLARS", "off")
    assert versions.briefs("ridhi", "video", TODAY)["inr_rate"] == 88.0


# ------------------------------------------------------------------ for the To make board
@pytest.fixture
def facts(db: FakeDb, monkeypatch: pytest.MonkeyPatch) -> FakeDb:
    from flowmerce.modules.creative import tagging

    ads = [
        ad("CR396", id="11", name="CR396 | Black Friday | Tablecloth"),
        ad("CR7", 1, 0.4, id="12"),
        ad("CR396", id="13"),
    ]
    extras = {a["id"]: EXTRA | {"product_handle": "scallop"} for a in ads}
    context = CONTEXT | {"live_offer": "45% off", "links": {}, "account_id": None}
    context["every_ad"] = [every_ad("CR396", 40, 2.8, id="11"), every_ad("CR7", 1, 0.4, id="12")]
    monkeypatch.setattr(versions, "_facts", lambda brand, today: (ads, extras, dict(context)))
    # The brief page is built from the same ads as the board.
    monkeypatch.setattr(versions, "_sheet", lambda b, k, t: vb.build(k, ads, extras, context))
    monkeypatch.setattr(versions, "_confirmed_claims", lambda brand: frozenset())
    monkeypatch.setattr(versions, "_picked_quietly", lambda brand, kind: set())
    monkeypatch.setattr(tagging, "store_ads", lambda brand: {"11": {"thumbnail_url": "p11"}})
    return db


def test_the_board_gets_every_winner_with_its_picture_and_no_christmas(facts: FakeDb) -> None:
    ads, extras, context = versions._facts("ridhi", TODAY)
    offered = vb.build(vb.VIDEO, ads, extras, context | {"picked": set()})["winners"]
    assert any(r["type"] == "christmas" for b in offered for r in b["rows"]), "on the brief page"
    blocks = versions._blocks("ridhi", TODAY, None)
    assert "CR396" in {b["creative"] for b in blocks}
    assert "CR7" not in {b["creative"] for b in blocks}, "not a winner"
    assert all(r["type"] != "christmas" for b in blocks for r in b["rows"])
    own = next(b for b in blocks if b["ad_id"] == "11")
    assert (own["picture"], own["product_handle"], own["live_offer"]) == (
        "p11",
        "scallop",
        "45% off",
    )


def test_a_version_can_be_made_of_any_ad_somebody_chooses(facts: FakeDb) -> None:
    blocks = versions.blocks_of("ridhi", "12")
    assert blocks and {b["ad_id"] for b in blocks} == {"12"}
    with pytest.raises(versions.InputError, match="Unknown ad"):
        versions.blocks_of("ridhi", "12;drop")


def test_a_chosen_version_brings_the_words_the_team_saved(facts: FakeDb) -> None:
    versions.save("ridhi", "video:CR396-C", {"words": "Typed by Asha"}, "asha")
    block, row = versions.one_version("ridhi", "video:CR396-C", "11")
    assert (block["ad_id"], row["words"], row["words_status"]) == ("11", "Typed by Asha", "draft")
    with pytest.raises(versions.InputError, match="cannot be made"):
        versions.one_version("ridhi", "video:CR999-C", "11")


def test_the_ads_to_fix_bring_their_own_kinds_versions(facts: FakeDb) -> None:
    found = versions.blocks_to_fix("ridhi", ["12", "11"])
    assert set(found) == {"11", "12"}, "two at once, a loser among them"
    assert not any(b.get("cross") for b in found.values())
    assert "hook_first_shot" in {r["type"] for r in found["12"]["rows"]}
    assert set(versions.blocks_to_fix("ridhi", ["12"])) == {"12"}, "not the winners beside it"
    assert versions.blocks_to_fix("ridhi", []) == {}


def test_a_catalogue_ad_has_nothing_to_fix_it_with(
    facts: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    ads, extras, context = versions._facts("ridhi", TODAY)
    context["every_ad"] = [{**a, "campaign_type": "catalog"} for a in context["every_ad"]]
    monkeypatch.setattr(versions, "_facts", lambda *_: (ads, extras, context))
    assert versions.blocks_to_fix("ridhi", ["12"]) == {}


def test_many_versions_are_looked_up_in_parts_and_none_is_lost(
    facts: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(versions, "ID_CHUNK", 2)
    asked: list[str] = []

    class Rows:
        def select(self, _table: str, params: list[tuple[str, str]], **_: Any) -> Any:
            wanted = dict(params)["item_id"]
            asked.append(wanted)
            found = [] if wanted == "is.null" else wanted[4:-1].split(",")
            return SimpleNamespace(rows=[{"item_id": i} for i in found])

    monkeypatch.setattr(versions.products, "client", lambda: Rows())
    assert set(versions._saved("ridhi", ["a", "b", "c"])) == {"a", "b", "c"}
    assert asked == ["in.(a,b)", "in.(c)"]
    assert versions._saved("ridhi", []) == {} and asked[-1] == "is.null"
