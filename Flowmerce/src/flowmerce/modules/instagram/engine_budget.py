"""What the Instagram content engine may spend on Claude (owner, 22 Dec 2026, decision E2;
docs/plans/instagram-content-engine.md, section 7): its own $10 a week inside the shared weekly
limit, and only while the week's blogs still fit.

Error strategy: a refusal is loud (HttpError 429 'daily_limit' with the figures), and it comes
before any money is spent: `check` is asked for the whole Monday read first, then for each call.
"""

from __future__ import annotations

from typing import Any, Final

from ..creative import agent_budget
from ..seo.integrations import claude
from ..seo.services import ai_budget
from ..seo.util import HttpError

STUDY: Final = "instagram_study"
FINDINGS: Final = "instagram_findings"
IDEAS: Final = "instagram_ideas"
SCRIPT: Final = "instagram_script"
REWRITE: Final = "instagram_rewrite"
# A final pack counts in the engine's own week but waits only for the shared limit (pack.py).
PACK: Final = "instagram_pack"
KINDS: Final = (STUDY, FINDINGS, IDEAS, SCRIPT, REWRITE, PACK)
ENGINE_WEEKLY_USD: Final = 10.0


def read_kinds(stores: int) -> tuple[str, ...]:
    """The calls of one Monday read: US trends, similar brands, the check against the pages, and one
    idea list for each store that needs ideas."""
    return (STUDY, STUDY, FINDINGS, *([IDEAS] * stores))


def usd(kinds: tuple[str, ...]) -> float:
    """What these calls may cost at most, in US dollars."""
    return round(sum(ai_budget.ESTIMATE_USD[k] for k in kinds), 2)


def check(kinds: tuple[str, ...], promised: float = 0.0) -> None:
    """Refuse (HTTP 429) these calls together when they do not fit the engine's own week beside what
    is `promised` to other work (scripts and final packs still to write), or would take the money
    kept for blogs."""
    need = sum(ai_budget.ESTIMATE_USD[k] for k in kinds)
    used = agent_budget.spent(KINDS)
    if used + need + promised > ENGINE_WEEKLY_USD:
        kept = f", ${promised:.2f} is kept for scripts and final packs" if promised else ""
        raise HttpError(
            429,
            f"Instagram's own Claude limit for this week is used (${used:.2f} of "
            f"${ENGINE_WEEKLY_USD:.2f}{kept}; this needs about ${need:.2f}). It starts again on "
            "Monday.",
            "daily_limit",
        )
    agent_budget.check_blogs_first(need + promised, "Instagram")


def record(brand: str, kind: str) -> float:
    """Count the Claude call that just ran on this thread; what it cost."""
    return float(ai_budget.record(claude.take_usage(), brand, kind))


def state(stores: int) -> dict[str, Any]:
    """The engine's spending this week, for the page, and what a read of so many stores and one
    store's new list would cost at most."""
    return {
        "spent_usd": round(agent_budget.spent(KINDS), 2),
        "limit_usd": ENGINE_WEEKLY_USD,
        "read_usd": usd(read_kinds(stores)),
        "ideas_usd": usd((IDEAS,)),
    }
