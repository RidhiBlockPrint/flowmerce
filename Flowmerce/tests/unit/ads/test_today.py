"""Ads > Today's rules (owner, 11 Dec 2026; docs/plans/ads-today.md): the new checks (not spending,
too early to judge, waiting), the team's marks, the ranking, Google's search terms and the store
line against the break-even. Pure functions: every day is passed in."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest

from flowmerce.modules.ads import today
from flowmerce.modules.ads.metrics import DEFAULT_RULES

YESTERDAY = date(2026, 12, 10)  # the account's last full day
TODAY = date(2026, 12, 11)
RULES = dict(DEFAULT_RULES)


def ad(ad_id: str, **over: Any) -> dict[str, Any]:
    """A live ad row as service._ads makes it, with plain figures."""
    row = {
        "id": ad_id,
        "code": f"CR{ad_id}",
        "name": f"CR{ad_id} | hook",
        "status": "ACTIVE",
        "_ctype": "abo",
        "campaign": "Quilts test",
        "campaign_id": "c1",
        "ad_set": "Set 1",
        "ad_set_id": "s1",
        "days_live": 10,
        "verdict": "continue",
        "reason": "",
        "spend_3d": 30.0,
        "spend_7d": 70.0,
        "lifetime": {"spend": 200.0, "purchases": 4, "roas": 2.5},
    }
    return row | over


def card(card_id: str, group: str = "stop", money: int = 0, **over: Any) -> dict[str, Any]:
    return {
        "id": card_id,
        "group": group,
        "title": card_id,
        "confidence": "Medium",
        "money_per_day": money,
        "proposed": "Paused",
    } | over


# --- not spending -------------------------------------------------------------------------------


def test_an_ad_set_whose_live_ads_spent_nothing_for_3_full_days_is_not_spending() -> None:
    cards = today.idle_cards([ad("1", spend_3d=0.0), ad("2", spend_3d=0.0)])
    assert [c["id"] for c in cards] == ["idle:s1"]
    assert "2 live ads" in cards[0]["evidence"]


def test_one_ad_with_spend_keeps_its_ad_set_off_the_list() -> None:
    assert today.idle_cards([ad("1", spend_3d=0.0), ad("2", spend_3d=0.01)]) == []


def test_an_ad_set_with_an_ad_younger_than_3_full_days_is_not_judged() -> None:
    assert today.idle_cards([ad("1", spend_3d=0.0), ad("2", spend_3d=0.0, days_live=2)]) == []


def test_an_ad_exactly_3_full_days_old_is_judged() -> None:
    assert len(today.idle_cards([ad("1", spend_3d=0.0, days_live=3)])) == 1


def test_paused_catalogue_and_undated_ads_never_make_an_ad_set_idle() -> None:
    rows = [
        ad("1", spend_3d=0.0, status="PAUSED", ad_set_id="s1"),
        ad("2", spend_3d=0.0, _ctype="catalog", ad_set_id="s2"),
        ad("3", spend_3d=0.0, days_live=None, ad_set_id="s3"),
    ]
    assert today.idle_cards(rows) == []


# --- too early, waiting -------------------------------------------------------------------------


def test_a_stop_card_for_an_ad_2_full_days_old_waits_until_its_third_day_is_in() -> None:
    rows = {"1": ad("1", days_live=2)}
    act, wait = today.too_early([card("stop:1", ad_id="1")], rows, YESTERDAY)
    assert act == []
    assert wait[0]["look_again"] == "2026-12-12"  # 10 Dec is its 2nd day; 11 Dec its 3rd


def test_a_stop_card_for_an_ad_3_full_days_old_is_acted_on() -> None:
    act, wait = today.too_early([card("stop:1", ad_id="1")], {"1": ad("1", days_live=3)}, YESTERDAY)
    assert [c["id"] for c in act] == ["stop:1"] and wait == []


def test_a_budget_card_is_never_held_back_by_an_ads_age() -> None:
    act, _ = today.too_early([card("budget:c1", "budget", ad_id=None)], {}, YESTERDAY)
    assert len(act) == 1


def test_an_ad_launched_yesterday_is_looked_at_again_in_3_days() -> None:
    assert today.look_again_on(YESTERDAY, 1, 3) == date(2026, 12, 13)


def test_the_look_again_day_crosses_the_month_end() -> None:
    assert today.look_again_on(date(2026, 12, 31), 1, 3) == date(2027, 1, 3)


def test_live_ads_in_their_test_wait_the_most_spent_first() -> None:
    rows = [
        ad("1", verdict="testing", lifetime={"spend": 20.0, "purchases": 0, "roas": None}),
        ad("2", verdict="testing", lifetime={"spend": 90.0, "purchases": 1, "roas": 1.0}),
        ad("3", verdict="stop"),
        ad("4", verdict="testing", status="PAUSED"),
    ]
    assert [w["id"] for w in today.waiting(rows, YESTERDAY, 110)] == ["2", "1"]


def test_a_waiting_ad_3_days_or_older_has_no_date_it_waits_for_its_spend() -> None:
    rows = [ad("1", verdict="testing", days_live=3, reason="In test: $64 of $110 spent.")]
    w = today.waiting(rows, YESTERDAY, 110)[0]
    assert w["look_again"] is None and w["why"] == "In test: $64 of $110 spent."


# --- stalled tests ------------------------------------------------------------------------------


def stuck(
    ad_id: str, spend: float = 60.0, purchases: int = 0, roas: float | None = None, **over: Any
) -> dict[str, Any]:
    """A live test ad still under the $110 test spend, 20 full days old, in ABO ad set s1."""
    life = {"spend": spend, "purchases": purchases, "roas": roas}
    return ad(ad_id, verdict="testing", days_live=20, spend_7d=7.0, lifetime=life) | over


@pytest.mark.parametrize(("days", "stalled"), [(13, False), (14, True), (15, True)])
def test_a_test_ad_under_its_test_spend_is_stalled_from_14_full_days(
    days: int, stalled: bool
) -> None:
    assert today.is_stalled(stuck("1", days_live=days)) is stalled
    assert len(today.stalled_cards([stuck("1", days_live=days)], RULES)) == int(stalled)


def test_paused_catalogue_undated_and_finished_tests_are_never_stalled() -> None:
    rows = [
        stuck("1", status="PAUSED"),
        stuck("2", _ctype="catalog"),
        stuck("3", days_live=None),
        stuck("4", verdict="continue"),  # it had its test spend
    ]
    assert today.stalled_cards(rows, RULES) == []


def test_one_card_per_ad_set_naming_its_campaign() -> None:
    rows = [stuck("1"), stuck("2"), stuck("3", ad_set_id="s2", ad_set="Set 2")]
    cards = today.stalled_cards(rows, RULES)
    assert [(c["id"], c["title"], c["where"]) for c in cards] == [
        ("stalled:s1", "Set 1", "Quilts test"),
        ("stalled:s2", "Set 2", "Quilts test"),
    ]
    assert cards[0]["group"] == "stalled" and today.GROUPS["stalled"] == "Stalled tests"


@pytest.mark.parametrize(
    ("campaign", "ad_set"),
    [
        ("#3 CBO BOF - CPC - 3OCT", "#3.1 BOF | Rectangle Tablecloth | Advantage+ | 27NOV26"),
        ("#3 CBO BOF - CPC - 3OCT", "BFCM Static Retargetting | Retargeting Audeince"),
        ("Quilts test", "#3.1 bof | ATC IC 60D , WV 30D"),
        ("ABO | Remarketing | Quilts", "Set 1"),
        ("Quilts test", "BOFU | Warm"),
    ],
)
def test_retargeting_and_bottom_of_funnel_ads_are_never_stalled(campaign: str, ad_set: str) -> None:
    # The owner, 11 Dec 2026: they reach people who know the shop, so they spend little by nature.
    row = stuck("1", campaign=campaign, ad_set=ad_set, _ctype="cbo")
    assert not today.is_stalled(row)
    assert today.stalled_cards([row], RULES) == []
    assert [w["id"] for w in today.waiting([row], YESTERDAY, 110)] == ["1"], "it waits as before"


@pytest.mark.parametrize(
    "ad_set",
    # "BOF" counts only as a word: a made-up print name that holds the letters stays judged.
    ["MOF | Rectangle Tablecloth", "TOF-20 | Rectangle Tablecloth MOF", "Bofanti print | Set 1"],
)
def test_middle_and_top_of_funnel_test_ads_are_still_judged(ad_set: str) -> None:
    assert today.is_stalled(stuck("1", ad_set=ad_set))


@pytest.mark.parametrize(
    ("purchases", "roas", "plan"),
    [
        (1, 2.2, "Re-test 1"),
        (1, 2.19, "Turn off 1"),
        (0, None, "Turn off 1"),
        (3, 4.0, "Re-test 1"),
    ],
)
def test_an_abo_ad_is_re_tested_only_with_a_purchase_at_the_winners_roas(
    purchases: int, roas: float | None, plan: str
) -> None:
    # The owner, 11 Dec 2026: a winner is ROAS 2.2 or more; judge a stalled test on what it has.
    card = today.stalled_cards([stuck("1", purchases=purchases, roas=roas)], RULES)[0]
    assert card["proposed"] == plan


def test_a_stalled_cbo_ad_is_turned_off_however_well_it_did() -> None:
    card = today.stalled_cards([stuck("1", purchases=3, roas=4.0, _ctype="cbo")], RULES)[0]
    assert card["proposed"] == "Turn off 1"
    assert card["evidence"].startswith(
        "In a CBO Meta chooses which ads get the money; after 14+ full days it has not given "
        "these their $110 test spend."
    )


def test_an_ad_set_with_both_says_which_to_turn_off_and_which_to_re_test() -> None:
    rows = [
        stuck("1", spend=107.0, purchases=1, roas=2.94),
        stuck("2", spend=40.0),
        stuck("3", spend=92.0, purchases=1, roas=1.18, days_live=86),
    ]
    card = today.stalled_cards(rows, RULES)[0]
    assert card["proposed"] == "Turn off 2, re-test 1"
    assert card["current"] == "3 test ads under $110 after 20 to 86 full days"
    assert card["evidence"] == (
        "After 14+ full days none has had its $110 test spend. "
        "Re-test in a new ad set, $110 over 3 days: CR1 | hook ($107, 1 purchase, ROAS 2.94). "
        "Turn off: CR3 | hook ($92, 1 purchase, ROAS 1.18); CR2 | hook ($40, no purchase)."
    )


def test_ads_are_named_in_full_as_copies_share_a_code() -> None:
    # 11 Dec 2026: two CPC ads both showed as "TOF-" (the code is the name's first word).
    rows = [stuck("1", name="TOF- 3 | Hook A"), stuck("2", name="TOF- 4 | Hook B")]
    evidence = today.stalled_cards(rows, RULES)[0]["evidence"]
    assert "TOF- 3 | Hook A ($60, no purchase)" in evidence
    assert "TOF- 4 | Hook B ($60, no purchase)" in evidence


def test_a_re_test_whose_text_names_an_old_sale_says_to_use_the_live_offer() -> None:
    rows = [stuck("1", purchases=1, roas=3.0), stuck("2")]
    evidence = today.stalled_cards(rows, RULES, {"1", "2"})[0]["evidence"]
    assert (
        "CR1 | hook ($60, 1 purchase, ROAS 3.00; its text names an old sale: use the live offer "
        "in the new ad)" in evidence
    )
    assert "Turn off: CR2 | hook ($60, no purchase)." in evidence  # being turned off: no note


def test_the_old_sale_ads_are_those_actions_old_sale_text_check_names() -> None:
    actions = [
        {"id": "offer:7", "group": "offer"},
        {"id": "test:8", "group": "test"},
        {"id": "budget:c1", "group": "budget"},
    ]
    assert today.old_sale_ads(actions) == {"7"}


def test_metas_decimal_purchase_counts_read_as_whole_purchases() -> None:
    # Meta's figures came back as 2.0 on 11 Dec 2026, so the card said "2.0 purchases".
    rows = [stuck("1", roas=1.19), stuck("2", roas=3.0)]
    rows[0]["lifetime"]["purchases"], rows[1]["lifetime"]["purchases"] = 2.0, 1.0
    evidence = today.stalled_cards(rows, RULES)[0]["evidence"]
    assert "CR2 | hook ($60, 1 purchase, ROAS 3.00)" in evidence
    assert "CR1 | hook ($60, 2 purchases, ROAS 1.19)" in evidence


def test_the_money_is_what_the_stalled_ads_spend_a_day_now() -> None:
    rows = [stuck("1", spend_7d=10.0), stuck("2", spend_7d=4.0)]
    card = today.stalled_cards(rows, RULES)[0]
    assert (card["money_per_day"], card["money_label"]) == (2, "$2/day spent on them")
    quiet = today.stalled_cards([stuck("1", spend_7d=0.0)], RULES)[0]
    assert (quiet["money_per_day"], quiet["money_label"]) == (0, "")
    assert quiet["current"] == "1 test ad under $110 after 20 full days"


def test_a_stalled_ad_leaves_the_waiting_list_and_a_younger_test_stays() -> None:
    rows = [stuck("1"), stuck("2", days_live=13)]
    assert [w["id"] for w in today.waiting(rows, YESTERDAY, 110)] == ["2"]


@pytest.mark.parametrize("group", ["test", "offer", "stop", "iterate", "grow"])
def test_every_other_card_about_a_stalled_ad_is_left_to_its_stalled_card(group: str) -> None:
    # The owner's plan, 11 Dec 2026: no ad shows twice on Today.
    rows = {"1": stuck("1"), "2": stuck("2", days_live=5)}
    cards = [card(f"{group}:1", group, ad_id="1"), card(f"{group}:2", group, ad_id="2")]
    cards += [card("budget:c1", "budget", ad_id=None), card("stalled:s1", "stalled")]
    kept = today.left_to_stalled_cards(cards, rows)
    assert [c["id"] for c in kept] == [f"{group}:2", "budget:c1", "stalled:s1"]


def test_a_stalled_winner_does_not_take_one_of_the_next_test_places() -> None:
    won = {"spend": 400.0, "purchases": 9, "roas": 3.0}
    ready = [
        stuck("1", purchases=12, roas=4.0, _ctype="cbo"),  # most bought, but stalled
        ad("2", lifetime=won),
        ad("3", lifetime=won | {"purchases": 8}),
    ]
    opts = {"rules": RULES, "audience_running": 0}
    cards = today.grow_cards(ready, [], opts)
    assert [c["ad_id"] for c in cards] == ["2", "3"]


def test_actions_cards_carry_the_ad_they_are_about() -> None:
    rows = {"1": stuck("1")}
    actions = [{"id": "offer:1", "group": "offer", "title": "CR1", "daily_impact": 0}]
    [offer] = today.action_cards(actions, rows)
    assert today.left_to_stalled_cards([offer], rows) == []


def test_an_ad_set_of_only_stalled_ads_gets_no_not_spending_card_as_well() -> None:
    idle_stalled = [stuck("1", spend_3d=0.0), stuck("2", spend_3d=0.0)]
    assert today.idle_cards(idle_stalled) == []
    mixed = [stuck("1", spend_3d=0.0), ad("2", spend_3d=0.0, verdict="continue")]
    assert [c["id"] for c in today.idle_cards(mixed)] == ["idle:s1"]


# --- tests that ran -----------------------------------------------------------------------------


def run(state: str, days: int = 3, code: str = "CR9") -> dict[str, Any]:
    return {"code": code, "ad_set": f"{code} | test", "days": days, "state": state, "answer": "x"}


def test_a_won_copy_test_and_a_finished_audience_test_are_cards() -> None:
    cards = today.result_cards(
        [run("won", code="CR1"), run("running", code="CR2"), run("unclear", code="CR3")],
        [run("lost", code="CR4"), run("unclear", code="CR5"), run("running", code="CR6")],
    )
    assert [c["id"] for c in cards] == ["copy:CR1:CR1 | test", "aud:CR4:CR4 | test"] + [
        "aud:CR5:CR5 | test"
    ]


def test_a_running_copy_test_waits_until_its_test_days_are_in() -> None:
    waits = today.running_tests(
        [run("running", days=1), run("unclear")],
        [run("unclear")],
        {"rules": RULES, "to": YESTERDAY},
    )
    assert [(w["title"], w["look_again"]) for w in waits] == [
        ("Copy test CR9", "2026-12-13"),
        ("Copy test CR9", None),
    ]


def test_no_audience_test_is_suggested_while_the_most_allowed_are_running() -> None:
    winner = ad("1", lifetime={"spend": 900.0, "purchases": 40, "roas": 3.0})
    opts = {"rules": RULES, "audience_running": int(RULES["audience_max_running"])}
    cards = today.grow_cards([], [winner], opts)
    assert cards == []


def test_the_copy_test_ideas_are_the_most_bought_winners_first() -> None:
    few = ad("1", lifetime={"spend": 500.0, "purchases": 21, "roas": 2.4})
    many = ad("2", lifetime={"spend": 900.0, "purchases": 60, "roas": 2.9})
    lots = ad("3", lifetime={"spend": 990.0, "purchases": 40, "roas": 2.5})
    cards = today.grow_cards([few, many, lots], [], {"rules": RULES, "audience_running": 0})
    assert [c["ad_id"] for c in cards] == ["2", "3"]


# --- Diagnosis and Google -----------------------------------------------------------------------


def finding(fid: str, severity: str, money: float | None) -> dict[str, Any]:
    return {
        "id": fid,
        "severity": severity,
        "money_at_stake": money,
        "title": "Same people too often",
        "entity": {"name": "Account"},
        "cause": "Frequency 3.4",
        "actions": ["Add new ads"],
        "evidence": ["CPM up 20%"],
    }


def test_only_diagnosis_findings_to_act_on_become_cards_with_money_per_day() -> None:
    cards = today.diagnosis_cards(
        [finding("dx:1", "watch", 700), finding("dx:2", "act", 70), finding("dx:3", "act", 140)],
        7,
    )
    assert [(c["id"], c["money_per_day"]) for c in cards] == [("dx:3", 20), ("dx:2", 10)]


def term(text: str, **over: Any) -> dict[str, Any]:
    row = {"term": text, "is_brand": False, "spend": 0.0, "purchases": 0, "clicks": 9, "roas": None}
    return row | over


def answer(*terms: dict[str, Any], keywords: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"terms": list(terms), "keywords": [{"text": k} for k in keywords]}


def test_a_term_that_spent_the_test_spend_without_a_sale_becomes_a_negative_keyword() -> None:
    cards = today.google_cards(answer(term("cheap quilt", spend=110.0)), "ridhi", RULES)
    assert [(c["id"], c["proposed"]) for c in cards] == [("gneg:cheap quilt", "Negative keyword")]


def test_a_term_just_under_the_test_spend_is_left_alone() -> None:
    assert today.google_cards(answer(term("cheap quilt", spend=109.99)), "ridhi", RULES) == []


def test_the_brands_own_name_is_never_made_a_negative_keyword() -> None:
    terms = answer(
        term("ridhi quilts", spend=500.0),
        term("block print sale", spend=500.0, is_brand=True),
    )
    assert today.google_cards(terms, "ridhi", RULES) == []
    cpc = answer(term("Cotton Print Club tablecloth", spend=500.0))
    assert today.google_cards(cpc, "cpc", RULES) == []


def test_the_misspelt_brand_name_riddhi_is_never_made_a_negative_keyword() -> None:
    assert today.google_cards(answer(term("riddhi home", spend=500.0)), "ridhi", RULES) == []


def test_a_winning_term_that_is_not_a_keyword_yet_becomes_one() -> None:
    win = term("kantha quilt", spend=100.0, purchases=3, roas=2.2)
    cards = today.google_cards(answer(win, keywords=("Other",)), "ridhi", RULES)
    assert [c["proposed"] for c in cards] == ["Its own keyword (exact match)"]
    assert today.google_cards(answer(win, keywords=("Kantha Quilt",)), "ridhi", RULES) == []


# --- marks --------------------------------------------------------------------------------------


def test_a_card_without_a_mark_is_open() -> None:
    assert today.mark_state(None, TODAY) == "open"


def test_done_holds_for_6_days_and_the_rule_can_call_again_on_the_7th() -> None:
    six = {"status": "done", "look_again": None, "marked_on": TODAY - timedelta(days=6)}
    seven = {"status": "done", "look_again": None, "marked_on": TODAY - timedelta(days=7)}
    assert today.mark_state(six, TODAY) == "done"
    assert today.mark_state(seven, TODAY) == "open"


def test_a_dismissed_card_stays_dismissed_within_the_week() -> None:
    mark = {"status": "skipped", "look_again": None, "marked_on": TODAY}
    assert today.mark_state(mark, TODAY) == "dismissed"


def test_look_again_hides_the_card_until_its_day_then_it_is_open() -> None:
    mark = {"status": "skipped", "look_again": TODAY + timedelta(days=1), "marked_on": TODAY}
    assert today.mark_state(mark, TODAY) == "later"
    assert today.mark_state(mark, TODAY + timedelta(days=1)) == "open"


def test_with_marks_gives_new_cards_and_the_look_again_day() -> None:
    original = card("stop:1")
    marks = {"stop:1": {"status": "skipped", "look_again": date(2026, 12, 20), "marked_on": TODAY}}
    out = today.with_marks([original], marks, TODAY)
    assert out[0]["state"] == "later" and out[0]["look_again"] == "2026-12-20"
    assert "state" not in original


def test_a_look_again_day_must_be_after_today_and_within_60_days() -> None:
    assert today.check_look_again(TODAY, TODAY) is not None
    assert today.check_look_again(TODAY + timedelta(days=1), TODAY) is None
    assert today.check_look_again(TODAY + timedelta(days=60), TODAY) is None
    assert today.check_look_again(TODAY + timedelta(days=61), TODAY) is not None


# --- order --------------------------------------------------------------------------------------


def test_cards_are_ranked_by_money_per_day_then_confidence_then_kind() -> None:
    cards = [
        card("iterate:1", "iterate", 0, confidence="High"),
        card("stop:2", "stop", 40),
        card("budget:3", "budget", 90),
        card("offer:4", "offer", 0, confidence="High"),
        card("idle:5", "idle", 0, confidence="Medium"),
    ]
    assert [c["id"] for c in today.ranked(cards)] == [
        "budget:3",
        "stop:2",
        "offer:4",
        "iterate:1",
        "idle:5",
    ]


def test_two_sources_naming_the_same_ad_give_one_card() -> None:
    cards = today.ranked([card("stop:1", money=10), card("stop:1", money=25)])
    assert [c["money_per_day"] for c in cards] == [25]


def test_one_kind_of_card_cannot_fill_the_list() -> None:
    many = [card(f"stop:{i}", money=i) for i in range(10)]
    assert len(today.ranked(many)) == today.MOST_PER_GROUP


def test_an_empty_list_stays_empty() -> None:
    assert today.ranked([]) == []


def test_action_cards_take_the_ads_daily_spend_and_the_budget_change() -> None:
    rows = {"7": ad("7", spend_7d=140.0)}
    actions = [
        {"id": "stop:7", "group": "stop", "title": "CR7", "daily_impact": 0},
        {"id": "budget:c1", "group": "budget", "title": "Quilts", "daily_impact": -45},
    ]
    stop, budget = today.action_cards(actions, rows)
    assert (stop["money_per_day"], stop["ad_id"]) == (20, "7")
    assert (budget["money_per_day"], budget["money_label"]) == (45, "−$45/day")


# --- the store line -----------------------------------------------------------------------------


def overview(sales: float | None, spend: float, mer: float | None, google: bool) -> dict[str, Any]:
    platforms = [{"platform": "meta", "roas": 3.5, "value": 700.0}]
    platforms.append({"platform": "google", "roas": 4.0, "value": 300.0 if google else None})
    return {
        "from": "2026-12-04",
        "to": "2026-12-10",
        "metrics": {
            "sales_ex_bulk": {"value": sales},
            "mer_ex_bulk": {"value": mer},
            "total_spend": {"value": spend},
        },
        "platforms": platforms,
    }


def test_store_sales_exactly_at_break_even_are_at_it_not_above() -> None:
    # The owner: the brand makes money only above the break-even (11 Dec 2026).
    assert today.store_line(overview(600.0, 200.0, 3.0, google=True), 3.0)["state"] == "at"


@pytest.mark.parametrize(("mer", "state"), [(2.99, "below"), (3.0, "at"), (3.01, "above")])
def test_a_cent_either_side_of_break_even_decides_the_word(mer: float, state: str) -> None:
    assert today.store_line(overview(600.0, 200.0, mer, google=True), 3.0)["state"] == state


def test_no_ad_spend_gives_no_verdict_rather_than_a_made_up_one() -> None:
    line = today.store_line(overview(0.0, 0.0, None, google=False), 3.0)
    assert line["state"] is None and line["mer"] is None


def test_each_platforms_claim_is_shown_on_its_own_never_added_together() -> None:
    # As on Overview: Meta and Google can both claim the same order.
    line = today.store_line(overview(600.0, 200.0, 3.0, google=True), 3.0)
    assert [(p["platform"], p["value"]) for p in line["platforms"]] == [
        ("meta", 700.0),
        ("google", 300.0),
    ]
    assert set(line) == {
        "from",
        "to",
        "mer",
        "break_even",
        "state",
        "sales",
        "spend",
        "complete",
        "platforms",
    }


def test_spend_not_read_up_to_the_last_day_marks_the_line_not_final() -> None:
    # Tester review, 18 Dec 2026: missing spend days made the figure look better than it is.
    line = today.store_line({**overview(600.0, 100.0, 6.0, google=True), "complete": False}, 3.0)
    assert line["complete"] is False


def test_a_line_from_an_overview_with_every_day_read_is_final() -> None:
    assert today.store_line({**overview(600.0, 100.0, 6.0, google=True), "complete": True}, 3.0)[
        "complete"
    ]


def test_a_google_account_not_connected_claims_nothing() -> None:
    line = today.store_line(overview(350.0, 100.0, 3.5, google=False), 3.0)
    assert [p["platform"] for p in line["platforms"]] == ["meta"]


# --- whole-account devices, placements and age groups (team feedback point 6) --------------------
def audience_flag(
    kind: str, spend: float, roas: float, account_roas: float = 3.0
) -> dict[str, Any]:
    return {
        "split": "device",
        "split_label": "Device",
        "segment": "tablet",
        "label": "Tablets",
        "spend": spend,
        "roas": roas,
        "account_roas": account_roas,
        "flag": {"kind": kind, "why": "why", "do": "Exclude this device for the account."},
    }


AUDIENCE_WINDOW = {"from": "2026-11-10", "to": "2026-12-09"}  # 30 days


def test_a_no_sale_device_puts_all_its_spend_at_stake() -> None:
    flags = [audience_flag("no_sale", 300, 0)]
    (card,) = today.audience_cards({"flags": flags, "window": AUDIENCE_WINDOW})
    assert card["money_per_day"] == 10 and card["money_label"] == "about $10/day at stake"
    assert card["id"] == "audience:device:tablet" and card["group"] == "audience"
    assert card["tab"] == "audiences" and card["confidence"] == "Medium"
    assert card["where"] == "All products · Device" and card["proposed"].startswith("Exclude")


def test_a_weak_device_puts_only_the_spend_that_missed_the_accounts_roas_at_stake() -> None:
    # $600 at ROAS 1 against 3 for the account: two thirds missed, $400 over 30 days.
    flags = [audience_flag("weak", 600, 1.0, account_roas=3.0)]
    (card,) = today.audience_cards({"flags": flags, "window": AUDIENCE_WINDOW})
    assert card["money_per_day"] == 13


def test_no_audience_cards_before_the_first_read() -> None:
    assert today.audience_cards({"flags": [], "window": None}) == []


def test_audience_cards_have_their_own_group_on_today() -> None:
    assert today.GROUPS["audience"] == "Placement or audience"


# ------------------------------------------------------------------ Ads > Checks' cards (point 7)
def check(kind: str, severity: str, **over: Any) -> dict[str, Any]:
    """One problem as Ads > Checks lists it."""
    return {
        "id": f"{kind}:x1:0",
        "check": kind,
        "severity": severity,
        "name": "CR1 | hook",
        "where": "Quilts › Set 1",
        "spend_7d": 70.0,
        "problem": "What is wrong.",
        "fix": "What to do.",
        **over,
    }


@pytest.mark.parametrize(
    ("kind", "severity"),
    [
        ("page", "fix"),
        ("budget", "fix"),
        ("few_ads", "fix"),
        ("fresh", "fix"),
        ("page_load", "look"),
    ],
)
def test_these_checks_become_today_cards(kind: str, severity: str) -> None:
    (card,) = today.setup_cards([check(kind, severity)])
    assert (card["id"], card["group"], card["money_per_day"]) == (f"setup:{kind}:x1:0", "setup", 10)


@pytest.mark.parametrize(
    ("kind", "severity"),
    [("vertical", "fix"), ("mix", "fix"), ("offer", "fix"), ("page", "look"), ("fresh", "look")],
)
def test_these_checks_stay_on_the_checks_page(kind: str, severity: str) -> None:
    assert today.setup_cards([check(kind, severity)]) == []


def test_a_rule_of_thumb_card_is_medium_confidence() -> None:
    (look,) = today.setup_cards([check("page_load", "look")])
    (fix,) = today.setup_cards([check("page", "fix")])
    assert (look["confidence"], fix["confidence"]) == ("Medium", "High")


def test_a_planned_ads_card_says_it_is_not_live_yet() -> None:
    (card,) = today.setup_cards([check("page", "fix", planned=True, spend_7d=0.0)])
    assert card["where"] == "Not live yet · Quilts › Set 1"
    assert (card["money_per_day"], card["money_label"]) == (0, "")


def test_a_set_up_card_opens_the_list_its_problem_is_in() -> None:
    """Tester review, 18 Dec 2026: "Open Set-up check" opened To fix even for a To look at row."""
    (look,) = today.setup_cards([check("page_load", "look")])
    (fix,) = today.setup_cards([check("page", "fix")])
    assert (look["part"], fix["part"]) == ("look", "fix")
