"""CRO Site health, "Why taps are slow on phones" (cro/tap_facts.py and cro/tap_checks.py, owner
16 Dec 2026): naming tools from file addresses, what a lab test and our homepage show, Meta's
automatic events setting, each check at its limits, grouping one tool's reasons into one item,
old facts turning grey, the Action plan cards and the tab's notes. Made-up pages, pixel ids and lab
answers only; no network.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from tests.unit.cro.test_behaviour import CFG, STORE, FakeDb

from flowmerce.modules.cro import homepage_read, recommendations, tap_checks, tap_facts
from flowmerce.modules.shipping.supabase import SupabaseClient

OWN = "ridhi.example"
NY = ZoneInfo("America/New_York")
TODAY = date(2026, 12, 16)
PIXEL_A, PIXEL_B = "111111111111111", "222222222222222"


@pytest.fixture(autouse=True)
def _switch(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("CRO_TAP_CHECKS", "on")
    monkeypatch.setenv("CRO_LAB_TEST_READ", "true")
    monkeypatch.setenv("CRO_HOMEPAGE_READ", "true")
    yield


# ----------------------------------------------------------------------------- naming tools
@pytest.mark.parametrize(
    ("url", "tool"),
    [
        ("https://widget.freshworks.com/widgets/1.js", "Freshworks chat"),
        ("https://rts-static-prod.freshworksapi.com/a.js", "Freshworks chat"),
        ("https://scripts.clarity.ms/0.8/clarity.js", "Microsoft Clarity"),
        ("https://cdn.shopify.com/extensions/01ab/judgeme-904/assets/w.js", "Judge.me"),
        ("https://cdn.shopify.com/extensions/01ab/propel-replays-88/assets/p.js", "Propel Replays"),
        ("https://cdn.shopify.com/extensions/01ab/shopify-chat-12/assets/c.js", "Shopify chat"),
        ("https://cdn.shopify.com/extensions/01ab/size-chart-pro-3/assets/s.js", "Size chart pro"),
        ("https://ridhi.example/cdn/shop/t/1/assets/theme.js", "Theme (our store)"),
        ("https://www.ridhi.example/collections/quilts", "Theme (our store)"),
        ("https://cdn.shopify.com/s/files/1/0/t/1/assets/a.js", "Theme (our store)"),
        ("https://ridhi.example/cdn/shopifycloud/checkout.js", "Shopify"),
        ("https://cdn.shopify.com/shopifycloud/perf.js", "Shopify"),
        ("https://www.googletagmanager.com/gtm.js?id=GTM-ABCDE", "Google tags"),
        ("https://connect.facebook.net/en_US/fbevents.js", "Meta pixel"),
        ("https://unknown.example.net/x.js", "Other (unknown.example.net)"),
        ("not a link", "Other"),
    ],
)
def test_a_file_is_named_by_its_address_not_lumped_under_shopify(url: str, tool: str) -> None:
    assert tap_facts.tool_of(url, OWN) == tool


# ----------------------------------------------------------------------------- the lab test
def lab_answer(
    scripts: list[tuple[str, float]] | None = None,
    requests: list[tuple[str, int, str]] | None = None,
    elements: int | None = 1200,
) -> dict[str, Any]:
    """A made-up PageSpeed answer: script time per file, files fetched, page elements."""
    boot = [{"url": u, "scripting": ms, "scriptParseCompile": 0.0} for u, ms in scripts or []]
    net = [
        {"url": u, "transferSize": size, "resourceType": kind} for u, size, kind in requests or []
    ]
    audits: dict[str, Any] = {
        "bootup-time": {"details": {"items": boot}},
        "network-requests": {"details": {"items": net}},
    }
    if elements is not None:
        stats = [{"statistic": "Total elements", "value": {"type": "numeric", "value": elements}}]
        audits["dom-size-insight"] = {"details": {"items": stats}}
    return {"lighthouseResult": {"audits": audits}}


def test_a_lab_test_gives_time_and_size_per_tool_ids_and_repeats() -> None:
    answer = lab_answer(
        scripts=[
            ("https://widget.freshworks.com/a.js", 400.4),
            ("https://widget.freshworks.com/b.js", 100.2),
            ("Unattributable", 900.0),
        ],
        requests=[
            ("https://widget.freshworks.com/a.js", 2048, "Script"),
            (f"https://connect.facebook.net/signals/config/{PIXEL_A}?v=2", 1024, "Script"),
            ("https://www.googletagmanager.com/gtm.js?id=GTM-AAAAA", 512, "Script"),
            ("https://www.googletagmanager.com/gtm.js?id=GTM-BBBBB", 512, "Script"),
            ("https://cdn.shopify.com/extensions/01/judgeme-9/assets/w.js?v=1", 100, "Script"),
            ("https://cdn.shopify.com/extensions/01/judgeme-9/assets/w.js?v=2", 100, "Script"),
            ("https://ridhi.example/hero.jpg", 4096, "Image"),
        ],
        elements=3587,
    )
    got = tap_facts.lab_summary(answer, "/collections/quilts", OWN)
    assert got["tools"]["Freshworks chat"] == {"ms": 501, "kb": 2}
    assert "Other" not in got["tools"]  # "Unattributable" has no file to name
    assert got["tools"]["Theme (our store)"] == {"ms": 0, "kb": 4}
    assert got["elements"] == 3587
    assert got["pixels"] == [PIXEL_A] and got["gtm"] == ["GTM-AAAAA", "GTM-BBBBB"]
    # Google's own tag file loads once per container by design: only Judge.me counts as twice
    assert got["twice"] == [
        {"file": "cdn.shopify.com/extensions/01/judgeme-9/assets/w.js", "times": 2}
    ]


def test_the_same_tag_manager_container_loaded_twice_is_caught() -> None:
    gtm = "https://www.googletagmanager.com/gtm.js?id=GTM-AAAAA"
    answer = lab_answer(requests=[(gtm, 512, "Script"), (gtm + "&l=dataLayer", 512, "Script")])
    got = tap_facts.lab_summary(answer, "/", OWN)
    assert got["twice"] == [{"file": "www.googletagmanager.com/gtm.js?id=GTM-AAAAA", "times": 2}]
    f = {**facts(), "home": home()}
    f["lab"]["twice"] = [{**got["twice"][0], "page": "/"}]
    (reason,) = items_of(f)["Google tags"]["reasons"]
    assert reason["evidence"] == "gtm.js?id=GTM-AAAAA runs 2 times on /"


def test_an_address_that_cannot_be_read_is_other_not_a_crash() -> None:
    answer = lab_answer(
        scripts=[("https://[bad/x.js", 120.0)], requests=[("https://[bad/x.js", 10, "Script")]
    )
    got = tap_facts.lab_summary(answer, "/", OWN)
    assert got["tools"] == {"Other": {"ms": 120, "kb": 0}}


def test_an_empty_answer_gives_an_empty_summary() -> None:
    got = tap_facts.lab_summary({}, "/", OWN)
    assert got == {"page": "/", "tools": {}, "elements": None, "twice": [], "pixels": [], "gtm": []}


def test_a_days_pages_keep_each_tool_at_its_worst_page_heaviest_first() -> None:
    home = {
        "page": "/",
        "tools": {"Klaviyo": {"ms": 90, "kb": 50}, "Meta pixel": {"ms": 150, "kb": 9}},
        "elements": 1800,
        "twice": [],
        "pixels": [PIXEL_A],
        "gtm": [],
    }
    quilts = {
        "page": "/collections/quilts",
        "tools": {"Klaviyo": {"ms": 170, "kb": 40}},
        "elements": 3600,
        "twice": [{"file": "a.example/x.js", "times": 3}],
        "pixels": [PIXEL_A],
        "gtm": ["GTM-AAAAA"],
    }
    got = tap_facts.merge_lab([home, quilts])
    assert [(t["name"], t["ms"], t["page"]) for t in got["tools"]] == [
        ("Klaviyo", 170, "/collections/quilts"),
        ("Meta pixel", 150, "/"),
    ]
    assert got["elements"] == {"count": 3600, "page": "/collections/quilts"}
    assert got["twice"] == [{"file": "a.example/x.js", "times": 3, "page": "/collections/quilts"}]
    assert got["pixels"] == [PIXEL_A] and got["gtm"] == ["GTM-AAAAA"]
    assert got["pages"] == ["/", "/collections/quilts"]


def test_no_pages_give_no_element_count() -> None:
    assert tap_facts.merge_lab([])["elements"] is None


# ----------------------------------------------------------------------------- the homepage
HOMEPAGE = (
    "<html><head>"
    f"<script>fbq('init', '{PIXEL_A}');</script>"
    '<script>var c = {"configuration":"{\\"pixel_id\\":\\"' + PIXEL_B + '\\",\\"x\\":1}"};</script>'
    "<script async src='https://www.googletagmanager.com/gtag/js?id=GTM-AAAAA'></script>"
    "<script>var g = 'GTM-BBBBB';</script>"
    '<script src="//ridhi.example/cdn/shop/t/1/assets/home.js?v=1" defer></script>'
    '<script src="//ridhi.example/cdn/shop/t/1/assets/home.js?v=1" defer></script>'
    '<script src="//ridhi.example/cdn/shop/t/1/assets/home.js?v=1" defer></script>'
    "</head><body><div id='shopify-chat-app-embed-data'></div>"
    "<script src='https://ridhi.example/a/goaffpro/loader.js'></script>"
    "<script src='https://cdn.shopify.com/extensions/01/affliate-by-secomapp-1/a.js'></script>"
    "</body></html>"
)


def test_the_homepage_shows_pixels_containers_apps_and_repeated_scripts() -> None:
    got = tap_facts.home_found(HOMEPAGE, OWN)
    assert got["pixels"] == [
        PIXEL_A,
        PIXEL_B,
    ]  # pasted in the theme and set by Shopify's connection
    assert got["gtm"] == ["GTM-AAAAA", "GTM-BBBBB"]
    assert got["tools"] == ["GoAffPro", "Shopify chat", "UpPromote (Secomapp)"]
    assert got["twice"] == [{"file": "ridhi.example/cdn/shop/t/1/assets/home.js", "times": 3}]


def test_an_empty_homepage_shows_nothing() -> None:
    got = tap_facts.home_found("", OWN)
    assert got == {"tools": [], "pixels": [], "gtm": [], "twice": [], "own_host": OWN}


@pytest.mark.parametrize(
    ("js", "on"),
    [
        (f'optIn("{PIXEL_A}", "InferredEvents", true);', True),
        (f'optIn("{PIXEL_A}",  "InferredEvents",true)', True),
        (f'optIn("{PIXEL_A}", "InferredEvents", false);', False),
        (f'optIn("{PIXEL_B}", "InferredEvents", true);', False),  # another pixel's line
        (f'optIn("{PIXEL_A}", "AutomaticMatching", true);', False),
        ("", False),
    ],
)
def test_metas_settings_file_says_whether_automatic_events_are_on(js: str, on: bool) -> None:
    assert tap_facts.automatic_events(js, PIXEL_A) is on


def test_a_pixel_file_that_cannot_be_read_is_kept_with_its_reason() -> None:
    def fetch(url: str) -> homepage_read.FileRead:
        if PIXEL_B in url:
            return homepage_read.FileRead("failed", url, "The site answered 500.")
        return homepage_read.FileRead(
            "read", url, "", f'optIn("{PIXEL_A}", "InferredEvents", true)'
        )

    got = tap_facts.pixel_settings([PIXEL_A, PIXEL_B], fetch)
    assert got == {
        PIXEL_A: {"state": "read", "automatic_events": True},
        PIXEL_B: {"state": "not_read", "message": "The site answered 500."},
    }


# ----------------------------------------------------------------------------- saving
OWNER = {"workspace_id": STORE["workspace_id"], "store_id": STORE["id"]}


def client(db: FakeDb) -> SupabaseClient:
    return SupabaseClient(CFG, httpx.MockTransport(db))


def test_the_lab_part_is_saved_alone_so_the_homepage_part_stays() -> None:
    db = FakeDb()
    tap_facts.save_lab(OWNER, TODAY, [tap_facts.lab_summary({}, "/", OWN)], client(db))
    ((_, _, params, rows),) = db.posted(tap_facts.TABLE)
    assert params["on_conflict"] == "store_id"
    assert set(rows[0]) == {"workspace_id", "store_id", "lab", "lab_day", "updated_at"}
    assert rows[0]["lab_day"] == "2026-12-16" and rows[0]["lab"]["pages"] == ["/"]


def test_a_day_without_phone_tests_saves_nothing() -> None:
    db = FakeDb()
    tap_facts.save_lab(OWNER, TODAY, [], client(db))
    assert db.posted(tap_facts.TABLE) == []


def test_the_homepage_part_carries_each_pixels_setting() -> None:
    db = FakeDb()
    found = tap_facts.home_found(HOMEPAGE, OWN)
    read = lambda url: homepage_read.FileRead("read", url, "", "")  # noqa: E731
    tap_facts.save_home(OWNER, TODAY, found, client(db), read)
    ((_, _, _, rows),) = db.posted(tap_facts.TABLE)
    assert set(rows[0]) == {"workspace_id", "store_id", "home", "home_day", "updated_at"}
    assert rows[0]["home"]["pixel_settings"][PIXEL_A] == {
        "state": "read",
        "automatic_events": False,
    }


def test_a_save_that_fails_is_logged_not_raised(caplog: pytest.LogCaptureFixture) -> None:
    tap_facts.save_lab(
        OWNER, TODAY, [tap_facts.lab_summary({}, "/", OWN)], client(FakeDb(fail=True))
    )
    assert "not saved" in caplog.text


# ----------------------------------------------------------------------------- the checks
def facts(
    tools: list[tuple[str, int]] | None = None,
    elements: int | None = 1000,
    lab_ids: dict[str, list[str]] | None = None,
    home: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fresh facts: the lab's tools (name, ms) on /collections/quilts, and a homepage part."""
    lab = {
        "pages": ["/collections/quilts"],
        "tools": [
            {"name": n, "ms": ms, "kb": 10, "page": "/collections/quilts"} for n, ms in tools or []
        ],
        "elements": {"count": elements, "page": "/collections/quilts"}
        if elements is not None
        else None,
        "twice": [],
        "pixels": (lab_ids or {}).get("pixels", []),
        "gtm": (lab_ids or {}).get("gtm", []),
    }
    return {"lab": lab, "home": home, "lab_day": TODAY.isoformat(), "home_day": None}


def items_of(f: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {i["subject"]: i for i in tap_checks.checklist(f)["items"]}


@pytest.mark.parametrize(
    ("ms", "state"),
    [(0, None), (99, None), (100, "amber"), (249, "amber"), (250, "red"), (1054, "red")],
)
def test_a_tool_is_heavy_from_100_ms_and_red_from_250_ms(ms: int, state: str | None) -> None:
    got = items_of(facts([("Freshworks chat", ms)]))
    assert (got["Freshworks chat"]["state"] if got else None) == state


def test_a_tool_we_need_is_told_to_load_later_never_to_go() -> None:
    got = items_of(facts([("Microsoft Clarity", 329), ("Freshworks chat", 550)]))
    (clarity,) = got["Microsoft Clarity"]["reasons"]
    assert clarity["check"] == "heavy_needed" and "Remove" not in clarity["fix"]
    assert got["Freshworks chat"]["reasons"][0]["check"] == "heavy_drop"


def test_our_theme_and_shopify_are_shown_but_never_a_tool_to_drop() -> None:
    f = facts([("Theme (our store)", 827), ("Shopify", 400)])
    assert items_of(f) == {}
    assert [t["name"] for t in tap_checks.tools_table(f)] == ["Theme (our store)", "Shopify"]


def test_the_tool_table_marks_what_we_need() -> None:
    rows = tap_checks.tools_table(facts([("Freshworks chat", 550), ("Klaviyo", 126)]))
    assert [(r["name"], r["needed"]) for r in rows] == [
        ("Freshworks chat", False),
        ("Klaviyo", True),
    ]


@pytest.mark.parametrize(
    ("count", "state"),
    [(1499, None), (1500, "amber"), (2999, "amber"), (3000, "red"), (6552, "red")],
)
def test_page_elements_are_amber_from_1500_and_red_from_3000(count: int, state: str | None) -> None:
    got = items_of(facts(elements=count))
    assert (got["Page size"]["state"] if got else None) == state


def test_no_element_count_is_not_checked_rather_than_passed() -> None:
    got = tap_checks.checklist(facts(elements=None))
    assert "Too many page elements" in got["not_checked"]


def home(**parts: Any) -> dict[str, Any]:
    return {"tools": [], "pixels": [], "gtm": [], "twice": [], "own_host": OWN, **parts}


def test_freshworks_tripping_two_checks_is_one_item_with_both_reasons() -> None:
    f = {
        **facts([("Freshworks chat", 550)]),
        "home": home(tools=["Freshworks chat", "Shopify chat"]),
    }
    got = items_of(f)
    assert list(got) == ["Freshworks chat"]
    assert [r["check"] for r in got["Freshworks chat"]["reasons"]] == ["heavy_drop", "two_chats"]
    assert got["Freshworks chat"]["key"] == "tap_check:freshworks_chat"


def test_one_chat_passes() -> None:
    got = tap_checks.checklist({**facts(), "home": home(tools=["Shopify chat"])})
    assert "Two chat tools" in got["passed"]


def test_without_a_homepage_read_the_presence_checks_are_not_checked_never_passed() -> None:
    # Google's lab test gives no cookie consent: one pixel in it does not mean one on the page
    f = facts([("Freshworks chat", 550)], lab_ids={"pixels": [PIXEL_A], "gtm": ["GTM-AAAAA"]})
    got = tap_checks.checklist(f)
    for title in (
        "Two Meta pixels",
        "Two Google Tag Manager containers",
        "Script loaded twice",
        "Two chat tools",
        "Two session recorders",
        "Two affiliate apps",
        "Meta automatic events",
    ):
        assert title in got["not_checked"] and title not in got["passed"], title
    assert [i["subject"] for i in got["items"]] == ["Freshworks chat"]  # tool time is lab-only


def test_the_lab_adds_to_the_homepage_read() -> None:
    f = {**facts(lab_ids={"pixels": [PIXEL_B]}), "home": home(pixels=[PIXEL_A])}
    assert items_of(f)["Meta pixel"]["reasons"][0]["check"] == "two_pixels"


def test_the_same_pixel_seen_by_the_lab_and_on_the_homepage_is_one_pixel() -> None:
    f = {**facts(lab_ids={"pixels": [PIXEL_A]}), "home": home(pixels=[PIXEL_A])}
    assert "Two Meta pixels" in tap_checks.checklist(f)["passed"]
    f = {**facts(lab_ids={"pixels": [PIXEL_A]}), "home": home(pixels=[PIXEL_B])}
    (reason,) = items_of(f)["Meta pixel"]["reasons"]
    assert (
        reason["check"] == "two_pixels"
        and PIXEL_A in reason["evidence"]
        and PIXEL_B in reason["evidence"]
    )


def test_two_tag_manager_containers_are_red() -> None:
    got = items_of({**facts(), "home": home(gtm=["GTM-AAAAA", "GTM-BBBBB"])})
    assert got["Google tags"]["reasons"][0]["check"] == "two_gtm"


@pytest.mark.parametrize(
    ("settings", "outcome"),
    [
        ({}, "not_checked"),
        ({PIXEL_A: {"state": "not_read", "message": "x"}}, "not_checked"),
        ({PIXEL_A: {"state": "read", "automatic_events": False}}, "passed"),
        ({PIXEL_A: {"state": "read", "automatic_events": True}}, "red"),
    ],
)
def test_automatic_events_are_red_only_when_metas_file_says_so(
    settings: dict[str, Any], outcome: str
) -> None:
    got = tap_checks.checklist({**facts(), "home": home(pixel_settings=settings)})
    if outcome == "red":
        assert got["items"][0]["reasons"][0]["check"] == "auto_events"
    else:
        assert "Meta automatic events" in got[outcome]


def test_a_second_session_recorder_is_named_and_clarity_is_kept() -> None:
    got = items_of({**facts(), "home": home(tools=["Microsoft Clarity", "Propel Replays"])})
    assert got["Propel Replays"]["reasons"][0]["check"] == "two_recorders"


def test_two_affiliate_apps_are_one_item() -> None:
    got = items_of({**facts(), "home": home(tools=["GoAffPro", "UpPromote (Secomapp)"])})
    assert got["Affiliate apps"]["state"] == "red"


def test_a_script_run_three_times_names_its_tool_and_count() -> None:
    twice = [{"file": f"{OWN}/cdn/shop/t/1/assets/home.js", "times": 3}]
    got = items_of({**facts(), "home": home(twice=twice)})
    (reason,) = got["Theme (our store)"]["reasons"]
    assert reason["evidence"] == "home.js runs 3 times on /"


def test_a_script_address_without_a_file_name_is_called_by_its_tool() -> None:
    twice = [{"file": "googleads.g.doubleclick.net/pagead/viewthroughconversion/1/", "times": 2}]
    (item,) = items_of({**facts(), "home": home(twice=twice)}).values()
    (reason,) = item["reasons"]
    assert reason["names"] == [item["subject"]] == ["Google tags"]
    assert reason["evidence"] == "Google tags runs 2 times on /"


def test_the_screen_gets_what_was_found_as_names_and_time_not_only_a_sentence() -> None:
    tools = ["Freshworks chat", "GoAffPro", "Shopify chat", "UpPromote (Secomapp)"]
    f = {
        **facts([("Freshworks chat", 1054)], elements=3000),
        "home": home(
            tools=tools,
            pixels=[PIXEL_A, PIXEL_B],
            gtm=["GTM-AAAAA", "GTM-BBBBB"],
            twice=[{"file": f"{OWN}/cdn/shop/t/1/assets/home.js", "times": 3}],
            pixel_settings={PIXEL_A: {"state": "read", "automatic_events": True}},
        ),
    }
    reasons = [r for i in tap_checks.checklist(f)["items"] for r in i["reasons"]]
    assert {r["check"]: r["page"] for r in reasons if r["page"]} == {
        "heavy_drop": "/collections/quilts"
    }
    assert {r["check"]: (r["names"], r["ms"]) for r in reasons} == {
        "heavy_drop": (["Freshworks chat"], 1054),
        "two_chats": (["Freshworks chat", "Shopify chat"], None),
        "auto_events": ([PIXEL_A], None),
        "two_pixels": (sorted([PIXEL_A, PIXEL_B]), None),
        "two_gtm": (["GTM-AAAAA", "GTM-BBBBB"], None),
        "loaded_twice": (["home.js"], None),
        "two_affiliates": (["GoAffPro", "UpPromote (Secomapp)"], None),
        "elements": ([], None),
    }


def test_red_items_come_before_amber_ones() -> None:
    got = tap_checks.checklist(facts([("Klaviyo", 120), ("Freshworks chat", 550)]))
    assert [(i["subject"], i["state"]) for i in got["items"]] == [
        ("Freshworks chat", "red"),
        ("Klaviyo", "amber"),
    ]


# ----------------------------------------------------------------------------- old facts
def row(lab_age: int | None, home_age: int | None) -> dict[str, Any]:
    f = facts([("Freshworks chat", 550)])
    return {
        "lab": f["lab"],
        "lab_day": (TODAY - timedelta(days=lab_age)).isoformat() if lab_age is not None else None,
        "home": home(gtm=["GTM-AAAAA", "GTM-BBBBB"]),
        "home_day": (TODAY - timedelta(days=home_age)).isoformat()
        if home_age is not None
        else None,
    }


@pytest.mark.parametrize(("age", "used"), [(0, True), (3, True), (4, False)])
def test_lab_facts_older_than_3_days_turn_grey(age: int, used: bool) -> None:
    got = tap_checks.fresh_facts(row(age, 0), TODAY)
    assert (got["lab"] is not None) is used


@pytest.mark.parametrize(("age", "used"), [(10, True), (11, False)])
def test_homepage_facts_older_than_10_days_turn_grey(age: int, used: bool) -> None:
    got = tap_checks.fresh_facts(row(0, age), TODAY)
    assert (got["home"] is not None) is used


def test_without_a_row_every_check_is_not_checked_none_passed() -> None:
    got = tap_checks.checklist(tap_checks.fresh_facts(None, TODAY))
    assert got["items"] == [] and got["passed"] == []
    assert len(got["not_checked"]) == len(tap_checks.CHECKS)


@pytest.mark.parametrize(
    ("lab_switch", "home_switch", "lab_text", "home_text"),
    [
        ("", "", "is off (CRO_LAB_TEST_READ)", "is off (CRO_HOMEPAGE_READ)"),
        (
            "true",
            "true",
            "no lab test from the last 3 days",
            "no homepage read from the last 10 days",
        ),
    ],
)
def test_the_updates_drawer_says_why_checks_are_grey(
    monkeypatch: pytest.MonkeyPatch,
    lab_switch: str,
    home_switch: str,
    lab_text: str,
    home_text: str,
) -> None:
    monkeypatch.setenv("CRO_LAB_TEST_READ", lab_switch)
    monkeypatch.setenv("CRO_HOMEPAGE_READ", home_switch)
    notes = tap_checks.missing_notes(tap_checks.fresh_facts(None, TODAY))
    assert lab_text in notes["tap_lab"] and home_text in notes["tap_home"]


def test_fresh_facts_need_no_note() -> None:
    assert tap_checks.missing_notes(tap_checks.fresh_facts(row(0, 0), TODAY)) == {}


# ----------------------------------------------------------------------------- trend and Done days
def test_the_tap_trend_keeps_days_with_a_figure() -> None:
    rows = [
        {"day": "2026-12-10", "metrics": {"inp": {"p75": 231}}},
        {"day": "2026-12-11", "metrics": {}},
        {"day": "2026-12-12", "metrics": {"inp": {"p75": 225}}},
    ]
    assert tap_checks.trend_points(rows) == [
        {"day": "2026-12-10", "inp": 231},
        {"day": "2026-12-12", "inp": 225},
    ]


def test_done_marks_are_the_tap_cards_marked_done_newest_first() -> None:
    statuses = {
        "tap_check:freshworks_chat": {"status": "done", "updated_at": "2026-12-18T10:00:00Z"},
        "tap_check:meta_pixel": {"status": "done", "status_at": "2026-12-20T09:00:00+00:00"},
        "tap_check:page_size": {"status": "open", "updated_at": "2026-12-19T10:00:00Z"},
        "landing_fix:/collections/quilts": {"status": "done", "updated_at": "2026-12-19T10:00:00Z"},
    }
    got = tap_checks.done_marks(statuses, {"tap_check:freshworks_chat": "Freshworks chat"}, NY)
    assert [(m["day"], m["subject"]) for m in got] == [
        ("2026-12-20", "meta_pixel"),  # no longer on the list: its key's name
        ("2026-12-18", "Freshworks chat"),
    ]


@pytest.mark.parametrize(
    ("moment", "day"),
    [
        ("2026-12-19T00:30:00Z", "2026-12-18"),  # 7:30 pm on the 18th in New York
        ("2026-12-19T05:00:00+00:00", "2026-12-19"),  # midnight in New York
        ("2026-12-19T04:59:59+00:00", "2026-12-18"),
        ("2027-01-01T03:00:00Z", "2026-12-31"),  # the year's last evening
        ("2026-12-19", "2026-12-19"),  # a plain date stays
        ("2026-12-19T00:30:00", "2026-12-18"),  # no zone given: stored moments are UTC
        ("", None),
        (None, None),
        ("not a date", None),
    ],
)
def test_a_done_moment_is_the_stores_own_day(moment: str | None, day: str | None) -> None:
    assert tap_checks.store_day(moment, NY) == day


@pytest.mark.parametrize(
    ("figures", "ours", "expected"),
    [
        ([179, 108, None, 121], 225, {"with_figure": 3, "faster": 3}),
        ([179, 250], 225, {"with_figure": 2, "faster": 1}),
        ([225], 225, {"with_figure": 1, "faster": 0}),  # the same is not faster
        ([179], None, {"with_figure": 1, "faster": 0}),
        ([], 225, {"with_figure": 0, "faster": 0}),
    ],
)
def test_competitors_count_only_those_with_a_phone_figure(
    figures: list[int | None], ours: int | None, expected: dict[str, int]
) -> None:
    assert tap_checks.faster_competitors(figures, ours) == expected


# ----------------------------------------------------------------------------- cards and switch
def test_a_red_item_becomes_one_card_with_every_reason_place_and_person() -> None:
    f = {
        **facts([("Freshworks chat", 550)]),
        "home": home(tools=["Freshworks chat", "Shopify chat"]),
    }
    (card,) = recommendations.tap_check_items(tap_checks.checklist(f)["items"])
    assert card["key"] == "tap_check:freshworks_chat" and card["area"] == "Site health"
    assert card["title"] == "Phone taps: Freshworks chat"
    assert len(card["evidence_list"]) == 2
    assert "Where: Shopify > Apps" in card["steps"][0] and "Who: Developer" in card["steps"][0]
    assert "never changes the store" in card["steps"][-1]
    assert card["measure"]["goal"] == "200 ms" and card["measure"]["check_after_days"] == 28


@pytest.mark.parametrize(
    ("key", "tap"), [("tap_check:meta_pixel", True), ("page_speed:product", False), ("", False)]
)
def test_only_tap_check_keys_are_judged_on_the_tap_trend(key: str, tap: bool) -> None:
    assert tap_checks.is_tap_key(key) is tap


def test_switched_off_the_tab_and_the_plan_read_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CRO_TAP_CHECKS", "")

    def no_reads() -> None:
        raise AssertionError("read while switched off")

    monkeypatch.setattr(tap_checks, "cro_client", no_reads)
    assert tap_checks.for_tab("RBP", LOCAL_NOON) == {}
    assert tap_checks.plan_items("RBP", TODAY) == []


# ----------------------------------------------------------------------------- switched on
LOCAL_NOON = datetime(2026, 12, 16, 12, tzinfo=NY)


class Reads(FakeDb):
    """FakeDb that also keeps each read's table and filters; tables in `missing` do not exist."""

    def __init__(self, missing: tuple[str, ...] = ()) -> None:
        super().__init__()
        self.reads: list[tuple[str, list[tuple[str, str]]]] = []
        self.missing = missing

    def __call__(self, request: httpx.Request) -> httpx.Response:
        table = request.url.path.rsplit("/", 1)[-1]
        if request.method == "GET":
            self.reads.append((table, list(request.url.params.multi_items())))
            if table in self.missing:
                return httpx.Response(404, json={"code": "PGRST205", "message": "no such table"})
        return super().__call__(request)

    def filters(self, table: str) -> list[tuple[str, str]]:
        return next(params for t, params in self.reads if t == table)


def stored_world(monkeypatch: pytest.MonkeyPatch, db: Reads) -> Reads:
    """A store whose lab test (2 days old) found Freshworks chat heavy and Klaviyo amber, whose
    homepage read shows two chats and two containers, with 2 days of Google's tap figure and one
    tap card marked Done on 9 Dec (New York)."""
    db.tables["cro_site_check"] = [
        {
            "lab": facts([("Freshworks chat", 550), ("Klaviyo", 130)])["lab"],
            "lab_day": "2026-12-14",
            "home": home(tools=["Freshworks chat", "Shopify chat"], gtm=["GTM-AAAAA", "GTM-BBBBB"]),
            "home_day": "2026-12-14",
        }
    ]
    db.tables["cro_page_speed"] = [
        {"day": "2026-12-14", "metrics": {"inp": {"p75": 231}}},
        {"day": "2026-12-15", "metrics": {"inp": {"p75": 227}}},
    ]
    done = {"tap_check:shopify_chat": {"status": "done", "status_at": "2026-12-10T01:00:00Z"}}
    monkeypatch.setattr(tap_checks, "cro_client", lambda: client(db))
    monkeypatch.setattr(tap_checks.data, "rec_statuses", lambda store: done)
    monkeypatch.delenv("CRO_COMPETITORS", raising=False)
    tap_checks.data.forget_reads()
    return db


def test_the_tab_shows_the_answer_checklist_trend_and_done_days(world: Reads) -> None:
    got = tap_checks.for_tab("RBP", LOCAL_NOON)
    assert got["tap_notes"] == {}
    tap = got["tap"]
    assert (tap["inp"], tap["inp_day"], tap["goal"]) == (227, "2026-12-15", 200)
    assert [(i["subject"], i["state"]) for i in tap["items"]] == [
        ("Freshworks chat", "red"),
        ("Google tags", "red"),
        ("Klaviyo", "amber"),
    ]
    assert tap["done"] == [
        {"key": "tap_check:shopify_chat", "day": "2026-12-09", "subject": "shopify_chat"}
    ]
    assert tap["competitors"] == {"with_figure": 0, "faster": 0}  # Competitors is off
    assert (tap["lab_day"], tap["home_day"]) == ("2026-12-14", "2026-12-14")


@pytest.fixture(autouse=False)
def world(monkeypatch: pytest.MonkeyPatch) -> Iterator[Reads]:
    yield stored_world(monkeypatch, Reads())
    tap_checks.data.forget_reads()


def test_the_tap_trend_reads_8_weeks_of_googles_phone_figure_for_this_store(world: Reads) -> None:
    tap_checks.for_tab("RBP", LOCAL_NOON)
    store = f"eq.{STORE['id']}"
    assert ("store_id", store) in world.filters("cro_site_check")
    trend = world.filters("cro_page_speed")
    for wanted in [
        ("store_id", store),
        ("source", "eq.field"),
        ("device", "eq.mobile"),
        ("status", "eq.ok"),
        ("day", "gte.2026-10-21"),  # 56 days before 16 Dec
    ]:
        assert wanted in trend, wanted


def test_the_tabs_four_reads_go_through_the_pages_runner_together(world: Reads) -> None:
    batches: list[int] = []

    def together(*calls: Callable[[], Any]) -> list[Any]:
        batches.append(len(calls))
        return [call() for call in calls]

    got = tap_checks.for_tab("RBP", LOCAL_NOON, together)
    assert batches == [4] and got["tap"]["inp"] == 227


def test_a_missing_table_says_which_sql_to_run(monkeypatch: pytest.MonkeyPatch) -> None:
    stored_world(monkeypatch, Reads(missing=("cro_site_check",)))
    got = tap_checks.for_tab("RBP", LOCAL_NOON)
    tap_checks.data.forget_reads()
    assert got == {
        "tap_notes": {
            "tap": "The tap checks cannot be shown yet: run new-database-sql/cro_site_check.sql."
        }
    }


def test_the_action_plan_gets_only_the_red_items(world: Reads) -> None:
    assert [i["subject"] for i in tap_checks.plan_items("RBP", TODAY)] == [
        "Freshworks chat",
        "Google tags",
    ]
    assert [t for t, _ in world.reads if t not in ("store",)] == ["cro_site_check"]  # one read


def test_the_action_plan_shows_no_tap_cards_when_the_row_cannot_be_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stored_world(monkeypatch, Reads(missing=("cro_site_check",)))
    assert tap_checks.plan_items("RBP", TODAY) == []


def test_competitors_beating_our_figure_are_counted_from_one_small_read(
    world: Reads, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CRO_COMPETITORS", "on")
    asked: list[str] = []

    def figures(brand: str, now: datetime, together: object) -> list[dict[str, Any]]:
        asked.append(brand)
        # the desktop figure is never mistaken for the phone one
        return [{"phone": {"inp": v}, "desktop": {"inp": 10}} for v in (179, 240, None)]

    monkeypatch.setattr(tap_checks.competitor_speed, "kept_figures", figures)
    tap = tap_checks.for_tab("RBP", LOCAL_NOON)["tap"]
    assert tap["competitors"] == {"with_figure": 2, "faster": 1} and asked == ["ridhi"]


def test_site_health_keeps_the_speed_notes_and_adds_the_tap_notes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from flowmerce.modules.cro import service

    monkeypatch.setattr(service, "_ctx", lambda brand: ("RBP", NY, LOCAL_NOON))
    monkeypatch.setattr(service, "_session_report", lambda brand, rq, build: {"brand": brand})
    monkeypatch.setattr(
        service.speed_tests,
        "for_tab",
        lambda store, today: {"speed": {}, "speed_notes": {"lab": "x"}},
    )

    def tab(store: str, now: datetime, together: object) -> dict[str, Any]:
        assert together is service._together  # the reads run at the same time, not one by one
        return {"tap": {"inp": 227}, "tap_notes": {"tap_home": "y"}}

    monkeypatch.setattr(service.tap_checks, "for_tab", tab)
    service.data.forget_reads()  # page answers are kept 5 minutes (service._kept)
    got = service.site_health("ridhi", None)  # type: ignore[arg-type]
    assert got["speed_notes"] == {"lab": "x", "tap_home": "y"} and got["tap"] == {"inp": 227}
    monkeypatch.setattr(service.tap_checks, "for_tab", lambda s, now, together: {})  # switched off
    service.data.forget_reads()
    got = service.site_health("ridhi", None)  # type: ignore[arg-type]
    service.data.forget_reads()
    assert got["speed_notes"] == {"lab": "x"} and got["tap"] is None
