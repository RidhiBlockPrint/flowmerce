"""Picture-led blogs (owner request 2026-11-30: "more images with less content", for marketing emails too): 600-900 words,
five product photos in the body, and 2-3 AI lifestyle scenes made by the image API and put under their headings
(services/blog_scenes.py). No network: Claude, the image API and Shopify are replaced by stand-ins."""
import pytest

from flowmerce.modules.seo.db import all_rows, get, now, run
from flowmerce.modules.seo.integrations import claude, image_gen, shopify
from flowmerce.modules.seo.services import ai_images, ai_jobs, ai_results, answer_checks, blog_scenes, image_prompts
from tests.fixtures.seo import DRAFT_RESULT, make_topic

PIC = "https://cdn.shopify.com/s/files/ait-scene-{n}.jpg"
BODY = ("<p>Ait linen care is simple when you know three things, and this guide covers them with photos of each step "
        "so you can see what to do before you start.</p>"
        "<h2>How to wash it</h2><p>Cold water and a mild soap keep the colours.</p>"
        "<h2>How to dry it</h2><p>Dry it flat in the shade.</p>"
        "<h2>Frequently asked questions</h2><h3>Can it be ironed?</h3><p>Yes, on the reverse.</p>")
SCENES = [{"after_heading": "How to dry it", "description": "Linen drying flat on a shaded veranda, morning light.", "alt": "Linen drying flat in the shade", "products": ["AIT Pic product 1"]},
          {"after_heading": "How to wash it", "description": "Hands rinsing printed cotton in a basin.", "alt": "Hands rinsing printed cotton", "products": ["AIT Pic product 2"]}]


def _notes(**extra):
    return {"secondary_keywords": [], "needs_confirmation": [], "recommendations": [], "technical_checks": [], "sources": [],
            "next_article": "", "image_brief": "", **extra}


@pytest.fixture
def pics(ai_env, monkeypatch):
    """Six synced product photos, and an image API, Shopify Files and a brand style that answer without the network."""
    for i in range(6):
        run("INSERT OR REPLACE INTO products (brand_id, handle, title, url, image_url, product_type, synced_at, source) VALUES (?,?,?,?,?,?,?,?)",
            "ridhi", f"ait-pic-{i}", f"AIT Pic product {i}", f"https://ridhiblockprint.com/products/ait-pic-{i}",
            f"https://cdn.shopify.com/s/files/ait-pic-{i}.jpg", "Tablecloth", now(), "test")
    made = []
    monkeypatch.setattr(ai_images, "active", lambda: True)
    monkeypatch.setattr(ai_images, "room", lambda: True)
    monkeypatch.setattr(image_gen, "generate", lambda prompt, refs, ratio, w, h: made.append(prompt) or (b"\xff\xd8\xff fake", "image/jpeg"))
    monkeypatch.setattr(image_gen, "model", lambda: "test-model")
    monkeypatch.setattr(shopify, "upload_image", lambda b, data, name, mime, alt="": PIC.format(n=len(made)))
    monkeypatch.setattr(image_prompts, "_style_text", lambda brand_id: "Soft window light, cream and indigo.")
    monkeypatch.setattr(image_prompts, "kick", lambda: None)
    monkeypatch.setattr(ai_images, "_download", lambda url: (b"\xff\xd8\xff ref", "image/jpeg"))
    yield made
    run("DELETE FROM article_scenes")
    run("DELETE FROM image_generations")
    run("DELETE FROM claude_usage")
    run("DELETE FROM products WHERE handle LIKE 'ait-pic-%'")


def _write_draft(monkeypatch, notes):
    tid = make_topic()
    monkeypatch.setattr(claude, "generate_draft", lambda *a: ({**DRAFT_RESULT, "body_html": BODY, "image_url": "", "notes": notes}, "m"))
    ai_jobs.create_job(None, "ridhi", "content_generation", {"topic_id": tid})
    ai_jobs.run_pending()
    return get("SELECT * FROM articles WHERE topic_id = ?", tid)


def test_a_claude_draft_gets_five_product_photos_and_its_lifestyle_scenes_queued(pics, monkeypatch):
    a = _write_draft(monkeypatch, _notes(scenes=SCENES))
    assert a["body_html"].count("<img") >= 5                                    # topped up from the store's product photos
    rows = blog_scenes.scenes_of(a["id"])
    assert [r["status"] for r in rows] == ["queued", "queued"] and rows[0]["after_heading"] == "How to dry it"


def test_a_made_scene_is_also_saved_to_dropbox(pics, monkeypatch):
    # Owner request 2026-12-01: a copy of every AI picture goes to a Dropbox folder for the team.
    from flowmerce.modules.seo.services import dropbox_archive
    saved = []
    monkeypatch.setattr(dropbox_archive, "archive", lambda brand_id, name, data: saved.append((brand_id, name, data)) or "/x")
    _write_draft(monkeypatch, _notes(scenes=SCENES))
    assert blog_scenes.process_next() == "done"
    assert len(saved) == 1 and saved[0][0] == "ridhi" and saved[0][1].endswith("-scene-1.jpg") and saved[0][2] == bytes([0xFF, 0xD8, 0xFF]) + b" fake"


def test_a_dropbox_failure_never_stops_a_scene(pics, monkeypatch):
    import httpx

    from flowmerce.modules.seo.config import config
    from flowmerce.modules.seo.integrations import dropbox
    for k, v in (("dropbox_app_key", "k"), ("dropbox_app_secret", "s"), ("dropbox_refresh_token", "r")):
        monkeypatch.setattr(config, k, v)
    monkeypatch.setattr(httpx, "post", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("down")))
    dropbox.reset()
    a = _write_draft(monkeypatch, _notes(scenes=SCENES))
    try:
        assert blog_scenes.process_next() == "done"                                       # Dropbox is down; the blog does not care
        assert get("SELECT status FROM article_scenes WHERE article_id = ? ORDER BY position LIMIT 1", a["id"])["status"] in ("ready", "queued")
        assert get("SELECT status FROM integration_status WHERE key = 'dropbox' AND brand_id = 'ridhi'")["status"] == "error"
    finally:
        run("DELETE FROM integration_status WHERE key = 'dropbox'")
        dropbox.reset()


def test_a_made_scene_goes_under_its_own_heading_while_the_article_is_a_draft(pics, monkeypatch):
    a = _write_draft(monkeypatch, _notes(scenes=SCENES))
    v = a["version"]
    assert blog_scenes.process_next() == "done"
    b = get("SELECT * FROM articles WHERE id = ?", a["id"])
    url = PIC.format(n=1)
    dry, faq = b["body_html"].index("<h2>How to dry it</h2>"), b["body_html"].index("<h2>Frequently asked questions</h2>")
    assert dry < b["body_html"].index(url) < faq                               # at the end of its own section
    assert 'alt="Linen drying flat in the shade"' in b["body_html"] and b["status"] == "draft" and b["version"] == v + 1
    assert "naming no real product" not in pics[0] and "Linen drying flat on a shaded veranda" in pics[0]
    assert "no words" in pics[0].lower() or "Do not include any words" in pics[0]
    assert get("SELECT kind, ok FROM image_generations WHERE article_id = ?", a["id"]) == {"kind": "scene", "ok": 1}
    assert blog_scenes.process_next() == "done" and blog_scenes.process_next() == "empty"
    assert blog_scenes.public(a["id"])["scenes"][1]["inArticle"] is True


def test_an_approved_article_keeps_its_text_and_the_picture_waits_for_a_person(pics, monkeypatch, users):
    a = _write_draft(monkeypatch, _notes(scenes=SCENES[:1]))
    run("UPDATE articles SET status = 'approved', approved_hash = content_hash WHERE id = ?", a["id"])
    assert blog_scenes.process_next() == "done"
    b = get("SELECT * FROM articles WHERE id = ?", a["id"])
    assert PIC.format(n=1) not in b["body_html"] and b["status"] == "approved"
    assert blog_scenes.public(a["id"])["scenes"][0]["inArticle"] is False
    assert blog_scenes.insert_ready(a["id"], users["admin"], force=True) == 1    # "Add to the article"
    assert PIC.format(n=1) in get("SELECT body_html FROM articles WHERE id = ?", a["id"])["body_html"]


def test_a_revision_keeps_the_articles_own_scene_picture(pics, monkeypatch):
    a = _write_draft(monkeypatch, _notes(scenes=SCENES[:1]))
    blog_scenes.process_next()
    body = get("SELECT body_html FROM articles WHERE id = ?", a["id"])["body_html"]
    own = frozenset(r["image_url"] for r in all_rows("SELECT image_url FROM article_scenes WHERE article_id = ?", a["id"]))
    kept = ai_results.check_against_store("ridhi", {"body_html": body, "notes": {}}, own)
    assert PIC.format(n=1) in kept["body_html"]
    dropped = ai_results.check_against_store("ridhi", {"body_html": body, "notes": {}})
    assert PIC.format(n=1) not in dropped["body_html"]                          # without it, a foreign picture would be removed


def test_a_worker_without_scenes_still_works_and_scenes_are_capped():
    clean = ai_results._validate_notes(_notes())
    assert clean["scenes"] == []
    many = ai_results._validate_notes(_notes(scenes=[{"after_heading": "", "description": f"Scene {i}", "alt": ""} for i in range(6)]))
    assert len(many["scenes"]) == 5                                            # up to 5 scenes: with product photos, 7-8 pictures
    with pytest.raises(ai_results.ResultError):
        ai_results._validate_notes(_notes(scenes=[{"description": "x", "where": "nowhere"}]))


def test_a_too_long_picture_alt_is_shortened_and_the_paid_draft_is_kept(pics, monkeypatch):
    # 7 Dec 2026: a Ridhi draft was thrown away because one scene's alt text, naming long product titles, ran past 250.
    long_alt = "AIT Pic product 1 hand block printed cotton tablecloth in indigo with matching napkins, " * 4
    a = _write_draft(monkeypatch, _notes(scenes=[{**SCENES[0], "alt": long_alt}]))
    assert a is not None and a["status"] == "draft"
    alt = blog_scenes.scenes_of(a["id"])[0]["alt_text"]
    assert len(alt) <= claude.SCENE_ALT_MAX and alt.endswith("…") and alt.startswith("AIT Pic product 1 hand")


def test_picture_text_is_cut_at_a_word_and_only_when_too_long():
    scene = {"after_heading": "", "description": "Linen on a line. " * 60, "alt": "x" * claude.SCENE_ALT_MAX, "products": []}
    out = ai_results._validate_notes(_notes(scenes=[scene]))["scenes"][0]
    assert out["alt"] == "x" * claude.SCENE_ALT_MAX                               # exactly at the limit: kept whole
    assert len(out["description"]) <= claude.SCENE_DESCRIPTION_MAX and out["description"].endswith("line…")
    assert ai_results.cut_at_word("one two three", 9) == "one two…"
    assert ai_results.cut_at_word("a" * 20, 10) == "a" * 9 + "…"            # one long word: cut inside it
    with pytest.raises(ai_results.ResultError):                                    # shortening never lets unsafe markup through
        ai_results._validate_notes(_notes(scenes=[{**scene, "alt": "<script>x</script>" * 30}]))


def test_claude_is_told_the_picture_text_limits():
    assert f"at most {claude.SCENE_ALT_MAX} characters" in claude.NOTES_RULES
    assert f"at most {claude.SCENE_DESCRIPTION_MAX} characters" in claude.NOTES_RULES


def test_scenes_wait_while_automatic_images_are_off(pics, monkeypatch):
    a = _write_draft(monkeypatch, _notes(scenes=SCENES))
    assert blog_scenes.still_working(a["id"], now()) is True
    monkeypatch.setattr(ai_images, "active", lambda: False)
    assert blog_scenes.still_working(a["id"], now()) is False                  # a blog is not held up when images are off
    assert blog_scenes.process_next() == "empty"


def test_a_failed_picture_is_tried_again_then_left_for_a_person(pics, monkeypatch):
    a = _write_draft(monkeypatch, _notes(scenes=SCENES[:1]))

    def boom(*a, **k):
        raise image_gen.ImageGenError("rate limited", "rate_limit", retryable=True)
    monkeypatch.setattr(image_gen, "generate", boom)
    assert blog_scenes.process_next() == "retry"
    run("UPDATE article_scenes SET next_at = NULL, attempts = ? WHERE article_id = ?", blog_scenes.MAX_ERRORS, a["id"])
    assert blog_scenes.process_next() == "failed"
    assert blog_scenes.public(a["id"])["scenes"][0]["status"] == "failed"


def test_placing_a_picture_when_its_heading_is_not_found_puts_it_before_the_faq():
    out = blog_scenes.place(BODY, "A heading that is not there", "<figure>X</figure>")
    assert out.index("<figure>X</figure>") < out.index("<h2>Frequently asked questions</h2>")
    assert out.index("<figure>X</figure>") > out.index("<h2>How to dry it</h2>")


def test_the_quality_check_wants_600_to_900_words_and_seven_pictures():
    words = lambda n: "<p>" + " ".join(["word"] * n) + "</p>"   # noqa: E731
    long = answer_checks.check({"title": "T", "primary_keyword": "word", "body_html": words(1100)}, "Ridhi Block Print")
    length = next(c for c in long["groups"]["fields"]["checks"] if c["id"] == "length")
    assert not length["ok"] and "Shorten" in length["fix"]
    ok = answer_checks.check({"title": "T", "primary_keyword": "word", "body_html": words(700)}, "Ridhi Block Print")
    assert next(c for c in ok["groups"]["fields"]["checks"] if c["id"] == "length")["ok"]
    pictures = next(c for c in ok["groups"]["llmo"]["checks"] if c["id"] == "images")
    assert not pictures["ok"] and "at least 7 pictures" in pictures["fix"]


# ---------------------------------------------------------------- 7-8 pictures telling the title's journey (2026-11-30)

JOURNEY = ("<p>Ait answer paragraph with enough words to stand as the short answer at the top of this test article here.</p>"
           "<h2>Choose the cloth</h2><p>Pick the size.</p>"
           "<h2>Lay the table</h2><p>Start with the cloth.</p>"
           "<h2>Add the napkins</h2><p>Fold them simply.</p>"
           "<h2>Light the candles</h2><p>Keep them low.</p>"
           "<h2>Frequently asked questions</h2><h3>Can it be washed?</h3><p>Yes.</p>")


def test_a_blog_is_filled_to_eight_pictures_one_per_section_and_never_into_the_faq(pics, monkeypatch):
    tid = make_topic()
    monkeypatch.setattr(claude, "generate_draft", lambda *a: ({**DRAFT_RESULT, "body_html": JOURNEY, "image_url": "", "notes": _notes(
        scenes=[{"after_heading": "Light the candles", "description": "Candles lit on a laid table at dusk.", "alt": "Candles on a laid table", "products": ["AIT Pic product 1"]}])}, "m"))
    ai_jobs.create_job(None, "ridhi", "content_generation", {"topic_id": tid})
    ai_jobs.run_pending()
    a = get("SELECT * FROM articles WHERE topic_id = ?", tid)
    body = a["body_html"]
    assert body.count("<img") == 6                                              # 6 synced products; 1 more picture comes as a scene (target 8)
    for head, nxt in (("Choose the cloth", "Lay the table"), ("Lay the table", "Add the napkins"), ("Add the napkins", "Light the candles")):
        seg = body[body.index(f"<h2>{head}</h2>"):body.index(f"<h2>{nxt}</h2>")]
        assert "<img" in seg, head                                              # every section of the journey gets a picture
    candles = body[body.index("<h2>Light the candles</h2>"):body.index("<h2>Frequently asked questions</h2>")]
    assert "<img" not in candles                                                # kept for its lifestyle scene
    assert "<img" not in body[body.index("<h2>Frequently asked questions</h2>"):].split("</p>")[0]   # nothing at the top of the FAQ
    assert blog_scenes.process_next() == "done"
    body = get("SELECT body_html FROM articles WHERE id = ?", a["id"])["body_html"]
    candles = body[body.index("<h2>Light the candles</h2>"):body.index("<h2>Frequently asked questions</h2>")]
    assert PIC.format(n=1) in candles and body.count("<img") == 7


def test_a_scene_that_cannot_be_made_is_replaced_by_a_product_photo(pics, monkeypatch):
    tid = make_topic()
    monkeypatch.setattr(claude, "generate_draft", lambda *a: ({**DRAFT_RESULT, "body_html": JOURNEY, "image_url": "", "notes": _notes(
        scenes=[{"after_heading": "Light the candles", "description": "Candles at dusk.", "alt": "Candles", "products": ["AIT Pic product 1"]}])}, "m"))
    ai_jobs.create_job(None, "ridhi", "content_generation", {"topic_id": tid})
    ai_jobs.run_pending()
    a = get("SELECT * FROM articles WHERE topic_id = ?", tid)
    run("INSERT OR REPLACE INTO products (brand_id, handle, title, url, image_url, product_type, synced_at, source) VALUES (?,?,?,?,?,?,?,?)",
        "ridhi", "ait-pic-9", "AIT Pic product 9", "https://ridhiblockprint.com/products/ait-pic-9", "https://cdn.shopify.com/s/files/ait-pic-9.jpg", "Candle", now(), "test")

    def refused(*a, **k):
        raise image_gen.ImageGenError("the prompt was refused", "refused", retryable=False)
    monkeypatch.setattr(image_gen, "generate", refused)
    assert blog_scenes.process_next() == "failed"
    body = get("SELECT body_html FROM articles WHERE id = ?", a["id"])["body_html"]
    candles = body[body.index("<h2>Light the candles</h2>"):body.index("<h2>Frequently asked questions</h2>")]
    assert "<img" in candles and body.count("<img") == 7                         # the empty section got a product photo instead


def test_strict_rule_only_our_products_and_never_a_picture_without_one(pics, monkeypatch):
    """Owner rule 2026-12-02: pictures show only our own catalogue products and prints."""
    a = _write_draft(monkeypatch, _notes(scenes=SCENES[:1]))
    assert blog_scenes.process_next() == "done"
    assert "STRICT RULE" in pics[-1] and "AIT Pic product 1" in pics[-1] and "Do NOT add any other fabric" in pics[-1] and "tassels" in pics[-1]
    run("DELETE FROM article_scenes")
    blog_scenes.plan(a["id"], "ridhi", [{"after_heading": "How to dry it", "description": "A sunny garden.", "alt": "", "products": []}])
    run("UPDATE articles SET body_html = ? WHERE id = ?", BODY, a["id"])      # no product links to fall back on
    n = len(pics)
    assert blog_scenes.process_next() == "failed" and len(pics) == n            # nothing made, nothing spent
    assert "strict rule" in blog_scenes.scenes_of(a["id"])[0]["error"]


def test_a_made_picture_nobody_wants_can_be_discarded_and_is_never_put_back(pics, monkeypatch, users):
    a = _write_draft(monkeypatch, _notes(scenes=SCENES[:1]))
    run("UPDATE articles SET status = 'approved', approved_hash = content_hash WHERE id = ?", a["id"])
    assert blog_scenes.process_next() == "done"
    sc = blog_scenes.public(a["id"])["scenes"][0]
    assert sc["status"] == "ready" and sc["inArticle"] is False
    blog_scenes.discard(users["admin"], a["id"], sc["id"])
    assert blog_scenes.public(a["id"])["scenes"] == []
    assert blog_scenes.insert_ready(a["id"], users["admin"], force=True) == 0   # "Add made pictures" has nothing to add
    assert get("SELECT 1 FROM audit_log WHERE action = 'article.scene_discarded'") is not None


def test_a_picture_in_the_text_or_being_made_is_not_discarded(pics, monkeypatch, users):
    from flowmerce.modules.seo.util import HttpError
    a = _write_draft(monkeypatch, _notes(scenes=SCENES[:2]))
    blog_scenes.process_next()                     # a draft: the made picture goes into the text
    made, waiting = blog_scenes.public(a["id"])["scenes"]
    assert made["inArticle"] is True
    with pytest.raises(HttpError, match="in the text"):
        blog_scenes.discard(users["admin"], a["id"], made["id"])
    run("UPDATE article_scenes SET status = 'working' WHERE id = ?", waiting["id"])
    with pytest.raises(HttpError, match="being made"):
        blog_scenes.discard(users["admin"], a["id"], waiting["id"])


# ---------------------------------------------------------------- owner, 2026-12-05: no more plain green tablecloths

GREEN = [("ait-cov-cloth", "Cotton Block Print Tablecloth - Agate Green"), ("ait-cov-cloth2", "Cotton Printed Tablecloth - Camellia Pink"),
         ("ait-cov-nap", "Cotton Cloth Napkins - Agate Green"), ("ait-cov-run", "Cotton Block Print Table Runner - Agate Green")]
OLD_PLAN = ("The finished result in the evening: a full dining table laid with a plain green cloth, a second-green runner, folded green "
            "napkins with a rosemary sprig at each place, a low evergreen centerpiece and lit candles; no printed patterns.")


@pytest.fixture
def green():
    for h, title in GREEN:
        run("INSERT OR REPLACE INTO products (brand_id, handle, title, url, image_url, product_type, synced_at, source) VALUES (?,?,?,?,?,?,?,?)",
            "ridhi", h, title, f"https://ridhiblockprint.com/products/{h}", f"https://cdn.shopify.com/s/files/{h}.jpg", "", now(), "test")
    yield {"brand_id": "ridhi", "title": "8 Christmas Table Ideas for a Green Holiday Table", "body_html": ""}
    run("DELETE FROM products WHERE handle LIKE 'ait-cov-%'")


def test_old_plain_cloth_wording_is_taken_out_of_a_picture_plan():
    t = blog_scenes.clean_description(OLD_PLAN)
    assert "plain" not in t and "no printed patterns" not in t
    assert "laid with a green cloth" in t and t.endswith("lit candles.")
    assert blog_scenes.clean_description("Folded plain cotton fabrics in greens. No prints.") == "Folded cotton fabrics in greens."


def test_every_textile_a_picture_names_gets_a_real_product_of_that_kind(green):
    sc = {"description": OLD_PLAN, "alt_text": "", "after_heading": "", "products_json": '["Cotton Cloth Napkins - Agate Green"]'}
    titles = [r["title"] for r in blog_scenes.references_for(green, sc)]
    assert titles[0] == "Cotton Cloth Napkins - Agate Green"
    assert "Cotton Block Print Tablecloth - Agate Green" in titles          # the matching green, not the pink one
    assert "Cotton Block Print Table Runner - Agate Green" in titles
    assert "Cotton Cloth Napkins" not in " ".join(t for t in titles if "Tablecloth" in t)


def test_a_missing_tablecloth_takes_the_place_of_a_third_napkin(green):
    for h in ("ait-cov-nap2", "ait-cov-nap3"):
        run("INSERT OR REPLACE INTO products (brand_id, handle, title, url, image_url, product_type, synced_at, source) VALUES (?,?,?,?,?,?,?,?)",
            "ridhi", h, f"Cotton Cloth Napkins - {h}", "", f"https://cdn.shopify.com/s/files/{h}.jpg", "", now(), "test")
    naps = [{"title": f"Cotton Cloth Napkins - {h}", "url": f"https://cdn.shopify.com/s/files/{h}.jpg"} for h in ("ait-cov-nap", "ait-cov-nap2", "ait-cov-nap3")]
    titles = [r["title"] for r in blog_scenes.cover_kinds(green, OLD_PLAN, naps)]
    assert len(titles) == 4 and "Cotton Block Print Tablecloth - Agate Green" in titles
    assert "Cotton Block Print Table Runner - Agate Green" in titles and titles[0] == naps[0]["title"]


def test_a_textile_with_no_product_photo_is_left_out_of_the_picture(green, monkeypatch):
    monkeypatch.setattr(image_prompts, "_style_text", lambda brand_id: "")
    sc = {"description": OLD_PLAN, "alt_text": "", "after_heading": "8. Set the table", "products_json": "[]"}
    p = blog_scenes.prompt_for({**green, "meta_description": ""}, sc, [{"title": "Cotton Cloth Napkins - Agate Green", "url": "x"}])
    assert "plain green cloth" not in p
    line = next(ln for ln in p.splitlines() if ln.startswith("None of our product photos"))
    assert "no tablecloth (the bare wooden table top shows)" in line and "no table runner" in line and "napkins" not in line


def test_a_change_asking_for_our_tablecloth_attaches_one_and_a_removal_does_not(green):
    from flowmerce.modules.seo.services import picture_studio
    refs = [{"title": "Cotton Block Print Table Runner - Agate Green", "url": "https://cdn.shopify.com/s/files/ait-cov-run.jpg"}]
    asked = picture_studio.change_refs(green, "change this table cloth to a matching cloth of our brand", refs)
    assert [r["title"] for r in asked][-1] == "Cotton Block Print Tablecloth - Agate Green"
    assert picture_studio.change_refs(green, "remove the table cloth from the table.", refs) == refs


def test_pictures_take_only_light_colour_and_mood_from_the_brand_style():
    style = "Light: soft daylight.\nColour palette: sage and indigo.\nBackgrounds and surfaces: cream panelled walls.\n" \
            "Props and styling: brass candlesticks.\nComposition and camera: centred.\nMood: calm.\nAvoid: clutter."
    kept = image_prompts.scene_style(style)
    assert "soft daylight" in kept and "sage" in kept and "calm" in kept and "clutter" in kept
    assert "panelled" not in kept and "candlesticks" not in kept and "centred" not in kept
    assert image_prompts.scene_style("No labels here.") == "No labels here."
