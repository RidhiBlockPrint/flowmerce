"""Fresh ideas: what Flowmerce already knows that our own ads have not tested (owner, 31 Dec 2026;
part 3 A of docs/plans/creative-next-ads.md; behind CREATIVE_FRESH_IDEAS, off).

The AI pack and the weekly plan may rest at most prompts.MAX_FRESH ideas on a source from here:
* an occasion of the blog calendar, from 35 to 21 days before it: the brief starts 35 days before
  and the ad is live 21 days before (owner, 29 Dec 2026), Christmas and Black Friday too;
* a product that sells most, by units: no money, customer or order number is read;
* the season now or coming, but for the holiday season: its occasions have the dates above;
* while CREATIVE_TREND_STUDY is on too, the findings of the month's study of outside trends, each
  with its link and quote (trend_study.py);
* and the products an idea may show, the best-sellers and next month's season first.
Each source has a number ("S1"). An idea that names a number it was not given is dropped
(generate.clean_pack, agent_facts.clean_plan). Competitor ads wait until enough are logged.

Days before an occasion are counted on the team's business day (India), as on the blog calendar and
in the weekly plan; units sold are counted on the store's own days.

Errors: nothing here stops a pack or a plan. A source that cannot be read is logged, left out and
named in `left_out`, which the page shows. Read only, and only when a pack or a plan is written.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, Final
from zoneinfo import ZoneInfo

from ..seo.services import ai_budget, calendar_plan
from . import agent_facts, products, trend_study
from .config import store_for, trend_study_on
from .patterns import season_for

log = logging.getLogger(__name__)

BRIEF_DAYS: Final = 35  # before the occasion: the brief starts
LIVE_DAYS: Final = 21  # before the occasion: the ad is live
SALES_DAYS: Final = 28
SOLD_READ: Final = 50  # the most the database's best-seller count answers
SELLERS: Final = 5
MAX_PRODUCTS: Final = 40
SEASON_IN_DAYS: Final = 28  # an ad asked for now runs about then
OCCASION_SEASON: Final = "holiday"

Row = Mapping[str, Any]
Fact = dict[str, Any]


@dataclass(frozen=True)
class Given:
    """What Claude is given for fresh ideas."""

    sources: list[Fact] = field(default_factory=list)  # [{id, kind, text}], a finding with its link
    products: list[Row] = field(default_factory=list)
    catalogue: int = 0  # how many products the store has with their category and print known
    left_out: list[str] = field(default_factory=list)

    def kept(self) -> dict[str, Any]:
        """What a pack keeps, for "What Claude was given" on the page."""
        return {
            "sources": self.sources,
            "products": len(self.products),
            "catalogue": self.catalogue,
            "leftOut": self.left_out,
        }


def for_pack(brand: str, patterns: Row | None) -> Given:
    """Everything the AI pack is given; it reads the seasons and the products itself."""
    from . import service

    left_out: list[str] = []
    calendar = _quietly(brand, "season calendar", lambda: service.rules(brand)["seasons"], left_out)
    listing = _quietly(brand, "product list", lambda: tagged_products(brand), left_out)
    return gather(brand, datetime.now(UTC), calendar or [], listing or [], patterns, left_out)


def tagged_products(brand: str) -> list[dict[str, Any]]:
    """The store's products whose category, print and colour are known."""
    return [p for p in products.listing(brand) if p.get("source")]


def gather(
    brand: str,
    now: datetime,
    calendar: list[dict[str, str]],
    listing: list[dict[str, Any]],
    patterns: Row | None,
    left_out: Iterable[str] = (),
) -> Given:
    """The numbered sources and the products, from what could be read."""
    missing = list(left_out)
    today = (now.astimezone(UTC) + ai_budget.UTC_OFFSET).date()
    events = _quietly(brand, "list of occasions", lambda: _events(brand, today), missing) or []
    sold = _quietly(brand, "best-seller count", lambda: _sold(brand, now), missing)
    now_sold, before = sold or ([], [])
    sellers = best_sellers(now_sold, before, listing)
    said: list[Fact] = [{"kind": "occasion", "text": text} for text in occasions(events, today)]
    said += [{"kind": "best_seller", "text": seller_text(s, patterns)} for s in sellers]
    usual = [s for s in calendar if s["season"] != OCCASION_SEASON]
    seasons = agent_facts.season_facts(usual, listing, today)
    said += [{"kind": "season", "text": text} for text in seasons]
    if trend_study_on():
        said += _findings(brand, today, missing)
    season = season_for((today + timedelta(days=SEASON_IN_DAYS)).isoformat(), calendar)
    return Given(
        [{"id": f"S{n}", **source} for n, source in enumerate(said, 1)],
        products_first(listing, [str(s["handle"]) for s in sellers], season)[:MAX_PRODUCTS],
        len(listing),
        missing,
    )


# ------------------------------------------------------------------------------- the rules (pure)
def occasions(events: Iterable[Row], today: date) -> list[str]:
    """The occasions whose ad can be briefed now and still be live in time."""
    out = []
    for e in events:
        day = date.fromisoformat(str(e["date"]))
        days = (day - today).days
        if not LIVE_DAYS <= days <= BRIEF_DAYS:
            continue
        live = day - timedelta(days=LIVE_DAYS)
        note = f" Good for: {_one_line(e.get('note'))}." if e.get("note") else ""
        out.append(
            f"{_one_line(e['name'])} is on {day:%d %b %Y}: "
            f"the ad is live by {live:%d %b %Y}.{note}"
        )
    return out


def best_sellers(
    now_sold: Iterable[Row], before: Iterable[Row], listing: Iterable[Row]
) -> list[Fact]:
    """The most sold products that are in the store's product list, with the units before them."""
    known = {str(p["handle"]): p for p in listing}
    earlier = {str(r.get("handle")): int(r.get("units") or 0) for r in before}
    return [
        {
            "handle": str(r["handle"]),
            "title": known[str(r["handle"])].get("title") or r.get("title"),
            "units": int(r["units"]),
            "before": earlier.get(str(r["handle"])),
        }
        for r in now_sold
        if str(r.get("handle")) in known and int(r.get("units") or 0) > 0
    ][:SELLERS]


def seller_text(seller: Row, patterns: Row | None) -> str:
    """One best-seller, and whether any ad of the period is tagged with it. Most ads have no product
    tagged, so this never says that a product has no ad."""
    before = seller["before"]
    earlier = f", {before} in the {SALES_DAYS} days before" if before is not None else ""
    text = (
        f"Among the most bought now: {_one_line(seller['title'])}, {seller['units']} units in the "
        f"last {SALES_DAYS} days{earlier}."
    )
    if not patterns:
        return text
    tags = [(a.get("tags") or {}).get("product_handle") for a in patterns.get("ads") or []]
    ads = tags.count(seller["handle"])
    period = f"shown from {_day(patterns['from'])} to {_day(patterns['to'])}"
    if not ads:
        return f"{text} No ad {period} is tagged with it."
    if ads == 1:
        return f"{text} 1 ad {period} is tagged with it."
    return f"{text} {ads} ads {period} are tagged with it."


def products_first(
    listing: list[dict[str, Any]], sellers: list[str], season: str | None
) -> list[Row]:
    """The products with the best-sellers first, then those for the season given."""
    rank = {handle: n for n, handle in enumerate(sellers)}
    return sorted(
        listing,
        key=lambda p: (rank.get(str(p.get("handle")), len(rank)), p.get("season_fit") != season),
    )


# ------------------------------------------------------------------------------------- the reads
def _events(brand: str, today: date) -> list[dict[str, Any]]:
    first, last = today + timedelta(days=LIVE_DAYS), today + timedelta(days=BRIEF_DAYS)
    return calendar_plan.events_between(brand, first.isoformat(), last.isoformat())


def _findings(brand: str, today: date, left_out: list[str]) -> list[Fact]:
    """This month's findings on outside trends; what is missing of the study is said."""
    told = _quietly(brand, "study of outside trends", lambda: trend_study.told(today), left_out)
    found, note = told or ([], None)
    if note:
        left_out.append(note)
    return list(found)


def _sold(brand: str, now: datetime) -> tuple[list[Row], list[Row]]:
    """Units sold per product in the last 28 whole days of the store, and in the 28 before."""
    c = products.client()
    params = [("select", "id,timezone"), ("code", f"eq.{store_for(brand)}")]
    store = c.select("store", params, limit=1).rows[0]
    last = now.astimezone(ZoneInfo(store["timezone"])).date() - timedelta(days=1)

    def units(end: date) -> list[Row]:
        # Counted by the database (new-database-sql/instagram_series_best_sellers.sql).
        args = {
            "p_store": store["id"],
            "p_first": (end - timedelta(days=SALES_DAYS - 1)).isoformat(),
            "p_last": end.isoformat(),
            "p_limit": SOLD_READ,
        }
        return list(c.rpc("ig_best_sellers", args) or [])

    return units(last), units(last - timedelta(days=SALES_DAYS))


def _quietly(brand: str, what: str, read: Callable[[], Any], left_out: list[str]) -> Any:
    """What `read` answers, or None with the source named in `left_out`."""
    try:
        return read()
    except Exception:  # noqa: BLE001 - an optional source, never a reason to fail the pack or plan
        log.warning("Creative fresh ideas for %s: %s not read", brand, what, exc_info=True)
        left_out.append(f"The {what} could not be read.")
        return None


def _day(iso: str) -> str:
    return f"{date.fromisoformat(iso):%d %b %Y}"


def _one_line(value: Any) -> str:
    return " ".join(str(value or "").split()).rstrip(".")[:160]
