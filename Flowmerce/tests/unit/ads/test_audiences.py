"""Ads > Audiences (team feedback, 12 Dec 2026, point 5): who buys each product line (Meta's age,
gender and placement split), where its buyers live (Shopify's sales by US state) and which
winners of a related line to remake. The rules are pure (audiences.py); the Meta read runs on an
httpx.MockTransport and the page's answer on the Ads test fake: no network, no database."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
from tests.unit.ads.test_meta import ACC
from tests.unit.ads.test_sync_service import RATE, TODAY, FakeData

from flowmerce.modules.ads import audiences as aud
from flowmerce.modules.ads import data, metrics, service, sync
from flowmerce.modules.ads.meta import MetaClient, MetaError, audience_row
from flowmerce.modules.cro import shopify as cro_shopify
from flowmerce.modules.shipping.supabase import SupabaseError

R = {
    **metrics.DEFAULT_RULES,
    "segment_spend_x": 1.5,
    "segment_weak_pct": 50,
}


def totals(spend: float, purchases: float, value: float) -> metrics.Totals:
    return metrics.Totals(spend=spend, purchases=purchases, value=value)


# a product line that spent $300 for 10 purchases ($30 each) at ROAS 3.0
LINE = totals(300, 10, 900)


# ------------------------------------------------------------------ related lines (owner)
def test_table_linen_lines_belong_together() -> None:
    assert aud.related("rectangle") == ("round", "stripe", "runner")
    assert aud.related("runner") == ("rectangle", "round", "stripe")


def test_quilts_and_pillow_covers_belong_together_and_tree_skirts_stand_alone() -> None:
    assert aud.related("quilt") == ("pillow",) and aud.related("pillow") == ("quilt",)
    assert aud.related("skirt") == () and aud.related("all") == ()


# ------------------------------------------------------------------ segment names
def test_age_and_gender_read_as_the_team_says_them() -> None:
    assert aud.segment_label("age_gender", "65+|female") == "Women 65+"
    assert aud.segment_label("age_gender", "25-34|male") == "Men 25-34"
    assert aud.segment_label("age_gender", "unknown|unknown") == "Gender unknown, age unknown"


def test_placements_read_as_in_ads_manager() -> None:
    label = aud.segment_label("placement", "instagram|instagram_stories|iphone")
    assert label == "Instagram · Stories · iPhone"
    assert (
        aud.segment_label("placement", "facebook|new_place|ipad") == "Facebook · New place · iPad"
    )


# ------------------------------------------------------------------ flags
def test_a_segment_is_judged_only_from_one_and_a_half_times_the_cost_per_purchase() -> None:
    assert not aud.has_spent_enough(totals(44.99, 0, 0), LINE, R)
    assert aud.has_spent_enough(totals(45, 0, 0), LINE, R)


def test_a_line_without_purchases_has_nothing_judged() -> None:
    assert not aud.has_spent_enough(totals(500, 0, 0), totals(500, 0, 0), R)


def test_no_sale_after_enough_spend_is_flagged_with_what_to_do() -> None:
    f = aud.flag("placement", totals(45, 0, 0), LINE, R)
    assert f is not None and f["kind"] == "no_sale"
    assert "No sale on $45" in f["why"] and "1.5×" in f["why"] and "($30)" in f["why"]
    assert f["do"].startswith("Exclude this placement")


def test_a_segment_under_half_the_lines_roas_is_flagged() -> None:
    weak = aud.flag("age_gender", totals(100, 2, 149), LINE, R)  # ROAS 1.49 against 3.00
    assert weak is not None and weak["kind"] == "weak" and "1.49 against 3.00" in weak["why"]
    assert "value rule" in weak["do"]
    assert aud.flag("age_gender", totals(100, 2, 150), LINE, R) is None  # exactly half: fine


def test_the_flag_settings_can_be_changed() -> None:
    strict = {**R, "segment_spend_x": 1.0, "segment_weak_pct": 60}
    assert aud.flag("placement", totals(30, 0, 0), LINE, strict) is not None
    assert aud.flag("age_gender", totals(100, 2, 170), LINE, strict) is not None  # 1.7 < 1.8


def test_a_split_lists_its_biggest_segments_first_and_at_most_15() -> None:
    segs = {f"s{n:02d}": totals(n + 1, 1, 3 * (n + 1)) for n in range(20)}
    v = aud.split_view("placement", segs, R)
    assert [s["segment"] for s in v["segments"]][:2] == ["s19", "s18"]
    assert len(v["segments"]) == 15 and v["more"] == 5
    assert v["spend"] == 210 and v["segments"][0]["share_pct"] == round(100 * 20 / 210, 1)


def test_the_list_to_look_at_holds_only_flagged_segments_biggest_spend_first() -> None:
    segs = {
        "a|feed|ipad": totals(60, 0, 0),
        "a|feed|iphone": totals(150, 9, 810),
        "a|reels|ipad": totals(90, 0, 0),
    }
    views = [aud.split_view("placement", segs, R)]
    assert [s["segment"] for s in aud.to_look_at(views)] == ["a|reels|ipad", "a|feed|ipad"]


def test_meta_rows_add_up_per_product_line_from_the_campaign_name() -> None:
    rows = [
        meta_row("CBO | Sales | Quilt | #4", "65+|female", 100, 2, 300),
        meta_row("ABO | Sales | Quilt Testing", "65+|female", 50, 1, 100),
        meta_row("#2 CBO RC Tablecloth", "65+|female", 10, 0, 0),
        meta_row("Partnership Campaign", "55-64|female", 5, 0, 0),
    ]
    who = aud.by_line(rows)
    quilt = who["quilt"]["age_gender"]["65+|female"]
    assert (quilt.spend, quilt.purchases, quilt.value, quilt.impressions) == (150, 3, 400, 2000)
    assert who["rectangle"]["age_gender"]["65+|female"].spend == 10
    assert "55-64|female" in who["all"]["age_gender"]


# ------------------------------------------------------------------ buyer states (Shopify)
def test_states_count_items_sold_per_line_and_leave_other_products_out() -> None:
    rows = [
        shop_row("Florida", "Tablecloth", "Round Block Print Tablecloth", 6, 300),
        shop_row("Texas", "Tablecloth", "Cotton Ruffle Round Tablecloth", 2, 120),
        shop_row("Florida", "Tablecloth", "Oval Tablecloth", 2, 90),
        shop_row("Florida", "Cloth Napkin", "Mixed Border Napkins", 40, 400),
        shop_row(None, "Tablecloth", "Round Tablecloth", 9, 450),
    ]
    states = aud.states_by_line(rows)
    assert set(states) == {"round"}  # napkins have no ad line; a row without a state is left out
    assert states["round"][0] == {"state": "Florida", "items": 8, "sales": 390, "share_pct": 80.0}
    assert states["round"][1]["state"] == "Texas"


@pytest.mark.parametrize(
    ("kind", "title", "line"),
    [
        ("Tablecloth", "Block Print Cotton Scallop Tablecloth - Taffy Pink", "stripe"),
        ("Tablecloth", "Forest Green Stripe With Green Scallop Pipping Round", "round"),
        ("Tablecloth", "Indigo Ground Floral Tablecloth", "rectangle"),  # "ground" is not round
        ("", "Round Block Print Tablecloth - Red Garnet", "round"),  # no type: the title decides
        ("Table Runner", "Ruby Red Stripe Embroidered Cotton Table Runner", "runner"),
        ("quilt", "Cloud Soft Reversible Quilt", "quilt"),
        ("Tree Skirt", "Heirloom Christmas Tree Skirt", "skirt"),
        ("", "Cotton Cushion Cover - Agate", "pillow"),
    ],
)
def test_a_store_product_belongs_to_its_ad_line(kind: str, title: str, line: str) -> None:
    assert aud.item_line(kind, title) == line


@pytest.mark.parametrize(
    ("kind", "title"),
    [
        ("Cloth Napkin", "Ruby Red Stripe Embroidery Napkins"),
        ("Placemat", "Slate Blue Stripe Round / Rectangle / Placemats"),
        ("", "Embroidered Scalloped Cotton Placemats - Agate Green"),
        ("Tissue Box Cover", "Stripe Tissue Box Cover"),
        ("Cosmetic Bag", "Quilted Cosmetic Bag"),
        ("", "Hand Block Printed Cotton Lampshade - Scallop Floral"),
    ],
)
def test_products_no_ad_line_sells_are_left_out(kind: str, title: str) -> None:
    assert aud.item_line(kind, title) is None


def test_state_counts_never_file_napkins_or_a_stripe_runner_as_tablecloths() -> None:
    rows = [
        shop_row("Ohio", "Cloth Napkin", "Ruby Red Stripe Embroidery Napkins", 30, 300),
        shop_row("Ohio", "Table Runner", "Ruby Red Stripe Embroidered Cotton Table Runner", 2, 80),
        shop_row("Ohio", "Placemat", "Slate Blue Stripe Round / Rectangle / Placemats", 5, 90),
    ]
    assert {line: [s["items"] for s in v] for line, v in aud.states_by_line(rows).items()} == {
        "runner": [2]
    }


def test_states_list_at_most_15() -> None:
    rows = [shop_row(f"State {n:02d}", "Quilt", "Quilt", n + 1, 10) for n in range(20)]
    assert len(aud.states_by_line(rows)["quilt"]) == 15


# ------------------------------------------------------------------ remakes for a related line
def ad(i: str, line: str, post: str, spend: float, buys: float, value: float, **kw: Any) -> dict:
    return {
        "id": i,
        "name": f"CR{i} | {line}",
        "code": f"CR{i}",
        "product_line": line,
        "post_id": post,
        "status": kw.get("status", "ACTIVE"),
        "_life": totals(spend, buys, value),
    }


def test_proven_winners_of_a_related_line_are_suggested_best_roas_first() -> None:
    ads = [
        ad("1", "rectangle", "p1", 300, 10, 900),  # ROAS 3.0
        ad("2", "stripe", "p2", 400, 12, 1600),  # ROAS 4.0
        ad("3", "quilt", "p3", 400, 12, 2000),  # not related to round
        ad("4", "rectangle", "p4", 100, 10, 900),  # under $220: not proven
    ]
    m = aud.remakes("round", ads, R)
    assert [w["id"] for w in m["winners"]] == ["2", "1"]
    assert [r["key"] for r in m["related"]] == ["rectangle", "stripe", "runner"]


def test_a_winner_whose_post_already_runs_for_the_line_is_not_suggested() -> None:
    ads = [ad("1", "rectangle", "p1", 300, 10, 900), ad("9", "round", "p1", 50, 1, 60)]
    assert aud.remakes("round", ads, R)["winners"] == []


def test_the_same_post_in_two_ad_sets_is_suggested_once_with_its_best_roas() -> None:
    ads = [ad("1", "rectangle", "p1", 300, 10, 900), ad("2", "rectangle", "p1", 300, 10, 1200)]
    assert [w["id"] for w in aud.remakes("round", ads, R)["winners"]] == ["2"]


def test_at_most_three_remakes_per_line() -> None:
    ads = [ad(str(n), "rectangle", f"p{n}", 300, 10, 900 + n) for n in range(5)]
    assert len(aud.remakes("round", ads, R)["winners"]) == 3


def test_each_remake_is_tested_against_the_lines_best_running_ad() -> None:
    ads = [
        ad("1", "rectangle", "p1", 300, 10, 900),
        ad("7", "round", "p7", 200, 3, 500),  # ROAS 2.5
        ad("8", "round", "p8", 200, 4, 800, status="PAUSED"),  # better, but paused
        ad("9", "round", "p9", 200, 2, 900),  # fewer than 3 purchases
    ]
    assert aud.remakes("round", ads, R)["control"]["id"] == "7"
    assert aud.remakes("runner", ads, R)["control"] is None  # no runner ad yet


# ------------------------------------------------------------------ the Meta read
def test_an_audience_row_reads_its_segment_purchases_and_value() -> None:
    r = audience_row(
        "placement",
        ("publisher_platform", "platform_position", "impression_device"),
        {
            "campaign_id": "c1",
            "campaign_name": "CBO | Quilt",
            "publisher_platform": "instagram",
            "platform_position": "feed",
            "spend": "880.5",
            "impressions": "1000",
            "inline_link_clicks": "20",
            "actions": [{"action_type": "purchase", "value": "3"}],
            "action_values": [{"action_type": "purchase", "value": "2640"}],
        },
    )
    assert r["segment"] == "instagram|feed|unknown"  # Meta left the device out
    assert r["spend"] == 880.5 and r["purchases"] == 3 and r["purchase_value"] == 2640
    assert r["link_clicks"] == 20 and r["split"] == "placement"


def test_the_read_asks_meta_once_per_split_per_campaign_with_gets_only() -> None:
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        q = request.url.params
        assert q["level"] == "campaign"
        assert json.loads(q["time_range"]) == {"since": "2026-11-10", "until": "2026-12-09"}
        asked.append(q["breakdowns"])
        row = {"campaign_id": "c1", "campaign_name": "CBO | Quilt", "spend": "10"}
        return httpx.Response(200, json={"data": [row]})

    out = MetaClient(ACC, transport=httpx.MockTransport(handler)).audience(
        date(2026, 11, 10), date(2026, 12, 9)
    )
    assert asked == ["age,gender", "publisher_platform,platform_position,impression_device"]
    assert [r["split"] for r in out] == ["age_gender", "placement"]


class FakeMeta:
    def __init__(self, fail: MetaError | None = None) -> None:
        self.calls: list[tuple[date, date]] = []
        self.fail = fail

    def audience(self, since: date, until: date) -> list[dict[str, Any]]:
        self.calls.append((since, until))
        if self.fail:
            raise self.fail
        return [meta_row("CBO | Quilt", "65+|female", 10, 1, 30)]


def test_the_sync_reads_the_30_settled_days_once_a_day(monkeypatch: pytest.MonkeyPatch) -> None:
    saved: dict[date, list[dict[str, Any]]] = {}
    monkeypatch.setattr(data, "audience_saved", lambda key, end, c=None: end in saved)
    monkeypatch.setattr(
        data, "save_audience", lambda key, a, b, rows, c=None: saved.setdefault(b, rows) and 1
    )
    m = FakeMeta()
    today = date(2026, 12, 12)
    assert sync.audiences("meta:ridhi", m, today, None) == 1  # type: ignore[arg-type]
    assert m.calls == [(date(2026, 11, 10), date(2026, 12, 9))]  # 30 days ending 3 days ago
    assert sync.audiences("meta:ridhi", m, today, None) == 0  # type: ignore[arg-type]
    assert len(m.calls) == 1


@pytest.fixture(autouse=True)
def no_remembered_empty_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sync, "_EMPTY_AUDIENCE", {})


class IdleMeta(FakeMeta):
    """An account with no spend in the window: Meta answers with no rows."""

    def audience(self, since: date, until: date) -> list[dict[str, Any]]:
        self.calls.append((since, until))
        return []


def test_an_idle_account_is_asked_once_a_day_not_every_run(monkeypatch: pytest.MonkeyPatch) -> None:
    # 14 Dec 2026: with nothing saved, the database never says "read", so every run asked again.
    monkeypatch.setattr(data, "audience_saved", lambda key, end, c=None: False)
    monkeypatch.setattr(data, "save_audience", lambda key, a, b, rows, c=None: len(rows))
    idle = IdleMeta()
    today = date(2026, 12, 12)
    for _run in range(3):
        assert sync.audiences("meta:cpc", idle, today, None) == 0  # type: ignore[arg-type]
    assert len(idle.calls) == 1
    assert sync.audiences("meta:cpc", idle, today + timedelta(days=1), None) == 0  # type: ignore[arg-type]
    assert len(idle.calls) == 2, "the next day's window is asked for again"


def test_one_idle_account_does_not_stop_another_being_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(data, "audience_saved", lambda key, end, c=None: False)
    monkeypatch.setattr(data, "save_audience", lambda key, a, b, rows, c=None: len(rows))
    today = date(2026, 12, 12)
    sync.audiences("meta:cpc", IdleMeta(), today, None)  # type: ignore[arg-type]
    busy = FakeMeta()
    assert sync.audiences("meta:ridhi", busy, today, None) == 1  # type: ignore[arg-type]
    assert len(busy.calls) == 1


def test_a_failed_read_is_tried_again_next_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(data, "audience_saved", lambda key, end, c=None: False)
    limited = FakeMeta(MetaError("rate_limited", "Meta's request limit"))
    today = date(2026, 12, 12)
    sync.audiences("meta:ridhi", limited, today, None)  # type: ignore[arg-type]
    sync.audiences("meta:ridhi", limited, today, None)  # type: ignore[arg-type]
    assert len(limited.calls) == 2, "a failure is not remembered as an empty read"


def test_an_audience_problem_never_fails_the_sync(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(data, "audience_saved", lambda key, end, c=None: False)
    limited = FakeMeta(MetaError("rate_limited", "Meta's request limit"))
    assert sync.audiences("meta:ridhi", limited, date(2026, 12, 12), None) == 0  # type: ignore[arg-type]

    def missing(key: str, end: date, c: Any = None) -> bool:
        raise SupabaseError("schema_missing", "no table")

    monkeypatch.setattr(data, "audience_saved", missing)
    assert sync.audiences("meta:ridhi", FakeMeta(), date(2026, 12, 12), None) == 0  # type: ignore[arg-type]


def test_every_sync_runs_the_audience_step(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.ads.test_sync_service import FakeMeta as SyncMeta
    from tests.unit.ads.test_sync_service import SyncData

    monkeypatch.setenv("RIDHI_META_AD_ACCOUNT_ID", "123")
    monkeypatch.setenv("RIDHI_META_ACCESS_TOKEN", "test-token")
    SyncData({"got_lock": True, "full_at": None, "loaded_from": None}).install(monkeypatch)
    ran: list[date] = []
    monkeypatch.setattr(sync, "audiences", lambda key, meta, today, c: ran.append(today) or 0)
    now = datetime(2026, 12, 12, 12, tzinfo=UTC)
    assert sync.sync_brand("ridhi", meta=SyncMeta(), now=now)["state"] == "ok"  # type: ignore[arg-type]
    assert ran == [date(2026, 12, 12)]


# ------------------------------------------------------------------ the page's answer
WINDOW = {"window_from": "2026-11-10", "window_to": "2026-12-09"}


@pytest.fixture
def shopify(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Shopify's sales report, faked: records each query and answers two quilt rows."""
    asked: list[str] = []
    service._states_kept.clear()

    def answer(gql: Any, query: str) -> list[dict[str, Any]]:
        asked.append(query)
        return [shop_row("Florida", "Quilt", "Cloud Quilt", 4, 800)]

    monkeypatch.setattr(cro_shopify, "report_gql_for", lambda store: None)
    monkeypatch.setattr(cro_shopify, "shopifyql", answer)
    return asked


def saved_read(monkeypatch: pytest.MonkeyPatch, rows: list[dict[str, Any]]) -> None:
    monkeypatch.setattr(data, "audience_rows", lambda key, c=None: [{**WINDOW, **r} for r in rows])


def test_the_answer_gives_each_line_who_buys_in_dollars_and_where(
    fake: FakeData, shopify: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    saved_read(
        monkeypatch, [meta_row("CBO | Sales | Quilt | #4", "65+|female", 100 * RATE, 3, 900 * RATE)]
    )
    a = service.audiences("ridhi")
    quilt = next(line for line in a["lines"] if line["key"] == "quilt")
    (age,) = quilt["who"]
    assert age["label"] == "Who buys: age and gender" and age["spend"] == 100 and age["roas"] == 9.0
    assert quilt["states"][0]["state"] == "Florida" and a["notes"] == []
    assert quilt["highlights"][3] == {
        "key": "top_state",
        "title": "Top buyer state",
        "name": "Florida",
        "share_pct": quilt["states"][0]["share_pct"],
        "sales": quilt["states"][0]["sales"],
    }
    assert a["window"] == {"from": "2026-11-10", "to": "2026-12-09"}
    assert "SINCE 2026-11-10 UNTIL 2026-12-09" in shopify[0]
    assert "shipping_country = 'United States'" in shopify[0]
    assert a["rule"] == {"spend_x": 1.5, "weak_pct": 50}


def test_a_line_with_no_ads_of_its_own_gets_the_related_lines_winners(
    fake: FakeData, shopify: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    saved_read(monkeypatch, [])
    pillow = next(line for line in service.audiences("ridhi")["lines"] if line["key"] == "pillow")
    # a3 (ROAS 3.0, post p3) and a2 (ROAS 2.78, post p1); a1 shares p1 but is not proven
    assert [w["id"] for w in pillow["remake"]["winners"]] == ["a3", "a2"]
    assert pillow["remake"]["control"] is None and pillow["who"] == []


def test_before_the_first_read_the_page_says_when_figures_arrive(
    fake: FakeData, shopify: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    saved_read(monkeypatch, [])
    a = service.audiences("ridhi")
    assert a["notes"] == [
        "Meta's age, gender and placement figures arrive with the next daily Ads read."
    ]
    to = TODAY - timedelta(days=3)
    assert a["window"] == {"from": (to - timedelta(days=29)).isoformat(), "to": to.isoformat()}


def test_without_the_table_the_page_says_which_file_to_run(
    fake: FakeData, shopify: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(key: str, c: Any = None) -> list[dict[str, Any]]:
        raise SupabaseError("schema_missing", "no table")

    monkeypatch.setattr(data, "audience_rows", missing)
    assert "ads_audience.sql" in service.audiences("ridhi")["notes"][0]


def test_any_other_database_problem_fails_loudly(
    fake: FakeData, shopify: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(key: str, c: Any = None) -> list[dict[str, Any]]:
        raise SupabaseError("unreachable", "database down")

    monkeypatch.setattr(data, "audience_rows", down)
    with pytest.raises(SupabaseError):
        service.audiences("ridhi")


def test_shopify_that_cannot_be_read_leaves_states_out_with_a_note(
    fake: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    service._states_kept.clear()
    saved_read(monkeypatch, [])

    def refused(gql: Any, query: str) -> list[dict[str, Any]]:
        raise cro_shopify.AnalyticsError("shopify_error", "busy")

    monkeypatch.setattr(cro_shopify, "report_gql_for", lambda store: None)
    monkeypatch.setattr(cro_shopify, "shopifyql", refused)
    a = service.audiences("ridhi")
    assert all(line["states"] == [] for line in a["lines"])
    assert (
        a["notes"][-1] == "Shopify's sales report could not be read, so buyer states are not shown."
    )


def test_a_shopify_report_cut_at_its_row_limit_is_told(
    fake: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    service._states_kept.clear()
    saved_read(monkeypatch, [])
    monkeypatch.setattr(service, "SHOPIFY_ROWS", 2)
    monkeypatch.setattr(cro_shopify, "report_gql_for", lambda store: None)
    rows = [
        shop_row("Florida", "Quilt", "Quilt", 1, 10),
        shop_row("Texas", "Quilt", "Quilt", 1, 10),
    ]
    monkeypatch.setattr(cro_shopify, "shopifyql", lambda gql, query: rows)
    notes = service.audiences("ridhi")["notes"]
    assert notes[-1] == "Shopify's sales report stopped at 2 rows: state counts may be low."
    assert service.audiences("ridhi")["notes"] == notes  # still told when kept


def test_spend_in_campaigns_naming_no_product_is_told(
    fake: FakeData, shopify: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    saved_read(monkeypatch, [meta_row("Partnership Campaign", "65+|female", 50 * RATE, 1, 0)])
    assert service.audiences("ridhi")["no_line_spend"] == 50


def test_shopify_is_asked_once_for_the_same_days(
    fake: FakeData, shopify: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    saved_read(monkeypatch, [])
    service.audiences("ridhi")
    service.audiences("ridhi")
    assert len(shopify) == 1


# ------------------------------------------------------------------ helpers
def meta_row(campaign: str, segment: str, spend: float, buys: float, value: float) -> dict:
    return {
        "campaign_id": campaign,
        "campaign_name": campaign,
        "split": "age_gender",
        "segment": segment,
        "spend": spend,
        "impressions": 1000,
        "link_clicks": 10,
        "purchases": buys,
        "purchase_value": value,
    }


def shop_row(state: str | None, kind: str, title: str, items: int, sales: float) -> dict:
    return {
        "shipping_region": state,
        "product_type": kind,
        "product_title": title,
        "net_items_sold": str(items),
        "net_sales": str(sales),
    }


# ------------------------------------------------------------------ the whole account (point 6)
def place_row(segment: str, spend: float, buys: float, value: float, campaign: str = "C") -> dict:
    return {**meta_row(campaign, segment, spend, buys, value), "split": "placement"}


def account_view(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {v["split"]: v for v in aud.whole_account(rows, R)["who"]}


def test_ipads_and_android_tablets_count_together_as_tablets() -> None:
    splits = aud.account_splits(
        [
            place_row("facebook|feed|ipad", 60, 1, 30),
            place_row("instagram|stories|android_tablet", 40, 1, 30),
            place_row("facebook|feed|iphone", 500, 10, 1500),
            place_row("instagram|reels|android_smartphone", 400, 10, 1200),
            place_row("facebook|right_hand_column|desktop", 50, 1, 100),
            place_row("audience_network|an_classic|smart_tv", 5, 0, 0),
        ]
    )
    devices = splits["device"]
    tablet = devices["tablet"]
    assert (tablet.spend, tablet.purchases, tablet.value, tablet.impressions) == (100, 2, 60, 2000)
    assert devices["phone"].spend == 900 and devices["desktop"].spend == 50
    assert devices["other"].spend == 5
    assert aud.segment_label("device", "tablet") == "Tablets"


def test_a_placement_alone_adds_up_every_device() -> None:
    splits = aud.account_splits(
        [place_row("facebook|feed|iphone", 70, 2, 200), place_row("facebook|feed|ipad", 30, 1, 50)]
    )
    assert list(splits["position"]) == ["facebook|feed"]
    assert splits["position"]["facebook|feed"].spend == 100
    assert len(splits["placement"]) == 2  # the full combinations stay apart


def test_age_rows_and_placement_rows_never_mix() -> None:
    splits = aud.account_splits(
        [meta_row("C", "25-34|female", 80, 2, 200), place_row("facebook|feed|iphone", 80, 2, 200)]
    )
    assert list(splits["age_gender"]) == ["25-34|female"]
    assert splits["device"]["phone"].spend == 80 and list(splits["device"]) == ["phone"]
    assert list(splits["position"]) == ["facebook|feed"]


def a_weak_tablet_account() -> list[dict[str, Any]]:
    # Account: $1,000 for 32 orders ($31.25 each, ROAS 2.76). Tablets: $100, 2 orders, ROAS 0.6.
    return [
        place_row("facebook|feed|iphone", 900, 30, 2700, campaign="CBO | Quilt"),
        place_row("facebook|feed|ipad", 100, 2, 60, campaign="ABO | Rect"),
    ]


def test_tablets_with_two_orders_at_a_low_roas_are_flagged_against_the_whole_account() -> None:
    tablet = next(
        s for s in account_view(a_weak_tablet_account())["device"]["segments"] if s["flag"]
    )
    assert tablet["label"] == "Tablets" and tablet["flag"]["kind"] == "weak"
    assert tablet["flag"]["why"] == "ROAS 0.60 against 2.76 for all products."
    assert tablet["flag"]["do"].startswith("Exclude this device for the account")


def test_the_whole_account_shows_device_placement_combination_and_age_in_that_order() -> None:
    rows = [*a_weak_tablet_account(), meta_row("C", "65+|female", 100, 2, 300)]
    views = aud.whole_account(rows, R)["who"]
    assert [v["split"] for v in views] == ["device", "position", "placement", "age_gender"]
    assert [v["label"] for v in views] == [
        "Device ads are seen on",
        "Where ads show",
        "Where ads show, by device",
        "Who buys: age and gender",
    ]
    assert [v["segment_word"] for v in views] == [
        "Device",
        "Placement",
        "Placement and device",
        "Age group",
    ]


def test_a_no_sale_device_says_the_accounts_cost_per_purchase() -> None:
    rows = [
        place_row("facebook|feed|iphone", 300, 10, 900),
        place_row("facebook|feed|ipad", 60, 0, 0),
    ]
    (flagged,) = [s for s in account_view(rows)["device"]["segments"] if s["flag"]]
    assert flagged["flag"]["why"] == (
        "No sale on $60: 1.7× the cost per purchase of all products ($36)."
    )


def test_today_gets_device_placement_and_age_flags_but_never_the_full_combinations() -> None:
    flags = aud.card_flags(aud.whole_account(a_weak_tablet_account(), R))
    assert [f["split"] for f in flags] == ["device"]  # the feed as a whole sells well
    assert flags[0]["account_roas"] == 2.76
    whole = aud.whole_account(a_weak_tablet_account(), R)
    assert any(s["split"] == "placement" for s in whole["look_at"])  # on the page, not on Today


def test_the_answer_carries_the_whole_account(
    fake: FakeData, shopify: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    saved_read(
        monkeypatch,
        [
            {**r, "spend": r["spend"] * RATE, "purchase_value": r["purchase_value"] * RATE}
            for r in a_weak_tablet_account()
        ],
    )
    device = service.audiences("ridhi")["account"]["who"][0]
    assert device["split"] == "device" and device["spend"] == 1000


def test_today_has_no_audience_flags_before_the_first_read(
    fake: FakeData, monkeypatch: pytest.MonkeyPatch
) -> None:
    saved_read(monkeypatch, [])
    assert service.audience_cards_input(service._recent("ridhi")) == {"flags": [], "window": None}


@pytest.mark.parametrize(
    ("split", "segment"),
    [
        ("device", "other"),
        ("position", "unknown|unknown"),
        ("placement", "facebook|feed|unknown"),
        ("age_gender", "45-54|unknown"),
        ("age_gender", "unknown|female"),
    ],
)
def test_a_row_meta_could_not_name_is_never_flagged(split: str, segment: str) -> None:
    assert not aud.can_change(split, segment)


def test_unknown_rows_keep_their_figures_but_get_no_flag() -> None:
    rows = [
        place_row("facebook|feed|iphone", 300, 10, 900),
        place_row("unknown|unknown|unknown", 60, 0, 0),
    ]
    view = account_view(rows)
    other = next(s for s in view["device"]["segments"] if s["segment"] == "other")
    assert other["spend"] == 60 and other["flag"] is None
    assert aud.whole_account(rows, R)["look_at"] == []
    assert aud.can_change("device", "tablet") and aud.can_change("age_gender", "65+|female")


# ----------------------------------------------------------- the clearer page (owner, 18 Dec 2026)
# Age and gender: $1,000 for 29 purchases (ROAS 2.47, $34.48 each; judged from $51.72).
AGES = {
    "65+|female": totals(600, 20, 1800),  # ROAS 3.0, above the list
    "65+|male": totals(100, 0, 0),  # judged, no sale
    "55-64|female": totals(200, 5, 300),  # ROAS 1.5: under the list, not under half of it
    "45-54|female": totals(10, 1, 100),  # ROAS 10 on $10: too little to judge
    "55-64|unknown": totals(90, 3, 270),  # Meta could not name the gender
}


def age_view() -> dict[str, Any]:
    return aud.split_view("age_gender", AGES, R)


def test_the_age_grid_runs_oldest_first_with_women_then_men() -> None:
    grid = age_view()["grid"]
    assert [row["age"] for row in grid["rows"]] == ["65+", "55-64", "45-54"]
    women, men = grid["rows"][0]["cells"]
    assert women is not None and women["roas"] == 3.0 and women["share_pct"] == 60.0
    assert men is not None and men["purchases"] == 0


def test_a_grid_box_meta_spent_nothing_on_is_empty() -> None:
    grid = age_view()["grid"]
    assert grid["rows"][1]["cells"][1] is None and grid["rows"][2]["cells"][1] is None


def test_unknown_genders_are_one_share_under_the_grid() -> None:
    assert age_view()["grid"]["other_share_pct"] == 9.0


def test_each_box_is_coloured_as_the_flags_judge_it() -> None:
    cells = [c for row in age_view()["grid"]["rows"] for c in row["cells"] if c]
    assert [c["tone"] for c in cells] == ["above", "no_sale", "below", "unjudged"]


@pytest.mark.parametrize(
    ("spend", "buys", "value", "tone"),
    [
        (60, 0, 0, "no_sale"),
        (60, 1, 60, "weak"),  # ROAS 1.0 under half of 3.0
        (60, 2, 90, "below"),  # ROAS 1.5: exactly half is not weak
        (60, 2, 150, "below"),
        (60, 2, 180, "above"),  # the line's own ROAS counts as above
        (44, 2, 600, "unjudged"),  # under 1.5 x $30
    ],
)
def test_a_box_colour_at_its_edges(spend: float, buys: float, value: float, tone: str) -> None:
    assert aud.grid_tone(totals(spend, buys, value), LINE, R) == tone


def test_a_box_and_its_flag_never_disagree() -> None:
    for seg in (totals(60, 0, 0), totals(60, 1, 60), totals(60, 2, 180)):
        found = aud.flag("age_gender", seg, LINE, R)
        tone = aud.grid_tone(seg, LINE, R)
        assert (found["kind"] if found else None) == (tone if tone in {"no_sale", "weak"} else None)


def test_the_grid_counts_every_age_not_only_the_listed_biggest() -> None:
    many = {f"{n}|female": totals(100 + n, 2, 300) for n in range(20)}
    view = aud.split_view("age_gender", {**many, "zz|male": totals(1, 0, 0)}, R)
    assert len(view["segments"]) == aud.MOST_ROWS
    assert view["grid"]["rows"][0]["age"] == "zz" and view["grid"]["rows"][0]["cells"][1]


def test_each_listed_row_carries_its_colour_and_unnamed_rows_stay_grey() -> None:
    tones = {s["segment"]: s["tone"] for s in age_view()["segments"]}
    assert tones == {
        "65+|female": "above",
        "55-64|female": "below",
        "65+|male": "no_sale",
        "55-64|unknown": "unjudged",  # spent enough, but nobody can act on an unknown gender
        "45-54|female": "unjudged",
    }


def test_only_the_age_list_has_a_grid() -> None:
    view = aud.split_view("placement", {"facebook|feed|iphone": totals(100, 2, 300)}, R)
    assert "grid" not in view and view["segment_word"] == "Placement and device"


def test_the_best_age_group_is_the_highest_roas_judged_and_not_flagged() -> None:
    view = age_view()
    best_age = aud.highlights([view], aud.to_look_at([view]), [])[0]
    # Women 45-54 earn ROAS 10 on $10 and the unknown gender sells well, but neither is judged.
    assert best_age == {
        "key": "best_age",
        "title": "Best age group",
        "name": "Women 65+",
        "roas": 3.0,
        "share_pct": 60.0,
    }


def test_two_groups_at_the_same_roas_pick_the_bigger_spend() -> None:
    same = {"65+|female": totals(100, 2, 300), "55-64|female": totals(400, 8, 1200)}
    view = aud.split_view("age_gender", same, R)
    assert aud.highlights([view], [], [])[0]["name"] == "Women 55-64"


def test_a_flagged_group_is_never_the_best() -> None:
    # Only a low-ROAS and a no-sale group have spent enough: there is no best age group to name.
    weak_only = {"65+|female": totals(300, 10, 900), "55-64|female": totals(100, 1, 50)}
    view = aud.split_view("age_gender", {**weak_only, "45-54|male": totals(100, 0, 0)}, R)
    assert view["segments"][0]["tone"] == "above"
    flagged = {**view, "segments": view["segments"][1:]}
    best = aud.highlights([flagged], [], [])[0]
    assert best["name"] is None and best["reason"] == "all_flagged"


def test_with_nothing_judged_the_answers_say_so() -> None:
    view = aud.split_view("age_gender", {"65+|female": totals(10, 0, 0)}, R)
    cards = aud.highlights([view], [], [])
    assert [c["name"] for c in cards] == [None, None, None, None]
    assert cards[0]["reason"] == "unjudged" and cards[1]["reason"] == "unjudged"
    assert [c["title"] for c in cards] == [
        "Best age group",
        "Best placement",
        "Biggest waste",
        "Top buyer state",
    ]


def test_the_biggest_waste_is_a_no_sale_before_a_bigger_low_roas() -> None:
    look_at = [
        {"label": "Tablets", "spend": 500, "roas": 0.5, "flag": {"kind": "weak"}},
        {"label": "Desktop", "spend": 100, "roas": 0.0, "flag": {"kind": "no_sale"}},
    ]
    waste = aud.highlights([], look_at, [])[2]
    assert waste == {
        "key": "waste",
        "title": "Biggest waste",
        "name": "Desktop",
        "spend": 100,
        "roas": 0.0,
        "kind": "no_sale",
    }


def test_without_a_no_sale_the_biggest_low_roas_is_the_waste() -> None:
    look_at = [{"label": "Tablets", "spend": 500, "roas": 0.5, "flag": {"kind": "weak"}}]
    assert aud.highlights([], look_at, [])[2]["name"] == "Tablets"


def test_all_products_answer_the_best_device_and_its_best_placement() -> None:
    cards = aud.whole_account(a_weak_tablet_account(), R)["highlights"]
    assert [c["key"] for c in cards] == ["best_age", "best_placement", "waste", "best_device"]
    assert cards[3]["name"] == "Phones" and cards[1]["name"] == "Facebook · Feed"
    assert cards[2]["name"] == "Tablets"
