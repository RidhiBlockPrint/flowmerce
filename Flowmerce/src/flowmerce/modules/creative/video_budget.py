"""What reading ad videos may cost (Creative redesign step 4, part A, owner 22 Dec 2026; behind
CREATIVE_VIDEO_DETAILS; docs/plans/creative-material.md): at most $0.10 for one video and $3 a week
for both brands together, Monday to Sunday in business time.

Google Gemini is asked, not Claude, so this is outside the shared Claude budget. The money is added
up from the videos' own rows, so every copy of Flowmerce counts together. Before a video is read its
most is set aside; the real cost replaces it, and a call that never answered stays counted.

Pure functions; a video that cannot fit is refused in words for the page (VideoError).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta
from typing import Any, Final

from ..seo.integrations import gemini_video

MODEL: Final = "gemini-3.8-flash"
VIDEO_USD: Final = 0.10
WEEKLY_USD: Final = 3.0
MOST_OUT: Final = 8_000  # tokens of the answer, Google's thinking included
QUESTION_TOKENS: Final = 2_000
# What Google reads: tokens a picture and a second of sound (measured 22 Dec 2026 on 5 minutes).
PICTURE_TOKENS, SOUND_TOKENS = 70, 35
PICTURES_A_SECOND: Final = (5, 3, 2, 1)  # as many as fit the price: a cut is seen better with more


class VideoError(ValueError):
    """Something that cannot be done with a video now, with what to do about it."""


def most_usd(seconds: float, pictures: int) -> float:
    """The most reading a video of this length can cost."""
    read = seconds * (pictures * PICTURE_TOKENS + SOUND_TOKENS) + QUESTION_TOKENS
    return float(gemini_video.cost(MODEL, read, MOST_OUT))


def pictures_for(seconds: float) -> int:
    """How many pictures a second Google looks at, within the price of one video."""
    fits = (n for n in PICTURES_A_SECOND if most_usd(seconds, n) <= VIDEO_USD)
    chosen = next(fits, None)
    if chosen is None:
        raise VideoError(
            f"This video is {seconds / 60:.1f} minutes long, too long to read for "
            f"${VIDEO_USD:.2f}. Choose a shorter cut of it."
        )
    return chosen


def week_start(now: datetime, ahead_of_utc: timedelta) -> datetime:
    """This week's Monday 0:00 in business time, in UTC."""
    local = now + ahead_of_utc
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight - timedelta(days=local.weekday()) - ahead_of_utc


def spent(rows: Iterable[Mapping[str, Any]], since: datetime) -> float:
    """What the videos' calls have cost since then, in US dollars, with what is set aside."""
    return round(
        sum(
            float(call["usd"])
            for row in rows
            for call in row.get("calls") or []
            if datetime.fromisoformat(call["at"]) >= since
        ),
        4,
    )


def refuse_over(total: float) -> None:
    """Refuse when the week, with this video already set aside in it, is over its limit."""
    if total > WEEKLY_USD + 1e-9:
        raise VideoError(
            f"This week's limit for reading videos is used (${WEEKLY_USD:.2f}). It starts again on "
            "Monday."
        )
