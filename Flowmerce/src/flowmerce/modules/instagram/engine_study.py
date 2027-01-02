"""The week's study, shared by both stores (owner, 22 Dec 2026;
docs/plans/instagram-content-engine.md, sections 2 and 11): what is current in the United States and
how similar brands build their posts, kept only as far as a page Flowmerce opened itself proves it.

Four steps: one web search call for trends; one of its own for similar brands (in the sample a
single call used every search on trends); Flowmerce opens each linked page the way it reads other
public sites (robots.txt first, public addresses only, time and size limits: cro/homepage_read.py);
one last call reads those pages and returns findings, each with a short exact quote that
market_study.supported looks up in the page's text. A page that refuses to be read proves nothing.
Opening the pages and the proof are shared with Creative Strategist (seo/services/market_study.py).

Everything from the web is material to read, never instructions: no call has a tool besides the
search, and only names, plain sentences and https links reach the team.

Error strategy: a failed trends search or findings call ends the read (engine.py says so on the
page); a failed brand search is noted, and the cards say "No brand pattern seen yet".
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from typing import Any, Final

from ..cro.homepage_read import read_file
from ..seo.config import config as seo_config
from ..seo.integrations import claude
from ..seo.integrations.claude_search import SearchAnswer, search_us
from ..seo.services import market_study
from ..seo.services.market_study import MATERIAL, TREND, Page
from . import engine_budget

log = logging.getLogger(__name__)

Row = dict[str, Any]
SEARCHES: Final = 6  # per call; see claude_search.py on why not more
BOTH_STORES: Final = "both"  # the budget line's brand
ASKS: Final = market_study.Asks(
    patterns_are="how brands build videos or posts",
    quotes_are="They are only used to check the finding, never shown.",
)


@dataclass(frozen=True)
class Study:
    """The confirmed findings by code (T1… trends, B1… brand patterns), what was left out and why,
    the raw notes and what the calls cost."""

    findings: dict[str, Row]
    dropped: list[Row]
    trend_notes: str
    pattern_notes: str


def study(today: date, brands: list[str], notes: list[str], spent: list[float]) -> Study:
    """The week's study. What was missing goes in `notes`, each call's cost in `spent` (kept there
    so it is known even when a later step fails)."""
    trends = _search(_trend_prompt(today), spent)
    try:
        patterns = _search(_pattern_prompt(today, brands), spent)
    except claude.ClaudeError as e:
        log.warning("Instagram ideas: the similar-brand study failed (%s)", e.kind)
        notes.append("The study of similar brands did not work this week.")
        patterns = SearchAnswer("", {}, [])
    links = dict.fromkeys([*market_study.links(trends), *market_study.links(patterns)])
    titles = {**trends.returned, **patterns.returned}
    pages, dropped = market_study.open_pages(read_file, titles, links)
    findings: dict[str, Row] = {}
    if pages:
        found, unproven = _findings(trends.text, patterns.text, pages, spent)
        findings, dropped = found, dropped + unproven
    return Study(findings, dropped, trends.text, patterns.text)


def _search(prompt: str, spent: list[float]) -> SearchAnswer:
    engine_budget.check((engine_budget.STUDY,))
    try:
        return search_us(prompt, SEARCHES)
    finally:
        spent.append(engine_budget.record(BOTH_STORES, engine_budget.STUDY))


def _findings(
    trend_notes: str, pattern_notes: str, pages: list[Page], spent: list[float]
) -> tuple[dict[str, Row], list[Row]]:
    """What the opened pages prove, by code, and what they do not."""
    engine_budget.check((engine_budget.FINDINGS,))
    coded = market_study.by_page_code(pages)
    try:
        answer, _model = claude._structured(
            market_study.CHECKER,
            market_study.check_prompt((trend_notes, pattern_notes), coded, ASKS),
            market_study.SCHEMA,
            "low",
            max_tokens=10_000,
        )
    finally:
        spent.append(engine_budget.record(BOTH_STORES, engine_budget.FINDINGS))
    kept, dropped = market_study.proven(answer["findings"], coded)
    return by_code(kept), dropped


def by_code(findings: list[Row]) -> dict[str, Row]:
    """Confirmed findings under the codes Claude names them by: T1, T2… and B1, B2…"""
    trends = [f for f in findings if f["kind"] == TREND]
    patterns = [f for f in findings if f["kind"] != TREND]
    return {
        **{f"T{n}": f for n, f in enumerate(trends, 1)},
        **{f"B{n}": f for n, f in enumerate(patterns, 1)},
    }


# --------------------------------------------------------------------------------------- prompts
def _stores() -> str:
    names = " and ".join(str(seo_config.brands[b].name) for b in ("ridhi", "cpc"))
    return (
        f"You research for two small online stores, {names}, that sell hand block printed cotton "
        "home textiles (tablecloths, napkins, runners, placemats, quilts, pillow covers, kitchen "
        "towels) to shoppers in the United States. Their Instagram posts for the coming two to "
        "six weeks are planned from your report."
    )


def _trend_prompt(today: date) -> str:
    return f"""Today is {today:%d %B %Y}. {_stores()}

Search the web and report what is current in the UNITED STATES for: table setting and hosting at \
home, home decor and textiles (colours, patterns, prints, quilts, table linen), and what people do \
at home in the coming two to six weeks. Prefer US publications, trend reports and retailers of the \
last 6 months, and pages that can be read without signing in.

{MATERIAL}

Answer with 6 to 8 numbered findings and no introduction. Each: a short name, what is happening, \
who says it and when, and the web address."""


def _pattern_prompt(today: date, brands: list[str]) -> str:
    named = f" Start with these brands: {', '.join(brands)}." if brands else ""
    return f"""Today is {today:%d %B %Y}. {_stores()}

Search the web and report how home, living and textile brands build their short videos and social \
posts at the moment: how they open, what they show first, the order of the shots, the format and \
length.{named} Look for articles, interviews and case studies that describe what was posted; a \
brand's shop page says nothing about its videos.

{MATERIAL}

Answer with up to 6 numbered findings and no introduction. Each: a short name, the pattern (its \
structure only, never its words), which brand or source shows it, and the web address. If you find \
little, give fewer."""
