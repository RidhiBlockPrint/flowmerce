"""Shopify Admin GraphQL API, one store per brand.

Needs a custom-app Admin API access token (shpat_…), or a Dev Dashboard app's client id and secret, with scopes read_content, write_content and
read_products, set as RIDHI_SHOPIFY_ADMIN_TOKEN / CPC_SHOPIFY_ADMIN_TOKEN. It never leaves the server.

Writes are deliberately narrow. Drafts stay in Flowmerce and are never sent here (owner decision 2026-11-24). The only
function that writes an article is publish_article(), called by services/publishing.py after an authorized publish
request: live now, or (a schedule) saved hidden with a future publishDate, which Shopify shows at that time.
upload_image() stores a picture in the store's Files for a featured image (needs the extra scope write_files).
list_orders_with_journey() only reads orders, for blog revenue (needs read_orders).

Slowing down: when Shopify asks us to (HTTP 429, or THROTTLED in the answer), _gql waits and asks again, at most
ATTEMPTS times; every wait and the final give-up go to the log with the brand (owner, 8 Dec 2026: a CRO page once
waited 20 s in silence). ask_once() asks once and raises SlowDown instead, for callers that would rather say so at
once (CRO's reports)."""
from __future__ import annotations

import logging
import threading
import time
from typing import Any

import httpx

from ..config import BrandConfig, config
from ..util import HttpError, parse_iso

ARTICLE_FIELDS = """
  id title handle body summary tags isPublished publishedAt createdAt updatedAt
  author { name }
  image { url altText }
  seoTitle: metafield(namespace: "global", key: "title_tag") { value }
  seoDescription: metafield(namespace: "global", key: "description_tag") { value }
"""


log = logging.getLogger(__name__)
ATTEMPTS = 4  # asks of one request when Shopify keeps asking us to slow down
MAX_WAIT_SECONDS = 10.0  # longest single wait _gql makes, whatever Shopify's Retry-After says

_tokens: dict[str, tuple[str, float]] = {}   # brand id -> (access token, monotonic expiry); memory only
_token_lock = threading.Lock()


def configured(b: BrandConfig) -> bool:
    """A static Admin API token, or a Dev Dashboard app's client id + secret (exchanged for a short-lived token)."""
    return bool(b.shop_domain and (b.admin_token or (b.client_id and b.client_secret)))


def _access_token(b: BrandConfig, force: bool = False) -> str:
    """The static token if set; otherwise a client-credentials token, cached until shortly before it expires."""
    if b.admin_token:
        return b.admin_token
    with _token_lock:
        cached = _tokens.get(b.id)
        if cached and not force and cached[1] > time.monotonic() + 300:
            return cached[0]
        res = httpx.post(f"https://{b.shop_domain}/admin/oauth/access_token", timeout=30,
                         data={"grant_type": "client_credentials", "client_id": b.client_id, "client_secret": b.client_secret})
        if res.status_code >= 300:
            raise RuntimeError(f"Shopify refused the client id/secret for {b.name} ({res.status_code}). Check the app is installed on "
                               f"{b.shop_domain} and belongs to the same organisation as the store.")
        data = res.json()
        token = data.get("access_token")
        if not token:
            raise RuntimeError(f"Shopify returned no access token for {b.name}.")
        _tokens[b.id] = (token, time.monotonic() + float(data.get("expires_in") or 3600))
        return token


def check_access(b: BrandConfig) -> dict:
    """Connection test in two separate steps, so the result says which one failed:
    auth = an access token was obtained (static token present, or the client id/secret exchange worked);
    api  = a real Admin API request (the shop query) succeeded."""
    out: dict[str, Any] = {"auth": False, "api": False}
    if not configured(b):
        out["error"] = f"Shopify Admin API is not set up for {b.name}."
        return out
    try:
        _access_token(b)
        out["auth"] = True
        info = shop_info(b)
        out["api"] = True
        out["shop"] = info.get("name")
        out["domain"] = info.get("myshopifyDomain")
    except Exception as e:  # noqa: BLE001 — the message is the result of the test
        out["error"] = getattr(e, "message", None) or str(e)
    return out


class SlowDown(RuntimeError):
    """Shopify asked this store to slow down: HTTP 429, or a THROTTLED error in the answer. Raised by ask_once, which
    never waits, so the caller can tell the person at once instead of sleeping (CRO's report reads, 8 Dec 2026);
    _gql catches it, waits and asks again.

    `retry_after`: seconds from Shopify's Retry-After header, None when it sent none.
    `extensions`: the answer's `extensions` ({} when there were none); ShopifyQL reports put their per-minute
    allowance there (`shopifyqlCost`: points left and when the minute resets), which CRO reads (cro/shopify.py).
    `step`: seconds added to each of _gql's waits when Shopify did not say how long."""

    step = 2.0

    def __init__(self, message: str, retry_after: float | None = None, extensions: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.retry_after = retry_after
        self.extensions = extensions or {}


class TooManyRequests(SlowDown):
    """Shopify answered HTTP 429."""

    step = 1.5


def _gql(b: BrandConfig, query: str, variables: dict | None = None) -> dict:
    """Ask Shopify and return the answer's data. When Shopify asks us to slow down, wait and ask again, at most
    ATTEMPTS times; each wait is logged with the brand."""
    for attempt in range(ATTEMPTS):
        try:
            return ask_once(b, query, variables)["data"]
        except SlowDown as e:
            wait = min(MAX_WAIT_SECONDS, e.retry_after) if e.retry_after is not None else e.step * (attempt + 1)
            log.warning("%s; waiting %.1f s (ask %d of %d)", e, wait, attempt + 1, ATTEMPTS)
            time.sleep(wait)
    log.warning("Shopify kept asking %s to slow down; gave up after %d asks", b.name, ATTEMPTS)
    raise RuntimeError("Shopify kept rate-limiting the request; try again shortly.")


def _retry_after_seconds(res: Any) -> float | None:
    """Shopify's Retry-After header in seconds (never negative), or None when it sent none or an unreadable one."""
    try:
        return max(0.0, float(res.headers.get("Retry-After")))
    except (TypeError, ValueError, AttributeError):
        return None


def ask_once(b: BrandConfig, query: str, variables: dict | None = None) -> dict[str, Any]:
    """One Admin GraphQL request that never sleeps: the whole answer (`data` and `extensions`), or SlowDown when Shopify
    asks this store to slow down. A 401 with a short-lived client-credentials token gets a new token and is sent once
    more (an expired token is not a slow-down). Raises HttpError when the brand is not set up, RuntimeError for
    anything else."""
    if not configured(b):
        raise HttpError(412, f"Shopify Admin API is not set up for {b.name}.", "pending_setup")
    res = _post(b, query, variables, _access_token(b))
    if res.status_code == 401 and not b.admin_token:   # the short-lived token expired: get a new one once
        res = _post(b, query, variables, _access_token(b, force=True))
    if res.status_code == 429:
        raise TooManyRequests(f"Shopify asked {b.name} to slow down (HTTP 429)", _retry_after_seconds(res))
    if res.status_code in (401, 403):
        raise RuntimeError(f"Shopify {res.status_code}: the access token for {b.name} was refused or lacks a scope "
                           "(needs read_content, write_content, read_products).")
    if res.status_code >= 300:
        raise RuntimeError(f"Shopify {res.status_code}: {res.text[:300]}")
    answer: dict[str, Any] = res.json()
    errors = answer.get("errors") or []
    if any((e.get("extensions") or {}).get("code") == "THROTTLED" for e in errors):
        raise SlowDown(f"Shopify asked {b.name} to slow down (throttled)", _retry_after_seconds(res), answer.get("extensions"))
    if errors:
        raise RuntimeError("Shopify: " + "; ".join(e.get("message", "") for e in errors))
    return answer


def _post(b: BrandConfig, query: str, variables: dict | None, token: str) -> Any:
    url = f"https://{b.shop_domain}/admin/api/{config.shopify_api_version}/graphql.json"
    return httpx.post(url, json={"query": query, "variables": variables or {}},
                      headers={"X-Shopify-Access-Token": token}, timeout=30)


class MissingScope(RuntimeError):
    """The store's access token lacks a scope a call needs (Shopify answers "Access denied")."""


def upload_image(b: BrandConfig, data: bytes, filename: str, mime: str, alt: str = "") -> str:
    """Put an image in the store's Files (Shopify CDN) and return its public URL, for use as a featured image. Nothing on
    the storefront changes: a file is only a stored image until an article uses it. Needs the `write_files` scope.
    Steps: a staged upload target, the file posted to it, fileCreate, then waiting until Shopify has processed it."""
    try:
        staged = _gql(b, """mutation($input: [StagedUploadInput!]!) { stagedUploadsCreate(input: $input) {
                              stagedTargets { url resourceUrl parameters { name value } } userErrors { field message } } }""",
                      {"input": [{"filename": filename, "mimeType": mime, "resource": "IMAGE", "httpMethod": "POST", "fileSize": str(len(data))}]})
    except RuntimeError as e:
        if "access denied" in str(e).lower() or "write_files" in str(e):
            raise MissingScope(str(e)) from None
        raise
    res = staged["stagedUploadsCreate"]
    if res["userErrors"] or not res["stagedTargets"]:
        raise RuntimeError("Shopify refused the upload: " + "; ".join(x["message"] for x in res["userErrors"]))
    target = res["stagedTargets"][0]
    up = httpx.post(target["url"], data={x["name"]: x["value"] for x in target["parameters"]}, files={"file": (filename, data, mime)}, timeout=120)
    if up.status_code >= 300:
        raise RuntimeError(f"The image could not be sent to Shopify's storage ({up.status_code}).")
    made = _gql(b, """mutation($files: [FileCreateInput!]!) { fileCreate(files: $files) {
                        files { id fileStatus ... on MediaImage { image { url } } } userErrors { field message } } }""",
                {"files": [{"originalSource": target["resourceUrl"], "contentType": "IMAGE", "alt": alt[:500]}]})["fileCreate"]
    if made["userErrors"] or not made["files"]:
        raise RuntimeError("Shopify did not keep the image: " + "; ".join(x["message"] for x in made["userErrors"]))
    f = made["files"][0]
    for _ in range(20):   # Shopify processes the image in the background, usually within a few seconds
        url = (f.get("image") or {}).get("url") or ""
        if url:
            return str(url)
        if f.get("fileStatus") == "FAILED":
            raise RuntimeError("Shopify could not process this image. Try a JPG or PNG under 15 MB.")
        time.sleep(1.5)
        f = _gql(b, "query($id: ID!) { node(id: $id) { ... on MediaImage { id fileStatus image { url } } } }", {"id": f["id"]})["node"] or {}
    raise RuntimeError("Shopify is still processing the image. Try again in a minute.")


def shop_info(b: BrandConfig) -> dict:
    return _gql(b, "{ shop { name myshopifyDomain primaryDomain { url } } }")["shop"]


def find_blog(b: BrandConfig) -> dict:
    nodes = _gql(b, "{ blogs(first: 50) { nodes { id handle title } } }")["blogs"]["nodes"]
    blog = next((n for n in nodes if n["handle"] == b.blog_handle), nodes[0] if nodes else None)
    if not blog:
        raise RuntimeError(f"No blog exists on {b.name}'s store. Create one in Shopify → Online Store → Blog posts.")
    return blog


ARTICLE_PAGES, PRODUCT_PAGES = 40, 20   # 50 articles / 100 products per page: 2,000 of each at most


class Listing(list):
    """A list of results that also says whether it stopped at the page limit (more exist in Shopify than were read)."""
    truncated: bool = False


def list_articles(b: BrandConfig, blog_id: str) -> Listing:
    out = Listing()
    after = None
    for _ in range(ARTICLE_PAGES):
        d = _gql(b, f"""query($id: ID!, $after: String) {{
          blog(id: $id) {{ articles(first: 50, after: $after) {{ nodes {{ {ARTICLE_FIELDS} }} pageInfo {{ hasNextPage endCursor }} }} }}
        }}""", {"id": blog_id, "after": after})
        conn = (d.get("blog") or {}).get("articles")
        if not conn:
            return out
        out.extend(conn["nodes"])
        if not conn["pageInfo"]["hasNextPage"]:
            return out
        after = conn["pageInfo"]["endCursor"]
    out.truncated = True
    return out


def get_article(b: BrandConfig, article_id: str) -> dict | None:
    return _gql(b, f"query($id: ID!) {{ article(id: $id) {{ {ARTICLE_FIELDS} }} }}", {"id": article_id})["article"]


def list_products(b: BrandConfig) -> Listing:
    out = Listing()
    after = None
    for _ in range(PRODUCT_PAGES):
        d = _gql(b, """query($after: String) {
          products(first: 100, after: $after, query: "status:active") {
            nodes { handle title productType onlineStoreUrl featuredMedia { preview { image { url } } } }
            pageInfo { hasNextPage endCursor }
          }
        }""", {"after": after})
        for p in d["products"]["nodes"]:
            img = (((p.get("featuredMedia") or {}).get("preview") or {}).get("image") or {}).get("url", "")
            out.append({"handle": p["handle"], "title": p["title"], "type": p.get("productType") or "", "image": img,
                        "url": p.get("onlineStoreUrl") or f"https://{b.storefront_domain}/products/{p['handle']}"})
        if not d["products"]["pageInfo"]["hasNextPage"]:
            return out
        after = d["products"]["pageInfo"]["endCursor"]
    out.truncated = True
    return out


PRODUCT_DETAILS = """query($handle: String!) {
  shop { currencyCode }
  productByIdentifier(identifier: {handle: $handle}) {
    id
    priceRangeV2 { minVariantPrice { amount } maxVariantPrice { amount } }
    variants(first: 100) { pageInfo { hasNextPage } nodes { title price selectedOptions { name value } } }
    media(first: 6) { nodes { preview { image { url } } } }
  }
}"""


def product_details(b: BrandConfig, handle: str) -> dict[str, Any] | None:
    """One product's price, sizes and first photos, for Creative's briefs (owner, 22 Dec 2026). Read-only. None when
    the store has no such product. The price range is of the whole product; the variants are the first 100, and `more`
    says there are others."""
    d = _gql(b, PRODUCT_DETAILS, {"handle": handle})
    p = d["productByIdentifier"]
    if not p:
        return None
    photos = [((m.get("preview") or {}).get("image") or {}).get("url") for m in p["media"]["nodes"]]
    prices = p["priceRangeV2"]
    return {"id": p["id"], "currency": d["shop"]["currencyCode"], "photos": [u for u in photos if u],
            "priceFrom": prices["minVariantPrice"]["amount"], "priceTo": prices["maxVariantPrice"]["amount"],
            "more": p["variants"]["pageInfo"]["hasNextPage"],
            "variants": [{"title": v["title"], "price": v["price"], "options": v["selectedOptions"]} for v in p["variants"]["nodes"]]}


# Blog revenue (owner, 7 Dec 2026): which orders came from customers who visited a blog article first. Read-only.
# A journey lists the customer's visits before the order; the first 10 are enough (the check of 7 Dec found blog
# visits at most 8 days before the order). Needs read_orders; without read_all_orders Shopify shows only 60 days.
ORDER_PAGES = 200            # 50 orders a page: 10,000 orders at most per read
JOURNEY_VISITS = 10
ORDERS_WITH_JOURNEY = f"""query($q: String!, $after: String) {{
  shop {{ ianaTimezone }}
  orders(first: 50, after: $after, query: $q) {{
    pageInfo {{ hasNextPage endCursor }}
    nodes {{
      legacyResourceId createdAt cancelledAt test
      currentTotalPriceSet {{ shopMoney {{ amount currencyCode }} }}
      customerJourneySummary {{
        firstVisit {{ landingPage }}
        moments(first: {JOURNEY_VISITS}) {{ nodes {{ ... on CustomerVisit {{ landingPage }} }} }}
      }}
    }}
  }}
}}"""


class OrderListing(Listing):
    """Orders as Shopify returns them, plus the store's time zone (for each order's business date)."""
    timezone: str = "UTC"


def list_orders_with_journey(b: BrandConfig, updated_since: str) -> OrderListing:
    """Every order changed on or after `updated_since` (YYYY-MM-DD), with the pages its customer landed on before
    buying. Changed, not created, so a later refund or cancellation is read again."""
    out = OrderListing()
    after = None
    for _ in range(ORDER_PAGES):
        d = _gql(b, ORDERS_WITH_JOURNEY, {"q": f"updated_at:>={updated_since}", "after": after})
        out.timezone = (d.get("shop") or {}).get("ianaTimezone") or "UTC"
        out.extend(d["orders"]["nodes"])
        if not d["orders"]["pageInfo"]["hasNextPage"]:
            return out
        after = d["orders"]["pageInfo"]["endCursor"]
    out.truncated = True
    return out


def _article_input(a: dict) -> dict:
    metafields = []
    if a.get("meta_title"):
        metafields.append({"namespace": "global", "key": "title_tag", "type": "single_line_text_field", "value": a["meta_title"]})
    if a.get("meta_description"):
        metafields.append({"namespace": "global", "key": "description_tag", "type": "multi_line_text_field", "value": a["meta_description"]})
    out: dict[str, Any] = {
        "title": a["title"], "handle": a["handle"], "body": a["body"], "summary": a.get("summary") or None,
        "tags": a.get("tags", []), "author": {"name": a.get("author") or "Editorial Team"},
    }
    if a.get("image_url"):
        out["image"] = {"url": a["image_url"], "altText": a.get("image_alt") or a["title"]}
    if metafields:
        out["metafields"] = metafields
    return out


def _check(m: dict, what: str) -> dict:
    if m.get("userErrors"):
        raise RuntimeError(f"Shopify rejected the {what}: " + "; ".join(
            f"{'.'.join(e.get('field') or [])} {e['message']}".strip() for e in m["userErrors"]))
    if not m.get("article"):
        raise RuntimeError(f"Shopify returned no article for the {what}.")
    return m["article"]


_CREATE = """mutation($article: ArticleCreateInput!) {
  articleCreate(article: $article) { article { id handle isPublished publishedAt } userErrors { field message } } }"""
_UPDATE = """mutation($id: ID!, $article: ArticleUpdateInput!) {
  articleUpdate(id: $id, article: $article) { article { id handle isPublished publishedAt } userErrors { field message } } }"""


def publish_article(b: BrandConfig, blog_id: str, article_id: str | None, a: dict, publish_date: str | None) -> dict:
    """Make an article visible now, at a future time, or replace a live article's content.
    Called only by services/publishing.py.

    Scheduling (publish_date given): the article is saved HIDDEN with publishDate set, and Shopify makes it visible at
    that time. Shopify refuses isPublished: true together with a future publishDate, so the two are never sent together."""
    visibility: dict[str, Any] = {"isPublished": False, "publishDate": publish_date} if publish_date else {"isPublished": True}
    what = "schedule" if publish_date else "publish"
    if article_id:
        d = _gql(b, _UPDATE, {"id": article_id, "article": {**_article_input(a), **visibility}})
        res = _check(d["articleUpdate"], what)
    else:
        d = _gql(b, _CREATE, {"article": {**_article_input(a), "blogId": blog_id, **visibility}})
        res = _check(d["articleCreate"], what)
    if publish_date:
        if res.get("isPublished"):
            raise RuntimeError("Shopify made the article visible straight away instead of scheduling it. Check it in Shopify admin.")
        got = res.get("publishedAt")
        if not got or abs(parse_iso(got).timestamp() - parse_iso(publish_date).timestamp()) > 60:
            raise RuntimeError(f"Shopify saved the article hidden but did not keep the schedule (it reports {got or 'no publish date'}). "
                               "Check it in Shopify admin.")
    return res
