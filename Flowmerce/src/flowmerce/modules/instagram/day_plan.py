"""The day plan's two reads, each asked for only when a person opens it (owner, 29 Dec 2026;
docs/plans/instagram-day-plan.md; behind INSTAGRAM_DAY_PLAN): a carousel's picture prompts and a
time to post. The rules are picture_prompts.py and best_time.py; this file fetches what they need.

Nothing is stored, sent anywhere or paid for. The product photos come from the store's saved
product list; the visits from CRO's own answer, kept 5 minutes there and shared with its page.

Errors: a post or brand that cannot be read fails loudly, naming it. Visits that cannot be read
give no suggestion, say so on the screen and log why: the post keeps the time the team chose.
"""

from __future__ import annotations

import logging
from typing import Any, Final

from ..cro import service as cro_service
from ..cro.shopify import AnalyticsError
from ..seo.services.sync import products_for
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import best_time, data, engine_write, picture_prompts, service

log = logging.getLogger(__name__)

Row = dict[str, Any]
VISIT_DAYS: Final = 28
NOT_READ: Final = "The store's visits could not be read just now. Keep the time you chose."


def picture_prompts_page(post_id: str) -> Row:
    """A carousel's picture prompts, one a slide, or why it has none."""
    post = data.post(service._id(post_id, "post")) or service._missing("post", post_id)
    brand = service._brand_of(post["store_id"])
    photos = {
        str(p["handle"]): str(p["image_url"]) for p in products_for(brand) if p.get("image_url")
    }
    return picture_prompts.build(post, engine_write.store_name(brand), photos)


def best_time_page(brand: str, day: str) -> Row:
    """The time to post on `day` (the post's date in its store's zone), from the last 28 days."""
    store = service._one_store(brand)
    weekday = service._day(day, "post date").weekday()
    heat = _visits(str(brand))
    if heat is None:
        return {"available": False, "why": NOT_READ}
    found = best_time.suggest(heat["cells"], weekday, str(heat.get("source") or ""))
    return {**found, "timezone": store["timezone"], "days": VISIT_DAYS}


def _visits(brand: str) -> Row | None:
    """CRO's visits by weekday and hour, or None (logged) when they cannot be read."""
    try:
        return cro_service.buy_heatmap(brand, VISIT_DAYS)
    except (AnalyticsError, SupabaseError, HttpError, cro_service.InputError) as e:
        log.warning("Instagram best time: %s visits not read (%s)", brand, e)
        return None
