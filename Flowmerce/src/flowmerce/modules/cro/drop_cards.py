"""CRO Drop points, phase 4 (owner, 9 Dec 2026): the "Why" of a landing page, put together from the
figures already read for it. Pure: it reads and writes nothing; the rules are in drop_points.py and
the reads in service.py. docs/plans/cro-drop-points.md sections 4 and 5.

For one page and device it gives the verdict (drop point, watch, disagree or no drop), each
witness's vote with the figures behind it, the money at stake and the likely cause. The page's
step states, Shopify's counts per device (which devices dropped), GA4's and Clarity's stored rows,
the biggest single ad's visits and, for the Why card only, the page's mobile speed are passed in.

Error strategy: nothing here can fail on an outside service. A source that could not be read is
passed in empty (no rows) and votes "too_little", so one missing source means fewer drop points,
never wrong ones; service.py lists why under Updates. No average order gives no money figure.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from . import drop_points as dp
from .drop_funnel import Counts, Days
from .traffic import rate

DEVICES = ("mobile", "desktop", "tablet")
ALL = "all"
# Clarity's own device names against ours ("PC" is a desktop); anything else is left out.
CLARITY_DEVICE = {"mobile": "mobile", "pc": "desktop", "desktop": "desktop", "tablet": "tablet"}
NO_COUNTS: Counts = {"visits": 0, "completed_checkout": 0}


@dataclass(frozen=True)
class AverageOrder:
    """The store's orders and what they came to over its usual days, in cents."""

    revenue_cents: int
    orders: int


@dataclass(frozen=True)
class PageInputs:
    """Everything the Why of one page and device is judged on.

    shopify: device -> (counts now, counts usually or None when Shopify did not answer), for "all"
    and each of DEVICES. ga4: the stored GA4 rows of the page for `device`; clarity: its stored
    Clarity rows for every device; steps: Shopify's step states (added_to_cart, ...);
    top_ad_visits: landing-page views of the page's biggest ad (None: ads not read, or not "all");
    orders_lost: the page's orders lost against its usual; speed: 'poor' or 'good' for the page's
    phones (None: not read)."""

    device: str
    shopify: dict[str, tuple[Counts | None, Counts | None]]
    ga4: list[dict[str, Any]]
    clarity: list[dict[str, Any]]
    steps: dict[str, str]
    top_ad_visits: int | None
    orders_lost: int | None
    speed: str | None = None


def judge(page: PageInputs, now: Days, usual: Days, average: AverageOrder | None) -> dict[str, Any]:
    """The Why of one page: verdict, the three votes with their figures, money at stake in cents
    (None without an orders-lost or average-order figure, and for a page with no drop) and the
    likely cause (None unless the page is a drop point or on watch). `now` and `usual` are the
    range and its usual 28 days."""
    by_device = _clarity_by_device(page.clarity)
    shopify = dp.shopify_seen(*_counted(page.shopify[page.device]))
    ga4 = dp.ga4_seen(page.ga4, now, usual)
    clarity = dp.clarity_seen(by_device.get(page.device, []), now, usual)
    seen = {"shopify": shopify, "ga4": ga4, "clarity": clarity}
    votes = {name: dp.vote(s) for name, s in seen.items()}
    verdict = dp.page_verdict(votes)
    evidence = dp.Evidence(
        clarity=dp.measure_votes(clarity),
        clicks_worse_on=_clicks_worse_on(by_device, now, usual),
        drop_on=_drop_on(page.shopify),
        scroll=_scroll(by_device.get(page.device, []), now, usual),
        engaged=dp.measure_votes(ga4).get("engaged", dp.TOO_LITTLE),
        one_source_share=_one_source_share(page),
        steps=page.steps,
        mobile_speed=page.speed,
    )
    # A page nobody calls worse has nothing at stake, whatever its orders did on a thin sample.
    money = None if verdict == "no_drop" else _money(page.orders_lost, average)
    return {
        "verdict": verdict,
        "votes": {name: _witness(s, votes[name]) for name, s in seen.items()},
        "money_cents": money,
        "cause": dp.likely_cause(verdict, evidence),
        "speed": page.speed,
    }


def _money(orders_lost: int | None, average: AverageOrder | None) -> int | None:
    if average is None:
        return None
    return dp.money_at_stake(orders_lost, average.revenue_cents, average.orders)


def _counted(pair: tuple[Counts | None, Counts | None]) -> tuple[Counts, Counts | None]:
    """A page missing from Shopify's rows had no visits; a usual Shopify lacked stays None."""
    now, usual = pair
    return (now or NO_COUNTS, usual)


def _drop_on(shopify: dict[str, tuple[Counts | None, Counts | None]]) -> frozenset[str]:
    """The devices on which Shopify's orders of visits are worse than usual."""
    worse = {
        device
        for device in DEVICES
        if dp.vote(dp.shopify_seen(*_counted(shopify[device]))) == dp.WORSE
    }
    return frozenset(worse)


def _clicks_worse_on(
    by_device: dict[str, list[dict[str, Any]]], now: Days, usual: Days
) -> frozenset[str] | None:
    """The devices on which Clarity's rage clicks or dead clicks are worse than usual; None when
    Clarity has no rows of the page by device."""
    if not any(by_device.get(device) for device in DEVICES):
        return None
    worse = set()
    for device in DEVICES:
        votes = dp.measure_votes(dp.clarity_seen(by_device.get(device, []), now, usual))
        if dp.WORSE in (votes["rage_clicks"], votes["dead_clicks"]):
            worse.add(device)
    return frozenset(worse)


def _scroll(rows: list[dict[str, Any]], now: Days, usual: Days) -> tuple[float, float] | None:
    """Clarity's average scroll depth now and usually; None when either has no figure."""
    then, before = dp.scroll_depth(dp.in_days(rows, now)), dp.scroll_depth(dp.in_days(rows, usual))
    return None if then is None or before is None else (then, before)


def _one_source_share(page: PageInputs) -> float | None:
    """The biggest single ad's landing-page views out of the page's visits (all devices only)."""
    visits = (page.shopify[ALL][0] or NO_COUNTS)["visits"]
    if page.top_ad_visits is None or not visits:
        return None
    return page.top_ad_visits / visits


def _clarity_by_device(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Clarity's stored rows by our device names; 'all' is the row not split by device."""
    out: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        name = str(r.get("device") or "").strip().lower()
        device = ALL if name == ALL else CLARITY_DEVICE.get(name)
        if device:
            out.setdefault(device, []).append(r)
    return out


def _witness(seen: dp.Seen | None, vote: str) -> dict[str, Any]:
    """One witness for the card: its vote, the days of its own figures in the usual window, the days
    it needs there to vote and each measure's share now and usually (in %) with its own vote;
    `votes` is false for a clue. A witness that could not be read has no figures."""
    if seen is None:
        return {"vote": vote, "days": 0, "need": dp.MIN_HISTORY_DAYS, "measures": []}
    votes = dp.measure_votes(seen)
    measures = []
    for key, now in seen.now.items():
        before = seen.usual.get(key)
        measures.append(
            {
                "key": key,
                "now": rate(now.went, now.of, 1),
                "usual": rate(before.went, before.of, 1) if before else None,
                "vote": votes[key],
                "votes": seen.votes_on is None or key in seen.votes_on,
            }
        )
    return {"vote": vote, "days": seen.usual_days, "need": seen.need, "measures": measures}
