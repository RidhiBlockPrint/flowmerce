"""Article scorecard (owner, managers' meeting 10 Dec 2026): for every published article, what it is made of and what it earns.

Made of, worked out from what is already stored (nothing new is saved, nothing is written to Shopify):
  - pictures: the featured picture and each picture in the text, as an AI banner, an AI lifestyle picture, a catalogue
    photo, or "not recorded" (uploaded in Shopify, so Flowmerce cannot say; most articles imported from Shopify);
  - the catalogue products it features: products linked in the text, catalogue photos in it, and the products stored
    with the AI pictures it shows (lifestyle scenes do not keep theirs, owner 10 Dec 2026: left out for now);
  - internal links: out to other articles and to products, and in from the brand's other live articles;
  - words, headings and the day it was published.
Earns: GA4 visits, Search Console clicks and position (services/analytics.article_rows, reused) and blog sales. Sales are
shown only while SEO_BLOG_ORDERS is on (owner, 10 Dec 2026); refunded orders already count as 0 (services/blog_orders).

Each request reads, per brand, the live articles (with their text), the products and the AI picture records once.

Failures:
 - Loud: none. This only reads; it touches no saves, money, stock or shipping.
 - Quiet: a traffic source with no data shows None ("—"), as in services/analytics; Sales are None while the switch is
   off, and before blog orders were first read. Markup the HTML reader cannot follow is read as far as it goes.
 - Log only: nothing."""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlparse

from ..config import config
from ..db import Row, all_rows, get
from ..util import HttpError, page_path
from . import analytics, blog_orders
from .brands import brand

AI_BANNER, AI_LIFESTYLE, CATALOGUE, NOT_RECORDED, NO_PICTURE = "ai_banner", "ai_lifestyle", "catalogue", "not_recorded", "none"
INLINE_KINDS = (AI_BANNER, AI_LIFESTYLE, CATALOGUE, NOT_RECORDED)
HEADINGS = {"h2", "h3", "h4"}               # h1 is the article's title, which Shopify adds; h5/h6 are styling, not sections
NOT_WORDS = {"script", "style", "noscript"}
PRODUCT_PAGE = re.compile(r"^(?:/[a-z]{2}(?:-[a-z]{2})?)?(?:/collections/[^/]+)?/products/([^/]+)$", re.IGNORECASE)
WORD = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*")


# ---------------- reading one article's text ----------------

class _BodyReader(HTMLParser):
    """Collects an article body's links, pictures, headings and words in one pass."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.pictures: list[str] = []
        self.headings = 0
        self.words = 0
        self._skipping = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found = dict(attrs)
        if tag in NOT_WORDS:
            self._skipping += 1
        elif tag == "a" and found.get("href"):
            self.links.append(str(found["href"]).strip())
        elif tag == "img" and found.get("src"):
            self.pictures.append(str(found["src"]).strip())
        elif tag in HEADINGS:
            self.headings += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in NOT_WORDS and self._skipping:
            self._skipping -= 1

    def handle_data(self, data: str) -> None:
        if not self._skipping:
            self.words += len(WORD.findall(data))


def read_body(body_html: str) -> dict[str, Any]:
    """The links, pictures (in order), number of headings and number of words in an article's HTML."""
    reader = _BodyReader()
    reader.feed(body_html or "")
    reader.close()
    return {"links": reader.links, "pictures": reader.pictures, "headings": reader.headings, "words": reader.words}


# ---------------- links ----------------

def bare_host(host: str) -> str:
    """A host name without www. and port, in lower case, so ridhiblockprint.com and www.ridhiblockprint.com match."""
    host = host.lower().split(":", 1)[0]
    return host[4:] if host.startswith("www.") else host


def link_target(href: str, store_hosts: set[str]) -> tuple[str, str] | None:
    """What a link points at: ("article", "/blogs/<blog>/<handle>"), ("product", handle), ("page", path) for another page
    of the same store, or ("outside", host). None for links that go nowhere countable (#anchors, mail, phone)."""
    try:
        u = urlparse(href)
    except ValueError:
        return None
    if u.scheme not in ("", "http", "https") or not (u.netloc or u.path):
        return None
    if u.netloc and bare_host(u.netloc) not in store_hosts:
        return ("outside", bare_host(u.netloc))
    article = article_key(href)
    if article:
        return ("article", article)
    product = PRODUCT_PAGE.match(page_path(href))
    return ("product", product.group(1).lower()) if product else ("page", page_path(href))


def links_out(links: list[str], store_hosts: set[str], own_path: str) -> dict[str, Any]:
    """The articles and products an article links to (each once, itself left out) and how many other links it has."""
    articles: list[str] = []
    products: list[str] = []
    pages = outside = 0
    for href in links:
        target = link_target(href, store_hosts)
        if target is None:
            continue
        kind, key = target
        if kind == "article" and key != own_path and key not in articles:
            articles.append(key)
        elif kind == "product" and key not in products:
            products.append(key)
        elif kind == "page":
            pages += 1
        elif kind == "outside":
            outside += 1
    return {"articles": articles, "products": products, "pages": pages, "outside": outside}


def article_key(url: str | None) -> str | None:
    """An article's address as links and live_url are compared: /blogs/<blog>/<handle>, market prefix dropped, lower case."""
    path = blog_orders.article_path(url)
    return path.lower() if path else None


def name_from_address(address: str) -> str:
    """A readable name for an article or product Flowmerce does not know, from the last part of its address."""
    return address.rstrip("/").rsplit("/", 1)[-1].replace("-", " ")


# ---------------- pictures and products ----------------

def picture_key(url: str) -> str:
    """A picture's address without its ?v= version and scheme, so one Shopify file matches however it was written."""
    u = urlparse(url.strip())
    return (bare_host(u.netloc) + u.path).lower()


def picture_kind(url: str, known: dict[str, str]) -> str:
    """The kind of one picture: AI banner, AI lifestyle, catalogue photo, or not recorded (no picture: "none")."""
    if not url:
        return NO_PICTURE
    return known.get(picture_key(url), NOT_RECORDED)


def known_pictures(ai_pictures: list[Row], products: list[Row]) -> dict[str, str]:
    """Each known picture address and its kind. An AI record wins over a product photo with the same address."""
    known = {picture_key(p["image_url"]): CATALOGUE for p in products if p["image_url"]}
    known.update({picture_key(p["url"]): p["kind"] for p in ai_pictures})
    return known


def products_featured(links: dict[str, Any], shown: list[str], ai_pictures: list[Row], catalogue: dict[str, Any]) -> list[dict]:
    """The products an article features, each once: linked in the text, a catalogue photo it shows, or a product given to
    an AI picture it shows. A linked product that is not in the synced catalogue is kept, named by its handle."""
    shown_keys = {picture_key(u) for u in shown if u}
    handles = list(links["products"])
    handles += [catalogue["by_photo"][k] for k in shown_keys if k in catalogue["by_photo"]]
    for p in ai_pictures:
        if picture_key(p["url"]) in shown_keys:
            handles += [h for h in (_reference_handle(r, catalogue) for r in _references(p)) if h]
    out: list[dict] = []
    for h in dict.fromkeys(handles):
        p = catalogue["by_handle"].get(h)
        out.append({"handle": h, "title": p["title"] if p else name_from_address(h), "url": p["url"] if p else None})
    return out


def _references(picture: Row) -> list[dict]:
    try:
        refs = json.loads(picture.get("refs") or "[]")
    except ValueError:
        return []
    return [r for r in refs if isinstance(r, dict)] if isinstance(refs, list) else []


def _reference_handle(ref: dict, catalogue: dict[str, Any]) -> str | None:
    """The product handle a stored AI picture reference stands for: its product page, its photo, or its title."""
    product = PRODUCT_PAGE.match(page_path(str(ref.get("product_url") or "")))
    if product:
        return product.group(1).lower()
    return catalogue["by_photo"].get(picture_key(str(ref.get("url") or ""))) or catalogue["by_title"].get(str(ref.get("title") or "").strip().lower())


def catalogue_index(products: list[Row]) -> dict[str, Any]:
    """The brand's synced products by handle, by photo address and by title."""
    return {"by_handle": {p["handle"].lower(): p for p in products},
            "by_photo": {picture_key(p["image_url"]): p["handle"].lower() for p in products if p["image_url"]},
            "by_title": {p["title"].strip().lower(): p["handle"].lower() for p in products}}


# ---------------- one brand's scorecards ----------------

def made_of(articles: list[Row], ai_pictures: list[Row], products: list[Row], store_hosts: set[str]) -> dict[int, dict]:
    """What each live article is made of, by article id (pure: the caller reads the rows)."""
    known = known_pictures(ai_pictures, products)
    catalogue = catalogue_index(products)
    paths = {a["id"]: article_key(a["live_url"]) or page_path(a["live_url"]).lower() for a in articles}
    titles = {paths[a["id"]]: {"id": a["id"], "title": a["title"]} for a in articles}
    read = {a["id"]: read_body(a["body_html"]) for a in articles}
    out_links = {a["id"]: links_out(read[a["id"]]["links"], store_hosts, paths[a["id"]]) for a in articles}
    result = {}
    for a in articles:
        body, links = read[a["id"]], out_links[a["id"]]
        shown = [a["image_url"], *body["pictures"]]
        inline = [picture_kind(u, known) for u in body["pictures"]]
        result[a["id"]] = {
            "featured": picture_kind(a["image_url"], known),
            "featuredUrl": a["image_url"] or None,
            "inline": {k: inline.count(k) for k in INLINE_KINDS},
            "inlinePictures": [{"url": u, "kind": k} for u, k in zip(body["pictures"], inline, strict=True)],
            "products": products_featured(links, shown, [p for p in ai_pictures if p["article_id"] == a["id"]], catalogue),
            "linksTo": [{"path": p, **titles.get(p, {"id": None, "title": name_from_address(p)})} for p in links["articles"]],
            # links_out already leaves out an article's links to itself
            "linkedFrom": [{"id": o["id"], "title": o["title"]} for o in articles if paths[a["id"]] in out_links[o["id"]]["articles"]],
            "productLinks": len(links["products"]), "otherPages": links["pages"], "outsideLinks": links["outside"],
            "words": body["words"], "headings": body["headings"],
        }
    return result


def summary(card: dict) -> dict[str, Any]:
    """The few figures the scorecard list shows per article, from its full made-of record."""
    return {"featured": card["featured"], "inline": card["inline"], "products": len(card["products"]),
            "linksOut": len(card["linksTo"]) + card["productLinks"], "linksIn": len(card["linkedFrom"]),
            "words": card["words"], "headings": card["headings"]}


def brand_scorecards(brand_id: str, frm: str, to: str) -> dict:
    """The brand's traffic rows (services/analytics) for frm..to, each with what the article is made of in full."""
    articles = all_rows("""SELECT id, title, status, live_url, published_at, shopify_published, image_url, body_html
                           FROM articles WHERE brand_id = ? AND live_url IS NOT NULL ORDER BY published_at DESC""", brand_id)
    cards = made_of(articles, _ai_pictures(brand_id), all_rows("SELECT handle, title, url, image_url FROM products WHERE brand_id = ?", brand_id),
                   store_hosts(brand_id, articles))
    sold = blog_orders.by_article(brand_id, frm, to) if config.seo_blog_orders else None
    report = analytics.article_rows(brand_id, frm, to, sold, articles=articles)
    return {**report, "salesOn": config.seo_blog_orders, "rows": [{**r, "madeOf": cards[r["id"]]} for r in report["rows"]]}


def scorecard_list(brand_id: str, frm: str, to: str) -> dict:
    """The brand's scorecards with the list's few figures only (the drawer asks for one article in full)."""
    report = brand_scorecards(brand_id, frm, to)
    return {**report, "rows": [{**r, "madeOf": summary(r["madeOf"])} for r in report["rows"]]}


def article_scorecard(article_id: int, frm: str, to: str) -> dict:
    """One live article's scorecard in full, for the drawer. Links in need the brand's other articles, so the brand is read."""
    found = get("SELECT brand_id FROM articles WHERE id = ? AND live_url IS NOT NULL", article_id)
    report = brand_scorecards(found["brand_id"], frm, to) if found else {"rows": []}
    row = next((r for r in report["rows"] if r["id"] == article_id), None)   # a sync may unpublish it between the reads
    if row is None:
        raise HttpError(404, f"Article {article_id} is not published, so it has no scorecard yet.")
    return {"range": {"from": frm, "to": to}, "brand": report["brand"], "sources": report["sources"], "salesOn": report["salesOn"],
            "ordersMeasured": report["ordersMeasured"], "article": row}


def store_hosts(brand_id: str, articles: list[Row]) -> set[str]:
    """The brand's own web addresses: its storefront, its myshopify address and the hosts of its live articles."""
    b = brand(brand_id)
    hosts = {bare_host(b.storefront_domain), bare_host(b.shop_domain)}
    return hosts | {bare_host(urlparse(a["live_url"]).netloc) for a in articles if "://" in (a["live_url"] or "")}


def _ai_pictures(brand_id: str) -> list[Row]:
    """Every AI picture made for the brand's articles, with its kind and the product photos it was given."""
    return all_rows("""SELECT article_id, ? AS kind, image_url AS url, references_json AS refs FROM image_prompts
                        WHERE brand_id = ? AND image_url != ''
                       UNION ALL
                       SELECT article_id, CASE WHEN slot = 'featured' THEN ? ELSE ? END, image_url, references_json FROM picture_studio
                        WHERE brand_id = ? AND status = 'ready' AND image_url != ''
                       UNION ALL
                       SELECT article_id, ?, image_url, '[]' FROM article_scenes WHERE brand_id = ? AND status = 'ready' AND image_url != ''""",
                    AI_BANNER, brand_id, AI_BANNER, AI_LIFESTYLE, brand_id, AI_LIFESTYLE, brand_id)
