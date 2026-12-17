"""Rules for specific ads on the Ads pages (owner, 17 Dec 2026; ADS_AD_RULES), on the Ads test
fake: the verdicts and the CBO budget use a rule's numbers, its conditions are Checks and Today
cards, and the Rules card saves, refuses and deletes. No network, no database.

The fake's ads: a1 in the CBO c_cbo (ad set s1); a2, a3 and a4 in the ABO c_abo (ad set s2). a4
has spent $150 in its life with no purchase, so the brand rules (test spend $110) say stop."""

from __future__ import annotations

from typing import Any

import pytest
from tests.unit.ads.test_checks_service import shop  # noqa: F401 - the Checks fixture
from tests.unit.ads.test_sync_service import FakeData

from flowmerce.modules.ads import data, service, today_service
from flowmerce.modules.shipping.supabase import SupabaseError

RULE_ID = "6f1c1b7e-0000-4000-8000-000000000001"


@pytest.fixture
def stored(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """ADS_AD_RULES on; the brand's stored rules are this list (the test fills it)."""
    monkeypatch.setenv("ADS_AD_RULES", "on")
    rows: list[dict[str, Any]] = []

    def save(brand: str, rule_id: str | None, rule: dict[str, Any], by: str, c: Any = None) -> Any:
        if rule_id is None:
            row = {"id": RULE_ID, **rule, "updated_by": by}
            rows.append(row)
            return row
        for row in rows:
            if row["id"] == rule_id:
                row.update(rule)
                return row
        return None

    def delete(brand: str, rule_id: str, c: Any = None) -> Any:
        for row in rows:
            if row["id"] == rule_id:
                rows.remove(row)
                return row
        return None

    monkeypatch.setattr(data, "ad_rules", lambda brand, c=None: [dict(r) for r in rows])
    monkeypatch.setattr(data, "save_ad_rule", save)
    monkeypatch.setattr(data, "delete_ad_rule", delete)
    return rows


def a_rule(kind: str, scope_id: str, **over: Any) -> dict[str, Any]:
    return {
        "id": RULE_ID,
        "name": "Slow quilt tests",
        "scope_kind": kind,
        "scope_id": scope_id,
        "numbers": {},
        "conditions": [],
        "action": None,
        "note": None,
        "enabled": True,
        **over,
    }


def verdict_of(ad_id: str) -> dict[str, Any]:
    out = service.creatives("ridhi", None, None)
    return next(a for a in out["ads"] if a["id"] == ad_id)


# ------------------------------------------------------------------ own numbers
def test_with_the_brand_rules_a4_is_stopped(fake: FakeData, stored: list[dict[str, Any]]) -> None:
    a4 = verdict_of("a4")
    assert a4["verdict"] == "stop" and a4["own_rules"] == []


def test_an_ad_rule_with_a_higher_test_spend_keeps_a4_in_test(
    fake: FakeData, stored: list[dict[str, Any]]
) -> None:
    stored.append(a_rule("ad", "a4", numbers={"test_spend": 200}))
    a4 = verdict_of("a4")
    assert a4["verdict"] == "testing" and "$200" in a4["reason"]
    assert a4["reason"].endswith("Own rule: \u201cSlow quilt tests\u201d.")
    assert a4["own_rules"] == [{"id": RULE_ID, "name": "Slow quilt tests"}]
    assert verdict_of("a3")["own_rules"] == []  # the other ads of the ad set keep the brand's


def test_an_ad_set_rule_covers_every_ad_in_it(fake: FakeData, stored: list[dict[str, Any]]) -> None:
    stored.append(a_rule("ad_set", "s2", numbers={"test_spend": 200}))
    assert {a: verdict_of(a)["own_rules"] != [] for a in ("a1", "a2", "a3", "a4")} == {
        "a1": False,
        "a2": True,
        "a3": True,
        "a4": True,
    }


def test_with_the_switch_off_every_ad_uses_the_brand_rules(
    fake: FakeData, stored: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    stored.append(a_rule("ad", "a4", numbers={"test_spend": 200}))
    monkeypatch.delenv("ADS_AD_RULES")
    assert verdict_of("a4")["verdict"] == "stop"


def test_rules_that_cannot_be_read_fall_back_to_the_brand_rules(
    fake: FakeData, stored: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(brand: str, c: Any = None) -> Any:
        raise SupabaseError("unreachable", "timed out")

    monkeypatch.setattr(data, "ad_rules", down)
    assert verdict_of("a4")["verdict"] == "stop"
    card = service.rules("ridhi")["ad_rules"]
    assert (card["ready"], card["state"], card["rules"]) == (False, "unreachable", [])


def test_a_campaign_rule_sets_its_cbo_size(fake: FakeData, stored: list[dict[str, Any]]) -> None:
    stored.append(a_rule("campaign", "c_cbo", numbers={"cbo_max_ads": 12}))
    out = service.campaigns("ridhi", "meta", None, None)
    cbo = next(r for r in out["campaigns"] if r["id"] == "c_cbo")
    assert cbo["health"]["max_ads"] == 12 and cbo["health"]["own_rules"][0]["id"] == RULE_ID


# ------------------------------------------------------------------ conditions
NO_SALE_AFTER_100 = [
    {"measure": "spend", "window": "life", "op": "above", "value": 100},
    {"measure": "purchases", "window": "life", "op": "below", "value": 1},
]


def test_a_rule_whose_conditions_hold_is_a_check_and_a_today_card(
    fake: FakeData,
    shop: dict[str, Any],  # noqa: F811
    stored: list[dict[str, Any]],
) -> None:
    rule = a_rule("line", "quilt", conditions=NO_SALE_AFTER_100, action="stop", note="Ask Ravi.")
    stored.append(rule)
    found = [p for p in service.checks("ridhi")["problems"] if p["check"] == "rule"]
    assert [(p["ad_id"], p["severity"]) for p in found] == [("a4", "fix")]
    assert found[0]["problem"].startswith("Rule “Slow quilt tests”: Spend since it started")
    assert found[0]["fix"] == "Stop the ad. Ask Ravi."
    cards = [c for c in today_service.today("ridhi")["cards"] if c["group"] == "setup"]
    assert [c["ad_id"] for c in cards] == ["a4"]


def test_a_look_rule_is_on_checks_and_today_too(
    fake: FakeData,
    shop: dict[str, Any],  # noqa: F811
    stored: list[dict[str, Any]],
) -> None:
    stored.append(a_rule("ad", "a4", conditions=NO_SALE_AFTER_100, action="look"))
    (p,) = [p for p in service.checks("ridhi")["problems"] if p["check"] == "rule"]
    assert p["severity"] == "look"
    assert [c["ad_id"] for c in today_service.today("ridhi")["cards"] if c["group"] == "setup"] == [
        "a4"
    ]


def test_with_the_switch_off_no_rule_is_checked(
    fake: FakeData,
    shop: dict[str, Any],  # noqa: F811
    stored: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stored.append(a_rule("line", "quilt", conditions=NO_SALE_AFTER_100, action="stop"))
    monkeypatch.delenv("ADS_AD_RULES")
    assert [p for p in service.checks("ridhi")["problems"] if p["check"] == "rule"] == []


# ------------------------------------------------------------------ the Rules card
def test_the_card_lists_every_rule_and_the_forms_choices(
    fake: FakeData, stored: list[dict[str, Any]]
) -> None:
    stored.append(a_rule("ad", "a4", numbers={"test_spend": 200}, enabled=False))
    card = service.rules("ridhi")["ad_rules"]
    assert card["ready"] is True and [r["enabled"] for r in card["rules"]] == [False]
    assert [s["key"] for s in card["scopes"]] == ["ad", "ad_set", "campaign", "line"]
    assert "test_spend" in card["ad_numbers"] and "budget_step_pct" in card["campaign_numbers"]


def test_the_card_is_not_sent_while_the_switch_is_off(
    fake: FakeData, stored: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ADS_AD_RULES")
    assert service.rules("ridhi")["ad_rules"] is None


def test_the_forms_choices_are_the_accounts_ads(
    fake: FakeData, stored: list[dict[str, Any]]
) -> None:
    out = service.ad_rule_choices("ridhi")
    assert {c["id"] for c in out["campaign"]} == {"c_cbo", "c_abo"}
    assert {c["id"] for c in out["ad_set"]} == {"s1", "s2"}
    assert {c["id"] for c in out["ad"]} == {"a1", "a2", "a3", "a4"}


NEW = {
    "name": "Slow quilt tests",
    "scope_kind": "ad",
    "scope_id": "a4",
    "scope_label": "CR4 | Hook a4 | Quilt",
    # A higher test spend needs a higher proven spend too (test spend + 2 days under it).
    "numbers": {"test_spend": 200, "proven_spend": 400},
}


def test_a_new_rule_is_saved_and_used_at_once(fake: FakeData, stored: list[dict[str, Any]]) -> None:
    out = service.save_ad_rule("ridhi", None, NEW, "owner")
    assert out["rule"]["numbers"] == {"test_spend": 200.0, "proven_spend": 400.0}
    assert len(stored) == 1
    assert verdict_of("a4")["verdict"] == "testing"


def test_a_rule_that_breaks_the_brand_rules_is_refused(
    fake: FakeData, stored: list[dict[str, Any]]
) -> None:
    with pytest.raises(service.InputError, match="proven spend"):
        service.save_ad_rule("ridhi", None, {**NEW, "numbers": {"test_spend": 300}}, "owner")
    assert stored == []


def test_a_clash_saved_elsewhere_is_seen(
    fake: FakeData, stored: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(data, "ANSWER_SECONDS", 300)  # answers are kept, as in the app
    assert service.specific_rules("ridhi") == []  # kept before the other copy of Flowmerce saved
    stored.append({**a_rule("ad", "a4", numbers={"test_spend": 150}), "id": "other", "name": "Old"})
    with pytest.raises(service.InputError, match="Old” already sets test_spend"):
        service.save_ad_rule("ridhi", None, NEW, "owner")


def test_changing_a_rule_does_not_clash_with_itself(
    fake: FakeData, stored: list[dict[str, Any]]
) -> None:
    stored.append(a_rule("ad", "a4", numbers={"test_spend": 150}))
    out = service.save_ad_rule("ridhi", RULE_ID, NEW, "owner")
    assert out["rule"]["numbers"]["test_spend"] == 200.0 and len(stored) == 1


def test_changing_a_rule_deleted_meanwhile_says_reload(
    fake: FakeData, stored: list[dict[str, Any]]
) -> None:
    with pytest.raises(service.InputError, match="deleted meanwhile"):
        service.save_ad_rule("ridhi", RULE_ID, NEW, "owner")


def test_a_deleted_rule_stops_counting(fake: FakeData, stored: list[dict[str, Any]]) -> None:
    stored.append(a_rule("ad", "a4", numbers={"test_spend": 200}))
    assert service.delete_ad_rule("ridhi", RULE_ID)["rule"]["name"] == "Slow quilt tests"
    assert verdict_of("a4")["verdict"] == "stop"
    with pytest.raises(service.InputError, match="already deleted"):
        service.delete_ad_rule("ridhi", RULE_ID)


def test_before_the_sql_is_run_a_save_names_the_file(
    fake: FakeData, stored: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(brand: str, c: Any = None) -> Any:
        raise SupabaseError("schema_missing", "Run new-database-sql/ads_ad_rules.sql.")

    monkeypatch.setattr(data, "ad_rules", missing)
    with pytest.raises(service.NotReadyError, match="ads_ad_rules.sql"):
        service.save_ad_rule("ridhi", None, NEW, "owner")
    assert service.rules("ridhi")["ad_rules"]["state"] == "missing"


def test_a_database_that_does_not_answer_is_not_told_to_run_the_sql(
    fake: FakeData, stored: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(brand: str, c: Any = None) -> Any:
        raise SupabaseError("unreachable", "timed out")

    monkeypatch.setattr(data, "ad_rules", down)
    with pytest.raises(SupabaseError):
        service.save_ad_rule("ridhi", None, NEW, "owner")


def test_nothing_is_saved_or_deleted_while_the_switch_is_off(
    fake: FakeData, stored: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ADS_AD_RULES")
    with pytest.raises(service.NotReadyError):
        service.save_ad_rule("ridhi", None, NEW, "owner")
    with pytest.raises(service.NotReadyError):
        service.delete_ad_rule("ridhi", RULE_ID)
    assert stored == []


def test_the_forms_choices_are_not_read_while_the_switch_is_off(
    fake: FakeData, stored: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ADS_AD_RULES")
    with pytest.raises(service.NotReadyError):
        service.ad_rule_choices("ridhi")
