"""A post's final pack (modules/instagram/pack.py, pack_service.py, pack_data.py, pack_write.py),
against an in-memory database and a made-up Claude: the final cut starts it, a person's words are
never overwritten, three packs a post at most, the week's money, the Amazon links, and which steps
close by themselves (never Verification)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from flowmerce.modules.creative import agent_budget
from flowmerce.modules.instagram import (
    api,
    data,
    engine,
    engine_budget,
    engine_ideas,
    engine_inputs,
    pack,
    pack_data,
    pack_service,
    pack_write,
    script_data,
    service,
    written_row,
)
from flowmerce.modules.instagram.config import set_instagram_client
from flowmerce.modules.instagram.service import InputError
from flowmerce.modules.seo.integrations import claude
from flowmerce.modules.seo.services import ai_budget
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import SupabaseClient, SupabaseError

from .test_script import (  # noqa: F401 - fixtures used by name
    NEW_ROW,
    POST,
    ScriptDb,
    Writer,
    _switched_on,
    add_post,
    money,
    open_row,
    writer,
)
from .test_script import answer as script_answer
from .test_script import press as press_script
from .test_service import ALICE, BEN, CFG, NOW, RIDHI, WORKSPACE

CUT = "https://dropbox.example/cut.mp4"
PAGE = "https://www.amazon.com/stores/ours"
VINE = [{"id": "vine", "title": "Vine Cloth"}]


class PackDb(ScriptDb):
    """ScriptDb with the pack's table and the Amazon links: links merge on their key and can be
    deleted, and a read by handle or by the stock's age answers only what was asked for."""

    KEYS = {**ScriptDb.KEYS, "ig_amazon_link": ("store_id", "handle")}

    def _answer(self, request: httpx.Request) -> httpx.Response:
        table = request.url.path.rsplit("/", 1)[-1]
        merges = "merge-duplicates" in request.headers.get("Prefer", "")
        if request.method == "POST" and table == "ig_setting" and not merges:
            new = json.loads(request.content)
            if any(r["key"] == new["key"] for r in self.tables.get(table, [])):
                return httpx.Response(409, json={"code": "23505", "message": "duplicate"})
        if request.method == "POST" and table == "ig_pack" and table not in self.missing:
            self.calls.append(("POST", table))
            blank = {"error": None, "ask": None, **pack_data._blank()}
            row = {**blank, **json.loads(request.content)}
            if self.row_of(table, row["post_id"]):
                return httpx.Response(409, json={"code": "23505", "message": "duplicate"})
            self.tables.setdefault(table, []).append(row)
            return httpx.Response(201, json=[row])
        if request.method == "DELETE":
            params = list(request.url.params.multi_items())
            rows = self.tables.get(table, [])
            gone = [r for r in rows if self._matches(r, params)]
            self.tables[table] = [r for r in rows if r not in gone]
            return httpx.Response(200, json=gone)
        return super()._answer(request)

    def _matches(self, row: dict[str, Any], params: list[tuple[str, str]]) -> bool:
        for key, value in params:
            op, _, wanted = value.partition(".")
            if key == "as_of" and datetime.fromisoformat(row[key]) < datetime.fromisoformat(wanted):
                return False
            if key != "handle":
                continue
            names = json.loads(f"[{wanted.strip('()')}]") if op == "in" else [wanted]
            if row["handle"] not in names:
                return False
        return super()._matches(row, params)

    def _shaped(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        if table == "ig_collab" and self.select.startswith("creator:"):
            return {"creator": {"handle": row["handle"]}}
        return super()._shaped(table, row)

    @property
    def pack(self) -> dict[str, Any]:
        (row,) = self.tables["ig_pack"]
        return row

    def pack_history(self) -> list[dict[str, Any]]:
        rows = self.tables.get("ig_history", [])
        return [h["change"] for h in rows if h["change"].keys() & {"pack", "link"}]


def answer(**changes: Any) -> dict[str, Any]:
    """A pack as Claude writes it, with nothing wrong."""
    return {
        "caption": "A slower morning.\nLink in our bio.",
        "hashtags": ["blockprint", "tablecloth"],
        "alt_text": "A vine cloth on a table.",
        "music": "Slow piano",
        "reply": "Here it is:",
        **changes,
    }


WORDS = {**answer(), "hashtags": "#blockprint #tablecloth"}


@pytest.fixture
def db() -> Iterator[PackDb]:
    fake = PackDb()
    set_instagram_client(SupabaseClient(CFG, transport=httpx.MockTransport(fake)))
    data.forget_stores()
    yield fake
    set_instagram_client(None)
    data.forget_stores()


@pytest.fixture(autouse=True)
def packer(writer: Writer, monkeypatch: pytest.MonkeyPatch) -> Writer:  # noqa: F811
    """The same made-up Claude, answering with packs; writing runs at once, not on a thread."""
    writer.answers = [answer()]
    monkeypatch.setattr(pack, "_in_background", pack.run)
    monkeypatch.setattr(engine_inputs, "similar_brands", lambda typed: ["Pottery Barn"])
    return writer


def act(action: str, by: str = ALICE, **body: Any) -> dict[str, Any]:
    """A press by somebody who sees the post, or its pack, as it is now."""
    seen = data.post(POST)["version"]  # type: ignore[index]
    if action == "write":
        seen = (pack_data.pack(POST) or {}).get("version", 0)
    return pack_service.act(POST, action, {"version": seen, **body}, by, NOW)


def cut() -> dict[str, Any]:
    out: dict[str, Any] = act("final-cut", url=CUT)
    return out


def change_post(**fields: Any) -> dict[str, Any]:
    body = {**fields, "version": data.post(POST)["version"]}  # type: ignore[index]
    out: dict[str, Any] = service.update_post(POST, body, BEN, NOW)
    return out


# --------------------------------------------------------------------------------- the final cut
def test_the_final_cut_closes_the_making_steps_and_writes_the_pack(
    db: PackDb, packer: Writer
) -> None:
    add_post(products=VINE)
    out = cut()
    assert db.steps() == {"idea": "done", "script": "done", "shoot": "done", "editing": "done",
                          "verification": "todo", "post": "todo"}  # fmt: skip
    assert out["pack"]["final_cut"] == CUT and out["pack"]["state"] == "ready"
    post = db.post
    assert post["caption"] == "A slower morning.\nLink in our bio."
    assert post["hashtags"] == "#blockprint #tablecloth"
    assert (post["alt_text"], post["audio"]) == ("A vine cloth on a table.", "Slow piano")
    assert out["pack"]["words"]["reply"] == "Here it is:" and out["pack"]["beside"] == []
    assert out["pack"]["problems"] == [] and len(packer.asked) == 1
    assert db.pack["cost_usd"] == 0.25 and db.pack["writes"] == 1
    assert db.pack_history() == [{"link": "Final cut"}, {"pack": "written"}]


def test_a_skipped_step_stays_skipped_when_the_cut_arrives(db: PackDb) -> None:
    add_post()
    service.save_step(POST, "shoot", {"state": "skipped", "version": 1}, ALICE, NOW)
    cut()
    assert db.steps()["shoot"] == "skipped" and db.steps()["editing"] == "done"


def test_a_better_cut_takes_the_old_ones_place_and_pays_nothing(db: PackDb, packer: Writer) -> None:
    add_post()
    act("footage", url="https://dropbox.example/raw")
    assert db.steps()["shoot"] == "todo"  # the raw clips close nothing
    cut()
    act("final-cut", url="https://dropbox.example/cut2.mp4")
    assert db.post["assets"] == [
        {"label": "Raw footage", "url": "https://dropbox.example/raw"},
        {"label": "Final cut", "url": "https://dropbox.example/cut2.mp4"},
    ]
    assert len(packer.asked) == 1


def test_the_teams_other_links_stay_and_ten_is_the_most(db: PackDb) -> None:
    team = [{"label": f"Ref {n}", "url": f"https://x.example/{n}"} for n in range(10)]
    add_post(assets=team)
    with pytest.raises(InputError, match="10 links already"):
        cut()
    assert db.post["assets"] == team and db.steps()["shoot"] == "todo"


@pytest.mark.parametrize("url", ["", "http://x.example/cut", "cut.mp4"])
def test_a_cut_without_a_safe_address_is_refused(db: PackDb, packer: Writer, url: str) -> None:
    add_post()
    with pytest.raises(InputError):
        act("final-cut", url=url)
    assert db.steps()["editing"] == "todo" and packer.asked == []


def test_a_cut_saved_from_an_older_copy_is_refused(db: PackDb) -> None:
    add_post()
    change_post(notes="Meanwhile")
    with pytest.raises(SupabaseError, match="reload"):
        act("final-cut", url=CUT, version=1)
    assert db.steps()["editing"] == "todo"


@pytest.mark.parametrize("why", ["money", "table", "guide"])
def test_the_cut_and_its_steps_stand_when_no_pack_can_be_written(
    db: PackDb, packer: Writer, money: SimpleNamespace, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
    why: str,
) -> None:  # fmt: skip
    if why == "money":
        money.left = 0.0
    elif why == "guide":
        monkeypatch.setattr(engine_inputs, "guide", lambda brand: "")
    else:
        db.missing = ("ig_pack",)
    add_post()
    part = cut()["pack"]
    assert db.steps()["editing"] == "done" and packer.asked == []
    if why == "table":
        assert not part["available"] and "instagram_final_pack.sql" in part["why"]
    else:
        assert ("limit" if why == "money" else "brand guide") in part["cannot_write"]


def test_a_storys_cut_writes_nothing_but_has_its_link(db: PackDb, packer: Writer) -> None:
    add_post(format="story", products=VINE)
    part = cut()["pack"]
    assert packer.asked == [] and not part["captioned"] and part["links"]["products"]
    with pytest.raises(InputError, match="link sticker"):
        act("write")


def test_no_pack_is_paid_for_when_the_team_wrote_every_word(db: PackDb, packer: Writer) -> None:
    add_post(caption="Mine. Link in bio.", hashtags="#mine", alt_text="Ours", audio="Our song")
    cut()
    assert packer.asked == [] and db.post["caption"] == "Mine. Link in bio."


# --------------------------------------------------------------------------------- whose words
def test_a_persons_words_stay_and_flowmerces_stand_beside_them(db: PackDb, packer: Writer) -> None:
    add_post(caption="Written by Ben. Link in bio.")
    part = cut()["pack"]
    assert db.post["caption"] == "Written by Ben. Link in bio." and part["beside"] == ["caption"]
    assert db.post["hashtags"] == "#blockprint #tablecloth"
    assert "Written by Ben" in packer.asked[0][1]
    assert "The team's own words stay" in packer.asked[0][1]


def test_the_scripts_draft_caption_is_replaced(db: PackDb, packer: Writer) -> None:
    add_post(caption="The draft")
    row = {**NEW_ROW, "workspace_id": WORKSPACE, **open_row(POST), "filled": {"caption": "The draft"}}  # noqa: E501
    db.tables["ig_script"] = [row]
    cut()
    assert db.post["caption"] == "A slower morning.\nLink in our bio."


def test_writing_again_follows_the_request_and_keeps_what_ben_typed(
    db: PackDb, packer: Writer
) -> None:
    add_post()
    cut()
    change_post(hashtags="#bens")
    packer.answers = [answer(caption="Shorter. Link in our bio.", hashtags=["new"])]
    part = act("write", ask="Shorter")["pack"]
    assert db.post["caption"] == "Shorter. Link in our bio." and db.post["hashtags"] == "#bens"
    assert part["beside"] == ["hashtags"] and "Shorter" in packer.asked[1][1]


def test_words_typed_while_it_was_writing_are_kept(db: PackDb, packer: Writer) -> None:
    add_post()

    def typing() -> None:
        packer.during = None
        change_post(caption="Typed meanwhile. Link in bio.")

    packer.during = typing
    part = cut()["pack"]
    assert db.post["caption"] == "Typed meanwhile. Link in bio." and part["beside"] == ["caption"]
    assert db.post["alt_text"] == "A vine cloth on a table."


def test_a_save_between_reading_and_filling_is_read_again(
    db: PackDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    fill, pressed = written_row.fill_post, []

    def somebody_first(post: dict[str, Any], values: dict[str, Any]) -> bool:
        if not pressed:
            pressed.append(1)
            change_post(caption="Typed that second. Link in bio.")
        return fill(post, values)

    monkeypatch.setattr(written_row, "fill_post", somebody_first)
    add_post()
    part = cut()["pack"]
    assert db.post["caption"] == "Typed that second. Link in bio." and part["beside"] == ["caption"]
    assert db.post["alt_text"] == "A vine cloth on a table."


def test_words_too_long_for_their_box_are_offered_not_put_in(db: PackDb, packer: Writer) -> None:
    long = "x" * (service.TEXT_LIMITS["alt_text"] + 1)
    packer.answers = [answer(alt_text=long)]
    add_post()
    part = cut()["pack"]
    assert not db.post.get("alt_text") and part["words"]["alt_text"] == long
    assert "alt_text" in part["beside"]


def close(step: str) -> None:
    seen = data.post(POST)["version"]  # type: ignore[index]
    service.save_step(POST, step, {"state": "done", "version": seen}, BEN, NOW)


@pytest.mark.parametrize("how", ["approved", "posted"])
def test_words_that_were_approved_or_posted_are_never_replaced(
    db: PackDb, packer: Writer, how: str
) -> None:
    add_post(caption="The draft. Link in bio.")
    row = {**NEW_ROW, "workspace_id": WORKSPACE, **open_row(POST),
           "filled": {"caption": "The draft. Link in bio."}}  # fmt: skip
    db.tables["ig_script"] = [row]

    def meanwhile() -> None:
        packer.during = None
        if how == "approved":
            close("verification")
        else:
            change_post(instagram_url="https://www.instagram.com/p/abc/")

    packer.during = meanwhile
    part = cut()["pack"]
    assert db.post["caption"] == "The draft. Link in bio." and not db.post.get("hashtags")
    assert part["state"] == "ready" and set(part["beside"]) == {"caption", "hashtags", "alt_text",
                                                               "music"}  # fmt: skip


def test_a_change_asked_after_the_check_stands_beside_the_approved_words(
    db: PackDb, packer: Writer
) -> None:
    add_post()
    cut()
    close("verification")
    packer.answers = [answer(caption="Newer. Link in our bio.")]
    part = act("write", ask="Shorter")["pack"]
    assert db.post["caption"] == "A slower morning.\nLink in our bio."
    assert part["beside"] == ["caption"]


def test_a_new_cut_of_a_checked_post_pays_nothing(db: PackDb, packer: Writer) -> None:
    add_post()
    close("verification")
    cut()
    assert packer.asked == []


def test_a_skipped_check_does_not_stop_the_words(db: PackDb) -> None:
    add_post()
    service.save_step(POST, "verification", {"state": "skipped", "version": 1}, BEN, NOW)
    cut()
    assert db.post["caption"] == "A slower morning.\nLink in our bio."


def test_a_box_somebody_emptied_stays_empty_after_a_change(db: PackDb, packer: Writer) -> None:
    add_post()
    cut()
    change_post(hashtags="")
    part = act("write", ask="Shorter")["pack"]
    assert not db.post.get("hashtags") and part["beside"] == ["hashtags"]
    assert "words_the_team_already_wrote" not in packer.asked[1][1]


def test_flowmerce_remembers_its_words_of_every_pack(db: PackDb, packer: Writer) -> None:
    add_post()
    cut()
    long = "x" * (service.TEXT_LIMITS["alt_text"] + 1)
    packer.answers = [answer(alt_text=long)]
    act("write", ask="Longer")
    packer.answers = [answer(alt_text="The third one.")]
    act("write", ask="Shorter")
    assert db.post["alt_text"] == "The third one."


# ------------------------------------------------------------------------------- what Claude sees
def test_claude_gets_what_was_filmed_and_only_the_posts_products(
    db: PackDb, packer: Writer
) -> None:
    add_post(products=[{"id": "rose", "title": "Rose Napkins"}], hook="Fold it once",
             voiceover="It softens")  # fmt: skip
    cut()
    ((system, prompt),) = packer.asked
    assert "The guide of ridhi" in system and "Fold it once" in prompt and "It softens" in prompt
    assert "Rose Napkins" in prompt and "Vine Cloth" not in prompt
    assert "Sales and search figures are for the team only" in system
    assert "The team's own words stay" not in prompt


def test_a_pack_written_without_the_photos_says_so(
    db: PackDb, packer: Writer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pack_write, "write", lambda *_: (dict(WORDS), False))
    add_post(products=VINE)
    assert "without seeing the product photos" in cut()["pack"]["notes"][0]


def test_a_wrong_answer_goes_back_once_and_the_better_one_stays(
    db: PackDb, packer: Writer
) -> None:
    add_post()
    packer.answers = [
        answer(caption="Like Pottery Barn, see www.x.com", hashtags=["falltable", "summer"]),
        answer(caption="Better"),
    ]
    part = cut()["pack"]
    assert len(packer.asked) == 2 and "does not fit a post" in packer.asked[1][1]
    assert "names another brand" in packer.asked[1][1]
    assert db.post["caption"] == "Better" and db.pack["cost_usd"] == 0.5
    assert [p["key"] for p in part["problems"]] == ["bio"]


def test_an_answer_without_alt_text_goes_back(db: PackDb, packer: Writer) -> None:
    add_post()
    packer.answers = [answer(alt_text=""), answer()]
    cut()
    assert len(packer.asked) == 2 and db.post["alt_text"] == "A vine cloth on a table."


def test_only_a_creator_tied_to_the_post_is_credited(
    db: PackDb, packer: Writer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "on")
    other = "aaaaaaaa-0000-4000-8000-000000000009"
    db.PLAIN = (*db.PLAIN, "reshare_post_id")  # type: ignore[misc]
    db.tables["ig_collab"] = [
        {"handle": "her.table", "reshare_post_id": POST},
        {"handle": "not.ours", "reshare_post_id": other},
    ]
    add_post()
    packer.answers = [answer(caption="With @her.table. Link in our bio.")]
    part = cut()["pack"]
    assert part["credit"] == ["her.table"] and part["problems"] == []
    assert "@her.table" in packer.asked[0][1] and "not.ours" not in packer.asked[0][1]
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "off")
    assert pack.credit_of(POST) == []


# ----------------------------------------------------------------------------- tries and money
def test_three_packs_a_post_at_most(db: PackDb, packer: Writer) -> None:
    add_post()
    cut()
    act("write", ask="Shorter")
    assert act("write", ask="Warmer")["pack"]["writes_left"] == 0
    with pytest.raises(InputError, match="already wrote it 3 times"):
        act("write", ask="Again")
    assert len(packer.asked) == 3


def test_a_failed_pack_says_why_and_try_again_keeps_the_request(
    db: PackDb, packer: Writer
) -> None:
    add_post()
    packer.answers = [claude.ClaudeError("Claude is busy", "server"), answer()]
    part = act("write", ask="Warmer")["pack"]
    assert part["state"] == "failed" and "Claude is busy" in part["error"]
    assert db.post.get("caption") in (None, "") and part["writes_left"] == 3
    assert part["cost_usd"] == 0.25  # a call that failed is paid for too
    assert act("write")["pack"]["state"] == "ready" and "Warmer" in packer.asked[1][1]


def test_a_failed_rewrite_leaves_the_pack_that_was_there(db: PackDb, packer: Writer) -> None:
    add_post()
    cut()
    packer.answers = [claude.ClaudeError("Claude is busy", "server")]
    part = act("write", ask="Warmer")["pack"]
    assert part["state"] == "failed" and part["words"]["reply"] == "Here it is:"


def test_two_presses_pay_once_and_an_old_copy_is_refused(db: PackDb, packer: Writer) -> None:
    add_post()
    packer.during = lambda: act("write")  # a colleague presses while it writes
    act("write")
    assert len(packer.asked) == 1
    packer.during = None
    with pytest.raises(SupabaseError, match="reload"):
        act("write", version=0)
    assert len(packer.asked) == 1


def test_a_try_cut_off_by_a_restart_can_be_pressed_again(db: PackDb) -> None:
    add_post()
    cut()
    db.pack.update(state="writing", started_at=(NOW - timedelta(minutes=34)).isoformat())
    assert pack_service.post_page(POST, NOW)["pack"]["state"] == "writing"
    part = pack_service.post_page(POST, NOW + timedelta(minutes=2))["pack"]
    assert part["state"] == "failed" and "half-way" in part["error"]


def test_a_late_answer_of_an_older_try_changes_nothing(db: PackDb, packer: Writer) -> None:
    add_post()
    packer.during = lambda: db.pack.update(try_id="somebody else")
    act("write")
    assert db.pack["pack"] is None and not db.post.get("caption")


def test_a_pack_waits_for_no_blog_and_not_for_the_engines_ten_dollars(
    db: PackDb, packer: Writer, money: SimpleNamespace  # noqa: F811
) -> None:
    money.engine, money.blogs = engine_budget.ENGINE_WEEKLY_USD, 50
    add_post()
    assert cut()["pack"]["state"] == "ready"
    money.left = ai_budget.ESTIMATE_USD["instagram_pack"] - 0.01
    with pytest.raises(HttpError, match="limit is used up"):
        act("write", ask="Shorter")
    assert len(packer.asked) == 1


def test_a_second_try_over_the_weeks_limit_is_not_made(
    db: PackDb, packer: Writer, money: SimpleNamespace  # noqa: F811
) -> None:
    add_post()
    packer.answers = [answer(alt_text=""), answer()]
    packer.during = lambda: setattr(money, "left", 0.0)
    part = cut()["pack"]
    assert len(packer.asked) == 1 and part["state"] == "ready" and part["words"]["alt_text"] == ""


def owe(db: PackDb, n: int = 1, **post: Any) -> str:
    """A post with a script of Flowmerce and no pack yet."""
    post_id = f"aaaaaaaa-0000-4000-8000-0000000001{n:02}"
    add_post(post_id, **{"publish_day": "2026-12-20", **post})
    rows = db.tables.setdefault("ig_script", [])
    rows.append({**NEW_ROW, "workspace_id": WORKSPACE, **open_row(post_id), "state": "ready"})
    return post_id


def test_money_is_kept_for_the_packs_of_the_coming_week(db: PackDb) -> None:
    each = ai_budget.ESTIMATE_USD["instagram_pack"]
    today = service.workflow.team_today(NOW, "Asia/Kolkata")
    days = [today + timedelta(days=n) for n in (-1, 0, 7, 8)]
    for n, day in enumerate(days):
        owe(db, n, publish_day=day.isoformat())
    assert pack_data.owed_usd(NOW) == pytest.approx(2 * each)
    first = "aaaaaaaa-0000-4000-8000-000000000101"
    db.tables["ig_pack"] = [{"post_id": first, "state": "writing"}]
    assert pack_data.owed_usd(NOW) == pytest.approx(2 * each)
    db.tables["ig_pack"][0]["state"] = "ready"
    assert pack_data.owed_usd(NOW) == pytest.approx(each)


def test_no_money_is_kept_for_stories_archived_checked_and_posted_posts(db: PackDb) -> None:
    owe(db, 1, format="story")
    away = owe(db, 3)
    next(r for r in db.tables["ig_post"] if r["id"] == away)["archived"] = True
    body = {"instagram_url": "https://www.instagram.com/p/abc/", "version": 1}
    service.update_post(owe(db, 4), body, BEN, NOW)  # on Instagram, never checked
    checked = owe(db, 2)
    service.save_step(checked, "verification", {"state": "done", "version": 1}, ALICE, NOW)
    assert pack_data.owed_usd(NOW) == 0


def test_no_money_is_kept_before_the_sql_is_run(db: PackDb) -> None:
    owe(db)
    assert pack_data.owed_usd(NOW) > 0
    db.missing = ("ig_post",)  # an embedded table that is missing answers the same way
    assert pack_data.owed_usd(NOW) == 0


def test_scripts_and_the_monday_read_leave_the_packs_money(
    db: PackDb, packer: Writer, money: SimpleNamespace  # noqa: F811
) -> None:
    owe(db)
    add_post()
    money.engine = engine_budget.ENGINE_WEEKLY_USD - ai_budget.ESTIMATE_USD["instagram_script"]
    with pytest.raises(HttpError, match="is kept for scripts and final packs"):
        press_script("write")
    money.engine = engine_budget.ENGINE_WEEKLY_USD - engine_budget.usd(
        engine_budget.read_kinds(2)
    )
    with pytest.raises(HttpError, match="is kept for scripts and final packs"):
        engine.start(ALICE, NOW)
    assert engine_ideas.content_page("all", NOW)["ideas"]["engine"]["cannot_read"]
    assert packer.asked == []


def test_a_script_leaves_the_money_of_blogs_and_packs_together(
    db: PackDb, money: SimpleNamespace  # noqa: F811
) -> None:
    owe(db)
    add_post()
    money.blogs = 1
    need = ai_budget.ESTIMATE_USD["instagram_script"] + pack_data.owed_usd(NOW)
    keep = agent_budget.auto_blog.BLOG_ESTIMATE_USD + agent_budget.RESERVE_USD
    money.left = keep + need - 0.05  # enough for the script alone
    with pytest.raises(HttpError, match="kept for the blogs"):
        press_script("write")


# ------------------------------------------------------------------------------ the Amazon links
def test_the_store_page_is_kept_for_every_post_and_taken_away_again(db: PackDb) -> None:
    add_post()
    cut()
    part = act("amazon-link", url=PAGE)["pack"]
    assert part["links"]["main"]["url"] == PAGE
    (row,) = db.tables["ig_amazon_link"]
    assert (row["store_id"], row["handle"], row["updated_by"]) == (RIDHI["id"], "", ALICE)
    assert act("amazon-link", url="")["pack"]["links"]["main"] is None


def test_a_products_link_comes_from_amazons_stock_of_this_store(db: PackDb) -> None:
    held = {"store_id": RIDHI["id"], "handle": "vine",
            "as_of": (NOW - timedelta(days=2, hours=23)).isoformat()}  # fmt: skip
    old = (NOW - timedelta(days=3, hours=1)).isoformat()
    db.tables["ig_amazon_listing"] = [
        {**held, "store_id": "another store", "asin": "B000000009", "fulfillable": 99},
        {**held, "asin": "B000000008", "fulfillable": 50, "as_of": old},
        {**held, "asin": "B000000001", "fulfillable": 2},
    ]
    add_post(products=VINE)
    links = cut()["pack"]["links"]
    assert links["main"]["url"] == "https://www.amazon.com/dp/B000000001"
    tagged = "https://www.amazon.com/dp/B000000001?maas=1"
    links = act("amazon-link", product="vine", url=tagged)["pack"]["links"]
    assert links["main"]["url"] == tagged and links["products"][0]["pasted"] == tagged


def test_an_address_that_is_not_amazons_or_not_the_posts_is_refused(db: PackDb) -> None:
    add_post(products=VINE)
    with pytest.raises(InputError, match="not an Amazon address"):
        act("amazon-link", url="https://amazon.evil.example/")
    with pytest.raises(InputError, match="does not show that product"):
        act("amazon-link", product="rose", url=PAGE)
    assert not db.tables.get("ig_amazon_link")


def test_without_amazons_stock_list_the_store_page_is_used_and_said(db: PackDb) -> None:
    add_post(products=VINE)
    act("amazon-link", url=PAGE)
    db.missing = ("ig_amazon_listing",)
    links = cut()["pack"]["links"]
    assert links["main"]["url"] == PAGE and "could not be read" in links["why"]


def test_a_post_not_filmed_yet_reads_no_links(db: PackDb) -> None:
    add_post(products=VINE)
    db.calls.clear()
    part = pack_service.post_page(POST, NOW)["pack"]
    assert part["links"] is None and part["problems"] == []
    assert not [t for _, t in db.calls if t.startswith("ig_amazon")]


# ----------------------------------------------------------------------------------- the bio link
def filmed(**post: Any) -> dict[str, Any]:
    """A filmed post of Ridhi with the store's Amazon page to link to; its pack."""
    add_post(**post)
    act("amazon-link", url=PAGE)
    out: dict[str, Any] = cut()["pack"]
    return out


def bio_changed(url: str, version: int = 0, by: str = BEN, now: datetime = NOW) -> Any:
    body = {"url": url, "version": version}
    return pack_service.act(POST, "bio-changed", body, by, now)["pack"]["bio"]


def bios(db: PackDb) -> Any:
    rows = [r for r in db.tables.get("ig_setting", []) if r["key"] == "bio_link"]
    return rows[0]["value"] if rows else None


VINE_LINK = "https://www.amazon.com/dp/B000000001"


def test_a_post_asks_for_its_bio_link_until_somebody_noted_it(db: PackDb) -> None:
    assert filmed()["bio"] == {"version": 0, "needs": PAGE, "last": None}
    assert bio_changed(PAGE) is None
    assert bios(db) == {"ridhi": {"url": PAGE, "by": BEN, "at": NOW.isoformat()}}
    assert {"bio_link": PAGE} in [h["change"] for h in db.tables["ig_history"]]


def test_a_post_that_needs_another_link_says_what_was_set_when_and_by_whom(db: PackDb) -> None:
    filmed()
    late = datetime(2027, 1, 11, 20, 0, tzinfo=UTC)  # already the 12th where the team works
    assert bio_changed(VINE_LINK, now=late) == {
        "version": 1,
        "needs": PAGE,
        "last": {"url": VINE_LINK, "by": BEN, "set_on": "2027-01-12"},
    }


def test_two_people_cannot_note_over_each_other(db: PackDb) -> None:
    filmed()
    bio_changed(VINE_LINK, version=0)
    with pytest.raises(SupabaseError, match=f"{BEN} noted a bio link") as first:
        bio_changed(PAGE, version=0, by=ALICE)
    assert first.value.state == "conflict"
    bio_changed(PAGE, version=1)
    with pytest.raises(SupabaseError, match="noted a bio link"):
        bio_changed(VINE_LINK, version=1, by=ALICE)
    assert bios(db)["ridhi"]["url"] == PAGE


def test_each_store_keeps_its_own_bio_link(db: PackDb) -> None:
    theirs = {"url": VINE_LINK, "by": ALICE, "at": NOW.isoformat()}
    db.tables["ig_setting"] = [
        {"workspace_id": WORKSPACE, "key": "bio_link", "value": {"cpc": theirs}, "version": 4}
    ]
    assert filmed()["bio"] == {"version": 4, "needs": PAGE, "last": None}
    bio_changed(PAGE, version=4)
    assert bios(db)["cpc"] == theirs and bios(db)["ridhi"]["url"] == PAGE


@pytest.mark.parametrize("url", ["", "http://www.amazon.com/x", "https://amazon.evil.example/"])
def test_a_bio_link_that_is_not_amazons_is_not_noted(db: PackDb, url: str) -> None:
    filmed()
    with pytest.raises(InputError):
        bio_changed(url)
    assert bios(db) is None


def test_a_note_that_was_not_saved_names_the_post(db: PackDb) -> None:
    filmed(title="Vine reel")
    db.failing = ("ig_setting",)
    with pytest.raises(SupabaseError, match="Vine reel: the new bio link was not noted"):
        bio_changed(PAGE)


def test_a_story_or_a_post_without_a_link_asks_for_no_bio_link(db: PackDb) -> None:
    add_post()
    part = cut()["pack"]
    assert part["links"]["main"] is None and part["bio"] is None and part["public_reply"] == ""


def test_a_storys_link_goes_on_a_sticker_not_in_the_bio(db: PackDb) -> None:
    part = filmed(format="story")
    assert part["links"]["main"]["url"] == PAGE and part["bio"] is None


def test_the_public_reply_promises_the_link_and_carries_none(db: PackDb) -> None:
    assert filmed()["public_reply"] == "We have just sent you the link."
    assert "private message" in pack_write._RULES


def test_no_page_carries_the_bio_link_while_the_engine_is_off(
    db: PackDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    filmed()
    bio_changed(PAGE)
    assert service.lists_page(NOW)["bio_link"]["version"] == 1
    monkeypatch.setenv("INSTAGRAM_CONTENT_ENGINE", "off")
    assert "bio_link" not in service.lists_page(NOW)
    assert "bio_link" not in service.post_page(POST, NOW)


# ------------------------------------------------------------------------- steps that close alone
def test_the_instagram_link_closes_everything_but_verification(db: PackDb) -> None:
    add_post()
    service.save_step(POST, "shoot", {"state": "skipped", "version": 1}, ALICE, NOW)
    change_post(instagram_url="https://www.instagram.com/p/abc/")
    assert db.steps() == {"idea": "done", "script": "done", "shoot": "skipped", "editing": "done",
                          "verification": "todo", "post": "done"}  # fmt: skip
    assert db.post["posted_at"] == NOW.isoformat()


def test_a_posted_posts_moment_is_not_moved_by_a_corrected_link(db: PackDb) -> None:
    add_post()
    change_post(instagram_url="https://www.instagram.com/p/abc/")
    db.post["posted_at"] = "2026-12-01T00:00:00+00:00"
    change_post(instagram_url="https://www.instagram.com/p/abd/")
    assert db.post["posted_at"] == "2026-12-01T00:00:00+00:00"


@pytest.mark.parametrize("off", [True, False])
def test_the_link_closes_nothing_while_the_engine_is_off_or_it_is_taken_away(
    db: PackDb, monkeypatch: pytest.MonkeyPatch, off: bool
) -> None:
    add_post()
    if off:
        monkeypatch.setenv("INSTAGRAM_CONTENT_ENGINE", "off")
    change_post(instagram_url="https://www.instagram.com/p/abc/" if off else "")
    assert set(db.steps().values()) == {"todo"}


def test_a_link_saved_with_a_new_date_does_both(db: PackDb) -> None:
    add_post()
    change_post(instagram_url="https://www.instagram.com/p/abc/", publish_day="2027-01-20")
    steps = db.tables["ig_post_step"]
    check = next(s for s in steps if s["step"] == "verification")
    assert db.steps()["post"] == "done" and check["due_on"].startswith("2027-01")


# ------------------------------------------------------------------------------------- the pages
def test_an_opened_post_carries_script_and_pack(db: PackDb) -> None:
    add_post()
    cut()
    page = pack_service.post_page(POST, NOW)
    assert page["script"]["available"] and page["pack"]["state"] == written_row.READY
    saved = pack_service.with_engine(change_post(notes="x"), NOW)
    assert saved["script"]["available"] and saved["pack"]["state"] == written_row.READY


def test_a_pack_that_cannot_be_read_never_breaks_the_post(db: PackDb) -> None:
    add_post()
    db.missing = ("ig_pack",)
    page = pack_service.post_page(POST, NOW)
    assert page["post"]["id"] == POST and "instagram_final_pack.sql" in page["pack"]["why"]


def test_checks_the_post_shows_already_are_not_shown_twice(db: PackDb) -> None:
    add_post(caption="Free shipping. Link in bio.", hashtags="#a #b #c #d #e #f",
             alt_text="Free shipping", audio="x")  # fmt: skip
    problems = cut()["pack"]["problems"]
    assert {p["part"] for p in problems} == {"alt_text"}


def test_a_posted_post_has_nothing_to_put_right(db: PackDb) -> None:
    add_post(caption="No word of the link", hashtags="#a", alt_text="x", audio="x")
    assert cut()["pack"]["problems"]
    change_post(instagram_url="https://www.instagram.com/p/abc/")
    assert pack_service.post_page(POST, NOW)["pack"]["problems"] == []


def test_switched_off_a_post_has_no_pack_and_its_buttons_are_gone(
    db: PackDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_post()
    assert api._post_call(lambda: service.post_page(POST, NOW))["pack"]["available"]
    db.missing = ("ig_amazon_link",)
    with pytest.raises(HttpError, match="instagram_final_pack.sql"):
        api._pack_call(lambda: act("amazon-link", url=PAGE))
    monkeypatch.setenv("INSTAGRAM_CONTENT_ENGINE", "off")
    assert "pack" not in api._post_call(lambda: service.post_page(POST, NOW))
    with pytest.raises(HttpError) as e:
        api._pack_call(lambda: act("final-cut", url=CUT))
    assert e.value.status == 404 and db.steps()["editing"] == "todo"


def test_an_unknown_press_is_refused(db: PackDb) -> None:
    add_post()
    with pytest.raises(InputError, match="Unknown"):
        act("publish")


def test_the_script_keeps_counting_after_the_pack_is_written(db: PackDb, packer: Writer) -> None:
    packer.answers = [script_answer(), answer()]
    add_post(products=VINE)
    press_script("write")
    assert db.post["caption"] == "One cloth. Link in our bio."
    out = cut()
    assert db.post["caption"] == "A slower morning.\nLink in our bio."
    assert out["script"]["counts"] and out["script"]["boxes_are"] == "same"
    assert script_data.script(POST)["state"] == "ready"  # type: ignore[index]
