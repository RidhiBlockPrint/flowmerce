"""Article scorecard (owner, managers' meeting 10 Dec 2026): what each published article is made of and what it earns.

Articles, products, pictures and orders below are made up."""
import json

import pytest

from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.db import run
from flowmerce.modules.seo.services import blog_orders, scorecard
from flowmerce.modules.seo.services.articles import create_article
from flowmerce.modules.seo.util import HttpError

STORE = "https://www.ridhiblockprint.com"
HOSTS = {"ridhiblockprint.com", "guz0he-21.myshopify.com"}
GUIDE = "/blogs/news/tablecloth-size-guide"
CARE = "/blogs/news/caring-for-block-print"
CDN = "https://cdn.shopify.com/s/files/1/0659/8505/2833/files"
INDIGO = {"handle": "indigo-tablecloth", "title": "Indigo Tablecloth", "url": f"{STORE}/products/indigo-tablecloth", "image_url": f"{CDN}/indigo.jpg?v=1"}
RUNNER = {"handle": "emerald-runner", "title": "Emerald Table Runner", "url": f"{STORE}/products/emerald-runner", "image_url": f"{CDN}/emerald.png?v=3"}


# ---------------- helpers ----------------

def article(aid, path, body="", image="", title=None):
    return {"id": aid, "title": title or path.rsplit("/", 1)[-1], "live_url": STORE + path, "image_url": image, "body_html": body}


def ai_picture(aid, url, kind=scorecard.AI_BANNER, refs=()):
    return {"article_id": aid, "kind": kind, "url": url, "refs": json.dumps(list(refs))}


def made(articles, pictures=(), products=(INDIGO, RUNNER)):
    return scorecard.made_of(list(articles), list(pictures), list(products), HOSTS)


def handles(card):
    return [p["handle"] for p in card["products"]]


# ---------------- links ----------------

@pytest.mark.parametrize("href", [GUIDE, f"{STORE}{GUIDE}", f"https://ridhiblockprint.com{GUIDE}/", f"{STORE}/en-ca{GUIDE}",
                                  f"https://guz0he-21.myshopify.com{GUIDE}", f"{STORE}{GUIDE}?utm_source=email#sizes"])
def test_every_way_of_writing_an_own_article_link_counts_as_that_article(href):
    assert scorecard.link_target(href, HOSTS) == ("article", GUIDE)


@pytest.mark.parametrize("href", ["/products/Indigo-Tablecloth", f"{STORE}/collections/tablecloths/products/indigo-tablecloth",
                                  f"{STORE}/en-us/products/indigo-tablecloth"])
def test_product_links_give_the_product_handle(href):
    assert scorecard.link_target(href, HOSTS) == ("product", "indigo-tablecloth")


@pytest.mark.parametrize("href, kind", [("/blogs/news", "page"), ("/blogs/news/tagged/linen", "page"), ("/pages/our-story", "page"),
                                        ("https://cottonprintclub.com/blogs/news/a-cpc-article", "outside"),
                                        ("https://www.pinterest.com/pin/1", "outside")])
def test_blog_index_tag_pages_and_other_sites_are_not_articles(href, kind):
    assert scorecard.link_target(href, HOSTS)[0] == kind


@pytest.mark.parametrize("href", ["#sizes", "mailto:hello@example.com", "tel:+15550100", "javascript:void(0)", ""])
def test_links_that_go_nowhere_are_not_counted(href):
    assert scorecard.link_target(href, HOSTS) is None


def test_an_article_linking_twice_to_one_article_or_to_itself_counts_each_other_article_once():
    out = scorecard.links_out([GUIDE, f"{STORE}{GUIDE}", CARE, "/products/indigo-tablecloth", "/products/indigo-tablecloth",
                               "/pages/faq", "https://example.org/"], HOSTS, own_path=CARE)
    assert out == {"articles": [GUIDE], "products": ["indigo-tablecloth"], "pages": 1, "outside": 1}


def test_links_in_come_only_from_the_other_live_articles_that_link_here():
    cards = made([article(1, GUIDE, f'<a href="{CARE}">care</a>'),
                  article(2, CARE, f'<a href="{CARE}">me</a><a href="{STORE}{GUIDE}">guide</a>'),
                  article(3, "/blogs/news/third", f'<a href="{STORE}/en-ca{CARE}">care</a>')])
    assert [a["id"] for a in cards[2]["linkedFrom"]] == [1, 3]
    assert [a["id"] for a in cards[1]["linkedFrom"]] == [2]
    assert cards[3]["linkedFrom"] == []


def test_a_link_to_an_article_flowmerce_does_not_know_is_named_from_its_address():
    cards = made([article(1, GUIDE, '<a href="/blogs/news/old-shopify-post">old</a>')])
    assert cards[1]["linksTo"] == [{"path": "/blogs/news/old-shopify-post", "id": None, "title": "old shopify post"}]


# ---------------- words and headings ----------------

def test_words_leave_out_tags_scripts_and_entities():
    body = "<h2>Choosing&nbsp;a size</h2><p>A <b>hand-printed</b> cloth&#8217;s drape.</p><script>var x = 'not words';</script><style>p{}</style>"
    read = scorecard.read_body(body)
    assert read["words"] == 7   # Choosing a size A hand-printed cloth’s drape
    assert read["headings"] == 1


def test_only_section_headings_count_not_the_title_or_styling_headings():
    assert scorecard.read_body("<h1>Title</h1><h2>a</h2><h3>b</h3><h4>c</h4><h5>d</h5>")["headings"] == 3


def test_an_empty_article_has_no_words_links_or_pictures():
    card = made([article(1, GUIDE)])[1]
    assert (card["words"], card["headings"], card["linksTo"], card["productLinks"], card["products"]) == (0, 0, [], 0, [])
    assert card["featured"] == scorecard.NO_PICTURE
    assert card["inline"] == {k: 0 for k in scorecard.INLINE_KINDS}


def test_broken_markup_is_read_as_far_as_it_goes():
    read = scorecard.read_body('<p>Two words<a href="/pages/x">link <img src="/a.jpg"')
    assert read["words"] == 3 and read["links"] == ["/pages/x"]


# ---------------- pictures ----------------

def test_an_ai_banner_is_known_from_its_record_whatever_its_version():
    cards = made([article(1, GUIDE, image=f"{CDN}/banner.png?v=9")], [ai_picture(1, f"{CDN}/banner.png?v=2")])
    assert cards[1]["featured"] == scorecard.AI_BANNER


def test_a_studio_featured_picture_is_a_banner_and_a_studio_text_picture_is_lifestyle():
    body = f'<img src="{CDN}/studio-scene.jpg">'
    cards = made([article(1, GUIDE, body, image=f"{CDN}/studio-banner.jpg")],
                 [ai_picture(1, f"{CDN}/studio-banner.jpg"), ai_picture(1, f"{CDN}/studio-scene.jpg", scorecard.AI_LIFESTYLE)])
    assert cards[1]["featured"] == scorecard.AI_BANNER
    assert cards[1]["inline"][scorecard.AI_LIFESTYLE] == 1


def test_a_catalogue_photo_is_known_even_with_another_version_number():
    cards = made([article(1, GUIDE, f'<img src="{CDN}/emerald.png?v=8">', image=f"{CDN}/indigo.jpg?v=5")])
    assert cards[1]["featured"] == scorecard.CATALOGUE
    assert cards[1]["inline"][scorecard.CATALOGUE] == 1


def test_a_picture_uploaded_in_shopify_is_not_recorded_never_guessed():
    cards = made([article(1, GUIDE, f'<img src="{CDN}/../articles/20.jpg">', image="https://cdn.shopify.com/s/files/1/2833/articles/20.jpg")])
    assert cards[1]["featured"] == scorecard.NOT_RECORDED
    assert cards[1]["inline"][scorecard.NOT_RECORDED] == 1


# ---------------- products ----------------

def test_a_product_linked_and_shown_in_a_photo_is_listed_once():
    body = f'<a href="/products/indigo-tablecloth">Indigo</a><img src="{CDN}/indigo.jpg">'
    assert handles(made([article(1, GUIDE, body)])[1]) == ["indigo-tablecloth"]


def test_products_given_to_an_ai_picture_count_only_when_the_article_shows_that_picture():
    shown = ai_picture(1, f"{CDN}/banner.png", refs=[{"title": "Emerald Table Runner", "url": RUNNER["image_url"]}])
    not_shown = ai_picture(1, f"{CDN}/discarded.png", refs=[{"title": "x", "product_url": INDIGO["url"]}])
    cards = made([article(1, GUIDE, image=f"{CDN}/banner.png")], [shown, not_shown])
    assert handles(cards[1]) == ["emerald-runner"]


def test_an_ai_reference_is_matched_by_product_page_then_photo_then_title():
    refs = [{"title": "?", "product_url": INDIGO["url"]}, {"title": "Emerald Table Runner", "url": "https://elsewhere/unknown.png"}]
    cards = made([article(1, GUIDE, image=f"{CDN}/banner.png")], [ai_picture(1, f"{CDN}/banner.png", refs=refs)])
    assert handles(cards[1]) == ["indigo-tablecloth", "emerald-runner"]


def test_a_linked_product_missing_from_the_synced_catalogue_is_kept_by_its_handle():
    card = made([article(1, GUIDE, '<a href="/products/old-quilt">quilt</a>')])[1]
    assert card["products"] == [{"handle": "old-quilt", "title": "old quilt", "url": None}]


def test_another_articles_ai_picture_never_adds_its_products_here():
    picture = ai_picture(2, f"{CDN}/banner.png", refs=[{"title": "Emerald Table Runner"}])
    cards = made([article(1, GUIDE, image=f"{CDN}/banner.png"), article(2, CARE)], [picture])
    assert handles(cards[1]) == []


def test_the_list_summary_counts_links_out_to_articles_and_products_together():
    body = f'<a href="{CARE}">c</a><a href="/products/indigo-tablecloth">i</a><a href="/pages/faq">f</a>'
    card = made([article(1, GUIDE, body), article(2, CARE)])[1]
    assert scorecard.summary(card)["linksOut"] == 2


# ---------------- earns: traffic and sales, from the stored rows ----------------

PERIOD = ("2026-11-01", "2026-11-30")


@pytest.fixture
def live_guide(monkeypatch):
    """A live Ridhi article with GA4, Search Console and one blog order (and a refunded one) in November; blog orders
    count as read (their first good read is faked, so no stored status changes)."""
    monkeypatch.setattr(blog_orders, "status_of", lambda _key, _brand: {"last_success_at": "2026-12-01T00:00:00Z"})
    a = create_article(None, "ridhi", {"title": "Scorecard tablecloth size guide", "body_html": '<h2>Sizes</h2><p>Three words here</p>'})
    url = f"{STORE}/blogs/news/scorecard-guide"
    run("UPDATE articles SET live_url = ?, shopify_published = 1, published_at = '2026-11-30T23:30:00Z' WHERE id = ?", url, a["id"])
    run("""INSERT INTO ga4_page_daily (brand_id, date, page_path, sessions, engaged_sessions, engagement_rate, avg_engagement_seconds, key_events, source, imported_at)
           VALUES ('ridhi','2026-11-30',?,40,20,0.5,30,1,'api','2026-12-01')""", "/blogs/news/scorecard-guide")
    run("""INSERT INTO gsc_page_daily (brand_id, date, page, clicks, impressions, ctr, position, source, imported_at)
           VALUES ('ridhi','2026-11-30',?,7,100,0.07,4.5,'api','2026-12-01')""", "/blogs/news/scorecard-guide")
    for oid, cents in (("SC-1", 12500), ("SC-2", 0)):
        run("INSERT INTO blog_orders (brand_id, order_id, order_day, amount_cents, currency, blog_path, synced_at) VALUES ('ridhi',?,'2026-11-30',?,'USD',?,'2026-12-01')",
            oid, cents, "/blogs/news/scorecard-guide")
    yield a
    run("DELETE FROM blog_orders WHERE order_id IN ('SC-1','SC-2')")
    run("DELETE FROM ga4_page_daily WHERE page_path = '/blogs/news/scorecard-guide'")
    run("DELETE FROM gsc_page_daily WHERE page = '/blogs/news/scorecard-guide'")
    run("DELETE FROM article_revisions WHERE article_id = ?", a["id"])
    run("DELETE FROM articles WHERE id = ?", a["id"])


def test_the_scorecard_shows_visits_clicks_and_position_for_the_range(live_guide):
    card = scorecard.article_scorecard(live_guide["id"], *PERIOD)["article"]
    assert (card["sessions"], card["clicks"], card["position"]) == (40, 7, 4.5)
    assert (card["madeOf"]["words"], card["madeOf"]["headings"]) == (4, 1)


def test_sales_show_only_while_blog_orders_are_switched_on(live_guide, monkeypatch):
    monkeypatch.setattr(config, "seo_blog_orders", False)
    off = scorecard.article_scorecard(live_guide["id"], *PERIOD)
    assert off["salesOn"] is False and off["article"]["revenueCents"] is None and off["article"]["orders"] is None
    monkeypatch.setattr(config, "seo_blog_orders", True)
    on = scorecard.article_scorecard(live_guide["id"], *PERIOD)
    assert on["salesOn"] is True and on["article"]["revenueCents"] == 12500


def test_a_range_ending_before_the_sale_brings_no_sales_and_no_unmeasured_zero_visits(live_guide, monkeypatch):
    monkeypatch.setattr(config, "seo_blog_orders", True)
    card = scorecard.article_scorecard(live_guide["id"], "2026-11-01", "2026-11-29")["article"]
    assert card["revenueCents"] == 0 and card["orders"] == 0
    assert card["sessions"] is None and card["clicks"] is None   # no GA4 or Search Console rows in that range: "—", not 0


def test_the_list_carries_only_the_summary_figures(live_guide):
    row = next(r for r in scorecard.scorecard_list("ridhi", *PERIOD)["rows"] if r["id"] == live_guide["id"])
    assert set(row["madeOf"]) == {"featured", "inline", "products", "linksOut", "linksIn", "words", "headings"}


def test_an_article_that_is_not_published_has_no_scorecard():
    a = create_article(None, "ridhi", {"title": "Scorecard draft only"})
    try:
        with pytest.raises(HttpError) as err:
            scorecard.article_scorecard(a["id"], *PERIOD)
        assert err.value.status == 404 and str(a["id"]) in err.value.message
    finally:
        run("DELETE FROM article_revisions WHERE article_id = ?", a["id"])
        run("DELETE FROM articles WHERE id = ?", a["id"])


def test_links_and_addresses_that_differ_only_in_case_or_market_prefix_are_the_same_article():
    cards = made([article(1, "/blogs/News/Tablecloth-Size-Guide"),
                  article(2, CARE, f'<a href="{STORE}/en-ca/blogs/news/tablecloth-size-guide">guide</a>'),
                  article(3, "/blogs/news/third", '<a href="/BLOGS/NEWS/TABLECLOTH-SIZE-GUIDE">guide</a>')])
    assert [a["id"] for a in cards[1]["linkedFrom"]] == [2, 3]
    assert cards[2]["linksTo"] == [{"path": GUIDE, "id": 1, "title": "Tablecloth-Size-Guide"}]


def test_an_article_unpublished_by_a_sync_between_the_two_reads_gets_the_not_published_answer(live_guide, monkeypatch):
    monkeypatch.setattr(scorecard, "brand_scorecards", lambda *_a: {"rows": []})
    with pytest.raises(HttpError) as err:
        scorecard.article_scorecard(live_guide["id"], *PERIOD)
    assert err.value.status == 404
