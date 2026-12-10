"""The Clarity helper (cro/clarity.py): what it asks Clarity, which failures it asks again, how it
counts attempts, and how Clarity's metric blocks become one row per page. No network: Clarity is a
MockTransport.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from flowmerce.modules.cro import clarity

PROJECT = clarity.ClarityProject("ridhi", "secret-token-123")
HOSTS = frozenset({"shop.com", "www.shop.com"})
SHOP = clarity.ClarityProject("ridhi", "secret-token-123", HOSTS, "shop.com")


def traffic(url: str, sessions: int, **dims: str) -> dict[str, Any]:
    return {"totalSessionCount": str(sessions), "totalBotSessionCount": "0", "URL": url, **dims}


def clarity_answering(
    *answers: httpx.Response | Exception,
) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    """A Clarity that gives `answers` in turn (an exception is raised as a network failure)."""
    seen: list[httpx.Request] = []
    queue = list(answers)

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        answer = queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return httpx.MockTransport(handle), seen


def read(
    transport: httpx.MockTransport, calls_left: int = 8
) -> tuple[Callable[[], Any], list[str], list[float]]:
    outcomes: list[str] = []
    pauses: list[float] = []

    def go() -> clarity.Insights:
        return clarity.read_insights(
            PROJECT,
            ("URL", "Device"),
            calls_left=calls_left,
            on_call=outcomes.append,
            transport=transport,
            sleep=pauses.append,
        )

    return go, outcomes, pauses


OK = httpx.Response(
    200, json=[{"metricName": "Traffic", "information": [traffic("https://x.com/a", 9)]}]
)


# ------------------------------------------------------------------ asking Clarity
def test_asks_for_the_last_24_hours_by_the_given_dimensions_with_the_token() -> None:
    transport, seen = clarity_answering(OK)
    go, outcomes, _ = read(transport)
    got = go()
    q = seen[0].url.params
    assert (q["numOfDays"], q["dimension1"], q["dimension2"]) == ("1", "URL", "Device")
    assert "dimension3" not in q
    assert seen[0].headers["Authorization"] == "Bearer secret-token-123"
    assert outcomes == ["ok"] and got.attempts == 1 and not got.cut_off


@pytest.mark.parametrize(
    ("status", "state"),
    [(401, "token_refused"), (403, "token_refused"), (429, "daily_limit"), (400, "error")],
)
def test_a_refusal_is_not_asked_again(status: int, state: str) -> None:
    transport, seen = clarity_answering(httpx.Response(status, text="no"))
    go, outcomes, pauses = read(transport)
    with pytest.raises(clarity.ClarityError) as e:
        go()
    assert e.value.state == state and len(seen) == 1 and outcomes == [state] and pauses == []
    assert "secret-token-123" not in e.value.message


def test_a_server_error_is_asked_again_after_a_pause() -> None:
    transport, seen = clarity_answering(httpx.Response(503), OK)
    go, outcomes, pauses = read(transport)
    got = go()
    assert len(seen) == 2 and outcomes == ["server_error", "ok"] and pauses == [5.0]
    assert got.attempts == 2


def test_network_failures_stop_after_three_attempts_with_growing_pauses() -> None:
    transport, seen = clarity_answering(*[httpx.ConnectError("down")] * 3)
    go, outcomes, pauses = read(transport)
    with pytest.raises(clarity.ClarityError) as e:
        go()
    assert e.value.state == "connection_failed" and len(seen) == 3
    assert outcomes == ["connection_failed"] * 3 and pauses == [5.0, 20.0]


def test_retries_never_go_past_the_calls_left() -> None:
    transport, seen = clarity_answering(httpx.Response(500), OK)
    go, outcomes, _ = read(transport, calls_left=1)
    with pytest.raises(clarity.ClarityError) as e:
        go()
    assert e.value.state == "server_error" and len(seen) == 1 and outcomes == ["server_error"]


def test_no_calls_left_means_clarity_is_not_asked() -> None:
    transport, seen = clarity_answering(OK)
    go, outcomes, _ = read(transport, calls_left=0)
    with pytest.raises(clarity.ClarityError) as e:
        go()
    assert e.value.state == "daily_limit" and seen == [] and outcomes == []


def test_an_answer_that_is_not_a_list_is_an_error() -> None:
    transport, _ = clarity_answering(httpx.Response(200, json={"message": "?"}))
    go, outcomes, _ = read(transport)
    with pytest.raises(clarity.ClarityError) as e:
        go()
    assert e.value.state == "error" and outcomes == ["error"]


# ------------------------------------------------------------------ the row limit
@pytest.mark.parametrize(("count", "cut"), [(999, False), (1000, True)])
def test_a_metric_with_the_full_1000_rows_is_flagged_as_cut_off(count: int, cut: bool) -> None:
    body = [
        {"metricName": "Traffic", "information": [traffic(f"/p{i}", 9) for i in range(count)]},
        {"metricName": "Rage Click Count", "information": []},
    ]
    assert clarity.is_cut_off(body) is cut


# ------------------------------------------------------------------ one row per page
def test_metric_blocks_become_one_row_per_page_and_device() -> None:
    body = [
        {
            "metricName": "Traffic",
            "information": [
                traffic("https://shop.com/products/cloth?variant=1", 40, Device="Mobile"),
                traffic("https://shop.com/products/cloth?variant=1", 12, Device="PC"),
            ],
        },
        {
            "metricName": "Rage Click Count",
            "information": [
                {
                    "URL": "https://shop.com/products/cloth?variant=1",
                    "Device": "Mobile",
                    "sessionsCount": "7",
                },
            ],
        },
    ]
    rows = {r["device"]: r for r in clarity.rows(body, SHOP)}
    mobile = rows["Mobile"]
    assert mobile["page_url"] == "https://shop.com/products/cloth"
    assert mobile["page_path"] == "/products/cloth" and mobile["channel"] == clarity.ALL
    assert mobile["metrics"]["Rage Click Count"] == {"sessionsCount": 7}
    assert mobile["metrics"]["Traffic"]["totalSessionCount"] == 40
    assert "Rage Click Count" not in rows["PC"]["metrics"]


def test_rows_without_a_url_are_left_out() -> None:
    body = [
        {"metricName": "Traffic", "information": [traffic("", 50), {"totalSessionCount": "50"}]}
    ]
    assert clarity.rows(body, SHOP) == []


@pytest.mark.parametrize(("sessions", "kept"), [(0, False), (4, False), (5, True)])
def test_pages_below_the_minimum_visits_are_left_out(sessions: int, kept: bool) -> None:
    body = [{"metricName": "Traffic", "information": [traffic("/a", sessions)]}]
    assert bool(clarity.rows(body, SHOP)) is kept


def test_a_page_without_a_traffic_figure_is_kept() -> None:
    body = [
        {"metricName": "Dead Click Count", "information": [{"URL": "/a", "sessionsCount": "2"}]}
    ]
    assert [r["page_path"] for r in clarity.rows(body, SHOP)] == ["/a"]


def test_an_empty_answer_gives_no_rows() -> None:
    assert clarity.rows([], SHOP) == [] and clarity.is_cut_off([]) is False


def test_tagged_variants_of_one_page_count_together_for_the_minimum() -> None:
    # Three ad-tagged URLs of one product page, 2 visits each: one page with 6, so it is kept.
    variants = [traffic(f"https://shop.com/products/cloth?fbclid={i}", 2) for i in range(3)]
    body = [{"metricName": "Traffic", "information": [*variants, traffic("/other", 4)]}]
    [page] = clarity.rows(body, SHOP)
    assert page["page_path"] == "/products/cloth"
    assert page["metrics"]["Traffic"]["totalSessionCount"] == 6
    assert page["metrics"][clarity.MERGE_NOTE] == {"urlVariants": 3}


def test_the_minimum_is_counted_per_device() -> None:
    body = [
        {
            "metricName": "Traffic",
            "information": [traffic("/a", 3, Device="Mobile"), traffic("/a?x=1", 3, Device="PC")],
        }
    ]
    assert clarity.rows(body, SHOP) == []


@pytest.mark.parametrize(
    ("length", "kept"), [(clarity.MAX_URL_LENGTH, True), (clarity.MAX_URL_LENGTH + 1, False)]
)
def test_urls_longer_than_the_table_allows_are_skipped_and_counted(length: int, kept: bool) -> None:
    url = "/p?" + "u" * (length - 3)
    body = [{"metricName": "Traffic", "information": [traffic(url, 9), traffic("/ok", 9)]}]
    assert ("/p" in {r["page_path"] for r in clarity.rows(body, SHOP)}) is kept
    assert clarity.left_out(body, HOSTS)["long_urls"] == (0 if kept else 1)


# ------------------------------------------------------------------ tokens
def test_the_token_comes_from_the_brand_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CPC_CLARITY_TOKEN", " abc ")
    monkeypatch.delenv("RIDHI_CLARITY_TOKEN", raising=False)
    cpc = clarity.project_for("cpc")
    assert cpc is not None and cpc.token == "abc" and cpc.home == "cottonprintclub.com"
    # The store's own addresses only (seo/config.py defaults): web address, www, myshopify.
    assert cpc.hosts == {
        "cottonprintclub.com",
        "www.cottonprintclub.com",
        "liquidationfashion.myshopify.com",
    }
    assert clarity.project_for("ridhi") is None
    assert clarity.project_for("unknown") is None


def test_an_empty_device_in_a_split_read_is_unknown_not_all() -> None:
    body = [{"metricName": "Traffic", "information": [traffic("/a", 9, Device="")]}]
    assert [r["device"] for r in clarity.rows(body, SHOP)] == [clarity.UNKNOWN]


# ------------------------------------------------------------------ the real answer (7 Dec 2026)
# The first real read: the URL comes back as "Url", metric names have no spaces, figures
# are numbers, almost every URL carries ad tags, and theme previews
# appear on their own hosts.
REAL = [
    {
        "metricName": "Traffic",
        "information": [
            {
                "totalSessionCount": 3,
                "totalBotSessionCount": 0,
                "distinctUserCount": 3,
                "pagesPerSessionPercentage": 1,
                "Url": "https://shop.com/products/quilt?utm_source=facebook",
            },
            {
                "totalSessionCount": 2,
                "totalBotSessionCount": 1,
                "distinctUserCount": 2,
                "pagesPerSessionPercentage": 1,
                "Url": "https://shop.com/products/quilt?fbclid=abc",
            },
            {
                "totalSessionCount": 9,
                "totalBotSessionCount": 0,
                "distinctUserCount": 9,
                "pagesPerSessionPercentage": 1,
                "Url": "https://abc-123.shopifypreview.com/products/quilt",
            },
        ],
    },
    {
        "metricName": "ScrollDepth",
        "information": [
            {
                "averageScrollDepth": 62.5,
                "Url": "https://shop.com/products/quilt?utm_source=facebook",
            },
        ],
    },
    {
        "metricName": "DeadClickCount",
        "information": [
            {
                "sessionsCount": 3,
                "sessionsWithMetricPercentage": 33.3,
                "sessionsWithoutMetricPercentage": 66.7,
                "pagesViews": 1,
                "subTotal": 1,
                "Url": "https://shop.com/products/quilt?fbclid=abc",
            },
        ],
    },
]


def test_the_real_answer_gives_one_row_per_page_on_the_stores_own_host() -> None:
    [page] = clarity.rows(REAL, SHOP)
    assert page["page_url"] == "https://shop.com/products/quilt"
    assert page["page_path"] == "/products/quilt" and page["device"] == clarity.ALL
    # The theme preview's 9 visits are not counted; the two tagged URLs are added up.
    assert page["metrics"]["Traffic"] == {
        "distinctUserCount": 5,
        "pagesPerSessionPercentage": 1.0,
        "totalBotSessionCount": 1,
        "totalSessionCount": 5,
    }
    assert page["metrics"]["ScrollDepth"] == {"averageScrollDepth": 62.5}
    assert page["metrics"][clarity.MERGE_NOTE] == {"urlVariants": 2}


def test_theme_previews_are_left_out_and_counted() -> None:
    assert clarity.left_out(REAL, HOSTS) == {"long_urls": 0, "other_hosts": 1}


def test_the_dimension_is_read_whatever_its_case() -> None:
    body = [
        {
            "metricName": "Traffic",
            "information": [{"totalSessionCount": 9, "URL": "/a", "device": "Mobile"}],
        }
    ]
    assert [(r["page_path"], r["device"]) for r in clarity.rows(body, SHOP)] == [("/a", "Mobile")]


# ------------------------------------------------------------------ merging a page's URL variants
def block(name: str, *rows: dict[str, Any]) -> dict[str, Any]:
    return {"metricName": name, "information": list(rows)}


def one_page(*blocks: dict[str, Any]) -> dict[str, Any]:
    [page] = clarity.rows(list(blocks), SHOP, min_sessions=0)
    return page


def test_the_store_address_with_and_without_www_is_one_page() -> None:
    page = one_page(
        block(
            "Traffic",
            traffic("https://www.shop.com/products/cloth/", 4),
            traffic("https://shop.com/Products/cloth?variant=2", 1),
        )
    )
    assert page["page_url"] == "https://shop.com/products/cloth"
    assert page["metrics"]["Traffic"]["totalSessionCount"] == 5


def test_a_click_share_is_the_share_of_all_the_pages_sessions() -> None:
    # 1 of 3 sessions on one variant and 1 of 1 on the other: 2 of 4 sessions, 50%.
    def dead(url: str, sessions: int, share: float) -> dict[str, Any]:
        return {"Url": url, "sessionsCount": sessions, "sessionsWithMetricPercentage": share}

    page = one_page(block("DeadClickCount", dead("/a?x=1", 3, 33.33), dead("/a?x=2", 1, 100)))
    assert page["metrics"]["DeadClickCount"] == {
        "sessionsCount": 4,
        "sessionsWithMetricPercentage": 50.0,
    }


def test_scroll_depth_is_weighted_by_each_variants_visits() -> None:
    # 3 visits at 60% and 1 visit at 100%: 70%, not the plain average of 80%.
    page = one_page(
        block("Traffic", traffic("/a?x=1", 3), traffic("/a?x=2", 1)),
        block(
            "ScrollDepth",
            {"Url": "/a?x=1", "averageScrollDepth": 60},
            {"Url": "/a?x=2", "averageScrollDepth": 100},
        ),
    )
    assert page["metrics"]["ScrollDepth"] == {"averageScrollDepth": 70.0}


def test_without_traffic_a_variants_weight_is_the_sessions_a_click_metric_saw() -> None:
    page = one_page(
        block(
            "RageClickCount",
            {"Url": "/a?x=1", "sessionsCount": 3},
            {"Url": "/a?x=2", "sessionsCount": 1},
        ),
        block(
            "EngagementTime",
            {"Url": "/a?x=1", "activeTime": 20, "totalTime": 40},
            {"Url": "/a?x=2", "activeTime": 60, "totalTime": 80},
        ),
    )
    assert page["metrics"]["EngagementTime"] == {"activeTime": 30.0, "totalTime": 50.0}


def test_a_page_seen_only_once_keeps_its_figures() -> None:
    page = one_page(
        block("ScrollDepth", {"Url": "/a", "averageScrollDepth": 42.5}),
    )
    assert page["metrics"]["ScrollDepth"] == {"averageScrollDepth": 42.5}
    assert page["metrics"][clarity.MERGE_NOTE] == {"urlVariants": 1}


def test_a_figure_with_no_merge_rule_is_left_out_and_named() -> None:
    body = [block("Traffic", {**traffic("/a", 9), "newFigure": 3})]
    [page] = clarity.rows(body, SHOP)
    assert "newFigure" not in page["metrics"]["Traffic"]
    assert clarity.unknown_fields(body) == ["newFigure"]
    assert clarity.unknown_fields(REAL) == []


def test_split_reads_merge_per_device_and_never_across_devices() -> None:
    body = [
        block(
            "Traffic",
            traffic("/a?x=1", 3, Device="Mobile"),
            traffic("/a?x=2", 4, Device="Mobile"),
            traffic("/a?x=3", 6, Device="PC"),
        )
    ]
    got = {
        r["device"]: r["metrics"]["Traffic"]["totalSessionCount"] for r in clarity.rows(body, SHOP)
    }
    assert got == {"Mobile": 7, "PC": 6}


def test_a_variant_with_zero_visits_does_not_pull_the_average() -> None:
    page = one_page(
        block("Traffic", traffic("/a?x=1", 4), traffic("/a?x=2", 0)),
        block(
            "ScrollDepth",
            {"Url": "/a?x=1", "averageScrollDepth": 50},
            {"Url": "/a?x=2", "averageScrollDepth": 100},
        ),
    )
    assert page["metrics"]["ScrollDepth"] == {"averageScrollDepth": 50.0}


def test_a_variants_click_sessions_are_counted_once_not_per_metric() -> None:
    # Two click metrics see the same 3 sessions on x=1: its weight is 3, not 6.
    page = one_page(
        block(
            "RageClickCount",
            {"Url": "/a?x=1", "sessionsCount": 3},
            {"Url": "/a?x=2", "sessionsCount": 1},
        ),
        block("DeadClickCount", {"Url": "/a?x=1", "sessionsCount": 3}),
        block(
            "ScrollDepth",
            {"Url": "/a?x=1", "averageScrollDepth": 60},
            {"Url": "/a?x=2", "averageScrollDepth": 100},
        ),
    )
    assert page["metrics"]["ScrollDepth"] == {"averageScrollDepth": 70.0}


def test_a_count_no_variant_has_is_stored_as_empty_not_zero() -> None:
    body = [
        block("Traffic", {"Url": "/a?x=1", "totalSessionCount": None, "totalBotSessionCount": 1})
    ]
    [page] = clarity.rows(body, SHOP)  # no visits figure: kept, like a page without Traffic
    assert page["metrics"]["Traffic"] == {"totalBotSessionCount": 1, "totalSessionCount": None}


def test_a_store_without_a_web_address_stores_pages_on_its_myshopify_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CPC_CLARITY_TOKEN", "abc")
    no_web = dataclasses.replace(clarity.config.brands["cpc"], storefront_domain="")
    monkeypatch.setitem(clarity.config.brands, "cpc", no_web)
    cpc = clarity.project_for("cpc")
    assert cpc is not None and cpc.hosts == {"liquidationfashion.myshopify.com"}
    body = [block("Traffic", traffic("https://liquidationfashion.myshopify.com/products/x?y=1", 9))]
    assert [r["page_url"] for r in clarity.rows(body, cpc)] == [
        "https://liquidationfashion.myshopify.com/products/x"
    ]
