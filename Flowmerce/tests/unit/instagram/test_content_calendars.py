"""The content-calendar import (modules/instagram/content_calendars.py): reading the three
calendars, the owner's rules (no order-by wording, blanks flagged), dates, steps and safe
re-runs. All calendar
text here is made up."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from datetime import date, time
from typing import Any

import httpx
import pytest
from tests.unit.instagram.test_service import CFG, NOW, FakeDb

from flowmerce.modules.instagram import content_calendars as cc
from flowmerce.modules.instagram import data, service, workflow
from flowmerce.modules.instagram.config import set_instagram_client
from flowmerce.modules.shipping.supabase import SupabaseClient

FIRST = date(2026, 12, 18)
TODAY = date(2026, 12, 18)


# ------------------------------------------------------------------------------- calendar makers
def cpc_december_html(*rows: dict[str, Any]) -> str:
    return f"<script>const data={json.dumps(list(rows))};const series=[];</script>"


def december_day(day: int, **changes: Any) -> dict[str, Any]:
    row = {
        "day": day,
        "title": "Linen first aid",
        "product": "Napkins",
        "hook": "Spilled something?",
        "series": "Nobody Told Me This",
        "pillar": "Educate",
        "format": "Carousel",
        "shots": [
            {"timing": "Cover", "shot": "Overhead napkin", "overlay": "Spilled something?"},
            {"timing": "Slide 1", "shot": "Blot", "overlay": "Blot, don't rub"},
        ],
        "voice": "No voiceover.",
        "caption": "Blot first.\n\n#CottonPrintClub #LinenCare",
        "cta": "Save this.",
        "comment": "Which stain worries you most?",
        "props": "Napkin, water",
        "stories": [{"text": "Blot first", "sticker": "Poll", "asset": "Macro"}],
        "guard": "Verify care claims.",
        "shoot": "Thursday product batch",
        "objective": "Saves",
        "edit": "4:5",
        "time": "12 PM EST / 9 AM PST / 10:30 PM IST",
    }
    return row | changes


def cpc_january_html(rows: list[list[Any]], shoots: dict[str, str]) -> str:
    body = ",\n".join("  " + repr(r) for r in rows)
    return f"<script>\nconst data = [\n{body}\n];\nconst shootPlan={shoots!r};\n</script>"


def january_day(day: int, **changes: Any) -> list[Any]:
    row = {
        "goal": "Prove",
        "title": "Before It Was Yours · Season 2 EP01",
        "product": "Hand block printing",
        "format": "Reel",
        "hook": "No two prints match.",
        "shots": "Show block; dip in colour; stamp",
        "overlays": "Before It Was Yours / By hand",
        "caption": "Every piece carries the hand that made it.",
        "cta": "Follow for Wednesdays.",
        "props": "Props: block, tray. Pinned comment: Uniform or handmade?",
        "hashtags": "Hashtags: #CottonPrintClub #HandBlockPrint",
    } | changes
    return [day, *row.values()]


def ridhi_doc(*rows: dict[str, str]) -> dict[str, Any]:
    return {"rows": list(rows)}


def ridhi_day(when: str, **changes: str) -> dict[str, str]:
    row = {
        "Date": when,
        "Content Title": "How to store quilts",
        "Content Pillar": "Educational",
        "Content Format": "Carousel",
        "Hook Line": '"Storing linens in plastic?"',
        "Creative Brief": "8 slides on storage.",
        "Caption": "Store them loosely. #ridhiblockprint #quiltcare",
    }
    return row | changes


def setup(**changes: Any) -> cc.Setup:
    base = {
        "workspace_id": "ws-1",
        "stores": {
            "ridhi": {"id": "store-ridhi", "timezone": "America/New_York"},
            "cpc": {"id": "store-cpc", "timezone": "America/Phoenix"},
        },
        "lead_times": {},
        "days_off": (7,),
        "today": TODAY,
    }
    return cc.Setup(**(base | changes))


def only(posts: list[cc.CalendarPost]) -> cc.CalendarPost:
    assert len(posts) == 1
    return posts[0]


def stored(post: cc.CalendarPost, **changes: Any) -> cc.NewPost:
    return only_new(cc.new_posts([post], setup(**changes), []))


def only_new(adds: list[cc.NewPost]) -> cc.NewPost:
    assert len(adds) == 1
    return adds[0]


def step(new: cc.NewPost, name: str) -> dict[str, Any]:
    return next(s for s in new.steps if s["step"] == name)


# ------------------------------------------------------------------------------- CPC December
def test_cpc_december_days_before_the_first_day_are_left_out() -> None:
    html = cpc_december_html(december_day(17), december_day(18))

    posts = cc.read_cpc_december(html, FIRST)

    assert [p.day for p in posts] == [date(2026, 12, 18)]


def test_cpc_december_puts_the_series_before_the_title_and_maps_goal_and_series() -> None:
    post = only(cc.read_cpc_december(cpc_december_html(december_day(18)), FIRST))

    assert post.title == "Nobody Told Me This · Linen first aid"
    assert (post.brand, post.format, post.purpose, post.pillar) == (
        "cpc",
        "carousel",
        "educational",
        "education_care",
    )


def test_cpc_december_splits_the_hashtags_from_the_caption() -> None:
    post = only(cc.read_cpc_december(cpc_december_html(december_day(18)), FIRST))

    assert post.words["caption"] == "Blot first."
    assert post.words["hashtags"] == "#CottonPrintClub #LinenCare"


def test_cpc_december_shots_give_the_shot_list_and_on_screen_text() -> None:
    post = only(cc.read_cpc_december(cpc_december_html(december_day(18)), FIRST))

    assert post.words["shot_list"] == "Cover: Overhead napkin\nSlide 1: Blot"
    assert post.words["on_screen_text"] == "Cover: Spilled something?\nSlide 1: Blot, don't rub"


def test_cpc_december_words_without_a_box_go_to_notes() -> None:
    post = only(cc.read_cpc_december(cpc_december_html(december_day(18)), FIRST))

    notes = cc.notes_text(post, post.words, post.notes, 0)

    assert "Pinned comment: Which stain worries you most?" in notes
    assert "Story frames: 1. Blot first (Poll; Macro)" in notes
    assert "Check before posting: Verify care claims." in notes
    assert notes.endswith("From: CPC December 2026 content calendar, 18 Dec 2026.")


def test_cpc_december_keeps_its_own_posting_time() -> None:
    html = cpc_december_html(december_day(18, time="11 AM EST / 8 AM PST / 9:30 PM IST"))

    assert only(cc.read_cpc_december(html, FIRST)).slot == time(11, 0)


def test_an_unknown_goal_stops_the_import_naming_the_day() -> None:
    html = cpc_december_html(december_day(19, pillar="Entertain"))

    with pytest.raises(cc.CalendarError, match="19 Dec 2026: unknown goal 'Entertain'"):
        cc.read_cpc_december(html, FIRST)


def test_a_file_without_the_month_data_stops_the_import() -> None:
    with pytest.raises(cc.CalendarError, match="CPC December 2026 content calendar"):
        cc.read_cpc_december("<html>no data</html>", FIRST)


def test_a_title_that_already_names_its_series_is_not_doubled() -> None:
    title = cc.series_title("The Friday Deal Drop", "Friday Deal Drop · Hosting essentials")

    assert title == "Friday Deal Drop · Hosting essentials"


# ------------------------------------------------------------------------------- CPC January
def test_cpc_january_keeps_the_shoot_date_of_its_plan() -> None:
    html = cpc_january_html([january_day(6)], {"6": "Jan 05 · Factory lead · Real footage only."})

    post = only(cc.read_cpc_january(html, FIRST))

    assert post.shoot_on == date(2027, 1, 5)
    assert ("Batch shoot / owner", "Jan 05 · Factory lead · Real footage only.") in post.notes


def test_a_december_shoot_date_in_the_january_plan_is_2026() -> None:
    assert cc.shoot_day("Dec 31 · Stylist", date(2027, 1, 1)) == date(2026, 12, 31)


def test_a_shoot_date_after_the_post_date_is_not_kept() -> None:
    assert cc.shoot_day("Jan 09 · Stylist", date(2027, 1, 8)) is None


def test_a_plan_line_without_a_date_gives_no_shoot_date() -> None:
    assert cc.shoot_day("Use pre-shot footage", date(2027, 1, 8)) is None


def test_cpc_january_founder_days_post_in_the_evening_slot() -> None:
    html = cpc_january_html([january_day(11), january_day(12)], {})

    slots = [p.slot for p in cc.read_cpc_january(html, FIRST)]

    assert slots == [time(19, 0), time(12, 0)]


def test_cpc_january_observance_days_are_festive() -> None:
    html = cpc_january_html([january_day(13, goal="Relate", title="Lohri Warmth · special")], {})

    assert only(cc.read_cpc_january(html, FIRST)).pillar == "festive"


def test_cpc_january_stories_days_have_no_hook_and_split_props_from_the_pinned_comment() -> None:
    row = january_day(2, goal="Stories", title="Your Home, Your Style", format="Stories")
    html = cpc_january_html([with_hook(row, "Today in Stories")], {})

    post = only(cc.read_cpc_january(html, FIRST))

    assert (post.format, post.purpose, post.pillar, post.words["hook"]) == (
        "story",
        "community",
        "styling",
        "",
    )
    assert ("Props", "block, tray.") in post.notes
    assert ("Pinned comment", "Uniform or handmade?") in post.notes


def with_hook(row: list[Any], hook: str) -> list[Any]:
    return [*row[:5], hook, *row[6:]]


def test_cpc_january_hashtags_lose_their_label() -> None:
    post = only(cc.read_cpc_january(cpc_january_html([january_day(6)], {}), FIRST))

    assert post.words["hashtags"] == "#CottonPrintClub #HandBlockPrint"
    assert post.words["shot_list"] == "Show block\ndip in colour\nstamp"


# ------------------------------------------------------------------------------- Ridhi Notion
def test_ridhi_days_before_the_first_day_are_left_out() -> None:
    doc = ridhi_doc(ridhi_day("December 17, 2026"), ridhi_day("December 18, 2026"))

    assert [p.day for p in cc.read_ridhi_notion(doc, FIRST)] == [date(2026, 12, 18)]


def test_ridhi_brief_becomes_the_script_and_the_hook_loses_its_quotes() -> None:
    post = only(cc.read_ridhi_notion(ridhi_doc(ridhi_day("December 22, 2026")), FIRST))

    assert post.words["hook"] == "Storing linens in plastic?"
    assert post.words["script"] == "8 slides on storage."
    assert post.words["caption"] == "Store them loosely."
    assert (post.purpose, post.pillar, post.slot) == ("educational", "education_care", time(12))


def test_a_ridhi_story_keeps_its_story_text_on_screen_not_as_a_caption() -> None:
    row = ridhi_day(
        "December 20, 2026", **{"Content Format": "Story", "Caption": 'Story text: "Quiz"'}
    )

    post = only(cc.read_ridhi_notion(ridhi_doc(row), FIRST))

    assert post.format == "story"
    assert (post.words["caption"], post.words["on_screen_text"]) == ("", 'Story text: "Quiz"')


def test_a_ridhi_static_post_is_a_single_image() -> None:
    row = ridhi_day("December 25, 2026", **{"Content Format": "Static Post"})

    assert only(cc.read_ridhi_notion(ridhi_doc(row), FIRST)).format == "image"


def test_a_ridhi_row_without_a_date_stops_the_import_naming_it() -> None:
    with pytest.raises(cc.CalendarError, match="'How to store quilts' has no readable date"):
        cc.read_ridhi_notion(ridhi_doc(ridhi_day("someday")), FIRST)


# ------------------------------------------------------------------------------- owner's word rules
def test_an_order_by_story_frame_is_left_out() -> None:
    text = 'Story text: "Packing day" / "Arrives before Christmas" / "Thank you"'

    assert cc.without_order_by(text) == ('Story text: "Packing day" / "Thank you"', 1)


def test_the_story_text_label_stays_when_the_first_frame_goes() -> None:
    text = 'Story text: "Arrives before Christmas" / "Packing day"'

    assert cc.without_order_by(text) == ('Story text: "Packing day"', 1)


def test_an_order_by_sentence_is_left_out() -> None:
    text = "Pack the parcels. Order by Dec 20 to have it in time."

    assert cc.without_order_by(text) == ("Pack the parcels.", 1)


def test_only_the_order_by_frame_goes_when_a_frame_has_several_sentences() -> None:
    text = 'Frames: "Thanks. See you soon" / "Order by Dec 20. Gift wrap free"'

    assert cc.without_order_by(text) == ('Frames: "Thanks. See you soon"', 1)


def test_christmas_delivery_wording_is_left_out() -> None:
    assert cc.without_order_by("Gift guide. Order by [date] for Christmas delivery.")[1] == 1


def test_ordinary_order_words_stay() -> None:
    text = "If you ordered this week, this could be yours.\nOrder yours, printed by hand. Pack it."

    assert cc.without_order_by(text) == (text, 0)


def test_notes_say_what_was_left_out_and_what_to_fill() -> None:
    row = ridhi_day(
        "December 24, 2026",
        **{"Content Format": "Story", "Caption": 'Story text: "[X] parcels" / "Order by [date]"'},
    )
    post = only(cc.read_ridhi_notion(ridhi_doc(row), FIRST))

    notes = stored(post).row["notes"]

    assert "To fill before Verification: the [bracketed] parts." in notes
    assert "Left out on import: order-by and delivery-date wording" in notes


def test_order_by_wording_in_notes_is_left_out_too() -> None:
    row = december_day(18, comment="Shop now. Order by Dec 20 for Christmas delivery.")
    post = only(cc.read_cpc_december(cpc_december_html(row), FIRST))

    notes = stored(post).row["notes"]

    assert "Pinned comment: Shop now." in notes
    assert "Order by" not in notes
    assert "Left out on import" in notes


def test_a_blank_in_notes_asks_to_be_filled() -> None:
    post = only(cc.read_cpc_december(cpc_december_html(december_day(18, props="[ASIN]")), FIRST))

    assert "To fill before Verification" in stored(post).row["notes"]


def test_a_post_without_blanks_or_order_wording_has_no_such_notes() -> None:
    post = only(cc.read_ridhi_notion(ridhi_doc(ridhi_day("December 22, 2026")), FIRST))

    notes = stored(post).row["notes"]

    assert "To fill" not in notes and "Left out" not in notes


# ------------------------------------------------------------------------------- times and slots
@pytest.mark.parametrize(
    ("text", "slot"),
    [
        ("12 PM EST / 9 AM PST", time(12, 0)),
        ("12 AM EST", time(0, 0)),
        ("7:30 PM ET", time(19, 30)),
        ("9 AM PST", time(12, 0)),
        ("", time(12, 0)),
    ],
)
def test_the_posting_slot_is_the_first_eastern_time(text: str, slot: time) -> None:
    assert cc.eastern_slot(text) == slot


def test_a_post_is_stored_at_its_eastern_time_on_the_stores_own_day() -> None:
    html = cpc_january_html([january_day(11)], {})
    post = only(cc.read_cpc_january(html, FIRST))  # 7 PM Eastern

    row = stored(post).row

    assert row["publish_at"] == "2027-01-12T00:00:00+00:00"
    assert row["publish_day"] == "2027-01-11"  # 5 PM in Phoenix, still the 11th


def test_a_post_shows_on_its_stores_own_day_when_that_differs_from_eastern() -> None:
    post = only(cc.read_cpc_january(cpc_january_html([january_day(11)], {}), FIRST))  # 7 PM ET
    stores = {"cpc": {"id": "store-cpc", "timezone": "Asia/Kolkata"}}

    new = stored(post, stores=stores)

    assert new.row["publish_day"] == "2027-01-12"  # 5:30 AM next day in India
    assert step(new, "post")["due_on"] == "2027-01-12"


# ------------------------------------------------------------------------------- steps
def test_idea_and_script_are_done_today_and_the_rest_are_to_do() -> None:
    post = only(cc.read_ridhi_notion(ridhi_doc(ridhi_day("December 29, 2026")), FIRST))

    new = stored(post)

    assert [(s["step"], s["state"]) for s in new.steps] == [
        ("idea", "done"),
        ("script", "done"),
        ("shoot", "todo"),
        ("editing", "todo"),
        ("verification", "todo"),
        ("post", "todo"),
    ]
    assert step(new, "idea")["done_on"] == "2026-12-18"
    assert step(new, "shoot")["done_on"] is None


def test_steps_follow_the_teams_lead_times() -> None:
    post = only(cc.read_ridhi_notion(ridhi_doc(ridhi_day("December 29, 2026")), FIRST))
    expected = workflow.due_dates(date(2026, 12, 29), workflow.lead_times_for("carousel", {}), (7,))

    new = stored(post)

    assert {s["step"]: s["due_on"] for s in new.steps} == {
        k: v.isoformat() for k, v in expected.items()
    }
    assert not any(s["due_by_hand"] for s in new.steps)


def test_the_calendars_shoot_date_is_set_by_hand_and_later_steps_never_come_before_it() -> None:
    html = cpc_january_html([january_day(6)], {"6": "Jan 05 · Factory lead"})
    post = only(cc.read_cpc_january(html, FIRST))

    new = stored(post)

    assert (step(new, "shoot")["due_on"], step(new, "shoot")["due_by_hand"]) == ("2027-01-05", True)
    assert step(new, "editing")["due_on"] == "2027-01-05"
    assert step(new, "verification")["due_on"] == "2027-01-05"
    assert step(new, "post")["due_on"] == "2027-01-06"


def test_an_early_calendar_shoot_date_leaves_later_steps_on_their_own_dates() -> None:
    html = cpc_january_html([january_day(6)], {"6": "Dec 20 · Stylist"})
    post = only(cc.read_cpc_january(html, FIRST))
    automatic = cc.due_dates(post, date(2027, 1, 6), setup())

    new = stored(post)

    assert step(new, "shoot")["due_on"] == "2026-12-20"
    assert step(new, "editing")["due_on"] == automatic["editing"].isoformat()
    assert automatic["editing"] > date(2026, 12, 20)


# ------------------------------------------------------------------------------- safe to repeat
def test_the_same_day_and_title_always_give_the_same_id() -> None:
    doc = ridhi_doc(ridhi_day("December 22, 2026"))

    first = only(cc.read_ridhi_notion(doc, FIRST))
    again = only(cc.read_ridhi_notion(doc, FIRST))

    assert cc.post_id(first) == cc.post_id(again)


def test_the_same_title_on_another_day_or_brand_is_another_post() -> None:
    a = only(cc.read_ridhi_notion(ridhi_doc(ridhi_day("December 22, 2026")), FIRST))
    b = only(cc.read_ridhi_notion(ridhi_doc(ridhi_day("December 23, 2026")), FIRST))

    assert len({cc.post_id(a), cc.post_id(b)}) == 2


def test_a_post_already_stored_is_not_added_again() -> None:
    doc = ridhi_doc(ridhi_day("December 22, 2026"), ridhi_day("December 23, 2026"))
    posts = cc.read_ridhi_notion(doc, FIRST)

    adds = cc.new_posts(posts, setup(), [cc.post_id(posts[0])])

    assert [a.row["publish_day"] for a in adds] == ["2026-12-23"]


def test_every_imported_post_is_marked_as_the_imports_own() -> None:
    post = only(cc.read_ridhi_notion(ridhi_doc(ridhi_day("December 22, 2026")), FIRST))

    row = stored(post).row

    assert row["created_by"] == row["updated_by"] == "import: content calendars"
    assert (row["store_id"], row["workspace_id"]) == ("store-ridhi", "ws-1")


def test_words_longer_than_a_box_stop_the_import_naming_the_day() -> None:
    row = ridhi_day("December 22, 2026", **{"Hook Line": "x" * 1001})
    post = only(cc.read_ridhi_notion(ridhi_doc(row), FIRST))

    with pytest.raises(cc.CalendarError, match="22 Dec 2026: the hook is longer than 1000"):
        stored(post)


# ------------------------------------------------------------------------------- pillars and counts
def test_the_two_new_pillars_are_added_after_the_teams_own() -> None:
    current = [{"key": "craft", "label": "Craft", "colour": None}]

    pillars = cc.pillar_list(current)

    assert [p["key"] for p in pillars or []] == ["craft", "festive", "brand_story"]


def test_pillars_already_there_are_not_added_twice() -> None:
    current = [{"key": "brand_story", "label": "Our story", "colour": "#000000"}]

    pillars = cc.pillar_list(current) or []

    assert [p["key"] for p in pillars] == ["brand_story", "festive"]
    assert pillars[0]["label"] == "Our story"


def test_no_pillar_change_when_the_team_has_both() -> None:
    current = [{"key": k, "label": label, "colour": c} for k, label, c in cc.NEW_PILLARS]

    assert cc.pillar_list(current) is None


def test_the_summary_counts_only_what_would_be_added() -> None:
    doc = ridhi_doc(ridhi_day("December 22, 2026"), ridhi_day("December 23, 2026"))
    posts = cc.read_ridhi_notion(doc, FIRST)
    adds = cc.new_posts(posts, setup(), [cc.post_id(posts[0])])

    counts = cc.summary(posts, adds, TODAY)

    assert (counts["posts_to_add"], counts["already_stored"]) == (1, 1)
    assert counts["by_brand"] == {"ridhi": 1}


def test_the_summary_counts_steps_already_late_on_arrival() -> None:
    soon = only(cc.read_ridhi_notion(ridhi_doc(ridhi_day("December 19, 2026")), FIRST))
    later = only(cc.read_ridhi_notion(ridhi_doc(ridhi_day("January 30, 2027")), FIRST))
    adds = cc.new_posts([soon, later], setup(), [])

    counts = cc.summary([soon, later], adds, TODAY)

    assert counts["posts_late_on_arrival"] == 1
    assert counts["steps_late_on_arrival"] == len(cc.late_steps(adds[0], TODAY)) > 0


def test_a_step_due_today_is_not_late() -> None:
    post = only(cc.read_ridhi_notion(ridhi_doc(ridhi_day("December 19, 2026")), FIRST))
    new = stored(post)
    due = {s["step"]: s["due_on"] for s in new.steps}

    late = cc.late_steps(new, date.fromisoformat(due["verification"]))

    assert "verification" not in late


@pytest.fixture
def lists_db() -> Iterator[FakeDb]:
    fake = FakeDb()
    set_instagram_client(SupabaseClient(CFG, transport=httpx.MockTransport(fake)))
    data.forget_stores()
    yield fake
    set_instagram_client(None)
    data.forget_stores()


def test_the_pillar_save_keeps_the_starting_pillars_and_archives_none(lists_db: FakeDb) -> None:
    pillars = cc.pillar_list(service.lists_page(NOW)["lists"]["pillar"])

    service.save_lists({"pillar": pillars, "lists_version": 0}, cc.BY, NOW)

    rows = [r for r in lists_db.tables["ig_list_item"] if r["kind"] == "pillar"]
    assert len(rows) == len(workflow.STARTING_LISTS["pillar"]) + len(cc.NEW_PILLARS)
    assert not any(r["archived"] for r in rows)


def test_nothing_from_the_clock_is_read() -> None:
    """Today comes from the setup: imported on another day, Idea and Script are done that day."""
    post = only(cc.read_ridhi_notion(ridhi_doc(ridhi_day("December 29, 2026")), FIRST))

    new = stored(post, today=date(2026, 12, 20))

    assert step(new, "script")["done_on"] == "2026-12-20"


# ------------------- moving the sheets' boxes out of Notes (owner, 18 Dec 2026; sheet-gaps plan)
FRAMES = [
    {
        "text": "Official account only",
        "sticker": "Question box: check; never pay.",
        "asset": "static",
    },
    {"text": "Blot first", "sticker": "Poll", "asset": "Macro"},
]


def imported(post: cc.CalendarPost, **changes: Any) -> dict[str, Any]:
    """The post as the import stored it, read back: no boxes filled yet, version 1."""
    row = stored(post).row
    base = {"props": None, "pinned_comment": None, "story_frames": [], "version": 1}
    return {**row, **base, **changes}


def december(**changes: Any) -> cc.CalendarPost:
    return only(cc.read_cpc_december(cpc_december_html(december_day(20, **changes)), FIRST))


def only_move(posts: list[cc.CalendarPost], rows: list[dict[str, Any]]) -> cc.NotesMove:
    moves = cc.notes_moves(posts, rows)
    assert len(moves) == 1
    return moves[0]


def test_props_comment_and_frames_move_into_their_boxes() -> None:
    post = december(stories=FRAMES)

    move = only_move([post], [imported(post)])

    assert move.moved == ("Props", "Pinned comment", "Story frames")
    assert move.change["props"] == "Napkin, water"
    assert move.change["pinned_comment"] == "Which stain worries you most?"
    assert move.change["story_frames"][0] == {
        "text": "Official account only",
        "sticker": "Question box: check; never pay.",
        "asset": "static",
    }


def test_the_moved_lines_leave_notes_and_the_rest_stays() -> None:
    post = december()

    notes = only_move([post], [imported(post)]).change["notes"]

    assert "Props:" not in notes and "Pinned comment:" not in notes
    assert "Story frames:" not in notes
    assert notes.startswith("Product: Napkins\n\nObjective: Saves")
    assert notes.endswith("From: CPC December 2026 content calendar, 20 Dec 2026.")


def test_a_line_the_team_rewrote_stays_in_notes_and_is_listed() -> None:
    post = december()
    row = imported(post)
    row["notes"] = row["notes"].replace("Props: Napkin, water", "Props: Napkin, water, a jug")

    move = only_move([post], [row])

    assert "Props" not in move.moved
    assert ("Props", cc.REWRITTEN) in move.kept
    assert "Props: Napkin, water, a jug" in move.change["notes"]


def test_a_box_the_team_already_filled_is_never_overwritten() -> None:
    post = december()

    move = only_move([post], [imported(post, pinned_comment="Our own pinned comment")])

    assert "pinned_comment" not in move.change
    assert ("Pinned comment", cc.FILLED) in move.kept
    assert "Pinned comment: Which stain worries you most?" in move.change["notes"]


def test_frames_whose_order_by_wording_was_left_out_on_import_stay_in_notes() -> None:
    frames = [{"text": "Last call", "sticker": "Order by Dec 15 for Christmas", "asset": "Wide"}]
    post = december(stories=frames)

    move = only_move([post], [imported(post)])

    assert "story_frames" not in move.change
    assert ("Story frames", cc.NOT_AS_IMPORTED) in move.kept


def test_props_too_long_for_their_box_stay_in_notes() -> None:
    post = december(props="x" * 1001)

    move = only_move([post], [imported(post)])

    assert ("Props", cc.TOO_LONG) in move.kept
    assert "props" not in move.change


@pytest.mark.parametrize(
    "frames",
    [
        [{"text": "Frame", "sticker": "Poll", "asset": "Wide"}] * 11,
        [{"text": "x" * 501, "sticker": "", "asset": ""}],
        [{"text": "Frame", "sticker": "y" * 301, "asset": ""}],
        [{"text": "", "sticker": "Poll", "asset": "Wide"}],
    ],
)
def test_frames_the_box_cannot_hold_stay_in_notes(frames: list[dict[str, str]]) -> None:
    post = december(stories=frames)

    move = only_move([post], [imported(post)])

    assert "story_frames" not in move.change
    assert ("Story frames", cc.FRAME_UNFIT) in move.kept


def test_a_post_the_import_did_not_make_is_untouched() -> None:
    post = december()

    assert cc.notes_moves([post], [imported(post, created_by="asha@example.com")]) == []


def test_a_post_whose_frames_the_files_do_not_match_is_listed_not_skipped() -> None:
    post = december()
    row = imported(post, id="another-post")

    move = only_move([], [row])

    assert move.moved == ()
    assert move.change == {}
    assert ("Story frames", cc.NOT_IN_FILE) in move.kept


def test_frames_in_notes_the_file_gives_no_parts_for_stay_in_notes() -> None:
    post = december(stories=FRAMES)
    row = imported(post)

    move = only_move([replace(post, frames=())], [row])

    assert "story_frames" not in move.change
    assert ("Story frames", cc.NOT_IN_FILE) in move.kept
    assert "Story frames: 1. Official account only" in move.change["notes"]


def test_run_twice_nothing_moves_the_second_time() -> None:
    post = december()
    first = only_move([post], [imported(post)])
    after = imported(post, **first.change, version=2)

    assert cc.notes_moves([post], [after]) == []


def test_a_post_with_none_of_the_three_lines_is_not_listed() -> None:
    post = december(props="", comment="", stories=[])

    assert cc.notes_moves([post], [imported(post)]) == []


def test_a_cpc_january_story_moves_its_pinned_comment_too() -> None:
    row = january_day(
        9, goal="Stories", format="Stories", props="Props: Mug. Pinned comment: Coffee or tea?"
    )
    post = only(cc.read_cpc_january(cpc_january_html([row], {}), FIRST))

    move = only_move([post], [imported(post)])

    assert move.change["pinned_comment"] == "Coffee or tea?"
    assert move.format == "story"


def test_undo_puts_notes_back_only_on_posts_unchanged_since() -> None:
    backup = [
        {"post_id": "p1", "title": "A", "notes": "Props: x", "fields": ["props"], "version": 2},
        {"post_id": "p2", "title": "B", "notes": "Props: y", "fields": ["props"], "version": 2},
    ]

    undo, left = cc.notes_undo(backup, {"p1": 2, "p2": 3})

    assert undo == [("p1", {"notes": "Props: x", "props": "", "version": 2})]
    assert left == ["B"]


def test_undo_clears_only_the_boxes_the_move_filled() -> None:
    backup = [
        {"post_id": "p1", "title": "A", "notes": "n", "fields": ["story_frames"], "version": 2}
    ]

    undo, _ = cc.notes_undo(backup, {"p1": 2})

    assert undo == [("p1", {"notes": "n", "story_frames": [], "version": 2})]
