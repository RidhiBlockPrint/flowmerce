"""Claude reading the live web: one question, a limited number of searches, and an answer in words
with the links it rests on (Instagram content engine, owner 22 Dec 2026;
docs/plans/instagram-content-engine.md). Answers that carry citations cannot be in a fixed form, so
a second call (claude._structured) turns the words into one.

What this costs: every search re-reads what the earlier ones found, so the price grows faster than
the number of searches (12 in one call cost $2.42 on 22 Dec 2026). Keep `searches` small and split
the questions. The search fee itself is counted by ai_budget.cost_usd (`webSearches`).

Web pages are untrusted: the call has no tool but the search, and the caller treats every word that
comes back as material to read. Errors are claude.ClaudeError, as for every other Claude call; the
usage of what already ran is kept for take_usage() even when a later part fails, so it is counted.
Refusal fallbacks are not sent with this call: the paused turn would have to be continued by the
model that began it.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from ..config import config
from . import claude

log = logging.getLogger(__name__)

TOOL_TYPE = "web_search_20260318"  # filters the results itself before Claude reads them
MAX_CONTINUATIONS = 4  # a long search turn pauses; it is sent back to go on at most this often
RESULT_TYPES = ("web_search_result", "web_search_result_location")


@dataclass(frozen=True)
class SearchAnswer:
    """The answer in words, every link the searches returned ({address: title}), and the links the
    answer cites, in order."""

    text: str
    returned: dict[str, str]
    cited: list[str]


def search_us(prompt: str, searches: int, max_tokens: int = 16000) -> SearchAnswer:
    """Ask Claude `prompt`, letting it make at most `searches` web searches as somebody in the
    United States would."""
    client = claude._get_client()
    tool = {
        "type": TOOL_TYPE,
        "name": "web_search",
        "max_uses": searches,
        "user_location": {
            "type": "approximate",
            "country": "US",
            "timezone": "America/New_York",
        },
    }
    extra: dict[str, Any] = {"output_config": {"effort": "medium"}}
    messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
    content: list[dict[str, Any]] = []
    totals: dict[str, Any] = {}
    started = time.monotonic()

    def send() -> Any:
        with client.messages.stream(
            model=config.claude_model,
            max_tokens=max_tokens,
            thinking={"type": "adaptive"},
            tools=[tool],
            messages=messages,
            extra_body=extra,
        ) as stream:
            return stream.get_final_message()

    for _ in range(1 + MAX_CONTINUATIONS):
        message, attempts = claude.with_retries(send)
        answer = message.model_dump(mode="json")
        totals = _added(totals, answer, attempts)
        claude._usage.last = {
            **totals,
            "durationMs": int((time.monotonic() - started) * 1000),
            "stopReason": answer.get("stop_reason"),
        }
        content += answer["content"]
        if answer.get("stop_reason") != "pause_turn":
            break
        messages.append({"role": "assistant", "content": message.content})
        if (answer.get("container") or {}).get("id"):
            extra["container"] = answer["container"]["id"]  # the paused work goes on where it was
    log.info("Claude search finished: %s", claude._usage.last)
    _refuse_unfinished(str(answer.get("stop_reason")))
    return SearchAnswer(_words(content), _returned(content), _cited(content))


def _added(totals: dict[str, Any], answer: dict[str, Any], attempts: int) -> dict[str, Any]:
    """The usage so far plus this part's."""
    u = answer.get("usage") or {}
    part = {
        "attempts": attempts,
        "inputTokens": u.get("input_tokens"),
        "outputTokens": u.get("output_tokens"),
        "cacheWriteTokens": u.get("cache_creation_input_tokens"),
        "cacheReadTokens": u.get("cache_read_input_tokens"),
        "webSearches": (u.get("server_tool_use") or {}).get("web_search_requests"),
    }
    summed = {k: int(totals.get(k) or 0) + int(v or 0) for k, v in part.items()}
    return {"model": answer["model"], "requestId": answer.get("id"), **summed}


def _refuse_unfinished(stop: str) -> None:
    if stop == "refusal":
        raise claude.ClaudeError("Claude declined this web search (refusal).", "refusal")
    if stop in ("max_tokens", "pause_turn", "model_context_window_exceeded"):
        raise claude.ClaudeError("Claude did not finish its web search. Try again.", "truncated")


def _words(content: list[dict[str, Any]]) -> str:
    return "".join(b.get("text") or "" for b in content if b.get("type") == "text")


def _cited(content: list[dict[str, Any]]) -> list[str]:
    links = [
        str(c["url"])
        for b in content
        if b.get("type") == "text"
        for c in b.get("citations") or []
        if c.get("url")
    ]
    return list(dict.fromkeys(links))


def _returned(content: list[dict[str, Any]]) -> dict[str, str]:
    """Every link the searches really returned: an address Claude writes that is not here was made
    up."""
    found: dict[str, str] = {}
    for item in _walk(content):
        if item.get("type") in RESULT_TYPES and item.get("url"):
            found.setdefault(str(item["url"]), str(item.get("title") or ""))
    return found


def _walk(value: Any) -> Iterator[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for inner in value.values():
            yield from _walk(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from _walk(inner)
