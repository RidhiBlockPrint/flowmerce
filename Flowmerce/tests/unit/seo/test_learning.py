"""Learning from the team (services/learning.py): signals, the weekly run, a person's decision, and the prompts."""
import pytest

from flowmerce.modules.seo.db import get, now, run
from flowmerce.modules.seo.integrations import claude
from flowmerce.modules.seo.services import ai_budget, blog_scenes, image_prompts, learning
from flowmerce.modules.seo.services.brands import brand
from flowmerce.modules.seo.util import HttpError
from tests.fixtures.seo import make_topic


@pytest.fixture
def clean(ai_env):
    for t in ("learned_lessons", "learning_runs", "topics", "review_notes", "audit_log"):
        run(f"DELETE FROM {t}")
    yield
    for t in ("learned_lessons", "learning_runs", "topics"):
        run(f"DELETE FROM {t}")


def _choices():
    for i in range(3):
        make_topic("approved", title=f"Christmas table idea {i}")
    make_topic("rejected", title="Summer picnic blanket guide")


def test_too_few_choices_spend_nothing(clean, monkeypatch):
    monkeypatch.setattr(claude, "learn_lessons", lambda *a: pytest.fail("Claude must not be called"))
    make_topic("approved", title="One topic")
    r = learning.run_now("ridhi")
    assert r["status"] == "skipped" and r["cost_usd"] == 0 and "too few" in r["message"]


def test_the_signals_show_what_the_team_chose_and_rejected(clean):
    _choices()
    sig = learning.signals("ridhi", "2000-01-01T00:00:00.000Z")
    assert len(sig["topicsChosen"]) == 3 and sig["topicsRejected"][0]["title"] == "Summer picnic blanket guide"
    assert learning.count(sig) >= 4


def test_a_run_proposes_lessons_that_reach_the_prompts_only_once_approved(clean, monkeypatch, users):
    _choices()
    seen = {}

    def fake(b, v, sig, current, waiting, rejected):
        seen["sig"] = sig
        return {"lessons": [
            {"area": "topics", "lesson": "Suggest seasonal table-setting topics, not outdoor ones.", "evidence": "3 chosen, 1 rejected", "examples": 4, "replaces": None},
            {"area": "pictures", "lesson": "Shoot tables at dusk with candlelight.", "evidence": "kept 2", "examples": 2, "replaces": None},
            {"area": "nonsense", "lesson": "ignored", "evidence": "", "examples": 2, "replaces": None},
        ]}, "m"
    monkeypatch.setattr(claude, "learn_lessons", fake)
    monkeypatch.setattr(claude, "take_usage", lambda: {})
    monkeypatch.setattr(ai_budget, "check", lambda kind: None)
    r = learning.run_now("ridhi", users["admin"], "manual")
    assert r["status"] == "done" and r["proposed"] == 2 and seen["sig"]["topicsRejected"]
    waiting = learning.lessons("ridhi", "proposed")
    assert {x["area"] for x in waiting} == {"topics", "pictures"}
    assert learning.prompt_block("ridhi", ("topics", "writing")) == ""        # not approved yet: not in any prompt

    t = next(x for x in waiting if x["area"] == "topics")
    p = next(x for x in waiting if x["area"] == "pictures")
    learning.decide(users["admin"], t["id"], "approve", "Suggest seasonal table-setting topics.")
    learning.decide(users["admin"], p["id"], "approve")
    block = learning.prompt_block("ridhi", ("topics", "writing"))
    assert "Choosing topics: Suggest seasonal table-setting topics." in block and "dusk" not in block
    assert "dusk" in learning.prompt_block("ridhi", ("pictures",))
    assert learning.prompt_block("cpc", ("topics", "writing", "pictures")) == ""   # each brand learns on its own

    # The lessons reach the real prompt builders, and never ahead of the product rule.
    system = claude._brand_system(brand("ridhi"), {"voice": "", "audience": "", "avoid": ""})
    assert "Suggest seasonal table-setting topics." in system[-1]["text"]
    monkeypatch.setattr(image_prompts, "_style_text", lambda b: "")
    a = {"brand_id": "ridhi", "title": "T", "meta_description": ""}
    prompt = blog_scenes.prompt_for(a, {"after_heading": "", "description": "A table."}, [])
    assert prompt.index("dusk") < prompt.index("STRICT")


def test_a_replacing_lesson_retires_the_old_one_and_decisions_are_checked(clean, users):
    old = learning.add(users["admin"], "ridhi", "writing", "Keep drafts under 900 words.")
    new_id = run("""INSERT INTO learned_lessons (brand_id, area, lesson, status, replaces_id, created_at, updated_at)
                    VALUES ('ridhi','writing','Keep drafts between 600 and 800 words.','proposed',?,?,?)""", old["id"], now(), now()).last_id
    learning.decide(users["admin"], new_id, "approve")
    assert get("SELECT status FROM learned_lessons WHERE id = ?", old["id"])["status"] == "retired"
    with pytest.raises(HttpError, match="cannot be approved"):
        learning.decide(users["admin"], new_id, "approve")
    learning.decide(users["admin"], new_id, "retire")
    learning.decide(users["admin"], new_id, "restore")
    assert get("SELECT status FROM learned_lessons WHERE id = ?", new_id)["status"] == "proposed"


def test_the_weekly_run_is_due_once_a_week(clean):
    assert learning.is_due("ridhi")
    learning.run_now("ridhi")                    # skipped: nothing to learn from
    assert not learning.is_due("ridhi")
    run("UPDATE learning_runs SET started_at = ?", "2000-01-01T00:00:00.000Z")
    assert learning.is_due("ridhi")
