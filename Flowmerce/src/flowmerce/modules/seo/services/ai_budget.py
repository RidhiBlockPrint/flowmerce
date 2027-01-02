"""The Claude spending limit. Owner, 2026-12-02: $100 a month, split by WEEK, no daily limit. Each week (Monday to Sunday,
business time) may spend at most budget x 7 / days-in-month (about $23 of $100), and the month never more than its budget.
Unused money does not roll over to the next week.

For the screens and callers built for the old daily limit, the old field names stay and now carry the week:
todayUsd = spent this week, dailyLimitUsd = the week's limit, remainingTodayUsd = left this week, resetsAt = next Monday,
error code daily_limit. New names say it plainly: weekUsd, weekLimitUsd, weekStart, period "week".

Every Claude call made by this server is recorded with its token counts and an estimated cost (list prices below).
Before a call, the expected cost of that kind of call is checked against what is left today; a call that would go
over the limit is refused (HTTP 429, code daily_limit) and nothing is sent to Claude. Calls made by an external worker
are not seen here and are not counted."""
from __future__ import annotations

import calendar
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any

from ..db import get, now, run
from ..util import HttpError

# The owner's ceiling: at most $100 a month (2026-12-02; was $90 from 2026-11-19). It can be set lower, never higher.
MAX_MONTHLY_USD = 100.0
DEFAULT_MONTHLY_USD = min(MAX_MONTHLY_USD, float(os.environ.get("CLAUDE_MONTHLY_BUDGET_USD", "100") or 100))
# Warn once this share of today's limit or of the month's budget is spent.
WARN_AT = 0.8
# The business day used for the limit: India by default (UTC+5:30). Set CLAUDE_BUDGET_UTC_OFFSET_MINUTES to change it.
UTC_OFFSET = timedelta(minutes=int(os.environ.get("CLAUDE_BUDGET_UTC_OFFSET_MINUTES", "330") or 330))

# US dollars per million tokens: input, output, cache read. A cache write costs 1.25 x input. Unknown models are priced
# as the default model, so the estimate never comes out lower than it should.
PRICES: dict[str, tuple[float, float, float]] = {
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-fable-5-2": (8.0, 40.0, 0.20),
    "claude-opus-5": (5.0, 25.0, 0.50),
    "claude-opus-4-8": (5.0, 25.0, 0.50),
    "claude-sonnet-5": (2.0, 10.0, 0.20),
}
DEFAULT_PRICE = PRICES["claude-opus-5-5"]
# One web search Claude makes ($10 per 1,000, list price 22 Dec 2026), on top of the words it reads and writes.
SEARCH_USD = 0.01
# What one call of each kind is expected to cost, used to refuse a call that would overshoot today's limit.
# cro_advice: Conversion (CRO) asks Claude for an action plan from a store's figures (modules/cro/ai_advice.py). The deep
# plan (2026-11-23) cost $0.37-0.59 a store in its first runs, so 0.60 keeps a call from overshooting today's limit.
# image_prompt / image_style: a featured-image prompt for one article, and the brand's visual style read from its photos
# (services/image_prompts.py). Both include photos, which cost about 1,000 input tokens each.
# learning: the weekly look at the team's choices (services/learning.py), medium effort, up to 8k output.
ESTIMATE_USD = {"learning": 0.40, "content_generation": 0.80, "content_revision": 0.80, "topic_research": 0.40, "assist": 0.15, "cro_advice": 0.60,
                "image_prompt": 0.10, "image_style": 0.15, "image_check": 0.04,
                # Creative Strategist: a pack reads the ad figures and writes four formats per concept
                # (high effort, up to 32k output); variations are one concept reworked (medium, 8k).
                "creative_pack": 0.60, "creative_variations": 0.20,
                # Recommendations: the day-by-day trend plus the same groupings a pack reads, 3-5
                # short recommendations out (medium effort, up to 6k output).
                "creative_recommendations": 0.30,
                # What the strategist monitors and its outputs (2026-11-28): one small low-effort
                # call per tagged ad or product; variations of one real ad; one designer brief.
                "creative_tagging": 0.005, "creative_ad_variations": 0.20,
                "creative_designer_brief": 0.25,
                # The weekly Creative agent (2026-12-03): one plan per brand a week, the briefs of approved work,
                # and its own tagging. Its own limits are in creative/agent_budget.py.
                "creative_agent_plan": 0.30, "creative_agent_brief": 0.20, "creative_agent_tagging": 0.005,
                # Creative's monthly study of outside trends (2026-12-31, creative/trend_study.py, at most $3 a month): one
                # web search on trends, one on other brands' ads (up to 6 searches each), one check against the pages.
                # The trial of 31 Dec cost $1.14, $0.47 and $0.25.
                "creative_trend_study": 1.25, "creative_trend_brands": 0.90, "creative_trend_findings": 0.45,
                # CRO Homepage ideas (2026-12-14, cro/homepage_claude.py): one call per store a week (about 12k
                # tokens in, medium effort, up to 16k out), about $0.10-0.15; 0.20 keeps it from overshooting.
                "cro_homepage": 0.20,
                # Instagram content engine (2026-12-22, instagram/engine.py), once a week: two web studies of up to 6
                # searches each, one call that checks them against the pages themselves, one idea list per store. The
                # sample's single 12-search study cost $2.42 because every search re-reads the earlier ones; these are
                # the most each part should cost until a real week is measured.
                "instagram_study": 0.90, "instagram_findings": 0.45, "instagram_ideas": 0.40,
                # One post's script and shot plan, or its rewrite (2026-12-22, instagram/script.py): about 10k tokens
                # in, medium effort, up to 12k out. The sample's script with its final pack cost about $0.15.
                "instagram_script": 0.22, "instagram_rewrite": 0.22,
                # One post's final pack (2026-12-22, instagram/pack.py): caption, hashtags, alt text and reply, about 9k
                # tokens in, medium effort, up to 6k out.
                "instagram_pack": 0.10}


def _local_now() -> datetime:
    return datetime.now(timezone.utc) + UTC_OFFSET


def today() -> str:
    return _local_now().date().isoformat()


def settings() -> dict[str, Any]:
    row = get("SELECT value_json FROM app_settings WHERE key = 'claude_budget'")
    saved = json.loads(row["value_json"]) if row else {}
    return {"monthlyBudgetUsd": min(MAX_MONTHLY_USD, float(saved.get("monthlyBudgetUsd", DEFAULT_MONTHLY_USD)))}


def update_settings(patch: dict, user_id: int | None) -> dict[str, Any]:
    try:
        monthly = round(float(patch.get("monthlyBudgetUsd")), 2)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise HttpError(400, "monthlyBudgetUsd must be a number of US dollars.")
    if not 0 <= monthly <= MAX_MONTHLY_USD:
        raise HttpError(400, f"The monthly budget must be between $0 and ${MAX_MONTHLY_USD:.0f}.")
    run("""INSERT INTO app_settings (key, value_json, updated_at, updated_by) VALUES ('claude_budget', ?, ?, ?)
           ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at, updated_by=excluded.updated_by""",
        json.dumps({"monthlyBudgetUsd": monthly}), now(), user_id)
    return settings()


def cost_usd(usage: dict[str, Any]) -> float:
    """Estimated list-price cost of one call from its usage record (see integrations/claude.take_usage), its web
    searches (`webSearches`) included."""
    p_in, p_out, p_read = PRICES.get(str(usage.get("model") or ""), DEFAULT_PRICE)
    tokens = lambda k: int(usage.get(k) or 0)  # noqa: E731
    return round((tokens("inputTokens") * p_in + tokens("cacheWriteTokens") * p_in * 1.25 + tokens("cacheReadTokens") * p_read
                  + tokens("outputTokens") * p_out) / 1_000_000 + tokens("webSearches") * SEARCH_USD, 6)


def record(usage: dict[str, Any] | None, brand_id: str, kind: str, job_id: str | None = None) -> float:
    """Store one Claude call. Returns its estimated cost. A missing usage record (no call was made) stores nothing."""
    if not usage or not usage.get("model"):
        return 0.0
    c = cost_usd(usage)
    run("""INSERT INTO claude_usage (ts, day, brand_id, kind, model, input_tokens, output_tokens, cache_write_tokens, cache_read_tokens, cost_usd, job_id)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        now(), today(), brand_id or "", kind, str(usage.get("model")), int(usage.get("inputTokens") or 0), int(usage.get("outputTokens") or 0),
        int(usage.get("cacheWriteTokens") or 0), int(usage.get("cacheReadTokens") or 0), c, job_id)
    return c


def status() -> dict[str, Any]:
    """This week's and this month's spend against the limits, for the dashboard (see the module note on field names)."""
    local = _local_now()
    days = calendar.monthrange(local.year, local.month)[1]
    monthly = settings()["monthlyBudgetUsd"]
    week_start = local.date() - timedelta(days=local.weekday())
    month_start = local.date().replace(day=1)
    w = get("SELECT COALESCE(SUM(cost_usd),0) usd, COUNT(*) n FROM claude_usage WHERE day >= ?", week_start.isoformat()) or {"usd": 0, "n": 0}
    m = get("SELECT COALESCE(SUM(cost_usd),0) usd FROM claude_usage WHERE day >= ?", month_start.isoformat()) or {"usd": 0}
    week_usd, month_usd = float(w["usd"]), float(m["usd"])
    # The week's share of the month, never more than what is left of the month.
    weekly = round(min(monthly * 7 / days, week_usd + max(0.0, monthly - month_usd)), 4)
    reset = datetime.combine(week_start + timedelta(days=7), datetime.min.time()) - UTC_OFFSET
    return {"warning": _warning(week_usd, weekly, month_usd, monthly), "maxMonthlyUsd": MAX_MONTHLY_USD, "monthlyBudgetUsd": monthly,
            "period": "week", "weekStart": week_start.isoformat(), "weekUsd": round(week_usd, 4), "weekLimitUsd": weekly,
            "dailyLimitUsd": weekly, "daysInMonth": days, "today": local.date().isoformat(),
            "todayUsd": round(week_usd, 4), "callsToday": int(w["n"]), "monthUsd": round(month_usd, 4),
            "remainingTodayUsd": round(max(0.0, weekly - week_usd), 4),
            "resetsAt": reset.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z"), "estimates": ESTIMATE_USD}


def _warning(week_usd: float, weekly: float, month_usd: float, monthly: float) -> dict[str, Any] | None:
    """A warning when the money is nearly or fully used: this week's limit first (it stops work soonest), then the month."""
    if weekly > 0 and week_usd >= weekly - ESTIMATE_USD["assist"]:
        return {"level": "crit", "scope": "week", "message": f"This week's Claude limit is used up (${week_usd:.2f} of ${weekly:.2f}). New Claude work waits until Monday."}
    if weekly > 0 and week_usd >= WARN_AT * weekly:
        return {"level": "warn", "scope": "week", "message": f"This week's Claude limit is almost used: ${week_usd:.2f} of ${weekly:.2f}, ${weekly - week_usd:.2f} left."}
    if monthly > 0 and month_usd >= WARN_AT * monthly:
        return {"level": "warn", "scope": "month", "message": f"This month's Claude budget is almost used: ${month_usd:.2f} of ${monthly:.2f}, ${monthly - month_usd:.2f} left."}
    return None


def seconds_until_reset() -> float:
    st = status()
    return max(60.0, (datetime.fromisoformat(st["resetsAt"].replace("Z", "+00:00")) - datetime.now(timezone.utc)).total_seconds())


def check(kind: str) -> None:
    """Refuse (429, code daily_limit kept for callers) a call whose expected cost does not fit in what is left of this week's limit."""
    st = status()
    need = ESTIMATE_USD.get(kind, ESTIMATE_USD["assist"])
    spent, limit = st["todayUsd"], st["dailyLimitUsd"]      # the old names carry the week (see the module note)
    if spent + need > limit:
        raise HttpError(429, f"This week's Claude limit is used up (${spent:.2f} of ${limit:.2f}; this needs about ${need:.2f}). "
                             "It resets on Monday, or an admin can raise the monthly budget (at most $100).", "daily_limit")
