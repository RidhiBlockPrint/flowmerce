"""Learning from the team (services/learning.py): signals, the weekly run, a person's decision, and the prompts."""
import pytest

from flowmerce.modules.seo.db import get, now, run
from flowmerce.modules.seo.integrations import claude
from flowmerce.modules.seo.services import ai_budget, answer_checks, articles, autopilot, blog_scenes, image_prompts, learning
from flowmerce.modules.seo.services.brands import brand
from flowmerce.modules.seo.util import HttpError
from tests.fixtures.seo import make_topic


@pytest.fixture
def clean(ai_env):
    for t in ("learned_lessons", "learning_runs", "article_scenes", "autopilot_runs", "ai_jobs", "review_notes", "articles", "topics", "audit_log"):
        run(f"DELETE FROM {t}")
    yield
    for t in ("learned_lessons", "learning_runs", "article_scenes", "autopilot_runs", "ai_jobs", "articles", "topics"):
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


# ---------------------------------------------------------------- only what people did (owner, 22 Dec 2026)

LONG_AGO = "2000-01-01T00:00:00.000Z"


def _claude_draft(approved_by=None, body="<p>Opening.</p><p>Shipping policy.</p>") -> int:
    a = articles.create_article(None, "ridhi", {"title": "Winter table", "body_html": body}, "claude", "draft")
    run("UPDATE article_revisions SET note = 'First draft by an AI job (x)' WHERE article_id = ?", a["id"])
    run("UPDATE articles SET status = 'approved', approved_by = ? WHERE id = ?", approved_by, a["id"])
    return a["id"]


def _approved(aid, user_id):
    run("UPDATE articles SET status = 'approved', approved_by = ? WHERE id = ?", user_id, aid)


def _edits():
    return learning.signals("ridhi", LONG_AGO)["draftEdits"]


def test_a_topic_flowmerce_approved_by_itself_is_not_the_teams_choice(clean):
    make_topic("approved", title="Chosen by a person")
    auto = make_topic("proposed", title="Approved by the clock")
    autopilot.approve_topic(get("SELECT * FROM topics WHERE id = ?", auto), "nobody answered in time")
    chosen = [t["title"] for t in learning.signals("ridhi", LONG_AGO)["topicsChosen"]]
    assert chosen == ["Chosen by a person"]


def test_a_topic_a_person_approved_after_flowmerce_did_counts(clean, users):
    from flowmerce.modules.seo.audit import audit
    t = make_topic("proposed", title="Picked again")
    autopilot.approve_topic(get("SELECT * FROM topics WHERE id = ?", t), "deadline")
    audit(users["admin"], "topic.approve", "topic", t, "ridhi", "Picked again")
    assert [x["title"] for x in learning.signals("ridhi", LONG_AGO)["topicsChosen"]] == ["Picked again"]


@pytest.mark.parametrize("action,shown", [("topic.decision", "topicsChosen"), ("topic.reject", "topicsRejected")])
def test_a_persons_later_word_on_an_automatic_topic_counts(clean, users, action, shown):
    """Put on the calendar, or rejected, by a person after Flowmerce had approved it."""
    from flowmerce.modules.seo.audit import audit
    t = make_topic("proposed", title="Second thoughts")
    autopilot.approve_topic(get("SELECT * FROM topics WHERE id = ?", t), "deadline")
    if action == "topic.reject":
        run("UPDATE topics SET status = 'rejected' WHERE id = ?", t)
    audit(users["admin"], action, "topic", t, "ridhi", "Second thoughts")
    assert [x["title"] for x in learning.signals("ridhi", LONG_AGO)[shown]] == ["Second thoughts"]


def _idea(title: str, days_old: float) -> int:
    t = make_topic("proposed", title=title)
    run("UPDATE topics SET source = 'claude', created_at = ? WHERE id = ?", learning._ago(days_old), t)
    return t


def test_ideas_are_passed_over_in_the_week_they_turn_two_weeks_old(clean):
    for title, days in (("Too new", 13), ("Just ripe", 15), ("Seen last week", 22)):
        _idea(title, days)
    assert [t["title"] for t in learning.signals("ridhi", learning._ago(7))["topicsPassedOver"]] == ["Just ripe"]


def test_ideas_flowmerce_left_itself_are_not_passed_over_by_the_team(clean):
    asked, own = _idea("Shown to the team", 15), _idea("Left by Flowmerce", 15)
    for jid, tid in (("learn-asked", asked), ("learn-own", own)):
        run("""INSERT INTO ai_jobs (id, brand_id, stage, task_type, provider, status, result_json, created_at, updated_at)
               VALUES (?, 'ridhi', 'topic_research', 'topic_research', 'anthropic_api', 'succeeded', ?, ?, ?)""",
            jid, learning.json.dumps({"topicIds": [tid]}), now(), now())
    run("INSERT INTO autopilot_runs (brand_id, step, research_job_id, created_at, updated_at) VALUES ('ridhi', 'done', 'learn-own', ?, ?)", now(), now())
    assert [t["title"] for t in learning.signals("ridhi", learning._ago(7))["topicsPassedOver"]] == ["Shown to the team"]


def test_the_automatic_quality_check_is_not_a_request_from_the_team(clean, users):
    auto = answer_checks.revision_request({"failures": [{"id": "lists", "label": "Lists", "fix": "Add a table."}]})
    for i, (who, text) in enumerate([(None, auto), (users["admin"]["id"], "Make the title shorter")]):
        run("""INSERT INTO ai_jobs (id, brand_id, stage, task_type, input_json, provider, created_by, created_at, updated_at)
               VALUES (?, 'ridhi', 'content_generation', 'content_revision', ?, 'anthropic_api', ?, ?, ?)""",
            f"learn-{i}", learning.json.dumps({"instructions": text}), who, now(), now())
    assert learning.signals("ridhi", LONG_AGO)["revisionRequests"] == ["Make the title shorter"]


def test_what_claude_changed_in_its_own_draft_is_not_a_team_edit(clean):
    aid = _claude_draft()
    articles.save_article(None, aid, {"body_html": "<p>Opening.</p><p>A table Claude added.</p>"}, "Revised by Claude")
    _approved(aid, None)
    assert _edits() == []


def test_only_the_persons_part_of_a_draft_changed_by_both_is_learned(clean, users):
    aid = _claude_draft()
    articles.save_article(None, aid, {"body_html": "<p>Opening.</p><p>Shipping policy.</p><p>Added by Claude.</p>"}, "Revised by Claude")
    articles.save_article(users["admin"], aid, {"title": "Short title", "body_html": "<p>Opening.</p><p>Added by Claude.</p><p>Added by a person.</p>"})
    _approved(aid, users["admin"]["id"])
    [e] = _edits()
    assert e["paragraphsAdded"] == ["Added by a person."] and e["paragraphsRemoved"] == ["Shipping policy."]
    assert (e["titleBefore"], e["titleAfter"], e["fieldsChanged"]) == ("Winter table", "Short title", ["title"])


def test_a_change_a_person_took_back_is_no_change(clean, users):
    aid = _claude_draft()
    articles.save_article(users["admin"], aid, {"title": "Tried", "body_html": "<p>Opening.</p>"})
    articles.save_article(users["admin"], aid, {"title": "Winter table", "body_html": "<p>Opening.</p><p>Shipping policy.</p>"})
    _approved(aid, users["admin"]["id"])
    [e] = _edits()
    assert "nothing" in e["changed"]


def test_putting_a_made_picture_in_is_not_an_edit_of_the_text(clean, users):
    aid = _claude_draft()
    articles.save_article(users["admin"], aid, {"body_html": "<p>Opening.</p><p>Shipping policy.</p><figure><img src='x'><figcaption>A laid table</figcaption></figure>"},
                          "1 lifestyle picture made by AI (model)")
    _approved(aid, users["admin"]["id"])
    assert "nothing" in _edits()[0]["changed"]


def test_an_untouched_draft_counts_only_when_a_person_approved_it(clean, users):
    aid = _claude_draft()
    assert _edits() == []
    _approved(aid, users["admin"]["id"])
    assert "nothing" in _edits()[0]["changed"]


def test_pictures_are_kept_only_when_a_person_approved_the_blog(clean, users):
    aid = _claude_draft(body='<p>Opening.</p><img src="https://x/1.jpg">')
    run("""INSERT INTO article_scenes (article_id, brand_id, description, status, image_url, created_at, updated_at)
           VALUES (?, 'ridhi', 'A laid table', 'ready', 'https://x/1.jpg', ?, ?)""", aid, now(), now())
    assert learning.signals("ridhi", LONG_AGO)["picturesKept"] == []
    _approved(aid, users["admin"]["id"])
    assert learning.signals("ridhi", LONG_AGO)["picturesKept"] == ["A laid table"]


# ---------------------------------------------------------------- a run that was cut off

def _running_since(hours: float) -> None:
    run("INSERT INTO learning_runs (brand_id, status, since, started_at) VALUES ('ridhi', 'running', ?, ?)", LONG_AGO, learning._ago(hours / 24))


def test_a_run_cut_off_by_a_restart_is_tried_again(clean):
    _running_since(2)
    assert learning.is_due("ridhi")
    learning.run_now("ridhi")
    assert [r["status"] for r in learning.all_rows("SELECT status FROM learning_runs ORDER BY id")] == ["failed", "skipped"]
    assert not learning.is_due("ridhi")


def test_a_run_that_is_still_going_is_left_alone(clean):
    _running_since(0.5)
    assert not learning.is_due("ridhi")
    with pytest.raises(HttpError, match="already learning"):
        learning.run_now("ridhi")


def test_the_choices_of_quiet_weeks_add_up(clean, monkeypatch):
    monkeypatch.setattr(claude, "learn_lessons", lambda *a: ({"lessons": []}, "m"))
    monkeypatch.setattr(claude, "take_usage", lambda: {})
    monkeypatch.setattr(ai_budget, "check", lambda kind: None)
    for i in range(2):
        make_topic("approved", title=f"Week one, topic {i}")
    run("UPDATE topics SET updated_at = ?", learning._ago(8))
    assert learning.run_now("ridhi")["status"] == "skipped"
    run("UPDATE learning_runs SET started_at = ?", learning._ago(7))
    make_topic("approved", title="Week two")
    r = learning.run_now("ridhi")
    assert r["status"] == "done" and "Read 3 choices" in r["message"]


@pytest.mark.parametrize("broken", ["answer", "saving"])
def test_an_unexpected_error_waits_like_any_failure_and_its_cost_is_kept(clean, monkeypatch, broken):
    _choices()

    def fake(*a):
        if broken == "answer":
            raise RuntimeError("odd")
        return {"lessons": [{"area": "writing", "lesson": "Keep titles short.", "examples": "many"}]}, "m"
    monkeypatch.setattr(claude, "learn_lessons", fake)
    monkeypatch.setattr(claude, "take_usage", lambda: {})
    monkeypatch.setattr(ai_budget, "record", lambda *a: 0.4)
    monkeypatch.setattr(ai_budget, "check", lambda kind: None)
    r = learning.run_now("ridhi")
    assert r["status"] == "failed" and r["cost_usd"] == 0.4 and "restart" not in r["message"]
    assert not learning.is_due("ridhi")
    run("UPDATE learning_runs SET started_at = ?", learning._ago((learning.RETRY_HOURS + 1) / 24))
    assert learning.is_due("ridhi")


# ---------------------------------------------------------------- the blogs keep their character

@pytest.mark.parametrize("area,lesson,fixed", [
    ("writing", "Start the craft line with 'At Ridhi Block Print, our pieces are printed by hand'.", True),
    ("writing", "Introduce it with “Here is the whole plan at a glance:”.", True),
    ("writing", 'Head each idea as a question ("1. Which green should lead?").', True),
    ("writing", "Keep the title short. Don't use the reader's time on what the brand's documents say already, that's enough.", False),
    ("writing", "Don't open with the readers' problem.", False),
    ("writing", "Never open with stock lines such as 'In this article we will explore'.", False),
    ("writing", 'Cut filler like "when it comes to table linen".', False),
    ("writing", "Don't say 'when it comes to linen'; say 'here is the whole plan'.", True),
    ("writing", "Drop the long introduction and open with 'Here is the whole plan at a glance'.", True),
    ("writing", "Instead of a history lesson, start with 'Here is the whole plan at a glance'.", True),
    ("writing", "Cut the shipping paragraph, and end every blog with 'Printed by hand, made for your table'.", True),
    ("writing", "Open with 'Here is the whole plan' or 'This is the whole plan'.", True),
    ("writing", "Never open with 'In this article we will' or 'When it comes to table linen'.", False),
    ("writing", "Avoid long titles. Open with 'here is the whole plan'.", True),
    ("writing", 'Name "Cotton Print Club" in full.', False),
    ("topics", 'Suggest ideas like "Winter Table Ideas Beyond Christmas".', False),
])
def test_set_wording_is_noticed(area, lesson, fixed):
    assert learning.sets_wording(area, lesson) is fixed


def test_lessons_that_would_make_every_blog_alike_are_not_proposed(clean, monkeypatch):
    _choices()
    ok = {"area": "writing", "evidence": "", "examples": 2, "same_in_every_blog": False, "replaces": None}
    monkeypatch.setattr(claude, "learn_lessons", lambda *a: ({"lessons": [
        {**ok, "lesson": "Keep titles short."},
        {**ok, "lesson": "Always end with a table.", "same_in_every_blog": True},
        {**ok, "lesson": "Open with 'Here is the plan at a glance'."},
        {**ok, "lesson": "Seen only once.", "examples": 1},
    ]}, "m"))
    monkeypatch.setattr(claude, "take_usage", lambda: {})
    monkeypatch.setattr(ai_budget, "check", lambda kind: None)
    assert learning.run_now("ridhi")["proposed"] == 1
    [x] = learning.lessons("ridhi")
    assert x["lesson"] == "Keep titles short." and learning.overview(["ridhi"])["brands"][0]["lessons"][0]["caution"] == ""


def test_the_brand_voice_wins_over_every_lesson(clean, users):
    learning.add(users["admin"], "ridhi", "writing", "Keep titles short.")
    block = learning.prompt_block("ridhi", ("writing",))
    assert "voice and standing instructions always win over a lesson" in block and "not as a template" in block


def test_a_lesson_from_before_the_fix_is_marked_and_a_persons_own_is_not(clean, users):
    rid = run("INSERT INTO learning_runs (brand_id, status, since, signals_json, started_at) VALUES ('ridhi','done',?,'{}',?)", LONG_AGO, now()).last_id
    for status in ("proposed", "approved"):
        run("""INSERT INTO learned_lessons (brand_id, area, lesson, status, run_id, created_at, updated_at)
               VALUES ('ridhi','writing',?,?,?,?,?)""", f"Old {status}", status, rid, now(), now())
    learning.add(users["admin"], "ridhi", "writing", "My own lesson.")
    cautions = {x["lesson"]: x["caution"] for x in learning.overview(["ridhi"])["brands"][0]["lessons"]}
    assert "automatic changes" in cautions["Old proposed"] and "automatic changes" in cautions["Old approved"]
    assert cautions["My own lesson."] == ""
