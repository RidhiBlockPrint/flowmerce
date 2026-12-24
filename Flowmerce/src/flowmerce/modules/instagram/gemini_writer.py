"""Google Gemini as the writer of a post's script (owner, 24 Dec 2026: "set gemini to generate the
script"; behind INSTAGRAM_GEMINI_SCRIPT), and what it may spend: $10 a week for both stores, Monday
to Sunday, India time. This is Google's bill, outside the shared Claude budget.

The week's money is added up from the scripts' own rows (`cost_usd`), so every copy of Flowmerce
counts together, with no table of its own. A row carries what its post cost in all, so a post
written again in a later week is counted in full: the sum can be too high, never too low. Two
presses in the same second may both pass, which can overshoot the limit by one script.

Error strategy: everything that stops the writing is loud (HttpError, in words for the post), before
a cent is spent where it can be known. A question that may have been charged is counted at its most.
Quiet and noted on the post: product photos that could not be read.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from typing import Any, Final

import httpx

from ..seo.integrations import gemini_text, gemini_video
from ..seo.integrations.image_gen import sniff
from ..seo.util import HttpError
from . import claude_run, written_row

log = logging.getLogger(__name__)

Row = dict[str, Any]
MODEL: Final = "gemini-3.8-flash"
MOST_OUT: Final = 16_000  # tokens of the answer, Google's thinking included
MOST_IN: Final = 40_000  # the guide, the rules and twelve small photos
MOST_USD: Final = gemini_video.cost(MODEL, MOST_IN, MOST_OUT)  # one question
TRY_USD: Final = 2 * MOST_USD  # a press: the script, and once more when a check fails
WEEKLY_USD: Final = 10.0
PHOTO_SECONDS: Final = 10.0
PHOTO_BYTES: Final = 2_000_000


# ------------------------------------------------------------------------------- may it run now?
def check_set_up(brand: str) -> None:
    """Refuse (412) when this server cannot write a script at all."""
    if not gemini_text.configured():
        raise HttpError(412, "Google Gemini is not connected on this server.", "pending_setup")
    claude_run.check_guide(brand, "script")


def check_week(rows: Iterable[Row], post_id: str, spent: float = 0.0) -> None:
    """Refuse (429) one more question when the week's limit does not hold it beside the scripts in
    `rows` (script_data.since), those being written counted at their most. `spent` is what this
    post's try has cost and is not stored yet."""
    used = spent + sum(_counted(r, post_id) for r in rows)
    if used + MOST_USD > WEEKLY_USD + 1e-9:
        raise HttpError(
            429,
            f"This week's Google limit for scripts is used (${used:.2f} of ${WEEKLY_USD:.2f}; one "
            f"more needs up to ${MOST_USD:.2f}). It starts again on Monday.",
            "daily_limit",
        )


def cut_off_usd(stored: Row | None) -> float:
    """What a try cut off by a restart may have cost: its answer never came back to say. Asked at
    the next press on the post, which would otherwise forget it."""
    return TRY_USD if stored and stored["state"] == written_row.WRITING else 0.0


def _counted(row: Row, post_id: str) -> float:
    held = TRY_USD if row["state"] == written_row.WRITING and row["post_id"] != post_id else 0.0
    return float(row["cost_usd"] or 0) + held


# ------------------------------------------------------------------------------------- asking
def ask(
    system: str,
    words: str,
    form: Row,
    products: Mapping[str, Mapping[str, str]],
    spent: list[float],
) -> tuple[Row, bool]:
    """Ask once, with each product's photo beside its code; the filled-in form, and whether every
    photo was there. What it cost is added to `spent`, also when the answer cannot be used."""
    photos, seen = _photos(products)
    question = gemini_text.Question(
        MODEL, system, [*photos, gemini_text.text(words)], form, MOST_OUT
    )
    try:
        answer, usd = gemini_text.ask(question)
    except gemini_text.GeminiTextError as e:
        spent.append(MOST_USD if e.usd is None else e.usd)
        raise HttpError(502, str(e), "gemini") from e
    spent.append(usd or MOST_USD)
    return answer, seen


def _photos(products: Mapping[str, Mapping[str, str]]) -> tuple[list[Row], bool]:
    parts = [gemini_text.text("The store's real products, each with its photo:")]
    seen = True
    for code, p in products.items():
        found = _photo(p["photo"])
        seen = seen and found is not None
        parts += [gemini_text.text(f"{code}: {p['title']}"), *([found] if found else [])]
    return parts, seen


def _photo(url: str) -> Row | None:
    """One product photo as Gemini takes it; None when it cannot be read."""
    if not url.startswith("https://"):
        return None
    try:
        r = httpx.get(url, timeout=PHOTO_SECONDS, follow_redirects=True)
    except httpx.HTTPError as e:
        log.warning("Instagram script: a product photo was not read (%s)", type(e).__name__)
        return None
    mime = sniff(r.content) if r.status_code == 200 and len(r.content) <= PHOTO_BYTES else None
    if mime is None:
        log.warning("Instagram script: a product photo was not read (HTTP %s)", r.status_code)
        return None
    return gemini_text.photo(r.content, mime)
