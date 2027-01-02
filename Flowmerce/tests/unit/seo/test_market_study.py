"""The proof behind every web study (seo/services/market_study.py): which links are opened, and that a finding counts only
when its page carries its quote and its figures. No network and no Claude."""

from types import SimpleNamespace

import pytest

from flowmerce.modules.seo.integrations.claude_search import SearchAnswer
from flowmerce.modules.seo.services import market_study as ms

FINDING = {
    "kind": "trend",
    "name": "Smaller suppers",
    "what": "42 percent of hosts plan smaller suppers",
    "page": "PAGE1",
    "quote": "42 percent of hosts plan a smaller supper",
}
PAGE = "Hosts say so: 42\npercent of hosts plan a smaller supper this “winter”, our survey found."
URL = "https://www.homes.example/suppers"


def test_a_finding_counts_when_its_quote_and_figures_are_on_the_page():
    assert ms.supported(FINDING, PAGE)


@pytest.mark.parametrize(
    "wrong",
    [
        {"quote": "hosts everywhere love a smaller supper"},  # not what the page says
        {"quote": "a smaller supper"},  # too short to prove anything
        {"what": "47 percent of hosts plan smaller suppers"},  # a figure the page does not have
        {"name": "Smaller suppers of 2027"},
    ],
)
def test_a_finding_the_page_does_not_carry_is_refused(wrong):
    assert not ms.supported({**FINDING, **wrong}, PAGE)


def test_figures_are_the_same_with_or_without_thousands_commas():
    assert ms.unknown_numbers("shown 1,200 times", ["1200 views"]) == []
    assert ms.unknown_numbers("shown 1,200 times, 3 a day", ["1200 views"]) == ["3"]


def test_a_proven_finding_keeps_the_address_flowmerce_opened():
    pages = ms.by_page_code([ms.Page(URL, "Suppers", PAGE)])
    unknown_page = {**FINDING, "page": "PAGE2"}
    kept, dropped = ms.proven([FINDING, unknown_page], pages)
    assert [(f["page"], f["site"], f["title"]) for f in kept] == [(URL, "homes.example", "Suppers")]
    assert dropped == [{"what": "Smaller suppers", "why": "The page does not say it."}]


def test_at_most_eight_pages_of_the_search_are_opened():
    found = {f"https://a.example/{n}": "" for n in range(10)}
    answer = SearchAnswer("", {**found, "http://plain.example": ""}, ["http://plain.example", "https://made.up", *found])
    assert ms.links(answer) == list(found)[:8]


def test_a_page_that_refuses_or_is_empty_proves_nothing_and_is_named():
    reads = {
        URL: SimpleNamespace(status="read", message="", text="<script>x()</script><p>Smaller&nbsp;suppers</p>"),
        "https://no.example": SimpleNamespace(status="refused", message="No robots", text="hidden"),
        "https://empty.example": SimpleNamespace(status="read", message="", text="<p> </p>"),
    }
    pages, dropped = ms.open_pages(reads.__getitem__, {}, list(reads))
    assert pages == [ms.Page(URL, "homes.example", "Smaller suppers")]
    assert dropped == [
        {"what": "https://no.example", "why": "No robots"},
        {"what": "https://empty.example", "why": "The page had no text."},
    ]


def test_the_check_is_asked_in_each_studys_own_words():
    asks = ms.Asks("how brands fold napkins", "Shown to the team.", "- Leave out holidays.")
    prompt = ms.check_prompt(("trend notes", "brand notes"), ms.by_page_code([ms.Page(URL, "", PAGE)]), asks)
    assert "how brands fold napkins." in prompt and "prove it. Shown to the team." in prompt
    assert prompt.endswith("6 patterns.\n- Leave out holidays.")
    assert f'<page id="PAGE1" address="{URL}">' in prompt
