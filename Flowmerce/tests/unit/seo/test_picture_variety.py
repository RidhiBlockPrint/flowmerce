"""Fresh pictures instead of repeated ones (owner, 2026-12-22, switch SEO_FRESH_PICTURES; services/picture_variety).
No network: the image service, Shopify and Claude's print check are stand-ins, so nothing is spent."""
import pytest

from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.db import all_rows, get, now, run
from flowmerce.modules.seo.integrations import claude, image_gen, shopify
from flowmerce.modules.seo.services import ai_images, ai_jobs, auto_blog, autopilot, blog_scenes, image_prompts, picture_variety
from flowmerce.modules.seo.services.articles import create_article
from tests.fixtures.seo import DRAFT_RESULT, make_topic

CDN = "https://cdn.shopify.com/s/files/"
PASSED = {"faithful": True, "looks_real": True, "problems": ""}
PRODUCTS = {"nap-red": "AIV Napkins Red", "nap-blue": "AIV Napkins Blue", "run-green": "AIV Table Runner Green",
            "cloth-red": "AIV Tablecloth Red", "quilt-rose": "AIV Quilt Rose", "lamp": "AIV Lampshade Oak"}


def photo(handle: str, version: str = "1") -> str:
    return f"{CDN}aiv-{handle}.jpg?v={version}"


def section(heading: str, handle: str, version: str = "1") -> str:
    return (f'<h2>{heading}</h2><p>Words.</p><figure><img src="{photo(handle, version)}" alt="{handle}">'
            f'<figcaption>See the <a href="/products/{handle}">{handle}</a>.</figcaption></figure>')


@pytest.fixture
def shop(ai_env, monkeypatch):
    """A Ridhi catalogue of six products, and an image service that records every prompt it is paid for."""
    for h, title in PRODUCTS.items():
        run("INSERT OR REPLACE INTO products (brand_id, handle, title, url, image_url, product_type, synced_at, source) VALUES (?,?,?,?,?,?,?,?)",
            "ridhi", f"aiv-{h}", title, f"https://ridhiblockprint.com/products/aiv-{h}", photo(h), "Lampshade" if h == "lamp" else "", now(), "test")
    prompts: list[str] = []
    monkeypatch.setattr(config, "seo_fresh_pictures", True)
    monkeypatch.setattr(ai_images, "active", lambda: True)
    monkeypatch.setattr(ai_images, "room", lambda: True)
    monkeypatch.setattr(ai_images, "_download", lambda url: (b"ref", "image/jpeg"))
    monkeypatch.setattr(ai_images, "_check", lambda a, refs, url: PASSED)
    monkeypatch.setattr(ai_images, "check_unavailable", lambda: "")
    monkeypatch.setattr(image_gen, "generate", lambda prompt, *a: prompts.append(prompt) or (b"new", "image/jpeg"))
    monkeypatch.setattr(shopify, "upload_image", lambda *a, **k: f"{CDN}aiv-new-{len(prompts)}.jpg?v=9")
    monkeypatch.setattr(image_prompts, "_style_text", lambda brand_id: "")
    monkeypatch.setattr(image_prompts, "kick", lambda: None)
    yield prompts
    for table in ("article_scenes", "image_generations", "claude_usage", "autopilot_runs"):
        run(f"DELETE FROM {table}")
    run("DELETE FROM articles WHERE title LIKE 'AIV %'")
    run("DELETE FROM products WHERE handle LIKE 'aiv-%'")


def blog(body: str, title: str = "AIV blog", brand: str = "ridhi", image_url: str = "") -> int:
    return create_article(None, brand, {"title": title, "body_html": body, "image_url": image_url}, "claude", "draft")["id"]


def body_of(article_id: int) -> str:
    return get("SELECT body_html FROM articles WHERE id = ?", article_id)["body_html"]


def make_all() -> list[str]:
    out = []
    while (r := blog_scenes.process_next()) != "empty":
        out.append(r)
    return out


# ---------------------------------------------------------------- noticing a repeat

def test_a_photo_another_blog_shows_is_a_repeat_even_with_another_file_version(shop):
    blog(section("Old", "nap-red", version="77"))
    new = blog(section("Napkins", "nap-red") + section("Runner", "run-green"))
    found = picture_variety.repeated_photos(get("SELECT * FROM articles WHERE id = ?", new))
    assert [p["title"] for p in found] == ["AIV Napkins Red"]


def test_the_other_brands_blogs_do_not_count_as_a_repeat(shop):
    blog(section("Old", "nap-red"), brand="cpc")
    assert picture_variety.plan_fresh(blog(section("Napkins", "nap-red"))) == 0


def test_another_blogs_featured_photo_counts_as_a_repeat(shop):
    blog("<p>Words.</p>", image_url=photo("nap-red"))
    assert picture_variety.plan_fresh(blog(section("Napkins", "nap-red"))) == 1


def test_the_new_picture_is_made_from_the_very_photo_it_replaces_even_when_two_products_share_a_name(shop, monkeypatch):
    run("UPDATE products SET title = 'AIV Napkins Red' WHERE handle = 'aiv-nap-blue'")
    sent = []
    monkeypatch.setattr(ai_images, "_download", lambda url: sent.append(url) or (b"ref", "image/jpeg"))
    for h in ("nap-red", "nap-blue"):
        blog(section("Old", h))
        picture_variety.plan_fresh(blog(section("Napkins", h)))
    make_all()
    assert sent == [photo("nap-red"), photo("nap-blue")]


def test_a_blog_without_repeats_or_pictures_is_left_alone(shop):
    assert picture_variety.plan_fresh(blog(section("Napkins", "nap-red"))) == 0
    assert picture_variety.plan_fresh(blog("<p>No pictures.</p>")) == 0


# ---------------------------------------------------------------- the fresh picture

def test_a_repeated_photo_is_swapped_for_a_fresh_picture_and_its_caption_stays(shop):
    blog(section("Old", "nap-red"))
    new = blog(section("Napkins", "nap-red") + section("Runner", "run-green"))
    assert picture_variety.plan_fresh(new) == 1
    assert photo("nap-red") in body_of(new)                       # no gap in the text while the new one is being made
    assert make_all() == ["done"]
    body = body_of(new)
    assert photo("nap-red") not in body and body.count("<img") == 2
    assert body.index("aiv-new-1.jpg") < body.index('/products/nap-red') < body.index("<h2>Runner</h2>")
    assert 'alt="AIV Napkins Red, ' in body
    assert "STRICT RULE" in shop[0] and "clearly different" in shop[0] and "never the product" in shop[0]


def test_planning_twice_never_orders_the_same_picture_twice(shop):
    blog(section("Old", "nap-red"))
    new = blog(section("Napkins", "nap-red"))
    assert [picture_variety.plan_fresh(new), picture_variety.plan_fresh(new)] == [1, 0]
    assert make_all() == ["done"] and picture_variety.plan_fresh(new) == 0


def test_at_most_three_fresh_pictures_a_blog_and_the_rest_become_unused_photos(shop):
    repeated = ("run-green", "cloth-red", "quilt-rose", "nap-red")
    blog("".join(section(h, h) for h in repeated))
    new = blog("".join(section(h, h) for h in repeated))
    assert picture_variety.plan_fresh(new) == 3
    assert photo("nap-red") not in body_of(new) and photo("nap-blue") in body_of(new)      # the fourth, same kind of product
    assert make_all() == ["done"] * 3 and len(shop) == 3
    assert body_of(new).count("<img") == 4


def test_a_live_or_approved_blog_is_never_changed(shop):
    blog(section("Old", "nap-red"))
    new = blog(section("Napkins", "nap-red"))
    run("UPDATE articles SET status = 'approved' WHERE id = ?", new)
    assert picture_variety.plan_fresh(new) == 0 and not picture_variety.use_spare_photo(new, photo("nap-red"))
    assert photo("nap-red") in body_of(new)


def test_switched_off_nothing_is_ordered_and_no_scene_gets_a_touch(shop, monkeypatch):
    monkeypatch.setattr(config, "seo_fresh_pictures", False)
    blog(section("Old", "nap-red"))
    new = blog(section("Napkins", "nap-red"))
    assert picture_variety.plan_fresh(new) == 0
    blog_scenes.plan(new, "ridhi", [{"after_heading": "Napkins", "description": "A laid place.", "alt": "", "products": ["AIV Napkins Red"]}])
    make_all()
    assert "clearly different" not in shop[0] and claude._variety_lines() == []


# ---------------------------------------------------------------- when it cannot be made

@pytest.mark.parametrize("check", [{"faithful": False, "looks_real": True, "problems": "The border changed."},
                                   {"faithful": True, "looks_real": False, "problems": "Melted edge."},
                                   {"skipped": "The print check could not run."}])
def test_a_picture_that_does_not_pass_the_print_check_is_not_used_and_not_paid_for_twice(shop, monkeypatch, check):
    monkeypatch.setattr(ai_images, "_check", lambda a, refs, url: check)
    blog(section("Old", "nap-red"))
    new = blog(section("Napkins", "nap-red"))
    picture_variety.plan_fresh(new)
    assert make_all() == ["failed"] and len(shop) == 1
    assert "aiv-new" not in body_of(new) and photo("nap-blue") in body_of(new)
    assert "/products/aiv-nap-blue" in body_of(new) and "nap-red" not in body_of(new)        # the caption names what is shown
    assert blog_scenes.scenes_of(new)[0]["error"]


def test_the_original_photo_stays_when_no_unused_photo_of_that_kind_is_left(shop, monkeypatch):
    monkeypatch.setattr(ai_images, "active", lambda: False)                                   # AI pictures are off
    blog(section("Old", "run-green"))
    new = blog(section("Runner", "run-green"))
    assert picture_variety.plan_fresh(new) == 0
    assert photo("run-green") in body_of(new) and body_of(new).count("<img") == 1


def test_with_ai_pictures_off_a_repeat_becomes_an_unused_photo_for_free(shop, monkeypatch):
    monkeypatch.setattr(ai_images, "active", lambda: False)
    blog(section("Old", "nap-red"))
    new = blog(section("Napkins", "nap-red"))
    assert picture_variety.plan_fresh(new) == 0 and photo("nap-blue") in body_of(new) and shop == []


def test_a_picture_not_ready_in_time_is_dropped_before_it_costs_anything(shop):
    blog(section("Old", "nap-red"))
    new = blog(section("Napkins", "nap-red"))
    picture_variety.plan_fresh(new)
    picture_variety.settle(new)
    assert photo("nap-blue") in body_of(new)
    assert make_all() == [] and shop == []


def test_a_fresh_picture_is_not_added_when_its_photo_left_the_text_meanwhile(shop, monkeypatch):
    blog(section("Old", "nap-red"))
    new = blog(section("Napkins", "nap-red"))
    picture_variety.plan_fresh(new)

    def slow(*a):      # a person takes the photo out while the picture is being made
        run("UPDATE articles SET body_html = '<h2>Napkins</h2><p>Words.</p>' WHERE id = ?", new)
        shop.append("paid")
        return b"new", "image/jpeg"
    monkeypatch.setattr(image_gen, "generate", slow)
    assert make_all() == ["done"] and "<img" not in body_of(new)
    assert blog_scenes.insert_ready(new, force=True) == 1 and "aiv-new-1.jpg" in body_of(new)   # a person may still add it


# ---------------------------------------------------------------- never pay for a picture that cannot be used

def _one_ordered() -> int:
    blog(section("Old", "nap-red"))
    new = blog(section("Napkins", "nap-red"))
    assert picture_variety.plan_fresh(new) == 1
    return new


def test_a_picture_shopify_does_not_store_is_paid_for_once(shop, monkeypatch):
    new = _one_ordered()

    def refused(*a, **k):
        raise RuntimeError("still processing")
    monkeypatch.setattr(shopify, "upload_image", refused)
    assert make_all() == ["failed"] and len(shop) == 1 and photo("nap-blue") in body_of(new)


def test_a_busy_image_service_is_tried_again_because_nothing_was_paid(shop, monkeypatch):
    new = _one_ordered()

    def busy(*a):
        raise image_gen.ImageGenError("busy", "rate_limit", retryable=True)
    monkeypatch.setattr(image_gen, "generate", busy)
    assert blog_scenes.process_next() == "retry" and photo("nap-red") in body_of(new)


@pytest.mark.parametrize("status", ["in_review", "approved"])
def test_nothing_is_paid_once_the_blog_is_no_longer_being_written(shop, status):
    new = _one_ordered()
    run("UPDATE articles SET status = ? WHERE id = ?", status, new)
    assert make_all() == ["failed"] and shop == [] and photo("nap-red") in body_of(new)


def test_when_the_print_check_cannot_run_an_unused_photo_is_taken_and_nothing_is_paid(shop, monkeypatch):
    waiting = _one_ordered()
    monkeypatch.setattr(ai_images, "check_unavailable", lambda: "The print check is switched off.")
    assert make_all() == ["failed"] and photo("nap-blue") in body_of(waiting)
    blog(section("Old", "run-green"))
    assert picture_variety.plan_fresh(blog(section("Runner", "run-green"))) == 0 and shop == []


def test_the_print_check_is_known_to_be_unavailable_when_off_or_out_of_budget(ai_env, monkeypatch):
    monkeypatch.setattr(ai_images, "settings", lambda: {**ai_images.DEFAULTS, "check": False})
    assert "switched off" in ai_images.check_unavailable()
    monkeypatch.setattr(ai_images, "settings", lambda: ai_images.DEFAULTS)
    monkeypatch.setattr(ai_images.ai_budget, "status", lambda: {"todayUsd": 0.0, "dailyLimitUsd": 20.0})
    assert ai_images.check_unavailable() == ""
    monkeypatch.setattr(ai_images.ai_budget, "status", lambda: {"todayUsd": 20.0, "dailyLimitUsd": 20.0})
    assert "limit is used up" in ai_images.check_unavailable()


def test_making_failed_pictures_again_pays_nothing_when_the_photo_was_already_replaced(shop, users):
    new = _one_ordered()
    picture_variety.settle(new)
    blog_scenes.retry(users["admin"], new)
    assert make_all() == ["failed"] and shop == [] and body_of(new).count("<img") == 1


def test_switching_off_drops_what_was_queued_and_leaves_the_text_alone(shop, monkeypatch):
    new = _one_ordered()
    before = body_of(new)
    monkeypatch.setattr(config, "seo_fresh_pictures", False)
    assert make_all() == ["failed"] and shop == [] and body_of(new) == before


# ---------------------------------------------------------------- the same photo twice in one blog, and revisions

def test_a_photo_shown_twice_in_one_blog_stays_once_and_the_other_copy_is_replaced(shop):
    new = blog(section("Napkins", "nap-red") + section("Again", "nap-red"))
    assert [picture_variety.plan_fresh(new), picture_variety.plan_fresh(new)] == [1, 0]
    assert make_all() == ["done"]
    assert body_of(new).count(photo("nap-red")) == 1 and body_of(new).count("<img") == 2
    assert picture_variety.plan_fresh(new) == 0


def test_both_copies_are_replaced_when_another_blog_shows_the_photo_too(shop):
    blog(section("Old", "nap-red"))
    new = blog(section("Napkins", "nap-red") + section("Again", "nap-red"))
    assert picture_variety.plan_fresh(new) == 2 and make_all() == ["done", "done"]
    assert photo("nap-red") not in body_of(new) and len({sc["touch"] for sc in blog_scenes.scenes_of(new)}) == 2


def _revise(monkeypatch, article_id: int, new_body: str) -> None:
    a = get("SELECT * FROM articles WHERE id = ?", article_id)
    run("UPDATE articles SET primary_keyword = 'aiv napkins' WHERE id = ?", article_id)
    notes = {"secondary_keywords": [], "needs_confirmation": [], "recommendations": [], "technical_checks": [], "sources": [],
             "next_article": "", "image_brief": ""}
    monkeypatch.setattr(claude, "revise_draft", lambda *x: ({**DRAFT_RESULT, "title": a["title"], "image_url": "", "notes": notes,
                                                            "body_html": DRAFT_RESULT["body_html"] + new_body}, "m"))
    job, _ = ai_jobs.create_job(None, "ridhi", "content_revision", {"article_id": article_id, "base_version": a["version"], "instructions": "Shorter."})
    ai_jobs.run_pending()
    assert get("SELECT status, error FROM ai_jobs WHERE id = ?", job["id"]) == {"status": "succeeded", "error": None}


def test_a_repeated_photo_a_revision_brings_in_is_noticed(shop, monkeypatch):
    blog(section("Old", "nap-red"))
    new = blog(section("Runner", "run-green"))
    _revise(monkeypatch, new, section("Napkins", "nap-red"))
    assert [f["replaces_url"] for f in _fresh_of(new)] == [photo("nap-red")]


def test_a_fresh_picture_a_revision_drops_goes_back_under_its_heading(shop, monkeypatch):
    new = _one_ordered()
    make_all()
    _revise(monkeypatch, new, "<h2>Napkins</h2><p>New words.</p><h2>End</h2><p>Bye.</p>")
    body = body_of(new)
    assert body.index("<h2>Napkins</h2>") < body.index("aiv-new-1.jpg") < body.index("<h2>End</h2>") and len(shop) == 1


@pytest.mark.parametrize(("status", "live"), [("published", 1), ("approved", 0)])
def test_a_revision_of_a_live_or_approved_blog_never_touches_its_pictures(shop, monkeypatch, status, live):
    blog(section("Old", "nap-red"))
    new = blog(section("Napkins", "nap-red"))
    run("UPDATE articles SET status = ?, shopify_published = ? WHERE id = ?", status, live, new)
    _revise(monkeypatch, new, section("Napkins", "nap-red"))
    assert get("SELECT status FROM articles WHERE id = ?", new)["status"] == "draft"        # it looks like a new blog again
    assert _fresh_of(new) == [] and photo("nap-red") in body_of(new)


def test_a_live_blog_back_in_draft_is_left_alone_by_every_step(shop):
    new = _one_ordered()
    run("UPDATE articles SET shopify_published = 1 WHERE id = ?", new)
    assert make_all() == ["failed"] and shop == [] and photo("nap-red") in body_of(new)


def test_a_photo_that_comes_back_after_its_replacement_is_noticed_again(shop):
    new = _one_ordered()
    make_all()
    run("UPDATE articles SET body_html = body_html || ? WHERE id = ?", section("Back", "nap-red"), new)
    assert picture_variety.plan_fresh(new) == 1 and make_all() == ["done"]
    assert photo("nap-red") not in body_of(new) and body_of(new).count("<img") == 2


def test_the_second_copy_is_the_one_replaced_and_belongs_to_its_own_section(shop):
    new = blog(section("Napkins", "nap-red") + section("Again", "nap-red"))
    picture_variety.plan_fresh(new)
    assert _fresh_of(new)[0]["after_heading"] == "Again"
    make_all()
    body = body_of(new)
    assert body.index(photo("nap-red")) < body.index("<h2>Again</h2>") < body.index("aiv-new-1.jpg")


def test_nothing_is_paid_or_changed_when_a_person_already_removed_the_extra_copy(shop):
    new = blog(section("Napkins", "nap-red") + section("Again", "nap-red"))
    picture_variety.plan_fresh(new)
    run("UPDATE articles SET body_html = ? WHERE id = ?", section("Napkins", "nap-red"), new)
    assert make_all() == ["failed"] and shop == [] and photo("nap-red") in body_of(new)


def test_a_dropped_picture_does_not_take_the_place_of_the_copy_that_stays(shop, monkeypatch):
    new = blog(section("Napkins", "nap-red") + section("Again", "nap-red"))
    picture_variety.plan_fresh(new)
    make_all()
    _revise(monkeypatch, new, section("Napkins", "nap-red") + "<h2>Again</h2><p>New words.</p>")
    body = body_of(new)
    assert photo("nap-red") in body and body.index("<h2>Again</h2>") < body.index("aiv-new-1.jpg")


# ---------------------------------------------------------------- a different touch each time

def test_the_same_product_gets_another_touch_in_the_next_blog(shop):
    blog(section("Old", "nap-red"))
    touches = []
    for i in range(3):
        new = blog(section("Napkins", "nap-red"), title=f"AIV blog {i}")
        picture_variety.plan_fresh(new)
        make_all()
        touches.append(blog_scenes.scenes_of(new)[0]["touch"])
    assert len(set(touches)) == 3 and "" not in touches


def test_two_products_repeated_in_one_blog_do_not_get_the_same_touch(shop):
    blog(section("Old", "nap-red") + section("Old 2", "run-green"))
    new = blog(section("Napkins", "nap-red") + section("Runner", "run-green"))
    picture_variety.plan_fresh(new)
    make_all()
    assert len({sc["touch"] for sc in blog_scenes.scenes_of(new)}) == 2


def test_scenes_repeating_a_product_in_one_blog_all_look_different_and_the_first_is_left_as_planned(shop):
    new = blog("".join(f"<h2>Part {i}</h2><p>Words.</p>" for i in range(5)))
    blog_scenes.plan(new, "ridhi", [{"after_heading": f"Part {i}", "description": "The laid place.", "alt": "Kept alt", "products": ["AIV Napkins Red"]}
                                    for i in range(5)])
    make_all()
    scenes = blog_scenes.scenes_of(new)
    assert scenes[0]["touch"] == "" and len({sc["touch"] for sc in scenes[1:]}) == 4
    assert "Camera:" in shop[1] and "Setting:" not in shop[1]           # the article decides where a planned scene is
    assert {sc["alt_text"] for sc in scenes} == {"Kept alt"}


def test_a_scene_of_another_product_gets_no_touch(shop):
    new = blog("<h2>A</h2><p>Words.</p><h2>B</h2><p>Words.</p>")
    blog_scenes.plan(new, "ridhi", [{"after_heading": h, "description": "At home.", "alt": "", "products": [t]}
                                    for h, t in (("A", "AIV Napkins Red"), ("B", "AIV Lampshade Oak"))])
    make_all()
    assert [sc["touch"] for sc in blog_scenes.scenes_of(new)] == ["", ""]


def test_a_touch_never_names_a_textile_the_picture_would_then_need():
    for t in picture_variety.TOUCHES:
        assert blog_scenes.kinds_named(f"{t.camera}. {t.setting}. {t.alt}") == set(), t.key
    assert len({t.key for t in picture_variety.TOUCHES}) == len(picture_variety.TOUCHES) >= 8     # one for each picture of a blog


def test_a_fresh_picture_is_told_not_to_make_up_what_the_product_photo_does_not_show(shop):
    """Real samples, 22 Dec 2026: an invented striped border and a large blank patch."""
    _one_ordered()
    make_all()
    assert picture_variety.AS_PHOTOGRAPHED in shop[0]
    planned = picture_variety.look_line({"touch": "close-up", "replaces_url": ""})
    assert planned and picture_variety.AS_PHOTOGRAPHED not in planned      # a planned scene lays the cloth as the article says


def test_no_touch_asks_for_a_border_or_an_edge_the_photo_may_not_show():
    for t in picture_variety.TOUCHES:
        assert not {"border", "edge", "hem"} & set(f"{t.camera} {t.setting} {t.alt}".replace(",", "").split()), t.key


# ---------------------------------------------------------------- inside the pipeline

def test_photos_flowmerce_adds_itself_are_ones_no_other_blog_shows(shop):
    blog(section("Old", "nap-red") + section("Old 2", "nap-blue"))
    new = blog("<h2>Napkins</h2><p>AIV napkins.</p>", title="AIV Napkins Red Blue")
    auto_blog.add_inline_images(new, 1)
    assert "aiv-nap-" not in body_of(new) and body_of(new).count("<img") == 1


def test_a_repeated_photo_is_not_added_back_because_the_text_links_to_its_product(shop):
    blog(section("Old", "nap-red"))
    new = blog('<h2>Napkins</h2><p>See the <a href="https://ridhiblockprint.com/products/aiv-nap-red">napkins</a>.</p>')
    auto_blog.add_inline_images(new, 1)
    assert "<img" in body_of(new) and photo("nap-red") not in body_of(new)


def _draft(monkeypatch, run_it: bool):
    blog(section("Old", "nap-red"))
    monkeypatch.setattr(auto_blog, "settings", lambda: {**auto_blog.DEFAULTS, "inlineImages": 1})
    tid = make_topic()
    monkeypatch.setattr(claude, "generate_draft", lambda *a: ({**DRAFT_RESULT, "body_html": DRAFT_RESULT["body_html"] + section("Napkins", "nap-red"), "image_url": "",
        "notes": {"secondary_keywords": [], "needs_confirmation": [], "recommendations": [], "technical_checks": [], "sources": [],
                  "next_article": "", "image_brief": ""}}, "m"))
    job, _ = ai_jobs.create_job(None, "ridhi", "content_generation", {"topic_id": tid})
    if run_it:
        run("INSERT INTO autopilot_runs (brand_id, status, step, draft_job_id, created_at, updated_at) VALUES ('ridhi', 'running', 'draft', ?, ?, ?)",
            job["id"], now(), now())
    ai_jobs.run_pending()
    return get("SELECT * FROM articles WHERE topic_id = ?", tid)


def _fresh_of(article_id: int) -> list:
    return all_rows("SELECT * FROM article_scenes WHERE article_id = ? AND replaces_url != ''", article_id)


def test_a_draft_someone_asked_for_is_checked_at_once(shop, monkeypatch):
    assert len(_fresh_of(_draft(monkeypatch, run_it=False)["id"])) == 1


def test_an_automatic_blog_is_checked_after_claudes_revision_and_waits_for_the_picture(shop, monkeypatch):
    a = _draft(monkeypatch, run_it=True)
    assert _fresh_of(a["id"]) == []                                     # Claude may still change the text
    r = get("SELECT * FROM autopilot_runs WHERE status = 'running'")
    autopilot._image_then_finish(r, a["id"], "Written.")
    assert len(_fresh_of(a["id"])) == 1 and blog_scenes.still_working(a["id"], now())


def test_an_automatic_blog_finished_without_its_picture_does_not_keep_the_repeat(shop, monkeypatch):
    a = _draft(monkeypatch, run_it=True)
    r = get("SELECT * FROM autopilot_runs WHERE status = 'running'")
    autopilot._image_then_finish(r, a["id"], "Written.")
    monkeypatch.setattr(autopilot, "approve_article", lambda *args: True)
    autopilot._finish_auto({**r, "source": "button"}, a["id"], "Written.")
    assert photo("nap-red") not in body_of(a["id"]) and [f["status"] for f in _fresh_of(a["id"])] == ["failed"]


def test_the_writer_is_told_to_vary_the_pictures_while_it_is_on(shop):
    assert claude._variety_lines() == [claude.VARIETY_RULE]
