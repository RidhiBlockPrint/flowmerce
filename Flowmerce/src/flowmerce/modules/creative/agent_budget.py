"""What the weekly agent (agent.py) may spend. Blogs come first (owner, 3 Dec 2026).

Claude's weekly limit is shared by every module (`seo/services/ai_budget.py`). On top of it, before
each of the agent's own calls:

  * the agent's calls of one week together stay under AGENT_WEEKLY_USD, whatever is left elsewhere;
  * tagging stays under TAG_WEEKLY_USD per brand, so it never uses up the plan's share;
  * the blogs still to be written this week, plus RESERVE_USD, must still fit afterwards.

Only calls recorded under AGENT_KINDS are held to this. A button somebody presses (Tag all, AI
pack, designer brief) keeps its own kind and only the shared limit, as before.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from ..seo.db import all_rows, get
from ..seo.services import ai_budget, auto_blog
from ..seo.util import HttpError

PLAN_KIND = "creative_agent_plan"
BRIEF_KIND = "creative_agent_brief"
TAG_KIND = "creative_agent_tagging"
AGENT_KINDS = (PLAN_KIND, BRIEF_KIND, TAG_KIND)

# Both brands together (was 2.50; lowered 4 Dec 2026, the first plan cost $0.08).
AGENT_WEEKLY_USD = 1.50
TAG_WEEKLY_USD = 0.10  # per brand
RESERVE_USD = 2.00


def spent(
    kinds: tuple[str, ...] = AGENT_KINDS, brand: str | None = None, since: str | None = None
) -> float:
    """What these kinds of call have cost since Monday, or since the day given, in US dollars."""
    marks = ",".join("?" * len(kinds))
    row = get(
        f"SELECT COALESCE(SUM(cost_usd), 0) usd FROM claude_usage WHERE kind IN ({marks})"  # noqa: S608 - marks only
        " AND day >= ?" + (" AND brand_id = ?" if brand else ""),
        *kinds,
        since or ai_budget.status()["weekStart"],
        *([brand] if brand else []),
    )
    return float(row["usd"]) if row else 0.0


def blogs_due() -> int:
    """Blogs that still need Claude before Sunday night: those being written, and the planned ones
    whose writing starts this week. Planned automatic blogs count only while automatic blogs are
    on; a blog somebody put on the calendar always counts."""
    st = auto_blog.settings()
    today = date.fromisoformat(ai_budget.today())
    sunday = today + timedelta(days=6 - today.weekday())
    row = get(
        "SELECT COUNT(*) n FROM auto_blogs WHERE status = 'writing' OR (status = 'planned' "
        "AND publish_on > ? AND publish_on <= ? AND (? OR topic_id IS NOT NULL))",
        today.isoformat(),
        (sunday + timedelta(days=int(st["leadDays"]))).isoformat(),
        int(bool(st["enabled"])),
    )
    return int(row["n"]) if row else 0


def check(kind: str, brand: str) -> None:
    """Refuse (HTTP 429) a call that does not fit. Kinds that are not the agent's only meet the
    shared weekly limit."""
    ai_budget.check(kind)
    if kind not in AGENT_KINDS:
        return
    need = ai_budget.ESTIMATE_USD[kind]
    used = spent()
    if used + need > AGENT_WEEKLY_USD:
        raise HttpError(
            429,
            f"The agent's own limit for this week is used (${used:.2f} of ${AGENT_WEEKLY_USD:.2f}; "
            f"this needs about ${need:.2f}). It starts again on Monday.",
            "daily_limit",
        )
    if kind == TAG_KIND and spent((TAG_KIND,), brand) + need > TAG_WEEKLY_USD:
        raise HttpError(429, "This week's share for tagging is used.", "daily_limit")
    check_blogs_first(need, "The agent")


def check_blogs_first(need: float, who: str) -> None:
    """Refuse (HTTP 429) work costing `need` dollars that would leave too little of the week's
    shared limit for the blogs still to write. `who` is what tries again on Monday (the agent;
    Instagram's ideas, 22 Dec 2026; the monthly study of outside trends, 31 Dec 2026)."""
    blogs = blogs_due()
    keep = blogs * auto_blog.BLOG_ESTIMATE_USD + RESERVE_USD
    left = ai_budget.status()["remainingTodayUsd"]  # what is left of the week
    if left - need < keep:
        raise HttpError(
            429,
            f"This week's Claude budget is kept for the blogs: ${left:.2f} is left and ${keep:.2f} "
            f"of it is reserved ({blogs} still to write). {who} tries again on Monday.",
            "daily_limit",
        )


def uses() -> list[dict[str, Any]]:
    """What each part of Flowmerce has spent on Claude since Monday, the most first."""
    rows = all_rows(
        "SELECT CASE WHEN kind LIKE 'creative_agent%' THEN 'Weekly agent' "
        "WHEN kind LIKE 'creative_trend_%' THEN 'Outside trends study' "
        "WHEN kind LIKE 'creative_%' THEN 'Creative buttons' "
        "WHEN kind LIKE 'instagram_brief%' THEN 'Instagram edit briefs' "
        "WHEN kind LIKE 'instagram_%' THEN 'Instagram content' "
        "WHEN kind LIKE 'cro_%' THEN 'Conversion (CRO)' ELSE 'Blogs and SEO' END used_by, "
        "SUM(cost_usd) usd FROM claude_usage WHERE day >= ? GROUP BY used_by ORDER BY usd DESC",
        ai_budget.status()["weekStart"],
    )
    return [{"name": r["used_by"], "usd": round(float(r["usd"]), 2)} for r in rows]


def state() -> dict[str, Any]:
    """The agent's spending this week, for its page."""
    blogs = blogs_due()
    return {
        "uses": uses(),
        "spentUsd": round(spent(), 2),
        "limitUsd": AGENT_WEEKLY_USD,
        "planUsd": ai_budget.ESTIMATE_USD[PLAN_KIND],
        "briefUsd": ai_budget.ESTIMATE_USD[BRIEF_KIND],
        "blogsDue": blogs,
        "reservedUsd": round(blogs * auto_blog.BLOG_ESTIMATE_USD + RESERVE_USD, 2),
        "weekLeftUsd": round(ai_budget.status()["remainingTodayUsd"], 2),
    }
