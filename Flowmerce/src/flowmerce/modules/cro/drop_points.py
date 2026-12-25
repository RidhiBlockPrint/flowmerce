"""CRO Drop points, phase 3 (owner, 8 Dec 2026; docs/plans/cro-drop-points.md section 4): which
pages are drop points, what they cost and the likely cause. Plain rules on figures already read:
nothing here reads or writes. Phase 4 wires them to the screen.

Three witnesses vote on a page and device, each against the page's own usual 28 days with the same
95% test as the funnel's cards (drop_funnel.verdict):
* Shopify: orders out of the visits that started on the page.
* GA4: add-to-carts out of the sessions that viewed the page. GA4 counts add-to-cart events, which
  can pass the sessions; verdict caps them at the sessions.
* Clarity: the share of visits with a rage click, a dead click or a quick back; there, higher is
  worse. Clarity sees no orders, so it votes on behaviour. Script errors and scrolling are clues
  for the cause, not votes (an average scroll depth has no count to test).
A witness says "too_little" with fewer than MIN_HISTORY_DAYS days of its own figures in the usual
28 days, or under drop_funnel.MIN_STEP_BASE visits. GA4 reads 31 days back once (behaviour.py);
Clarity has figures from 7 Dec 2026, so it starts voting around 28 Dec 2026.

A page is a drop point when at least two witnesses say "worse" (even if the third says "better":
owner, 9 Dec 2026), "watch" with one, "disagree" when exactly one says worse and another better
(then no cause is given), otherwise "no_drop".

Money at stake: orders lost against the page's usual x the store's average order over the same
days, in cents, rounded once. A page without a usual has no money figure and is listed after the
priced ones, most visits first.

The likely cause comes from CAUSES, a fixed table read top to bottom. A cause is named only when all
of its evidence is there, otherwise "unclear". Claude may word a cause, never choose one.

Error strategy: nothing here calls an outside service or can fail on one. A source that could not
be read is passed in as None and votes "too_little", so one missing source means fewer drop points,
never wrong ones; the caller logs why and lists it under Updates.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any

from .behaviour import GA4_BLOCK, stored_day
from .drop_funnel import USUAL_DAYS, Counts, Days, days_in, verdict

WORSE, BETTER, USUAL, TOO_LITTLE = "worse", "better", "usual", "too_little"
MIN_HISTORY_DAYS = 21  # days of a witness's own figures in the usual 28 before it votes
SCROLL_DROP = 10.0  # points of Clarity's average scroll depth below usual that count as less
ONE_SOURCE_SHARE = 0.5  # one ad or search term bringing at least half of the page's visits
# Clarity's metric for each problem (names as in its answers, docs/02-connectors-and-apis.md §4.4)
CLARITY_METRICS = {
    "rage_clicks": "RageClickCount",
    "dead_clicks": "DeadClickCount",
    "quick_backs": "QuickbackClick",
    "script_errors": "ScriptErrorCount",
}
CLARITY_VOTES = frozenset({"rage_clicks", "dead_clicks", "quick_backs"})
GA4_VOTES = frozenset({"carts"})


@dataclass(frozen=True)
class Share:
    """How many went on (`went`) out of a base (`of`)."""

    went: int
    of: int


@dataclass(frozen=True)
class Seen:
    """One witness on one page and device: each measure's share now and usually, the days of the
    usual window it has figures for, how many of them it needs before it votes (min_history), the
    measures it votes on (None: all of them) and whether a higher share is worse (Clarity's
    problems)."""

    now: dict[str, Share]
    usual: dict[str, Share]
    usual_days: int
    need: int = MIN_HISTORY_DAYS
    votes_on: frozenset[str] | None = None
    higher_is_worse: bool = False


def min_history(usual: Days) -> int:
    """The days of its own figures a witness needs in the usual window before it votes:
    MIN_HISTORY_DAYS of our usual 28, and the same share of any other days picked under "Compare
    to", rounded up, so one day needs that day (pure)."""
    return -(-days_in(usual) * MIN_HISTORY_DAYS // USUAL_DAYS)


# ----------------------------------------------------------------------------- the votes
def vote(seen: Seen | None) -> str:
    """The witness's vote: worse when any measure it votes on is worse, else better, else usual,
    else too_little (pure)."""
    if seen is None:
        return TOO_LITTLE
    votes = measure_votes(seen)
    counted = [v for k, v in votes.items() if seen.votes_on is None or k in seen.votes_on]
    return next((v for v in (WORSE, BETTER, USUAL) if v in counted), TOO_LITTLE)


def measure_votes(seen: Seen) -> dict[str, str]:
    """Each measure's own vote, all too_little while the witness has fewer days of the usual window
    than it needs (pure)."""
    if seen.usual_days < seen.need:
        return dict.fromkeys(seen.now, TOO_LITTLE)
    out = {}
    for key, now in seen.now.items():
        usual = seen.usual.get(key)
        got = verdict((now.went, now.of), (usual.went, usual.of)) if usual else TOO_LITTLE
        out[key] = _flipped(got) if seen.higher_is_worse else got
    return out


def page_verdict(votes: dict[str, str]) -> str:
    """drop_point (at least two witnesses say worse, whatever the others say), disagree (exactly one
    says worse and another better), watch (one worse) or no_drop, from the votes (pure)."""
    worse = sum(v == WORSE for v in votes.values())
    if worse >= 2:
        return "drop_point"
    if worse == 1 and BETTER in votes.values():
        return "disagree"
    return "watch" if worse == 1 else "no_drop"


def _flipped(got: str) -> str:
    return {WORSE: BETTER, BETTER: WORSE}.get(got, got)


# ----------------------------------------------------------------------------- the witnesses
def shopify_seen(now: Counts, usual: Counts | None) -> Seen | None:
    """Shopify's orders out of the visits that started on the page; None without a usual."""
    if usual is None:
        return None
    return Seen(
        {"orders": Share(now["completed_checkout"], now["visits"])},
        {"orders": Share(usual["completed_checkout"], usual["visits"])},
        USUAL_DAYS,
    )


def ga4_seen(rows: list[dict[str, Any]], now: Days, usual: Days) -> Seen:
    """GA4's add-to-carts (the vote) and engaged sessions (a clue) out of the sessions that viewed
    the page, from its stored rows (cro_behaviour_daily, source 'ga4', one page and device)."""
    return Seen(
        _ga4_shares(in_days(rows, now)),
        _ga4_shares(in_days(rows, usual)),
        len(days_of(in_days(rows, usual))),
        min_history(usual),
        votes_on=GA4_VOTES,
    )


def clarity_seen(rows: list[dict[str, Any]], now: Days, usual: Days) -> Seen:
    """Clarity's problems from its stored rows (source 'clarity', one page and device)."""
    return Seen(
        clarity_shares(in_days(rows, now)),
        clarity_shares(in_days(rows, usual)),
        len(days_of(in_days(rows, usual))),
        min_history(usual),
        votes_on=CLARITY_VOTES,
        higher_is_worse=True,
    )


def clarity_shares(rows: Iterable[dict[str, Any]]) -> dict[str, Share]:
    """The visits with each problem out of the visits Clarity counted for it, added over the rows.
    Each Clarity metric lists its own pages, so each has its own base."""
    out = {}
    for key, name in CLARITY_METRICS.items():
        went = of = 0
        for r in rows:
            m = (r.get("metrics") or {}).get(name) or {}
            sessions = float(m.get("sessionsCount") or 0)
            went += round(sessions * float(m.get("sessionsWithMetricPercentage") or 0) / 100)
            of += round(sessions)
        out[key] = Share(went, of)
    return out


def scroll_depth(rows: Iterable[dict[str, Any]]) -> float | None:
    """Clarity's average scroll depth over the rows, weighted by each row's visits; None without
    one."""
    depth = visits = 0.0
    for r in rows:
        m = r.get("metrics") or {}
        seen = float((m.get("Traffic") or {}).get("totalSessionCount") or 0)
        got = (m.get("ScrollDepth") or {}).get("averageScrollDepth")
        if got is not None and seen > 0:
            depth += float(got) * seen
            visits += seen
    return round(depth / visits, 1) if visits else None


def _ga4_shares(rows: list[dict[str, Any]]) -> dict[str, Share]:
    carts = engaged = sessions = 0
    for r in rows:
        m = (r.get("metrics") or {}).get(GA4_BLOCK) or {}
        carts += int(m.get("addToCarts") or 0)
        engaged += int(m.get("engagedSessions") or 0)
        sessions += int(m.get("sessions") or 0)
    return {"carts": Share(carts, sessions), "engaged": Share(engaged, sessions)}


def in_days(rows: Iterable[dict[str, Any]], w: Days) -> list[dict[str, Any]]:
    """The stored rows whose day falls in `w` (first and last day included)."""
    return [r for r in rows if w[0] <= stored_day(r) <= w[1]]


def days_of(rows: Iterable[dict[str, Any]]) -> set[date]:
    return {stored_day(r) for r in rows}


# ----------------------------------------------------------------------------- money at stake
def money_at_stake(orders_lost: int | None, sales_cents: int, orders: int) -> int | None:
    """Cents: orders lost x the store's average order (sales over orders, the same days), rounded
    once; 0 when the page sold more than usual. None without an orders-lost figure or orders."""
    if orders_lost is None or orders <= 0:
        return None
    return max(0, round(orders_lost * sales_cents / orders))


def ranked(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pages with a money figure (`money`) first, most first; then those without, most `visits`
    first."""
    return sorted(pages, key=lambda p: (p["money"] is None, -(p["money"] or 0), -p["visits"]))


# ----------------------------------------------------------------------------- the likely cause
@dataclass(frozen=True)
class Evidence:
    """What a drop's cause is judged on. None: not read, so a cause that needs it is not named.

    clarity: each Clarity measure's vote for the drop's device (measure_votes of clarity_seen).
    clicks_worse_on / drop_on: the devices where rage or dead clicks are worse, and where Shopify
    says the page is worse. scroll: Clarity's average scroll depth now and usually (%). engaged:
    GA4's engaged-sessions vote. one_source_share: the biggest single ad's or search term's share
    of the page's visits. steps: Shopify's step votes (added_to_cart, reached_checkout).
    mobile_speed: 'poor' or 'good' against Google's limits for the page's phones."""

    clarity: dict[str, str]
    clicks_worse_on: frozenset[str] | None = None
    drop_on: frozenset[str] | None = None
    scroll: tuple[float, float] | None = None
    engaged: str = TOO_LITTLE
    one_source_share: float | None = None
    steps: dict[str, str] | None = None
    mobile_speed: str | None = None


@dataclass(frozen=True)
class Cause:
    """One row of the cause table: its key, the likely cause and where the fix starts, in the
    team's words, and the test of its evidence."""

    key: str
    cause: str
    look_at: str
    found: Callable[[Evidence], bool]


def likely_cause(page: str, e: Evidence) -> dict[str, str] | None:
    """The first cause in CAUSES whose evidence is all there, else unclear; None for a page that
    is not a drop point or on watch (sources that disagree get no cause)."""
    if page not in ("drop_point", "watch"):
        return None
    found = next((c for c in CAUSES if c.found(e)), UNCLEAR)
    return {"key": found.key, "cause": found.cause, "look_at": found.look_at}


def scrolled_less(e: Evidence) -> bool:
    return e.scroll is not None and e.scroll[0] <= e.scroll[1] - SCROLL_DROP


def _worse(e: Evidence, measure: str) -> bool:
    return e.clarity.get(measure) == WORSE


def _not_worse(e: Evidence, measure: str) -> bool:
    """Known and not worse: too_little or missing is not evidence."""
    return e.clarity.get(measure) in (USUAL, BETTER)


def _promise_mismatch(e: Evidence) -> bool:
    one_source = e.one_source_share is not None and e.one_source_share >= ONE_SOURCE_SHARE
    return _worse(e, "quick_backs") and scrolled_less(e) and one_source


def _broken_on_device(e: Evidence) -> bool:
    one_device = e.clicks_worse_on is not None and len(e.clicks_worse_on) == 1
    return one_device and _worse(e, "script_errors")


def _not_clickable(e: Evidence) -> bool:
    return _worse(e, "dead_clicks") and _not_worse(e, "script_errors")


def _slow_on_phones(e: Evidence) -> bool:
    return e.drop_on == frozenset({"mobile"}) and e.mobile_speed == "poor"


def _like_but_dont_buy(e: Evidence) -> bool:
    liked = e.engaged in (USUAL, BETTER) and e.scroll is not None and not scrolled_less(e)
    return liked and (e.steps or {}).get("added_to_cart") == WORSE


def _cost_at_cart(e: Evidence) -> bool:
    return (e.steps or {}).get("reached_checkout") == WORSE


CAUSES = (
    Cause(
        "promise_mismatch",
        "The page doesn't match what the ad or search promised",
        "The ad's headline or the search term beside the page's title and first picture",
        _promise_mismatch,
    ),
    Cause(
        "broken_on_device",
        "Something is broken on one device",
        "That device's recordings in Clarity with script errors",
        _broken_on_device,
    ),
    Cause(
        "not_clickable",
        "Something looks clickable and isn't (a photo, swatch or size chart)",
        "Watch 5 of the page's recordings with dead clicks in Clarity",
        _not_clickable,
    ),
    Cause(
        "slow_on_phones",
        "The page is too slow on phones",
        "The page's mobile LCP and INP against Google's limits",
        _slow_on_phones,
    ),
    Cause(
        "like_but_dont_buy",
        "Shoppers like the page but don't add to cart: price, shipping, a missing size or "
        "colour, or stock",
        "The product's price against its group, its stock and its sold-out sizes",
        _like_but_dont_buy,
    ),
    Cause(
        "cost_at_cart",
        "A cost surprise at the cart (shipping or tax)",
        "The cart step by device and country",
        _cost_at_cart,
    ),
)
UNCLEAR = Cause(
    "unclear", "Unclear", "The page's recordings in Clarity for this device", lambda e: True
)
