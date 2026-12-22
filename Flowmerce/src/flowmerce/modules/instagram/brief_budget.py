"""What Instagram's edit briefs may spend (owner, 22 Dec 2026; docs/plans/instagram-edit-brief.md,
section 6): Google Gemini and Claude have a limit of $6 a week each, Monday to Sunday, India time.
Claude's is inside the shared $100 a month, and blogs come first.

The money is added up from the briefs' own rows (brief_data.py), so both copies of Flowmerce count
together. While a brief waits or runs it counts at the most it can cost; afterwards at what its
calls cost. A call that never answered stays counted at its estimate, also in the shared record.

Error strategy: a refusal is loud (HttpError 429 'daily_limit'), before the money is spent.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Final
from zoneinfo import ZoneInfo

from ..creative import agent_budget
from ..seo.config import config as seo_config
from ..seo.integrations import claude, gemini_video
from ..seo.services import ai_budget
from ..seo.util import HttpError
from .config import TEAM_TIMEZONE

Row = dict[str, Any]
GEMINI, CLAUDE = "gemini", "claude"
WEEKLY_USD: Final[Mapping[str, float]] = {GEMINI: 6.0, CLAUDE: 6.0}
NAMES: Final[Mapping[str, str]] = {GEMINI: "Google", CLAUDE: "Claude"}
KIND: Final = "instagram_brief"
WATCHER, CHECKER = "gemini-3.8-flash", "gemini-helium"
# The most tokens an answer may have; one that is cut off counts as failed.
WATCH_OUT, CLOSE_OUT, RECHECK_OUT, PLAN_OUT = 40_000, 10_000, 20_000, 14_000
# What Google reads: tokens a picture and a second of sound (101,773 for 299 silent seconds at 5
# pictures a second, measured 22 Dec 2026), and the words of a question.
PICTURE_TOKENS, SOUND_TOKENS, QUESTION_TOKENS = 70, 35, 4_000
PLAN_IN: Final = 30_000  # a full clip log, the post's words and the form
CLOSE_SECONDS, RECHECK_SECONDS = 12 * 3.0, 10 * 3.0


def video_usd(model: str, seconds: float, fps: int, most_out: int) -> float:
    """The most one question about some seconds of video can cost."""
    read = seconds * (fps * PICTURE_TOKENS + SOUND_TOKENS) + QUESTION_TOKENS
    return gemini_video.cost(model, read, most_out)


def plan_usd() -> float:
    """The most one plan from Claude can cost."""
    return float(ai_budget.cost_usd(_most_plan()))


def _most_plan() -> Row:
    return {
        "model": seo_config.claude_model,
        "inputTokens": PLAN_IN,
        "outputTokens": PLAN_OUT,
    }


def most(new_seconds: float) -> dict[str, float]:
    """The most a brief can cost, with this much video Google has not watched before."""
    google = video_usd(CHECKER, RECHECK_SECONDS, 24, RECHECK_OUT)
    if new_seconds:
        google += video_usd(WATCHER, new_seconds, 5, WATCH_OUT)
        google += video_usd(WATCHER, CLOSE_SECONDS, 24, CLOSE_OUT)
    return {GEMINI: round(google, 4), CLAUDE: round(2 * plan_usd(), 4)}


# ------------------------------------------------------------------------------------- the week
def week_start(now: datetime) -> datetime:
    """This week's Monday 0:00 where the team works, in UTC."""
    local = now.astimezone(ZoneInfo(TEAM_TIMEZONE))
    monday = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return (monday - timedelta(days=local.weekday())).astimezone(UTC)


def used(rows: Iterable[Row], since: datetime) -> dict[str, float]:
    """What the briefs in `rows` count for since `since`, per service."""
    total = {GEMINI: 0.0, CLAUDE: 0.0}
    for row in rows:
        spent = spent_on(row, since)
        held = row.get("held") or {}
        for service in total:
            kept = float(held.get(service) or 0) if row["state"] in ("queued", "running") else 0.0
            total[service] += max(kept, spent[service])
    return total


def spent_on(row: Row, since: datetime | None = None) -> dict[str, float]:
    """What one brief's calls have cost, per service."""
    total = {GEMINI: 0.0, CLAUDE: 0.0}
    for call in row.get("calls") or []:
        if since is None or datetime.fromisoformat(call["at"]) >= since:
            total[call["service"]] += float(call["usd"])
    return total


def check(rows: Iterable[Row], need: Mapping[str, float], now: datetime) -> None:
    """Refuse (429) work that does not fit this week's limits beside the briefs in `rows`, or that
    would take the Claude money kept for blogs."""
    counted = used(rows, week_start(now))
    for service, limit in WEEKLY_USD.items():
        if counted[service] + need[service] > limit + 1e-9:
            raise HttpError(
                429,
                f"This week's {NAMES[service]} limit for edit briefs is used "
                f"(${counted[service]:.2f} of ${limit:.2f}; this needs up to "
                f"${need[service]:.2f}). It starts again on Monday.",
                "daily_limit",
            )
    if need[CLAUDE]:
        agent_budget.check_blogs_first(need[CLAUDE], "Edit briefs")


# ------------------------------------------------------------------------------- Claude's record
def count_plan(brand: str, answered: bool) -> float:
    """Count the Claude call that just ran on this thread in the shared record; what it cost. One
    that may have been paid for but never answered counts at the most it can cost."""
    usage = claude.take_usage()
    if not usage.get("model") and not answered:
        usage = _most_plan()
    return float(ai_budget.record(usage, brand, KIND))
