"""The offer and claims guard (owner, 17 Dec 2026; docs/plans/ads-claims-guard.md): one list of
claims, confirmed per brand on Ads > Rules, used by the briefs, the Creative agent, Today, Checks
and CRO's homepage ideas."""

from __future__ import annotations

from typing import Any

import pytest

from flowmerce.modules.ads import claims_guard as g
from flowmerce.modules.ads import service, setup_checks
from flowmerce.modules.cro import homepage_claude


# ------------------------------------------------------------------ finding claims
@pytest.mark.parametrize(
    ("words", "key"),
    [
        ("Hand-quilted for your table", "hand_quilted"),
        ("Each one hand stitched", "hand_quilted"),
        ("Loved by 10,000+ customers", "customer_count"),
        ("Thousands of happy homes", "customer_count"),
        ("Free US shipping on every order", "free_shipping"),
        ("Ships free to the US", "free_shipping"),
        ("No customs fees to pay", "no_customs"),
        ("Duty-free to the US", "no_customs"),
        ("No import duties", "no_customs"),
        ("Now 45% off", "discount_46_45"),
        ("Rated 4.9/5 by our shoppers", "reviews"),
        ("Our customers say it is soft", "reviews"),
        ("Order by Dec 15 for Christmas", "date_promise"),
        ("It arrives in time for Christmas", "date_promise"),
        ("Last day to order", "date_promise"),
        # Reviewer, 17 Dec 2026: relative days and how long delivery takes are promises too.
        ("Ships by tomorrow", "date_promise"),
        ("Order today, delivered next week", "date_promise"),
        ("Arrives in 5 days", "date_promise"),
        ("Delivered in 7-10 business days", "date_promise"),
        ("Get it within two weeks", "date_promise"),
        ("Now 45 percent off", "discount_46_45"),
    ],
)
def test_each_claim_is_found_by_its_words(words: str, key: str) -> None:
    assert [c.key for c in g.unconfirmed(words)] == [key]


@pytest.mark.parametrize(
    "words",
    [
        "100% cotton, hand block printed in Jaipur",
        "Card 4/5: how to care for it",
        "Delivered by DHL from Jaipur",
        "Sorted in order by price",
        "Made to order, machine washable",
        "A custom size for your table",
        "Save 40% today",
        "Order today",
        "Ships within 3 days",
        "Shipped in a cotton bag",
        "Ready in 5 colours",
        "",
    ],
)
def test_near_misses_are_not_claims(words: str) -> None:
    assert g.unconfirmed(words) == []


# ------------------------------------------------------------------ confirming
def test_a_confirmed_claim_is_no_longer_a_problem_for_that_brand() -> None:
    words = "Free US shipping and hand-quilted"
    assert g.problems(words, {"free_shipping"}) == [
        "Says hand-quilted or hand-stitched: not confirmed."
    ]
    assert g.problems(words, {"free_shipping", "hand_quilted"}) == []


def test_a_date_promise_can_never_be_confirmed_here() -> None:
    assert g.problems("Arrives before Christmas", {"date_promise"}) == [
        'Says an order-by date or a delivery promise ("arrives before Christmas"): not allowed '
        "until a delivery date is set."
    ]


def test_the_live_offer_s_own_discount_is_the_offer_not_a_claim() -> None:
    assert g.problems("Now 45% off", live_offer="45% off sitewide") == []
    # A different one of the two is still a claim.
    assert g.problems("Now 46% off", live_offer="45% off sitewide")
    assert g.problems("45% off, then 46% off", live_offer="45% off sitewide")


@pytest.mark.parametrize(
    ("marks", "keys"),
    [
        ({"free_shipping": True, "reviews": False}, {"free_shipping"}),
        ({"date_promise": True}, set()),  # never confirmable
        ({"made_up": True}, set()),
        ({"free_shipping": "yes"}, set()),  # only a real true counts
        (None, set()),
        ([], set()),
    ],
)
def test_only_known_confirmable_true_marks_count(marks: Any, keys: set[str]) -> None:
    assert g.confirmed_keys(marks) == keys


def test_a_writer_is_told_what_it_may_and_may_not_claim() -> None:
    assert "Free shipping" not in " ".join(g.allowed_lines())
    assert g.allowed_lines({"free_shipping"})[-1].startswith("Free shipping")
    assert any(x.startswith("Free shipping") for x in g.forbidden_lines())
    assert not any(x.startswith("Free shipping") for x in g.forbidden_lines({"free_shipping"}))
    assert any(x.startswith("An order-by") for x in g.forbidden_lines({"date_promise"}))


def test_cro_judges_a_delivery_promise_with_the_same_words() -> None:
    assert homepage_claude.DEADLINE_WORDS is g.DATE_PROMISE


# ------------------------------------------------------------------ live ads (Checks, Today)
def test_a_live_ad_s_claims_are_fixes_with_what_to_do() -> None:
    found = setup_checks.claim_problems("Free US shipping, 10,000 customers", set(), None)
    assert [p["severity"] for p in found] == ["fix", "fix"]
    assert "Ads › Rules" in found[0]["fix"]
    assert setup_checks.claim_problems("Free US shipping", {"free_shipping"}, None) == []


# ------------------------------------------------------------------ the Rules list and saving
@pytest.fixture
def guard_on(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """The guard switched on, with a fake stored row the save writes back into."""
    monkeypatch.setenv("ADS_CLAIMS_GUARD", "on")
    stored: dict[str, Any] = {"claims": {"reviews": True}, "updated_by": "a", "updated_at": "t"}
    saved: list[dict[str, Any]] = []

    def set_facts(brand: str, changes: dict[str, Any], by: str) -> dict[str, Any]:
        saved.append({"brand": brand, "by": by, **changes})
        stored.update(changes)
        return stored

    monkeypatch.setattr(service.data, "claim_marks", lambda brand: dict(stored))
    monkeypatch.setattr(service.data, "set_offer_facts", set_facts)
    monkeypatch.setattr(service.data, "answer", lambda key, fn: fn())  # nothing kept in tests
    return {"stored": stored, "saved": saved}


def test_rules_list_every_claim_with_its_mark(guard_on: dict[str, Any]) -> None:
    out = service.claims_list("ridhi")
    assert out["ready"] is True
    marks = {i["key"]: i["confirmed"] for i in out["items"]}
    assert marks["reviews"] is True and marks["free_shipping"] is False
    locked = next(i for i in out["items"] if i["key"] == "date_promise")
    assert locked["confirmable"] is False and locked["why_locked"]


def test_saving_changes_only_the_claims_sent(guard_on: dict[str, Any]) -> None:
    service.save_claims("cpc", {"free_shipping": True}, "owner")
    assert guard_on["saved"] == [
        {"brand": "cpc", "by": "owner", "claims": {"reviews": True, "free_shipping": True}}
    ]
    service.save_claims("cpc", {"reviews": False}, "owner")
    assert guard_on["stored"]["claims"] == {"free_shipping": True}


@pytest.mark.parametrize(
    "changes",
    [{}, {"date_promise": True}, {"made_up": True}, {"reviews": "yes"}, ["reviews"]],
)
def test_a_wrong_save_is_refused_and_nothing_is_written(
    guard_on: dict[str, Any], changes: Any
) -> None:
    with pytest.raises(service.InputError):
        service.save_claims("ridhi", changes, "owner")
    assert guard_on["saved"] == []


def test_saving_before_the_sql_is_run_names_the_file(
    guard_on: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(brand: str) -> dict[str, Any]:
        raise service.SupabaseError("schema_missing", "Run new-database-sql/ads_claims.sql.")

    monkeypatch.setattr(service.data, "claim_marks", missing)
    assert service.confirmed_claims("ridhi") == frozenset()  # strictest: nothing confirmed
    out = service.claims_list("ridhi")
    assert (out["ready"], out["state"]) == (False, "missing")
    with pytest.raises(service.NotReadyError, match="ads_claims.sql"):
        service.save_claims("ridhi", {"free_shipping": True}, "owner")


def test_with_the_guard_off_nothing_is_confirmed_or_saved(
    guard_on: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ADS_CLAIMS_GUARD")
    assert service.confirmed_claims("ridhi") == frozenset()
    with pytest.raises(service.NotReadyError):
        service.save_claims("ridhi", {"free_shipping": True}, "owner")


def test_a_database_that_does_not_answer_is_not_told_to_run_the_sql(
    guard_on: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(brand: str) -> dict[str, Any]:
        raise service.SupabaseError("unreachable", "timed out")

    monkeypatch.setattr(service.data, "claim_marks", down)
    out = service.claims_list("ridhi")
    assert (out["ready"], out["state"]) == (False, "unreachable")
    with pytest.raises(service.SupabaseError):  # the page says the save failed, not "run the SQL"
        service.save_claims("ridhi", {"free_shipping": True}, "owner")


def test_a_failed_read_is_not_kept(
    guard_on: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    kept: dict[Any, Any] = {}

    def answer(key: Any, fn: Any) -> Any:
        if key not in kept:
            kept[key] = fn()  # like data.answer: an error raises before anything is kept
        return kept[key]

    calls = {"n": 0}

    def flaky(brand: str) -> dict[str, Any]:
        calls["n"] += 1
        if calls["n"] == 1:
            raise service.SupabaseError("unreachable", "timed out")
        return {"claims": {"reviews": True}, "updated_by": None, "updated_at": None}

    monkeypatch.setattr(service.data, "answer", answer)
    monkeypatch.setattr(service.data, "claim_marks", flaky)
    assert service.confirmed_claims("ridhi") == frozenset()
    assert service.confirmed_claims("ridhi") == {"reviews"}


def test_a_save_reads_the_stored_list_fresh_not_a_kept_copy(
    guard_on: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Another copy of Flowmerce ticked free shipping after this one kept its answer.
    monkeypatch.setattr(service, "_claim_marks_kept", lambda brand: {"claims": {}})
    guard_on["stored"]["claims"] = {"free_shipping": True}
    service.save_claims("ridhi", {"reviews": True}, "owner")
    assert guard_on["saved"][0]["claims"] == {"free_shipping": True, "reviews": True}
