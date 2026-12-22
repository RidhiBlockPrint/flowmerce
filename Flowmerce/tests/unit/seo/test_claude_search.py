"""The web search call (seo/integrations/claude_search.py): what is sent, a turn that pauses and goes on, which links
count as found, and that every token and search is counted, also when a later part fails. No network."""

from types import SimpleNamespace

import httpx
import pytest

from flowmerce.modules.seo.integrations import claude, claude_search
from flowmerce.modules.seo.services import ai_budget

PAGE = "https://example.com/small-suppers"


class Answer:
    """One message as the SDK gives it: content for sending back, model_dump for reading."""

    def __init__(self, content, stop="end_turn", searches=1, container=None):
        self.content = content
        self.told = {
            "id": "msg_1", "model": "claude-opus-5-5", "stop_reason": stop, "content": content, "container": container,
            "usage": {"input_tokens": 1000, "output_tokens": 100, "cache_creation_input_tokens": None, "cache_read_input_tokens": 0,
                      "server_tool_use": {"web_search_requests": searches}},
        }

    def model_dump(self, mode):
        assert mode == "json"
        return self.told


def words(text, *links):
    return {"type": "text", "text": text, "citations": [{"type": "web_search_result_location", "url": u, "title": "t"} for u in links] or None}


def results(*links):
    return {"type": "web_search_tool_result", "content": [{"type": "web_search_result", "url": u, "title": "Small suppers"} for u in links]}


@pytest.fixture
def ask(monkeypatch):
    """Script Claude's messages; returns the requests it was sent."""
    def install(*script):
        left, sent = list(script), []

        class Stream:
            def __init__(self, outcome):
                self.outcome = outcome

            def __enter__(self):
                if isinstance(self.outcome, Exception):
                    raise self.outcome
                return self

            def __exit__(self, *a):
                return False

            def get_final_message(self):
                return self.outcome

        def stream(**params):
            sent.append({**params, "messages": list(params["messages"]), "extra_body": dict(params["extra_body"])})
            return Stream(left.pop(0))

        monkeypatch.setattr(claude, "_get_client", lambda: SimpleNamespace(messages=SimpleNamespace(stream=stream)))
        return sent
    claude.take_usage()
    return install


def test_the_search_is_limited_and_made_as_from_the_united_states(ask):
    sent = ask(Answer([results(PAGE), words("Smaller suppers.", PAGE)]))
    answer = claude_search.search_us("What is current?", 6)
    tool = sent[0]["tools"][0]
    assert tool["max_uses"] == 6 and tool["user_location"]["country"] == "US"
    assert answer.text == "Smaller suppers." and answer.cited == [PAGE] and answer.returned == {PAGE: "Small suppers"}


def test_a_paused_search_goes_on_where_it_was_and_both_parts_are_counted(ask):
    first = Answer([results(PAGE)], stop="pause_turn", searches=4, container={"id": "box_1"})
    sent = ask(first, Answer([words("Done.")], searches=2))
    answer = claude_search.search_us("What is current?", 6)
    assert sent[1]["messages"][1] == {"role": "assistant", "content": first.content}
    assert sent[1]["extra_body"]["container"] == "box_1"
    assert answer.returned == {PAGE: "Small suppers"}                      # from the part before the pause
    usage = claude.take_usage()
    assert usage["webSearches"] == 6 and usage["inputTokens"] == 2000


def test_a_search_that_never_ends_is_stopped_and_still_counted(ask):
    paused = [Answer([], stop="pause_turn") for _ in range(9)]
    sent = ask(*paused)
    with pytest.raises(claude.ClaudeError) as e:
        claude_search.search_us("What is current?", 6)
    assert e.value.kind == "truncated" and len(sent) == 1 + claude_search.MAX_CONTINUATIONS
    assert claude.take_usage()["webSearches"] == len(sent)


def test_what_ran_before_a_failure_is_still_counted(ask):
    import anthropic
    refused = anthropic.BadRequestError("no", response=httpx.Response(400, request=httpx.Request("POST", "https://api.invalid")), body=None)
    ask(Answer([], stop="pause_turn", searches=3), refused)
    with pytest.raises(claude.ClaudeError):
        claude_search.search_us("What is current?", 6)
    assert claude.take_usage()["webSearches"] == 3


def test_a_search_that_failed_inside_a_good_answer_finds_nothing(ask):
    ask(Answer([{"type": "web_search_tool_result", "content": {"type": "web_search_tool_result_error", "error_code": "unavailable"}}, words("Nothing.")]))
    assert claude_search.search_us("What is current?", 6).returned == {}


def test_a_refusal_is_loud(ask):
    ask(Answer([], stop="refusal"))
    with pytest.raises(claude.ClaudeError) as e:
        claude_search.search_us("What is current?", 6)
    assert e.value.kind == "refusal"


def test_each_search_costs_a_cent_on_top_of_the_words():
    usage = {"model": "claude-opus-5-5", "inputTokens": 1_000_000, "outputTokens": 0}
    assert ai_budget.cost_usd({**usage, "webSearches": 12}) == pytest.approx(ai_budget.cost_usd(usage) + 0.12)
