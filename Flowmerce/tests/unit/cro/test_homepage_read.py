"""CRO Homepage ideas, phase 1 (cro/homepage_read.py, owner 11 Dec 2026): the brand lists, reading
a Shopify homepage's sections from its HTML, what changed since the last read, and the polite read
(robots.txt, refusals, retries, size). No network: every site is an httpx MockTransport.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator

import httpx
import pytest

from flowmerce.modules.cro import homepage_read as hr
from flowmerce.modules.seo.db import run
from flowmerce.modules.seo.util import HttpError

OWN = frozenset({"ridhiblockprint.com", "www.ridhiblockprint.com", "ridhi.myshopify.com"})


PUBLIC = ["93.184.215.14"]


@pytest.fixture(autouse=True)
def _dns(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[str]]:
    """Every host resolves to a public address unless a test says otherwise."""
    names: dict[str, list[str]] = {}
    monkeypatch.setattr(hr, "_addresses", lambda host: names.get(host, PUBLIC))
    return names


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    run("DELETE FROM app_settings WHERE key LIKE 'cro_homepage_sites:%'")
    yield
    run("DELETE FROM app_settings WHERE key LIKE 'cro_homepage_sites:%'")


def section(sid: str, inner: str) -> str:
    return f'<div id="shopify-section-{sid}" class="shopify-section">{inner}</div>'


PAGE = (
    "<html><head><title>Store</title><script>var x = '<div>';</script></head><body>"
    + section("sections--1__announcement-bar", "<p>Free shipping over $100</p>")
    + section("sections--1__header", "<nav><a href='/'>Home</a><a>Shop</a></nav>")
    + section("template--2__hero", "<img src='a.jpg'><img src='b.jpg'/>")
    + section(
        "template--2__best_sellers",
        "<h2>Best  Sellers</h2><a href='/c'>View All</a><a>Best Sellers</a>"
        "<p>Quilt $97.99 was $1,184.89<script>alert('x')</script>"
        "<li><button>Add to cart</button></div>",
    )
    + section("template--2__empty", "   ")
    + section(
        "template--2__blocks_product_carousel_aXwnHA",
        "<h3>New Favorites</h3>"
        + section("template--2__nested", "<h2>Inside</h2>")
        + "<a>Quick shop</a>",
    )
    + section("template--2__reviews", "<h2>Sale Sale</h2><p>Loved it</p>")
    + section("sections--1__footer", "<a>Contact</a>")
    + section("sections--1__announcement-bar-2", "<p>A second bar</p>")
    + "</body></html>"
)


# ----------------------------------------------------------------------------- brand lists
@pytest.mark.parametrize(
    ("raw", "host"),
    [
        ("https://www.Brooklinen.com/pages/x", "brooklinen.com"),
        ("brooklinen.com", "brooklinen.com"),
        ("  www.john-robshaw.co.uk ", "john-robshaw.co.uk"),
        ("not a site", ""),
        ("localhost", ""),
        ("127.0.0.1", ""),  # an IP address is not a website name
        ("http://10.0.0.5:8080/x", ""),
        ("169.254.169.254", ""),
        ("[::1]", ""),
        ("printer.local", ""),
        ("db.internal", ""),
        ("localhost.localdomain", ""),
        ("xn--bcher-kva.example", "xn--bcher-kva.example"),
        ("", ""),
        (None, ""),
    ],
)
def test_a_website_is_cleaned_to_its_host(raw: object, host: str) -> None:
    assert hr.clean_host(raw) == host


def test_ridhi_starts_from_the_playbook_list_and_cpc_from_none() -> None:
    ridhi = hr.sites("ridhi")
    assert ridhi["saved"] is False
    assert ridhi["sites"] == list(hr.DEFAULT_SITES["ridhi"])
    assert 0 < len(ridhi["sites"]) <= hr.SITES_MAX == ridhi["max"] == 12
    # the playbook's direct competitors (12 Dec 2026), not the large bedding brands
    assert {"augusttable.com", "juliska.com", "kimseybert.com"} <= set(ridhi["sites"])
    assert "brooklinen.com" not in ridhi["sites"]
    assert all(hr.clean_host(x) == x for x in ridhi["sites"])
    assert hr.sites("cpc")["sites"] == []


def test_a_saved_list_replaces_the_suggestion_and_keeps_its_order() -> None:
    saved = hr.set_sites("cpc", ["https://b.com/", "a.com", "www.b.com"], OWN, "manager@test.local")
    assert saved["sites"] == ["b.com", "a.com"]
    assert saved["saved"] is True
    assert saved["updated_by"] == "manager@test.local"
    assert hr.sites("cpc")["sites"] == ["b.com", "a.com"]
    assert hr.set_sites("cpc", [], OWN, "x")["sites"] == []  # an empty list watches none
    assert hr.sites("cpc")["saved"] is True


@pytest.mark.parametrize(
    ("raw", "words"),
    [
        ("brooklinen.com", "as a list"),
        (["brooklinen.com", "no such thing"], "is not a website"),
        (["https://www.ridhiblockprint.com/"], "our own store"),
        ([f"site{n}.com" for n in range(hr.SITES_MAX + 1)], f"at most {hr.SITES_MAX}"),
    ],
)
def test_a_list_that_cannot_be_used_is_refused_and_nothing_is_saved(
    raw: object, words: str
) -> None:
    with pytest.raises(HttpError) as e:
        hr.set_sites("ridhi", raw, OWN, "x")
    assert e.value.status == 400
    assert words in e.value.message
    assert hr.sites("ridhi")["saved"] is False


def test_six_repeated_sites_count_once() -> None:
    raw = [f"site{n % 3}.com" for n in range(hr.SITES_MAX + 3)]
    assert hr.checked_sites(raw, OWN) == ["site0.com", "site1.com", "site2.com"]


# ----------------------------------------------------------------------------- parsing
@pytest.mark.parametrize(
    ("sid", "kind"),
    [
        ("template--22889494413473__best_sellers", "best_sellers"),
        ("template--1__blocks_product_carousel_aXwnHA", "product_carousel"),
        ("template--1__slideshow_2_0_rC9Wtt", "slideshow"),
        ("template--1__rich_banner", "rich_banner"),  # six lower-case letters are a word
        ("template--1__colors", "colors"),
        ("announcement-bar", "announcement-bar"),
        ("template--1__featured_collection_CEihwr", "featured_collection"),
    ],
)
def test_a_section_kind_drops_the_theme_id_and_its_random_tail(sid: str, kind: str) -> None:
    assert hr.kind_of(f"shopify-section-{sid}") == kind


def test_the_sections_come_top_to_bottom_without_the_theme_chrome() -> None:
    got = hr.parse(PAGE)
    assert [(s["kind"], s["role"]) for s in got] == [
        ("announcement-bar", "top_bar"),
        ("hero", "section"),
        ("best_sellers", "section"),
        ("product_carousel", "section"),
        ("reviews", "section"),
    ]  # header, footer, the empty section and the second bar are left out


def test_a_section_keeps_its_headings_buttons_prices_and_pictures() -> None:
    got = {s["kind"]: s for s in hr.parse(PAGE)}
    best = got["best_sellers"]
    assert best["headings"] == ["Best Sellers"]
    assert best["buttons"] == ["View All", "Add to cart"]  # the heading's twin is not a button
    assert best["prices"] == ["$97.99", "$1,184.89"]
    assert "alert" not in best["text"]  # scripts are not text
    assert got["hero"]["images"] == 2
    assert got["hero"]["text"] == ""
    assert got["announcement-bar"]["text"] == "Free shipping over $100"
    assert got["announcement-bar"]["prices"] == ["$100"]


def test_a_section_keeps_where_its_links_lead() -> None:
    links = (
        "<a href='/collections/quilts?page=2#top'>Quilts</a>"
        "<a href='/collections/quilts'>Quilts again</a>"  # the same page once
        "<a href='https://www.ridhiblockprint.com/pages/our-story'>Story</a>"
        "<a href='//cdn.example/x.pdf'>Guide</a>"
        "<a href='#reviews'>Reviews</a><a href='mailto:a@b.c'>Mail</a><a href='tel:1'>Call</a>"
        "<a href='JavaScript:void(0)'>Menu</a><a href='page.html'>Odd</a><a>No link</a>"
        "<a href='/" + "x" * 250 + "'>Too long</a>"
        "<noscript><a href='/hidden'>Hidden</a></noscript>"
    )
    page = section("template--2__hero", links) + section("template--2__b", "<p>B</p>")
    got = {s["kind"]: s for s in hr.parse(page + section("template--2__c", "<p>C</p>"))}
    assert got["hero"]["links"] == [
        "/collections/quilts",
        "https://www.ridhiblockprint.com/pages/our-story",
        "https://cdn.example/x.pdf",
    ]
    assert got["b"]["links"] == []
    many = "".join(f"<a href='/products/p{i}'>P</a>" for i in range(25))
    grid = hr.parse(section("template--2__grid", many))[0]
    assert grid["links"] == [f"/products/p{i}" for i in range(hr.LINKS)]
    assert hr.LINKS == 20  # covers a product grid (Ridhi's best sellers had 13)


def test_a_watched_brand_is_stored_without_its_links() -> None:
    sections = [{"id": "a", "links": ["/x"], "headings": []}, {"id": "b", "headings": []}]
    assert hr.without_links(sections) == [{"id": "a", "headings": []}, {"id": "b", "headings": []}]
    assert sections[0]["links"] == ["/x"]  # the read itself is untouched


def test_a_section_inside_a_section_belongs_to_the_outer_one() -> None:
    carousel = {s["kind"]: s for s in hr.parse(PAGE)}["product_carousel"]
    assert carousel["headings"] == ["New Favorites", "Inside"]
    assert carousel["buttons"] == ["Quick shop"]
    assert "nested" not in [s["kind"] for s in hr.parse(PAGE)]


def test_a_text_repeated_for_phone_and_computer_reads_once() -> None:
    assert {s["kind"]: s for s in hr.parse(PAGE)}["reviews"]["headings"] == ["Sale"]
    assert hr._clean("A B A") == "A B A"
    assert hr._clean("  Shop   now  ") == "Shop now"


def test_a_page_with_no_sections_gives_none() -> None:
    assert hr.parse("<html><body><div id='app'></div></body></html>") == []
    assert hr.parse("") == []


def test_prices_stop_at_a_trailing_comma() -> None:
    assert hr.PRICE.findall("over $500, then $1,250.00 or £36.99 and €12345") == [
        "$500",
        "$1,250.00",
        "£36.99",
        "€12345",
    ]


# ----------------------------------------------------------------------------- what changed
def sec(sid: str, *heads: str, role: str = "section") -> dict[str, object]:
    return {"id": sid, "kind": sid, "role": role, "headings": list(heads)}


def test_with_no_earlier_read_nothing_is_marked() -> None:
    assert hr.changes(None, [sec("a", "A")]) == {"marks": {}, "removed": []}


def test_new_changed_and_gone_sections_are_marked() -> None:
    before = [sec("bar", role="top_bar"), sec("a", "A"), sec("b", "B"), sec("gone", "Old")]
    now = [sec("a", "A"), sec("b", "B2"), sec("c", "C")]
    got = hr.changes(before, now)
    assert got["marks"] == {"b": "changed", "c": "new"}
    assert got["removed"] == [{"kind": "gone", "headings": ["Old"]}]  # a top bar never "goes"


# ----------------------------------------------------------------------------- reading
def site(
    pages: dict[str, httpx.Response | list[httpx.Response] | Exception],
) -> tuple[httpx.MockTransport, list[str]]:
    seen: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        answer = pages[request.url.path]
        if isinstance(answer, list):
            answer = answer.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return httpx.MockTransport(handle), seen


def html(body: str = PAGE) -> httpx.Response:
    return httpx.Response(200, text=body, headers={"content-type": "text/html; charset=utf-8"})


def no_wait() -> tuple[Callable[[float], None], list[float]]:
    waits: list[float] = []
    return waits.append, waits


def test_a_homepage_is_read_after_robots_txt_allows_it() -> None:
    transport, seen = site(
        {"/robots.txt": httpx.Response(200, text="User-agent: *\nDisallow: /cart\n"), "/": html()}
    )
    sleep, _ = no_wait()
    got = hr.read_home("brand.example", transport, sleep)
    assert got.status == "read"
    assert got.url == "https://brand.example/"
    assert [s["kind"] for s in got.sections][:3] == ["announcement-bar", "hero", "best_sellers"]
    assert seen == ["/robots.txt", "/"]


def test_the_request_names_flowmerce() -> None:
    agents: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        agents.append(request.headers["user-agent"])
        return httpx.Response(404) if request.url.path == "/robots.txt" else html()

    hr.read_home("brand.example", httpx.MockTransport(handle), lambda s: None)
    assert agents and all("FlowmerceHomepageCheck" in a for a in agents)


def test_a_robots_txt_that_forbids_the_homepage_stops_before_it_is_asked_for() -> None:
    transport, seen = site(
        {"/robots.txt": httpx.Response(200, text="User-agent: *\nDisallow: /\n"), "/": html()}
    )
    got = hr.read_home("brand.example", transport, lambda s: None)
    assert got.status == "refused"
    assert seen == ["/robots.txt"]


def test_no_robots_txt_means_the_homepage_may_be_read() -> None:
    transport, _ = site({"/robots.txt": httpx.Response(404), "/": html()})
    assert hr.read_home("brand.example", transport, lambda s: None).status == "read"


def test_a_robots_txt_that_fails_stops_the_read() -> None:
    transport, seen = site({"/robots.txt": httpx.Response(503), "/": html()})
    sleep, waits = no_wait()
    got = hr.read_home("brand.example", transport, sleep)
    assert got.status == "failed"
    assert seen == ["/robots.txt", "/robots.txt"]  # asked again once, never the homepage
    assert waits == [hr.RETRY_WAIT]


@pytest.mark.parametrize("code", [401, 403, 429])
def test_a_site_that_refuses_is_not_asked_again(code: int) -> None:
    transport, seen = site({"/robots.txt": httpx.Response(404), "/": httpx.Response(code)})
    got = hr.read_home("brand.example", transport, lambda s: None)
    assert got.status == "refused"
    assert seen.count("/") == 1


def test_a_passing_server_error_is_tried_once_more() -> None:
    transport, seen = site({"/robots.txt": httpx.Response(404), "/": [httpx.Response(502), html()]})
    sleep, waits = no_wait()
    assert hr.read_home("brand.example", transport, sleep).status == "read"
    assert seen.count("/") == 2
    assert waits == [hr.RETRY_WAIT]


def test_a_site_that_never_answers_fails_after_the_last_attempt() -> None:
    down = httpx.ConnectTimeout("slow")
    transport, seen = site({"/robots.txt": [down, down]})
    sleep, waits = no_wait()
    got = hr.read_home("brand.example", transport, sleep)
    assert got.status == "failed"
    assert "did not answer" in got.message
    assert len(seen) == hr.ATTEMPTS
    assert waits == [hr.RETRY_WAIT]


def test_a_page_built_in_the_browser_cannot_be_read() -> None:
    few = (
        "<html><body>"
        + section("t__hero", "<h1>Hi</h1>")
        + section("t__x", "<p>x</p>")
        + "</body></html>"
    )
    transport, _ = site({"/robots.txt": httpx.Response(404), "/": html(few)})
    got = hr.read_home("brand.example", transport, lambda s: None)
    assert got.status == "not_readable"
    assert got.sections == []


def test_a_page_with_exactly_the_minimum_sections_is_read() -> None:
    body = "".join(section(f"t__s{n}", f"<h2>S{n}</h2>") for n in range(hr.MIN_SECTIONS))
    transport, _ = site({"/robots.txt": httpx.Response(404), "/": html(body)})
    assert hr.read_home("brand.example", transport, lambda s: None).status == "read"


def test_a_homepage_past_the_size_limit_is_not_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hr, "MAX_BYTES", len(PAGE.encode()))
    transport, _ = site({"/robots.txt": httpx.Response(404), "/": html()})
    assert hr.read_home("brand.example", transport, lambda s: None).status == "not_readable"


def test_an_answer_that_is_not_a_web_page_is_not_read() -> None:
    transport, _ = site(
        {"/robots.txt": httpx.Response(404), "/": httpx.Response(200, json={"a": 1})}
    )
    assert hr.read_home("brand.example", transport, lambda s: None).status == "not_readable"


# ----------------------------------------------------------------------------- only public websites
def moved(to: str) -> httpx.Response:
    return httpx.Response(301, headers={"location": to})


def test_a_name_that_resolves_to_a_private_address_is_never_asked(
    _dns: dict[str, list[str]],
) -> None:
    _dns["inside.example"] = ["10.0.0.5"]
    transport, seen = site({"/robots.txt": httpx.Response(404), "/": html()})
    got = hr.read_home("inside.example", transport, lambda s: None)
    assert got.status == "not_readable"
    assert "public website" in got.message
    assert seen == []


@pytest.mark.parametrize(
    "addresses", [["127.0.0.1"], ["93.184.215.14", "192.168.1.9"], ["::1"], []]
)
def test_every_address_of_a_host_must_be_public(
    _dns: dict[str, list[str]], addresses: list[str]
) -> None:
    _dns["brand.example"] = addresses
    transport, seen = site({"/robots.txt": httpx.Response(404), "/": html()})
    assert hr.read_home("brand.example", transport, lambda s: None).status == "not_readable"
    assert seen == []


def test_a_redirect_to_an_inside_address_is_not_followed(_dns: dict[str, list[str]]) -> None:
    hosts: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        hosts.append(request.url.host)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return moved("http://169.254.169.254/latest/meta-data/")

    got = hr.read_home("brand.example", httpx.MockTransport(handle), lambda s: None)
    assert got.status == "not_readable"
    assert "169.254.169.254" not in hosts


def test_a_redirect_to_another_host_reads_that_hosts_robots_txt_first() -> None:
    asked: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        asked.append(f"{request.url.host}{request.url.path}")
        if request.url.host == "brand.example":
            return (
                httpx.Response(404)
                if request.url.path == "/robots.txt"
                else moved("https://shop.brand.example/")
            )
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /\n")
        return html()

    got = hr.read_home("brand.example", httpx.MockTransport(handle), lambda s: None)
    assert got.status == "refused"
    assert asked == ["brand.example/robots.txt", "brand.example/", "shop.brand.example/robots.txt"]


def test_a_redirect_is_followed_to_the_real_homepage() -> None:
    transport, seen = site(
        {"/robots.txt": httpx.Response(404), "/": moved("/en-us"), "/en-us": html()}
    )
    got = hr.read_home("brand.example", transport, lambda s: None)
    assert got.status == "read"
    assert got.url == "https://brand.example/en-us"
    assert seen == ["/robots.txt", "/", "/en-us"]


def test_endless_redirects_stop() -> None:
    transport, seen = site({"/robots.txt": httpx.Response(404), "/": moved("/")})
    got = hr.read_home("brand.example", transport, lambda s: None)
    assert got.status == "failed"
    assert seen.count("/") == hr.MAX_REDIRECTS + 1


def test_a_name_that_does_not_resolve_is_tried_again_later(monkeypatch: pytest.MonkeyPatch) -> None:
    def gone(host: str) -> list[str]:
        raise OSError("name not found")

    monkeypatch.setattr(hr, "_addresses", gone)
    transport, seen = site({"/robots.txt": httpx.Response(404), "/": html()})
    got = hr.read_home("brand.example", transport, lambda s: None)
    assert got.status == "failed"
    assert seen == []


def test_robots_txt_rules_for_our_own_name_are_obeyed() -> None:
    rules = "User-agent: FlowmerceHomepageCheck\nDisallow: /\n\nUser-agent: *\nAllow: /\n"
    transport, seen = site({"/robots.txt": httpx.Response(200, text=rules), "/": html()})
    assert hr.read_home("brand.example", transport, lambda s: None).status == "refused"
    assert seen == ["/robots.txt"]


# ----------------------------------------------------------------------------- never raises
def test_a_character_set_python_does_not_know_is_read_as_utf8() -> None:
    odd = httpx.Response(
        200, content=PAGE.encode(), headers={"content-type": "text/html; charset=utf8mb4"}
    )
    transport, _ = site({"/robots.txt": httpx.Response(404), "/": odd})
    assert hr.read_home("brand.example", transport, lambda s: None).status == "read"


def test_an_unexpected_error_is_a_failed_read_not_a_crash() -> None:
    transport, _ = site({"/robots.txt": httpx.Response(404), "/": UnicodeError("bad name")})
    got = hr.read_home("brand.example", transport, lambda s: None)
    assert got.status == "failed"
    assert "UnicodeError" in got.message


def test_a_page_that_trickles_in_stops_at_the_total_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    ticks = iter(range(0, 10_000, 30))  # every look at the clock is 30 s later
    monkeypatch.setattr(hr, "_clock", lambda: float(next(ticks)))
    slow = httpx.Response(
        200,
        content=iter([b"<html>", b"<body>", b"...", b"</html>"]),
        headers={"content-type": "text/html"},
    )
    transport, _ = site({"/robots.txt": httpx.Response(404), "/": slow})
    got = hr.read_home("brand.example", transport, lambda s: None)
    assert got.status == "failed"
    assert "ReadTimeout" in got.message


def test_a_copied_theme_does_not_make_every_section_new() -> None:
    before = [sec("template--111__best_sellers", "A"), sec("template--111__hero")]
    after = [sec("template--999__best_sellers", "A"), sec("template--999__hero")]
    assert hr.changes(before, after) == {"marks": {}, "removed": []}


def test_a_robots_txt_that_redirects_inside_is_not_followed() -> None:
    hosts: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        hosts.append(request.url.host)
        return moved("http://127.0.0.1/robots.txt") if request.url.path == "/robots.txt" else html()

    got = hr.read_home("brand.example", httpx.MockTransport(handle), lambda s: None)
    assert got.status == "not_readable"
    assert hosts == ["brand.example"]


# ----------------------------------------------------------------------------- a public file
# CRO tap checks (owner, 16 Dec 2026): Meta's public pixel settings file, read with the same care.
PIXEL_PATH = "/signals/config/111111111111111"
PIXEL_URL = f"https://files.example{PIXEL_PATH}"


def test_a_public_file_is_read_after_robots_txt_and_keeps_its_text() -> None:
    js = 'optIn("111111111111111", "InferredEvents", true)'
    transport, seen = site(
        {"/robots.txt": httpx.Response(404), PIXEL_PATH: httpx.Response(200, text=js)}
    )
    got = hr.read_file(PIXEL_URL, transport, lambda s: None)
    assert (got.status, got.text) == ("read", js)
    assert seen == ["/robots.txt", PIXEL_PATH]


def test_a_file_robots_txt_forbids_is_not_asked_for() -> None:
    transport, seen = site(
        {"/robots.txt": httpx.Response(200, text="User-agent: *\nDisallow: /signals/\n")}
    )
    got = hr.read_file(PIXEL_URL, transport, lambda s: None)
    assert got.status == "refused" and seen == ["/robots.txt"]


def test_a_file_that_fails_twice_is_failed_with_its_answer() -> None:
    transport, seen = site(
        {"/robots.txt": httpx.Response(404), PIXEL_PATH: [httpx.Response(502), httpx.Response(502)]}
    )
    sleep, waits = no_wait()
    got = hr.read_file(PIXEL_URL, transport, sleep)
    assert got.status == "failed" and "502" in got.message
    assert seen.count(PIXEL_PATH) == 2 and waits == [hr.RETRY_WAIT]


@pytest.mark.parametrize("code", [401, 403, 429])
def test_a_file_the_site_refuses_is_refused(code: int) -> None:
    transport, _ = site({"/robots.txt": httpx.Response(404), PIXEL_PATH: httpx.Response(code)})
    assert hr.read_file(PIXEL_URL, transport, lambda s: None).status == "refused"


def test_a_file_on_a_private_address_is_never_read(_dns: dict[str, list[str]]) -> None:
    _dns["files.example"] = ["10.0.0.5"]
    transport, seen = site({})
    got = hr.read_file(PIXEL_URL, transport, lambda s: None)
    assert got.status == "not_readable" and seen == []


def test_a_homepage_read_keeps_its_text_for_the_tap_checks() -> None:
    transport, _ = site({"/robots.txt": httpx.Response(404), "/": html()})
    got = hr.read_home("brand.example", transport, lambda s: None)
    assert got.text == PAGE
