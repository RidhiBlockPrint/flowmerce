"""Publishing — the only code path that writes articles to Shopify.

Drafts stay in Flowmerce (owner decision 2026-11-24): nothing is sent to Shopify until a publish request is authorized.
Sending an article to Shopify, live now or hidden with a future publish date (a schedule), requires, all checked here:
  1. content approved by a reviewer, and unchanged since (content hash);
  2. a pending publish request for that same hash;
  3. a different person with publish:authorize approving it (admins may approve their own);
  4. the typed confirmation phrase PUBLISH;
  5. ALLOW_LIVE_PUBLISH=true in the server environment — off by default.
Blogs that publish themselves (owner, 9 Dec 2026, switch SEO_AUTO_PUBLISH): a calendar blog the automatic pipeline wrote,
pictured and checked is authorized by Flowmerce itself (send_automatically). Only 3 and 4, the person's click and typed
PUBLISH, are skipped; 1, 2 and 5 still hold. It only ever creates a new Shopify article: if the article is linked to one
already, or its handle is taken on Shopify, it is refused and waits for a person (14 Dec 2026).

Errors: a send Shopify refuses fails loudly (the request and the article are marked failed with Shopify's message, and a
reviewer can retry it); every send, refusal and automatic authorization goes to the audit log."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from ..audit import audit
from ..config import config
from ..db import Row, all_rows, get, now, run, tx
from ..integrations import shopify
from ..util import HttpError, parse_iso, s
from .articles import get_article
from .brands import brand

CONFIRM_PHRASE = "PUBLISH"


def _to_write(a: Row) -> dict:
    return {
        "title": a["title"], "handle": a["handle"], "body": a["body_html"], "summary": a["summary_html"],
        "tags": [t.strip() for t in (a["tags"] or "").split(",") if t.strip()], "author": a["author"],
        "image_url": a["image_url"] or None, "image_alt": a["image_alt"] or None,
        "meta_title": a["meta_title"] or None, "meta_description": a["meta_description"] or None,
    }


def _blog_id_for(a: Row) -> str:
    if a.get("shopify_blog_id"):
        return a["shopify_blog_id"]
    blog = shopify.find_blog(brand(a["brand_id"]))
    run("UPDATE articles SET shopify_blog_id = ? WHERE brand_id = ? AND shopify_blog_id IS NULL", blog["id"], a["brand_id"])
    return blog["id"]


def _adopt_existing(a: Row, blog_id: str) -> str | None:
    """Find an article with this handle already on Shopify, so a retry after a lost response updates it
    instead of creating a duplicate."""
    if a.get("shopify_article_id"):
        return a["shopify_article_id"]
    hit = next((x for x in shopify.list_articles(brand(a["brand_id"]), blog_id) if x["handle"] == a["handle"]), None)
    if hit:
        run("UPDATE articles SET shopify_article_id = ? WHERE id = ?", hit["id"], a["id"])
    return hit["id"] if hit else None


def request_publish(user: dict, aid: int, mode: str, publish_at: str | None, note: str) -> Row:
    with tx():
        a = get_article(aid)
        if mode not in ("publish_now", "schedule", "update_live"):
            raise HttpError(400, "Unknown publishing mode.")
        if a["status"] != "approved" or a["approved_hash"] != a["content_hash"]:
            raise HttpError(409, "Only reviewer-approved content can be put forward for publishing. Send it for review first.")
        if a["shopify_published"] and mode != "update_live":
            raise HttpError(409, 'This article is already live; choose "Update live article".')
        if not a["shopify_published"] and mode == "update_live":
            raise HttpError(409, "This article is not live yet; choose publish now or schedule.")
        when = None
        if mode == "schedule":
            try:
                t = parse_iso(str(publish_at or ""))
            except ValueError:
                raise HttpError(400, "Pick a date and time to schedule.")
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            if t < datetime.now(timezone.utc) + timedelta(minutes=10):
                raise HttpError(400, "Schedule at least 10 minutes ahead.")
            when = t.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        run("UPDATE publish_requests SET status='cancelled', decision_note='Replaced by a newer request', decided_at=? WHERE article_id=? AND status='pending'", now(), aid)
        r = run("""INSERT INTO publish_requests (article_id, brand_id, mode, publish_at, content_hash, version, status, requested_by, requested_at, note)
                   VALUES (?,?,?,?,?,?, 'pending', ?,?,?)""", aid, a["brand_id"], mode, when, a["content_hash"], a["version"], user["id"], now(), s(note, 2000))
        run("UPDATE articles SET status='publish_requested', publish_at=?, updated_at=? WHERE id=?", when, now(), aid)
        audit(user, "publish.request", "publish_request", r.last_id, a["brand_id"],
              f"{a['title']} — {mode.replace('_', ' ')}" + (f" at {when}" if when else ""), {"articleId": aid, "version": a["version"]})
        return get("SELECT * FROM publish_requests WHERE id = ?", r.last_id)  # type: ignore[return-value]


def _load_request(rid: int) -> Row:
    r = get("SELECT * FROM publish_requests WHERE id = ?", rid)
    if not r:
        raise HttpError(404, "Publish request not found.")
    return r


def _preflight(user: dict, req: Row, confirm: object) -> Row:
    if str(confirm or "").strip() != CONFIRM_PHRASE:
        raise HttpError(400, f"Type {CONFIRM_PHRASE} to confirm.", "confirmation_required")
    if req["requested_by"] == user["id"] and user["role"] != "admin":
        raise HttpError(403, "Someone other than the requester must authorize publishing.", "separation_of_duties")
    return _ready_to_send(req)


def _ready_to_send(req: Row) -> Row:
    """The checks every send passes, whoever authorizes it: unchanged approved content, the server switch, a Shopify
    connection and a schedule still in the future. Returns the article."""
    a = get_article(req["article_id"])
    if a["content_hash"] != req["content_hash"] or a["approved_hash"] != req["content_hash"]:
        run("UPDATE publish_requests SET status='cancelled', decision_note='Content changed after the request', decided_at=? WHERE id=?", now(), req["id"])
        raise HttpError(409, "The article changed after this request was made. It needs a new review and request.", "stale_request")
    if not config.allow_live_publish:
        raise HttpError(423, "Live publishing is switched off on this server (ALLOW_LIVE_PUBLISH is not set). Nothing was sent to Shopify.", "publishing_disabled")
    if not shopify.configured(brand(a["brand_id"])):
        raise HttpError(412, "Shopify Admin API is not set up for this brand.", "pending_setup")
    if req["mode"] == "schedule" and parse_iso(req["publish_at"]) < datetime.now(timezone.utc) + timedelta(minutes=1):
        raise HttpError(409, "The scheduled time has passed. Ask for a new schedule.", "schedule_passed")
    return a


def _execute(user: dict | None, req: Row, a: Row,
             find_existing: Callable[[Row, str], str | None] = _adopt_existing) -> dict:
    """Send the article to Shopify. `find_existing` gives the Shopify article to update, or None to create one."""
    b = brand(a["brand_id"])
    run("UPDATE publish_requests SET attempts = attempts + 1 WHERE id = ?", req["id"])
    try:
        blog_id = _blog_id_for(a)
        existing = find_existing(a, blog_id)
        scheduled = req["mode"] == "schedule"
        res = shopify.publish_article(b, blog_id, existing, _to_write(a), req["publish_at"] if scheduled else None)
        t = now()
        # A scheduled article sits hidden in Shopify until its publish date, so it is not marked live here. The Shopify
        # sync flips it to published (shopify_published=1) once Shopify reports it visible.
        run("""UPDATE articles SET status=?, shopify_article_id=?, shopify_blog_id=?, shopify_published=?, live_hash=?, live_url=?,
                 published_at=?, publish_at=?, shopify_synced_at=?, last_error=NULL, updated_at=? WHERE id=?""",
            "scheduled" if scheduled else "published", res["id"], blog_id, 0 if scheduled else 1, a["content_hash"],
            f"https://{b.storefront_domain}/blogs/{b.blog_handle}/{res['handle']}",
            res.get("publishedAt") or (req["publish_at"] if scheduled else t), req["publish_at"] if scheduled else None, t, t, a["id"])
        run("UPDATE publish_requests SET status='executed', executed_at=?, error=NULL WHERE id=?", t, req["id"])
        action = "publish.scheduled" if scheduled else "publish.update_live" if req["mode"] == "update_live" else "publish.live"
        audit(user, action, "article", a["id"], a["brand_id"], f"{a['title']} (v{a['version']})", {"requestId": req["id"], "shopifyId": res["id"]})
        return {"ok": True, "article": get_article(a["id"])}
    except Exception as e:
        msg = getattr(e, "message", None) or str(e)
        run("UPDATE publish_requests SET status='failed', error=? WHERE id=?", msg[:2000], req["id"])
        run("UPDATE articles SET status='failed', last_error=?, updated_at=? WHERE id=?", msg[:1000], now(), a["id"])
        audit(user, "publish.failed", "article", a["id"], a["brand_id"], msg[:300], {"requestId": req["id"]})
        raise HttpError(502, f"Shopify did not accept the publish: {msg}", "publish_failed")


def authorize_request(user: dict, rid: int, confirm: object, note: str) -> dict:
    req = _load_request(rid)
    if req["status"] != "pending":
        raise HttpError(409, f"This request is already {req['status']}.")
    a = _preflight(user, req, confirm)
    run("UPDATE publish_requests SET status='approved', decided_by=?, decided_at=?, decision_note=? WHERE id=?", user["id"], now(), s(note, 2000), rid)
    audit(user, "publish.authorize", "publish_request", rid, a["brand_id"], a["title"])
    return _execute(user, {**req, "status": "approved"}, a)


AUTO_NOTE = "Sent by Flowmerce (auto): the automatic blog pipeline wrote and checked it, and SEO_AUTO_PUBLISH is on."


def send_automatically(rid: int) -> dict:
    """Authorize and send one pending publish request with no person: only for a blog that publishes itself
    (services/auto_blog.publishes_itself decides; this does not)."""
    req = _load_request(rid)
    if req["status"] != "pending":
        raise HttpError(409, f"This request is already {req['status']}.")
    a = _ready_to_send(req)
    _refuse_if_already_on_shopify(a)
    run("UPDATE publish_requests SET status='approved', decided_by=NULL, decided_at=?, decision_note=? WHERE id=?", now(), AUTO_NOTE, rid)
    audit(None, "publish.authorize_auto", "publish_request", rid, a["brand_id"], a["title"])
    return _execute(None, {**req, "status": "approved"}, a, find_existing=_always_new)


def _refuse_if_already_on_shopify(a: Row) -> None:
    """A blog that publishes itself only ever creates a new Shopify article (owner rule, 9 Dec 2026; guard added 14 Dec):
    if the article is already linked to one, or Shopify already has an article with its handle, nothing is sent and the
    request waits under Publishing for a person, who may update it on purpose."""
    linked = a.get("shopify_article_id")
    taken = linked or a["handle"] in _shopify_handles(a)
    if not taken:
        return
    why = "it is already linked to a Shopify article" if linked else f"Shopify already has an article at /{a['handle']}"
    audit(None, "publish.auto_refused", "article", a["id"], a["brand_id"], f"{a['title']}: {why}")
    raise HttpError(409, f"Flowmerce only publishes new blogs by itself, and {why}. A person must check it and publish it by hand.",
                    "already_on_shopify")


def _shopify_handles(a: Row) -> set[str]:
    """The handles already on the brand's Shopify blog. A failed read is an HttpError naming the article, so the blog
    waits under Publishing for a person and its calendar slot says why, instead of the pipeline step failing."""
    try:
        return {x["handle"] for x in shopify.list_articles(brand(a["brand_id"]), _blog_id_for(a))}
    except HttpError:
        raise
    except Exception as e:  # noqa: BLE001 — any Shopify failure becomes the message the slot shows
        msg = getattr(e, "message", None) or str(e)
        raise HttpError(502, f"Shopify could not be asked whether \"{a['title']}\" is already there ({msg}).",
                        "shopify_unreachable") from e


def _always_new(a: Row, blog_id: str) -> None:
    """A blog that publishes itself always creates a new Shopify article: _refuse_if_already_on_shopify has just
    checked that none exists, so Shopify's article list is not read a second time."""
    return None


def retry_request(user: dict, rid: int, confirm: object) -> dict:
    req = _load_request(rid)
    if req["status"] != "failed":
        raise HttpError(409, "Only failed publishes can be retried.")
    a = _preflight(user, req, confirm)
    audit(user, "publish.retry", "publish_request", rid, a["brand_id"], a["title"])
    return _execute(user, req, a)


def reject_request(user: dict, rid: int, note: str) -> None:
    req = _load_request(rid)
    if req["status"] not in ("pending", "failed"):
        raise HttpError(409, f"This request is already {req['status']}.")
    if not str(note or "").strip():
        raise HttpError(400, "Give a reason for rejecting.")
    with tx():
        run("UPDATE publish_requests SET status='rejected', decided_by=?, decided_at=?, decision_note=? WHERE id=?", user["id"], now(), s(note, 2000), rid)
        run("UPDATE articles SET status='approved', publish_at=NULL, updated_at=? WHERE id=? AND status IN ('publish_requested','failed')", now(), req["article_id"])
    audit(user, "publish.reject", "publish_request", rid, req["brand_id"], s(note, 200))


def cancel_request(user: dict, rid: int) -> None:
    req = _load_request(rid)
    if req["status"] not in ("pending", "failed"):
        raise HttpError(409, f"This request is already {req['status']}.")
    if req["requested_by"] != user["id"] and user["role"] != "admin":
        raise HttpError(403, "Only the requester or an admin can withdraw a request.")
    with tx():
        run("UPDATE publish_requests SET status='cancelled', decided_by=?, decided_at=?, decision_note='Withdrawn' WHERE id=?", user["id"], now(), rid)
        run("UPDATE articles SET status='approved', publish_at=NULL, updated_at=? WHERE id=? AND status IN ('publish_requested','failed')", now(), req["article_id"])
    audit(user, "publish.cancel", "publish_request", rid, req["brand_id"])


def publishing_queue(brand_id: str | None) -> dict:
    bw = "AND r.brand_id = ?" if brand_id else ""
    aw = "AND brand_id = ?" if brand_id else ""
    args = [brand_id] if brand_id else []
    requests = [{**r, "stale": r["article_hash"] != r["content_hash"]} for r in all_rows(
        f"""SELECT r.*, a.title, a.handle, a.version AS article_version, a.content_hash AS article_hash, a.shopify_published,
                   ru.name AS requested_by_name, du.name AS decided_by_name
            FROM publish_requests r JOIN articles a ON a.id = r.article_id
            LEFT JOIN users ru ON ru.id = r.requested_by LEFT JOIN users du ON du.id = r.decided_by
            WHERE 1=1 {bw} ORDER BY CASE r.status WHEN 'pending' THEN 0 WHEN 'failed' THEN 1 ELSE 2 END, r.requested_at DESC LIMIT 200""", *args)]
    return {
        "requests": requests,
        "scheduled": all_rows(f"SELECT id, brand_id, title, publish_at, live_url FROM articles WHERE status = 'scheduled' {aw} ORDER BY publish_at", *args),
        # Every article that exists in Shopify but is not visible there, whoever created it: drafts imported from Shopify
        # (origin shopify_admin / shopify_public) and hidden drafts saved from Flowmerce (origin app / claude). The status
        # is the Flowmerce workflow status; being hidden in Shopify says nothing about approval.
        "drafts": all_rows(f"""SELECT id, brand_id, title, status, version, origin, shopify_synced_at, updated_at FROM articles
                               WHERE shopify_article_id IS NOT NULL AND shopify_published = 0 AND status != 'scheduled' {aw}
                               ORDER BY updated_at DESC""", *args),
        "readyForRequest": all_rows(f"SELECT id, brand_id, title, version, approved_at, shopify_published FROM articles WHERE status = 'approved' AND approved_hash = content_hash {aw} ORDER BY approved_at DESC", *args),
        "livePublishingEnabled": config.allow_live_publish,
        "confirmPhrase": CONFIRM_PHRASE,
    }
