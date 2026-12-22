"""Judge.me, the reviews app of both stores: reading the reviews (Creative redesign step 4, part C,
owner 22 Dec 2026). READ-ONLY: the key could also write, so this file has one call and it is a GET.

RIDHI_JUDGEME_TOKEN and CPC_JUDGEME_TOKEN are the stores' private API tokens (Judge.me > Settings >
Integrations), kept on the server only. Judge.me takes the key only in the address of a request, so
the web library's log line of these requests is dropped (`_without_key`).

Judge.me documents how to ask but not what a review looks like (looked up 22 Dec 2026), so callers
must cope with fields that are missing.

Errors: every failure is a JudgeMeError in plain words, never with the key or the address. A call
that failed for a moment (busy, server error, no connection) is tried 3 times with growing waits.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Any, Final

import httpx

ADDRESS: Final = "https://api.judge.me/api/v1/reviews"
PER_PAGE: Final = 100  # the most Judge.me gives
TIMEOUT_SECONDS: Final = 15.0
WAITS: Final = (1.0, 3.0)  # between the tries


class JudgeMeError(RuntimeError):
    """Judge.me could not be read; the message says why and what to do."""


def _without_key(record: logging.LogRecord) -> bool:
    return "judge.me" not in record.getMessage()


logging.getLogger("httpx").addFilter(_without_key)


def _token(brand: str) -> str:
    return (os.environ.get(f"{brand.upper()}_JUDGEME_TOKEN") or "").strip()


def configured(brand: str) -> bool:
    return bool(_token(brand))


def reviews(brand: str, shop_domain: str, page: int) -> list[dict[str, Any]]:
    """One page of a store's reviews (at most 100), as Judge.me gives them; pages start at 1."""
    if not configured(brand):
        raise JudgeMeError(
            f"Judge.me is not connected: add {brand.upper()}_JUDGEME_TOKEN to the server's .env."
        )
    params = {
        "api_token": _token(brand),
        "shop_domain": shop_domain,
        "per_page": str(PER_PAGE),
        "page": str(page),
    }
    answer = _asked(params)
    try:
        found = answer.json()["reviews"]
    except ValueError, KeyError, TypeError:
        found = None
    if not isinstance(found, list):
        raise JudgeMeError("Judge.me's answer had no list of reviews.")
    return [r for r in found if isinstance(r, dict)]


def _asked(params: dict[str, str]) -> httpx.Response:
    for wait in (*WAITS, None):
        problem = ""
        try:
            r = httpx.get(ADDRESS, params=params, timeout=TIMEOUT_SECONDS)
        except httpx.HTTPError as e:
            problem = f"Judge.me could not be reached ({type(e).__name__})."
        else:
            if r.status_code == 200:
                return r
            if r.status_code in (401, 403):
                raise JudgeMeError(
                    "Judge.me refused the key: check the store's JUDGEME_TOKEN in .env, and that "
                    "its Judge.me plan allows the API."
                )
            problem = f"Judge.me answered with an error ({r.status_code})."
            if r.status_code != 429 and r.status_code < 500:
                raise JudgeMeError(problem)
        if wait is None:
            break
        time.sleep(wait)
    raise JudgeMeError(f"{problem} Try again in a few minutes.")
