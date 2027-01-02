"""The monthly study of outside trends (owner, 31 Dec 2026; part 3 B of
docs/plans/creative-next-ads.md; behind CREATIVE_TREND_STUDY, off): what people in the United States
do and buy for the home in the coming weeks, and how table linen, quilt and bedding brands
advertise.

Once a month, for both stores together: two web searches by Claude, Flowmerce opens the linked pages
itself, and one last call keeps the findings those pages prove (seo/services/market_study.py). The
AI pack and the weekly plan may then rest a fresh idea on one (fresh_facts.py); each keeps its link
and the quoted words. A finding that names a holiday or an occasion (OCCASION) is not offered:
occasions have their own dates there.

Money (owner, 31 Dec 2026): at most LIMIT_USD a month, tries that failed included, and only while
the week's blogs still fit. It is checked before each step, so one step may end slightly over. The
expected cost of a step counts from before it starts until its real cost is known: a step cut off
by a restart or a broken line may have been charged, so there it stays counted (`held`). A
step that was paid for is kept: a later try goes on from there and does not pay for it again.

Kept in app_settings under `creative_trend_study`, so no table is added. The thread of the weekly
agent calls `run_due`; no page and no button starts a study.

Errors: a study that fails says why in the pack's "What Claude was given" and in the weekly plan's
notes, and is tried again after RETRY_HOURS, MAX_TRIES times a month. Money refused for the blogs is
asked for again on Monday; the month's own limit ends the month. A failed brand search is noted and
the trends still count. Last month's findings serve until they are FRESH_DAYS old.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Any, Final

from ..cro.homepage_read import read_file
from ..seo.integrations import claude
from ..seo.integrations.claude_search import SearchAnswer, search_us
from ..seo.services import ai_budget, market_study
from ..seo.util import HttpError
from . import agent_budget
from .config import creative_config, trend_study_on

log = logging.getLogger(__name__)

Row = dict[str, Any]
KEY: Final = "creative_trend_study"
BOTH_STORES: Final = "both"  # the budget line's brand
TRENDS_KIND: Final = "creative_trend_study"
BRANDS_KIND: Final = "creative_trend_brands"
CHECK_KIND: Final = "creative_trend_findings"
KINDS: Final = (TRENDS_KIND, BRANDS_KIND, CHECK_KIND)
LIMIT_USD: Final = 3.00  # a month, both stores together
SEARCHES: Final = 6  # per question; see claude_search.py on why not more
START_HOUR: Final = 7  # business time (India): before the weekly plan of a Monday the 1st
RETRY_HOURS: Final = 6
MAX_TRIES: Final = 3  # a month
FRESH_DAYS: Final = 45
MAX_TRENDS: Final = 4  # offered to a pack or a plan
MAX_PATTERNS: Final = 2
COMING_DAYS: Final = (14, 42)  # an ad asked for now runs two to six weeks from now
OCCASION: Final = re.compile(
    r"\b(?:holiday|christmas|xmas|hanukkah|diwali|ramadan|eid\b|passover|thanksgiving"
    r"|friendsgiving|halloween|easter\b|mardi gras|cinco de mayo|juneteenth|new years?\b"
    r"|(?:val|gal)entine|super ?bowl|world cup|olympic|academy award|oscars?\b|black friday"
    r"|cyber (?:monday|week)|(?:4th|fourth) of july|july (?:4|fourth)|graduation"
    r"|weddings?\b(?! ring)"  # Wedding Ring is a quilt pattern
    r"|(?!(?:this|business|previous) )[a-z]+s day\b"  # Presidents' Day, not "to this day"
    r"|(?:mother|father|memorial|labor|independence|veteran|earth|groundhog|prime) day\b)",
    re.I,
)
ASKS: Final = market_study.Asks(
    patterns_are="how brands build or present their ads",
    quotes_are="They are shown to the team beside the link.",
    also=(
        "- Leave out what is about a holiday or an occasion, about budgets, bidding or campaign "
        "settings, and advice nobody was seen using: keep what a designer can show in a picture or "
        "an editor can film."
    ),
)


class MonthUsedError(Exception):
    """The month's own limit does not leave enough for the next step."""


# --------------------------------------------------------------------------------- what is offered
def told(today: date) -> tuple[list[Row], str | None]:
    """The findings a fresh idea may rest on, [{kind, text, link}], and what the page says when
    there are none or the newest study failed."""
    saved = _saved()
    kept = list(saved.get("findings") or [])
    if not kept or today - date.fromisoformat(saved["day"]) > timedelta(days=FRESH_DAYS):
        return [], saved.get("error") or "There is no study of outside trends to use yet."
    kept = [f for f in kept if not OCCASION.search(_words(f))]
    trends = [f for f in kept if f["kind"] == market_study.TREND][:MAX_TRENDS]
    patterns = [f for f in kept if f["kind"] == market_study.PATTERN][:MAX_PATTERNS]
    return [_source(f) for f in trends + patterns], saved.get("error")


def _source(finding: Row) -> Row:
    is_trend = finding["kind"] == market_study.TREND
    about = "Current in US homes" if is_trend else "How other brands advertise"
    name, what = _cut(finding["name"], 80), _cut(finding["what"], 240)
    return {
        "kind": finding["kind"],
        "text": f"{about}: {name}. {what}. Source: {finding['site']}.",
        "link": {"url": finding["page"], "site": finding["site"], "quote": finding["quote"][:300]},
    }


def _words(finding: Mapping[str, Any]) -> str:
    said = f"{finding['name']} {finding['what']} {finding['quote']}"
    return said.replace("’", "").replace("'", "")


def _cut(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit].rstrip(" .")


# ------------------------------------------------------------------------------------ once a month
def is_due(saved: Mapping[str, Any], local: datetime) -> bool:
    """Whether this month's study is still to be made: from the 1st at START_HOUR, until it is there
    or this month's tries are used."""
    month = f"{local:%Y-%m}"
    if saved.get("month") == month or (local.day == 1 and local.hour < START_HOUR):
        return False
    tries = saved.get("tries") or {}
    if tries.get("month") != month:
        return True
    if tries.get("gave_up") or tries["n"] >= MAX_TRIES:
        return False
    return local >= datetime.fromisoformat(tries["next"])


def run_due(now: datetime | None = None) -> bool:
    """One look: make the month's study when it is due. True when it ran."""
    if not trend_study_on() or creative_config().demo or not claude.configured():
        return False
    local = (now or datetime.now(UTC)) + ai_budget.UTC_OFFSET
    saved = _saved()
    if not is_due(saved, local):
        return False
    saved = _with_try(saved, local)
    _save(saved)  # counted before the run, so a run cut off by a restart counts too
    try:
        _save(_studied(saved, local.date()))
    except MonthUsedError as e:
        _fail(str(e), gave_up=True)
    except HttpError as e:  # refused before any money was spent on the step: no try is used
        monday = datetime.combine(local.date() - timedelta(days=local.weekday() - 7), local.time())
        next_try = monday.replace(hour=START_HOUR, minute=0, second=0, microsecond=0)
        _fail(e.message, n=saved["tries"]["n"] - 1, next=next_try.replace(tzinfo=UTC).isoformat())
    except claude.ClaudeError as e:
        _fail(f"This month's study of outside trends failed: {e}")
    except Exception as e:  # noqa: BLE001 - background boundary; shown with the next pack or plan
        log.exception("Creative trend study failed")
        _fail(f"This month's study of outside trends failed ({type(e).__name__}).")
    return True


def _with_try(saved: Row, local: datetime) -> Row:
    """The record with one more try of this month; a new month starts without earlier steps."""
    month, tries = f"{local:%Y-%m}", saved.get("tries") or {}
    same = tries.get("month") == month
    n = tries["n"] + 1 if same else 1
    following = (local + timedelta(hours=RETRY_HOURS)).isoformat()
    steps = saved.get("steps") if same else None
    return {**saved, "steps": steps or {}, "tries": {"month": month, "n": n, "next": following}}


def _studied(saved: Row, today: date) -> Row:
    """The record with this month's findings in place of the last ones."""
    known = [f["name"] for f in saved.get("findings") or []]
    trends = _searched("trends", _trend_prompt(today, known), TRENDS_KIND)
    note = None
    try:
        # The last call must still fit afterwards, or the searches would be paid for nothing.
        patterns = _searched("brands", _brand_prompt(today, known), BRANDS_KIND, then=CHECK_KIND)
    except (claude.ClaudeError, MonthUsedError) as e:
        log.warning("Creative trend study: no brand search (%s)", e)
        note = "This month's study of outside trends has no findings on other brands' ads."
        patterns = SearchAnswer("", {}, [])
    links = dict.fromkeys([*market_study.links(trends), *market_study.links(patterns)])
    titles = {**trends.returned, **patterns.returned}
    pages, unread = market_study.open_pages(read_file, titles, links)
    found, unproven = _checked(trends.text, patterns.text, pages) if pages else ([], [])
    log.info("Creative trend study: %d findings, left out: %s", len(found), unread + unproven)
    if not found:
        raise claude.ClaudeError("no finding was proven by the page it names.", "invalid_output")
    done = {"month": f"{today:%Y-%m}", "day": today.isoformat(), "findings": found}
    return {**_saved(), **done, "error": note, "steps": {}}


def _searched(step: str, prompt: str, kind: str, then: str | None = None) -> SearchAnswer:
    """One web search, kept at once; the kept one when an earlier try already paid for it."""
    if done := _saved()["steps"].get(step):
        return SearchAnswer(done["text"], done["returned"], done["cited"])
    _check((kind, then) if then else (kind,))
    with _paid_step(kind):
        answer = search_us(prompt, SEARCHES)
    saved = _saved()
    kept = {"text": answer.text, "returned": answer.returned, "cited": answer.cited}
    _save({**saved, "steps": {**saved["steps"], step: kept}})
    return answer


def _checked(
    trend_notes: str, brand_notes: str, pages: list[market_study.Page]
) -> tuple[list[Row], list[Row]]:
    """What the opened pages prove, and what they do not."""
    _check((CHECK_KIND,))
    coded = market_study.by_page_code(pages)
    prompt = market_study.check_prompt((trend_notes, brand_notes), coded, ASKS)
    with _paid_step(CHECK_KIND):
        answer, _model = claude._structured(
            market_study.CHECKER, prompt, market_study.SCHEMA, "low", max_tokens=10_000
        )
    kept, dropped = market_study.proven(answer["findings"], coded)
    return kept, dropped


# --------------------------------------------------------------------------------------- the money
def spent(today: date) -> float:
    """What this month's study has cost so far, in US dollars, with what is held for steps whose
    real cost is not known."""
    measured = agent_budget.spent(KINDS, since=today.replace(day=1).isoformat())
    return measured + _held(_saved(), f"{today:%Y-%m}")


@contextmanager
def _paid_step(kind: str) -> Iterator[None]:
    """One call to Claude: its expected cost is held first, and let go once its real cost is
    recorded. It stays held when the call may have been charged without saying how much."""
    expected = ai_budget.ESTIMATE_USD[kind]
    _hold(expected)
    cost_known = False
    try:
        yield
        cost_known = True
    except claude.ClaudeError as e:
        cost_known = not e.ambiguous
        raise
    finally:
        ai_budget.record(claude.take_usage(), BOTH_STORES, kind)
        if cost_known:
            _hold(-expected)


def _held(saved: Mapping[str, Any], month: str) -> float:
    held = saved.get("held") or {}
    return float(held["usd"]) if held.get("month") == month else 0.0


def _hold(usd: float) -> None:
    saved, month = _saved(), ai_budget.today()[:7]
    left = max(0.0, round(_held(saved, month) + usd, 2))
    _save({**saved, "held": {"month": month, "usd": left}})


def _check(kinds: Iterable[str]) -> None:
    """Refuse the next step when it does not fit in the month's limit (MonthUsedError), in the
    shared weekly limit or beside the week's blogs (HTTP 429)."""
    need = sum(ai_budget.ESTIMATE_USD[k] for k in kinds)
    used = spent(date.fromisoformat(ai_budget.today()))
    if used + need > LIMIT_USD:
        raise MonthUsedError(
            f"The study of outside trends has used ${used:.2f} of its ${LIMIT_USD:.2f} this month, "
            "too much for its next step. It starts again next month."
        )
    agent_budget.check_blogs_first(need, "The study of outside trends")


# --------------------------------------------------------------------------------------- the record
def _saved() -> Row:
    from . import generate

    return generate._read(KEY)


def _save(record: Row) -> None:
    from . import generate

    generate._write(KEY, record)


def _fail(message: str, **tries: Any) -> None:
    """Say why this month has no study yet; the earlier findings stay."""
    log.warning("Creative trend study: %s", message)
    saved = _saved()
    _save({**saved, "error": message, "tries": {**saved["tries"], **tries}})


# --------------------------------------------------------------------------------------- prompts
_STORES: Final = (
    "You research for two small online stores in the United States that sell hand block printed "
    "cotton home textiles (tablecloths, napkins, runners, placemats, quilts, pillow covers and "
    "kitchen towels). Their next Meta and Google ads, still pictures and short videos, are "
    "planned from your report."
)


def _known_line(known: list[str]) -> str:
    if not known:
        return ""
    names = "\n".join(f"- {_cut(name, 80)}" for name in known)
    return f"\n\nLast month's findings. Look for what is new; do not report these again:\n{names}"


def _trend_prompt(today: date, known: list[str]) -> str:
    first, last = (today + timedelta(days=d) for d in COMING_DAYS)
    return f"""Today is {today:%d %B %Y}. {_STORES}

Search the web and report what people in the UNITED STATES do, plan and buy for the home from \
{first:%d %B} to {last:%d %B %Y}: everyday meals and hosting, table setting, bedding and guest \
rooms, and the colours, patterns and prints that are current. Prefer what is happening in those \
weeks over forecasts for a whole year. Leave holidays and occasions out: they are planned \
elsewhere. Prefer US publications, surveys and retailers of the last 3 months, and pages that can \
be read without signing in.{_known_line(known)}

{market_study.MATERIAL}

Answer with 6 to 8 numbered findings and no introduction. Each: a short name, what is happening, \
who says it and when, and the web address."""


def _brand_prompt(today: date, known: list[str]) -> str:
    return f"""Today is {today:%d %B %Y}. {_STORES}

Search the web and report how brands of table linen, quilts and bedding ADVERTISE in the United \
States at the moment, on Meta, Google, TikTok or Pinterest: how their ads open, still picture or \
video, what is shown first, the order of the shots, the format and the length. Start with table \
linen and quilts; go to bedding only when little is found. Look for articles, ad breakdowns, \
interviews and case studies of the last 12 months that describe real ads; a brand's shop page says \
nothing about its ads.{_known_line(known)}

{market_study.MATERIAL}

Answer with up to 6 numbered findings and no introduction. Each: a short name, the pattern (its \
structure only, never its words), which brand or source shows it, and the web address. If you find \
little, give fewer."""
