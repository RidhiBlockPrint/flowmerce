"""Claude (Anthropic Messages API) for topic research and first drafts.

It runs the requests this dashboard makes, and each one is logged as a workflow run or an AI job. It has no
view of Claude agents running elsewhere; those report progress through the job callbacks on
POST /api/hooks/workflow (see docs/decisions/0009-ai-job-bridge.md).

Output is constrained to JSON with structured outputs (output_config.format). Server-side refusal
fallbacks are on by default (CLAUDE_FALLBACKS=false turns them off).

Failures are raised as ClaudeError (a RuntimeError, so older callers keep working) with a kind, a retryable
flag and, for rate limits, the server's Retry-After. This module retries only what is safe to retry: rate
limits, 5xx and connection errors, a bounded number of times with exponential backoff. It never retries
authentication or invalid-request errors, and it never retries a timeout or an answer that broke off half way,
because the request may already have been processed and charged (marked ambiguous, so a person decides)."""
from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable
from datetime import date
from typing import Any

from ..config import BrandConfig, config
from ..services.knowledge import brand_knowledge   # a leaf module: it only reads the brand's files
from ..util import HttpError
from .clock import cut_off_after

log = logging.getLogger(__name__)

_client = None
_client_lock = threading.Lock()
_usage = threading.local()
MAX_BACKOFF_SECONDS = 30.0
LATE = "Claude did not finish in time, so the call was closed."


class ClaudeError(RuntimeError):
    """A classified Claude failure. kind: auth, rate_limit, invalid_request, refusal, truncated, invalid_output,
    server, connection, timeout. ambiguous=True means the request may already have been executed."""

    def __init__(self, message: str, kind: str, retryable: bool = False, retry_after: float | None = None, ambiguous: bool = False):
        super().__init__(message)
        self.kind = kind
        self.retryable = retryable
        self.retry_after = retry_after
        self.ambiguous = ambiguous


def configured() -> bool:
    return bool(config.anthropic_api_key)


def _get_client():
    global _client
    if not configured():
        raise HttpError(412, "ANTHROPIC_API_KEY is not set on the server.", "pending_setup")
    with _client_lock:
        if _client is None:
            import anthropic
            # Retries are done here (bounded, classified), so the SDK's own are off.
            _client = anthropic.Anthropic(api_key=config.anthropic_api_key, timeout=float(config.claude_timeout), max_retries=0)
        return _client


def take_usage() -> dict:
    """Metadata of the last Claude call made on this thread (model, tokens, request id, attempts, duration), then clear it.
    Never contains the prompt, the key or the answer."""
    u = getattr(_usage, "last", None) or {}
    _usage.last = None
    return u


def _retry_after(e: object) -> float | None:
    try:
        v = e.response.headers.get("retry-after")  # type: ignore[attr-defined]
        return max(0.0, float(v)) if v is not None else None
    except (AttributeError, TypeError, ValueError):
        return None


def _classify(e: Exception) -> ClaudeError:
    import anthropic
    if isinstance(e, anthropic.APITimeoutError):   # a subclass of APIConnectionError: test it first
        return ClaudeError("Claude did not answer in time. The request may still have been processed, so it was not retried automatically.", "timeout", ambiguous=True)
    if isinstance(e, anthropic.APIConnectionError):
        return ClaudeError("Could not reach the Claude API.", "connection", retryable=True)
    if isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return ClaudeError("Claude rejected the API key or its permissions. Check ANTHROPIC_API_KEY.", "auth")
    if isinstance(e, anthropic.RateLimitError):
        return ClaudeError("Claude rate limit reached (429).", "rate_limit", retryable=True, retry_after=_retry_after(e))
    if isinstance(e, (anthropic.BadRequestError, anthropic.NotFoundError, anthropic.UnprocessableEntityError)):
        return ClaudeError(f"Claude rejected the request ({getattr(e, 'status_code', 400)}): {getattr(e, 'message', 'invalid request')}", "invalid_request")
    if isinstance(e, anthropic.APIStatusError):
        status = getattr(e, "status_code", 0)
        return ClaudeError(f"Claude API error {status}: {getattr(e, 'message', '')}", "server" if status >= 500 else "invalid_request",
                           retryable=status in (408, 409, 425) or status >= 500, retry_after=_retry_after(e))
    return ClaudeError(f"Unexpected Claude error: {type(e).__name__}", "server")


def with_retries(send: Callable[[], Any], tries: int | None = None) -> tuple[Any, int]:
    """Send one request and return (Claude's message, the number of tries). Only what is safe to repeat is sent again
    (see the module note). Shared by _structured and by the web search (claude_search.py).
    `tries` limits the sends for one call (1: never again)."""
    import anthropic
    attempt = 0
    while True:
        attempt += 1
        try:
            return send(), attempt
        except anthropic.AnthropicError as e:
            err = _classify(e)
            if not err.retryable or attempt > config.claude_max_retries or attempt == tries:
                log.warning("Claude call failed: kind=%s attempts=%d", err.kind, attempt)
                raise err from e
            wait = min(MAX_BACKOFF_SECONDS, err.retry_after if err.retry_after is not None else 2.0 ** attempt)
            log.info("Claude call retrying after %s: attempt %d, waiting %.1fs", err.kind, attempt, wait)
            time.sleep(wait)


def finished(stream: Any) -> Any:
    """The finished answer of a stream. A line that drops while Claude is answering is never sent again: the answer may
    already be charged. Newer versions of Claude's library call that a failed connection, which with_retries would
    repeat, so it is told apart here (22 Dec 2026)."""
    import anthropic
    try:
        return stream.get_final_message()
    except Exception as e:
        dropped = isinstance(e, anthropic.APIConnectionError) and not isinstance(e, anthropic.APITimeoutError)
        if isinstance(e, anthropic.AnthropicError) and not dropped:
            raise   # Claude said why: with_retries puts it in words
        raise ClaudeError(f"The connection to Claude broke off ({type(e).__name__}).", "timeout", ambiguous=True) from e


def _final(stream: Any, until: float | None) -> Any:
    """The finished answer of a stream. With `until` (time.monotonic) the call is cut off then, whatever Claude still sends."""
    if until is None:
        return finished(stream)
    with cut_off_after(stream.response, until - time.monotonic()) as late:
        try:
            message = finished(stream)
        except Exception as e:
            if not late.is_set():
                raise
            raise ClaudeError(LATE, "timeout", ambiguous=True) from e
    if late.is_set():   # a connection that was shut can look like the end of the answer
        raise ClaudeError(LATE, "timeout", ambiguous=True)
    return message


def _structured(system: str | list[dict], prompt: str | list[dict], schema: dict, effort: str, max_tokens: int = 32000,
                model: str | None = None, within: float | None = None) -> tuple[dict, str]:
    """`prompt` is text, or a list of content blocks (text and images) for a request that shows Claude pictures.
    `model` overrides CLAUDE_MODEL for one call (Creative's tagging uses a smaller model). Haiku has no server-side
    refusal fallback, so the fallback parameter is only sent to the other models. `within` is a limit in seconds on the
    clock for the whole call: it is sent once, and closed when the time is up (Instagram's edit briefs, 22 Dec 2026)."""
    client = _get_client()
    extra: dict = {"output_config": {"effort": effort, "format": {"type": "json_schema", "schema": schema}}}
    use_model = model or config.claude_model
    use_fallbacks = config.claude_fallbacks and not use_model.startswith("claude-haiku")
    params = dict(model=use_model, max_tokens=max_tokens, thinking={"type": "adaptive"}, system=system,
                  messages=[{"role": "user", "content": prompt}])

    until = None
    if within is not None:
        import anthropic
        until = time.monotonic() + within
        params["timeout"] = anthropic.Timeout(within, connect=10.0)   # the wait for the first word

    def send():
        if use_fallbacks:
            extra["fallbacks"] = "default"
            with client.beta.messages.stream(**params, betas=["server-side-fallback-2026-07-01"], extra_body=extra) as stream:
                return _final(stream, until)
        with client.messages.stream(**params, extra_body=extra) as stream:
            return _final(stream, until)

    started = time.monotonic()
    message, attempt = with_retries(send, None if within is None else 1)
    u = getattr(message, "usage", None)
    _usage.last = {"model": message.model, "requestId": getattr(message, "_request_id", None), "attempts": attempt,
                   "inputTokens": getattr(u, "input_tokens", None), "outputTokens": getattr(u, "output_tokens", None),
                   "cacheWriteTokens": getattr(u, "cache_creation_input_tokens", None) or 0,
                   "cacheReadTokens": getattr(u, "cache_read_input_tokens", None) or 0,
                   "durationMs": int((time.monotonic() - started) * 1000), "stopReason": message.stop_reason}
    log.info("Claude call finished: %s", _usage.last)
    if message.stop_reason == "refusal":
        raise ClaudeError("Claude declined this request (refusal). Rephrase the topic and retry.", "refusal")
    if message.stop_reason == "max_tokens":
        raise ClaudeError("Claude ran out of output tokens before finishing. Retry or narrow the request.", "truncated")
    text = "".join(b.text for b in message.content if getattr(b, "type", "") == "text")
    try:
        data = json.loads(text)
    except ValueError as e:
        raise ClaudeError("Claude returned output that is not valid JSON.", "invalid_output") from e
    if not isinstance(data, dict):
        raise ClaudeError("Claude returned JSON that is not an object.", "invalid_output")
    return data, message.model


# ---------------------------------------------------------------- the system prompt

def _brand_system(b: BrandConfig, v: dict) -> list[dict]:
    """System prompt as two blocks. The first (role, ground rules and the brand's own documents) is identical for every
    request of a brand, so it is cached. The second holds what people edit on the dashboard (voice fields and standing
    instructions); it sits after the cache breakpoint, so editing it never invalidates the cached documents."""
    docs = brand_knowledge(b.id)
    head = "\n".join([
        f"You are the SEO content strategist and blog writer for {b.name} ({b.storefront_domain}), an online store selling hand block-printed cotton home textiles.",
        "Write for people first and search engines second. Do not invent statistics, awards, certifications, prices, shipping promises, reviews, "
        "quotes, product facts or URLs. If a fact about the store is not given to you, leave it out or list it under notes.needs_confirmation.",
        "Internal business figures (sales, revenue, order counts, shares) are background only: never put them in public article text.",
        "",
        f"{b.name}'s own brand documents follow. They are your operating specification: follow their voice, vocabulary, banned words, "
        "claims rules and approved article shape exactly.",
        "Some documents describe tools and steps you do not have here (Shopify or Dropbox connectors, saving drafts, publishing, approval gates). "
        "In this setting you only return the JSON asked for; Flowmerce saves it as an unpublished draft and people review and publish it. "
        "Put anything those steps need a person to check under notes.",
        "Approval in this setup: the owner has allowed Flowmerce to approve topics and drafts automatically and save them as hidden "
        "Shopify drafts. Going live still needs a person. Do not list missing topic or draft approvals as a problem; do list facts to confirm.",
    ])
    first: dict = {"type": "text", "text": f"{head}\n\n{docs}" if docs else head}
    if docs:
        first["cache_control"] = {"type": "ephemeral"}
    tail = [
        f"Voice note from the dashboard: {v['voice']}" if v.get("voice") else "",
        f"Audience note from the dashboard: {v['audience']}" if v.get("audience") else "",
        f"Never: {v['avoid']}" if v.get("avoid") else "",
    ]
    standing = str(v.get("claudeInstructions") or "").strip()
    if standing:
        tail += ["", "Standing instructions from the team (follow them; where they conflict with the documents they win, "
                     "except that you still never invent facts):", standing]
    from ..services import learning      # imported here: the lessons live in the database, read per request
    learned = learning.prompt_block(b.id, ("topics", "writing"))
    if learned:
        tail += ["", learned]
    blocks = [first]
    tail_text = "\n".join(tail).strip()
    if tail_text:
        blocks.append({"type": "text", "text": tail_text})
    return blocks


def _events_lines(events: list[dict] | None) -> list[str]:
    if not events:
        return []
    return ["", "Upcoming events and seasons (event date, name, the latest date an article for it should be live):",
            *[f"- {e['date']}: {e['name']} (publish by {e['publish_by']})" + (f" - {e['note']}" if e.get("note") else "") for e in events[:20]]]


# ---------------------------------------------------------------- topics

TOPIC_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["title", "primary_keyword", "secondary_keywords", "intent", "rationale"],
    "properties": {
        "title": {"type": "string"}, "primary_keyword": {"type": "string"},
        "secondary_keywords": {"type": "array", "items": {"type": "string"}},
        "intent": {"type": "string", "enum": ["informational", "commercial", "transactional", "navigational"]},
        "rationale": {"type": "string"},
    }}


def research_topics(b: BrandConfig, v: dict, existing_titles: list[str], products: list[str], queries: list[str], count: int, focus: str = "",
                    events: list[dict] | None = None, sister_titles: list[str] | None = None) -> tuple[dict, str]:
    schema = {"type": "object", "additionalProperties": False, "required": ["topics"],
              "properties": {"topics": {"type": "array", "items": TOPIC_SCHEMA}}}
    parts = [
        f"Today is {date.today().isoformat()}. Propose {count} new blog topics for {b.name}.",
        f"Focus: {focus}" if focus else "",
        "Each topic needs one primary keyword a shopper would actually type, 2-5 secondary keywords, the search intent, "
        "and one or two sentences on why it fits this store and this moment.",
        "Prefer topics that fit the brand documents' content pillars and gaps, and upcoming events whose publish-by date is still ahead.",
        "Do not repeat or closely overlap these existing articles:",
        *[f"- {t}" for t in existing_titles[:80]],
        *(["", "The sister brand (same owner, same shoppers) already has these articles or topics. Do not propose the same topic; "
            "stay inside this brand's own topic area from its editorial rules, or take a clearly different angle:",
            *[f"- {t}" for t in sister_titles[:80]]] if sister_titles else []),
        ("\nProducts the store sells (link-worthy):\n" + "\n".join(f"- {p}" for p in products[:60])) if products else "",
        ("\nSearch queries that already bring visitors to the blog (from Search Console):\n" + "\n".join(f"- {q}" for q in queries[:40])) if queries else "",
        *_events_lines(events),
        "You have no keyword-volume data: do not state or guess search volumes.",
    ]
    return _structured(_brand_system(b, v), "\n".join(p for p in parts if p), schema, "medium")


# ---------------------------------------------------------------- drafts

# The dashboard's SEO score (frontend/src/lib/seo.js). Keep the two in step.
SEO_RULES = """The dashboard scores every article with these checks. Meet all of them:
- title: 30-70 characters, contains the primary keyword (the exact phrase, any case). Write it as the shopper's question or task;
  no price or currency sign, no year unless the content is about that year, correct apostrophes (New Year's Eve).
- meta_title: 60 characters or fewer, contains the primary keyword.
- meta_description: 120-160 characters (aim for 140-155), contains the primary keyword, says what the reader gets.
- body_html: the exact primary keyword appears in the first <p> and in at least one <h2>; at least 2 <h2> headings; no <h1> (the theme renders the title).
- body_html: 600-900 words of useful text, never more than about 950 (owner decision 2026-11-30: picture-led blogs, used in
  marketing emails too; this overrides any longer length in the brand documents). Short sections; the pictures carry the story. Never pad.
- body_html: help first, products after: no product or collection link in the opening answer paragraph, and 3-6 product
  recommendations at most, each because it fits the advice (blog research 2026-11-30: catalogue-style posts lose readers).
- body_html: at least 2 internal links (aim for 3-8, never more than 10: link only where it helps the reader), with hrefs copied exactly from the link list below, and descriptive anchor text. Do not link the same page twice.
- handle: lowercase words joined by hyphens, 75 characters or fewer, containing the main words of the primary keyword.
- image_url: the featured image. Copy the image URL of the most relevant product from the product list exactly, or "" if none fits.
- image_alt: describe what that product photo shows, using its product name; not a keyword list. Empty when image_url is empty.
- Pictures tell the whole journey of the title (owner request 2026-11-30): 7-8 pictures in the body, one per section, in
  story order from the first moment to the finished result, so that scrolling through the pictures alone tells the title's
  story. Before writing, plan that journey as 7-8 moments and build the sections around them. Each moment is either:
  * a product photo, when a product from the list shows that moment, written as
    <figure><img src="..." alt="..."><figcaption>one short line, with a link to the product</figcaption></figure>
    right after its section. Copy each src exactly from the product list's image URLs, use a product once, never repeat the
    featured image, and describe what each photo shows in its alt text; or
  * a lifestyle scene (notes.scenes below): 1-3 products from the list shown in use in that moment (a laid table, a
    styled bed, hands at work). Flowmerce makes it from the products' real photos and puts it under that section's
    heading, so write no <img> for it."""

BODY_HTML_RULES = ("body_html: clean HTML using only <h2>, <h3>, <p>, <ul>, <ol>, <li>, <strong>, <em>, <a>, <blockquote>, "
                   "<figure>, <img>, <figcaption>, <table>, <thead>, <tbody>, <tr>, <th>, <td>. No inline styles, no scripts. Open with "
                   "a short answer paragraph (40-70 words) that answers the main question and contains the primary keyword. Then 7-8 "
                   "short sections in the order of the title's journey, each an <h2> that says what it answers and 2-3 sentences (about "
                   "40-80 words), each with its one picture: easy to scan on a phone and to lift into an email. Keep the order the brand documents approve (help first, "
                   "products after the help). Add a short FAQ (an <h2> with 2-3 <h3> questions) only for questions the body does not "
                   "already answer, and end with one closing line.")

NOTES_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["secondary_keywords", "needs_confirmation", "recommendations", "technical_checks", "sources", "next_article", "image_brief", "scenes"],
    "properties": {
        "secondary_keywords": {"type": "array", "items": {"type": "string"}},
        "needs_confirmation": {"type": "array", "items": {"type": "string"}},
        "recommendations": {"type": "array", "items": {"type": "string"}},
        "technical_checks": {"type": "array", "items": {"type": "string"}},
        "sources": {"type": "array", "items": {"type": "string"}},
        "next_article": {"type": "string"},
        "image_brief": {"type": "string"},
        "scenes": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["after_heading", "description", "alt", "products"],
            "properties": {"after_heading": {"type": "string"}, "description": {"type": "string"}, "alt": {"type": "string"},
                           "products": {"type": "array", "items": {"type": "string"}}}}},
    }}
# Picture text limits, told to Claude below and applied in services/ai_results.py. On 7 Dec 2026 a Ridhi draft was thrown
# away because a scene's alt text naming long product titles ran past 250 characters, and Claude had not been told.
SCENE_ALT_MAX = 250
SCENE_DESCRIPTION_MAX = 800
NOTES_RULES = f"""notes (shown to the team beside the draft, never published):
- secondary_keywords: the related terms the article covers.
- needs_confirmation: every claim, fact or brand decision a person must confirm before publishing (open questions from the brand documents that this article touches, facts you could not verify). Be specific.
- recommendations: concrete actions that would make this article or its results better (photos to take, older posts that should link here, a product page to fix, outreach ideas). At most 8.
- technical_checks: checks an admin should do in Shopify or Search Console for this article (indexing, schema the theme already outputs, broken pages the documents mention).
- sources: the brand documents (by file name) and any external sources you relied on. Never invent a URL.
- next_article: the next helpful article in the reader's journey, as a working title.
- image_brief: if no product photo fits, a short brief for the photo to take; otherwise "".
- scenes: 3-5 lifestyle photographs Flowmerce makes with an image tool and puts into the article: moments of the title's
  journey (a laid table, a styled bed, hands at work, a room in a season, the result) that show OUR products in use. Together
  with the product photos they give every section exactly one picture, 7-8 in all. STRICT RULE (owner, 2026-12-02): a scene
  shows only products from the product list above; EVERY textile in it (tablecloth, runner, napkins, cushions, stockings,
  throws) is one of the products you list for it, from the same store, with no other fabric, plain or patterned, and no
  tassels, fringe or trims the product does not have. If the moment needs napkins, list a real napkin product. Never
  describe a print, pattern or product that is not in the list. For each:
  after_heading, the exact text of the <h2> it belongs under (a section that has no product photo); products, 1-3 product
  titles copied exactly from the product list (the tablecloth, runner, napkins, stockings and so on the picture shows; their
  real photos are sent to the image tool, which copies them exactly); description, that moment in one or two sentences for a
  photographer (setting, light, mood, where each listed product sits, and how it follows the picture before it), naming
  those products by their titles, at most {SCENE_DESCRIPTION_MAX} characters; alt, one short sentence of alt text naming
  the products (a shortened product name is fine), at most {SCENE_ALT_MAX} characters."""

# Added to the draft and revision rules while SEO_FRESH_PICTURES is on (owner, 22 Dec 2026; services/picture_variety).
VARIETY_RULE = """- Every picture must look clearly different from the others in the article, even when it shows the same product: give each
  scene its own moment, camera distance and angle, light and arrangement, and vary which products are shown. When several
  products suit a section equally well, choose one the article has not shown yet. This never changes a product's own print."""


def _variety_lines() -> list[str]:
    return [VARIETY_RULE] if config.seo_fresh_pictures else []


ARTICLE_FIELDS = ["title", "handle", "meta_title", "meta_description", "summary_html", "body_html", "tags", "image_url", "image_alt", "notes"]
ARTICLE_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ARTICLE_FIELDS,
    "properties": {**{f: {"type": "string"} for f in ARTICLE_FIELDS if f not in ("tags", "notes")},
                   "tags": {"type": "array", "items": {"type": "string"}}, "notes": NOTES_SCHEMA},
}


def _link_lines(links: list[dict]) -> list[str]:
    products = [x for x in links if x.get("kind") != "article"]
    articles = [x for x in links if x.get("kind") == "article"]
    out = ["", "Internal link targets (use these hrefs exactly; pages the brand documents list as verified live may also be used):"]
    out += [f"- Product: {x['title']} | {x['url']}" + (f" | image: {x['image_url']}" if x.get("image_url") else "") for x in products[:60]]
    out += [f"- Article: {x['title']} | {x['url']}" for x in articles[:20]]
    return out


def generate_draft(b: BrandConfig, v: dict, topic: dict, links: list[dict]) -> tuple[dict, str]:
    parts = [
        f"Today is {date.today().isoformat()}. Write a complete blog article for {b.name}.",
        f"Working title: {topic['title']}",
        f"Primary keyword: {topic['primary_keyword']}",
        f"Secondary keywords: {topic['secondary_keywords']}" if topic.get("secondary_keywords") else "",
        f"Search intent: {topic['intent']}",
        f"Editor notes: {topic['notes']}" if topic.get("notes") else "",
        "",
        SEO_RULES,
        "",
        "Other fields:",
        f"- {BODY_HTML_RULES}",
        "- summary_html: one or two sentences in a <p> for the blog listing.",
        "- tags: 3-6 short, useful tags (categories for readers, not keyword lists).",
        "",
        NOTES_RULES,
        *_variety_lines(),
        *_link_lines(links),
    ]
    return _structured(_brand_system(b, v), "\n".join(parts), ARTICLE_SCHEMA, "high")


REVISABLE = ("title", "handle", "primary_keyword", "meta_title", "meta_description", "summary_html", "body_html", "tags", "image_url", "image_alt")


def revise_draft(b: BrandConfig, v: dict, article: dict, instructions: str, links: list[dict]) -> tuple[dict, str]:
    """Apply a person's change request to an existing draft and return the whole updated article (same shape as a new draft)."""
    current = {f: article.get(f, "") or "" for f in REVISABLE}
    parts = [
        f"Today is {date.today().isoformat()}. Revise this {b.name} blog draft.",
        "",
        "Requested changes from the team:",
        instructions.strip(),
        "",
        "Apply the requested changes. Keep everything else as it is unless a change is needed to keep the brand rules or the SEO checks below.",
        f"The primary keyword stays: {current['primary_keyword']}" if current["primary_keyword"] else "",
        "Return the complete updated article, not only the changed parts. Start notes.recommendations with one line saying what you changed.",
        "",
        "Current draft (JSON):",
        json.dumps(current, ensure_ascii=False),
        "",
        SEO_RULES,
        "",
        f"- {BODY_HTML_RULES}",
        "",
        NOTES_RULES,
        *_variety_lines(),
        *_link_lines(links),
    ]
    return _structured(_brand_system(b, v), "\n".join(parts), ARTICLE_SCHEMA, "high")


# ---------------------------------------------------------------- Ask Claude (small, synchronous helpers)

ASSIST_KINDS = ("topic", "keywords", "seo_fields")
_ASSIST_SCHEMAS: dict[str, dict] = {
    "topic": {"type": "object", "additionalProperties": False, "required": ["suggestions"],
              "properties": {"suggestions": {"type": "array", "items": TOPIC_SCHEMA}}},
    "keywords": {"type": "object", "additionalProperties": False, "required": ["primary_keyword", "secondary_keywords", "intent", "rationale"],
                 "properties": {"primary_keyword": {"type": "string"}, "secondary_keywords": {"type": "array", "items": {"type": "string"}},
                                "intent": {"type": "string", "enum": ["informational", "commercial", "transactional", "navigational"]},
                                "rationale": {"type": "string"}}},
    "seo_fields": {"type": "object", "additionalProperties": False,
                   "required": ["title", "meta_title", "meta_description", "handle", "summary", "tags", "image_alt"],
                   "properties": {"title": {"type": "string"}, "meta_title": {"type": "string"}, "meta_description": {"type": "string"},
                                  "handle": {"type": "string"}, "summary": {"type": "string"},
                                  "tags": {"type": "array", "items": {"type": "string"}}, "image_alt": {"type": "string"}}},
}


def assist(b: BrandConfig, v: dict, kind: str, context: dict, existing_titles: list[str] | None = None,
           events: list[dict] | None = None) -> tuple[dict, str]:
    """One quick suggestion for a field a person is filling in. Nothing is saved: the dashboard shows it and the person decides."""
    ctx = json.dumps(context, ensure_ascii=False)[:20000]
    if kind == "topic":
        parts = [f"Today is {date.today().isoformat()}. Suggest 3 blog topics for {b.name} based on what the person has typed so far (it may be partial or empty):",
                 ctx, "Each needs a title, one primary keyword a shopper would actually type, 2-5 secondary keywords, the intent and a one-sentence rationale.",
                 "Avoid overlapping these existing articles:", *[f"- {t}" for t in (existing_titles or [])[:80]], *_events_lines(events),
                 "You have no keyword-volume data: do not state or guess search volumes."]
    elif kind == "keywords":
        parts = [f"Choose the keywords for this {b.name} blog topic:", ctx,
                 "Return the one primary keyword a shopper would actually type (a phrase that can appear naturally in the title), "
                 "3-6 secondary keywords, the intent, and one sentence on why.",
                 "You have no keyword-volume data: do not state or guess search volumes."]
    elif kind == "seo_fields":
        parts = [f"Write the SEO fields for this {b.name} article. The current values and the article text follow:", ctx, "", SEO_RULES,
                 "summary: one or two sentences for the blog listing (plain text). tags: 3-6 useful tags. "
                 "image_alt: describe the featured image if its product is known, else \"\"."]
    else:
        raise ValueError(f"unknown assist kind {kind}")
    return _structured(_brand_system(b, v), "\n".join(p for p in parts if p), _ASSIST_SCHEMAS[kind], "low", max_tokens=16000)


# ---------------------------------------------------------------- AI image prompts (services/image_prompts.py)

def _image_system(b: BrandConfig, v: dict) -> str:
    """A short system prompt for image work. The brand's writing documents are not sent: they are long and about words,
    and the brand's look comes from its own photographs instead (the visual style below)."""
    return "\n".join(p for p in [
        f"You are the art director for {b.name} ({b.storefront_domain}), an online store selling hand block-printed cotton home textiles.",
        "You write prompts that a person pastes into an AI image tool (Gemini, ChatGPT or any other) to make the featured banner of a blog article.",
        "Brand rules you must keep:",
        "- STRICT RULE (owner, 2026-12-02): every picture is built around 1-2 of the store's own products, whose real photos are attached as "
        "references and copied exactly (print, colours, borders, proportions). Every textile in the picture (tablecloth, runner, napkins, "
        "cushions, stockings) is one of those products: no other fabric, plain or patterned, and no tassels, fringe or trims the product "
        "does not have. Never describe a print, pattern or product the store does not sell.",
        "- The image must look like a real photograph: no illustration, cartoon, 3D render or obvious AI gloss.",
        "- No words, letters, numbers, logos, watermarks, borders, frames or collages in the image.",
        f"Audience note from the dashboard: {v['audience']}" if v.get("audience") else "",
        f"Never: {v['avoid']}" if v.get("avoid") else "",
        _picture_lessons(b.id),
    ] if p)


def _picture_lessons(brand_id: str) -> str:
    from ..services import learning
    return learning.prompt_block(brand_id, ("pictures",))


def _image_block(url: str) -> dict:
    return {"type": "image", "source": {"type": "url", "url": url}}


IMAGE_STYLE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["style"], "properties": {"style": {"type": "string"}}}


def image_style(b: BrandConfig, v: dict, images: list[dict]) -> tuple[dict, str]:
    """Read the store's own photographs and describe its look, for every later image prompt. `images`: [{url, label}].
    The pictures are passed by link: Claude fetches them, so this server never holds them in memory."""
    content: list[dict] = [{"type": "text", "text": f"These are {len(images)} photographs {b.name} already uses (product photos and blog banners)."}]
    for i, im in enumerate(images, 1):
        content += [{"type": "text", "text": f"Photo {i}: {im['label']}"}, _image_block(im["url"])]
    content.append({"type": "text", "text": "\n".join([
        "Describe this store's visual style so that new AI-made blog banners look like they belong with these photos.",
        "Write 150-250 words of plain sentences under these labels, each on its own line: Light, Colour palette, Backgrounds and surfaces, "
        "Props and styling, Composition and camera, Mood, Avoid.",
        "Describe what you see across the set, not any one product. Do not name products.",
    ])})
    return _structured(_image_system(b, v), content, IMAGE_STYLE_SCHEMA, "low", max_tokens=8000)


IMAGE_PROMPT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["payoff", "concept", "scene", "pin_scene", "references", "alt_text", "file_name"],
    "properties": {"payoff": {"type": "string"}, "concept": {"type": "string"}, "scene": {"type": "string"}, "pin_scene": {"type": "string"},
                   "references": {"type": "array", "items": {"type": "integer"}},
                   "alt_text": {"type": "string"}, "file_name": {"type": "string"}}}

# How a professional blog editor judges a hero image (owner review 2026-11-23: the first banners were clean but read like
# catalogue shots). Claude is held to these, in this order.
EDITORIAL_RULES = """Art direction, as a professional blog editor would brief a photographer:
1. Show the answer, not just the product. Decide first what the reader gets from this article (the payoff), then make the picture show it:
   warmth and layering for "is it warm enough", the overhang against the table edge for "what size", the step in progress for a how-to,
   the finished occasion for an ideas article. A reader who sees only the picture and the title should guess the answer.
2. Catch a moment. Prefer a scene with life in it: hands at work (folding, smoothing, setting down a cup, pressing a block), a task half done,
   a person partly in frame. Keep faces out of frame or turned away. A still life is fine only when the moment is in the objects
   (steam rising, a napkin just unfolded, a bed just turned down).
3. Frame it like an editorial photo, not a product listing: off-centre subject, a strong diagonal or leading line, a close detail with depth
   behind, a top-down flat lay, or a view through a doorway. Never the straight-on, centred, symmetrical catalogue shot. Choose the framing
   that tells this article's story best.
4. Keep it real: a little natural imperfection (a crease, a slipped corner, crumbs, a ruffled pillow, uneven light) so it reads as photographed.
5. One clear focal point that still reads when the picture is shown small in a blog list."""


def image_prompt(b: BrandConfig, v: dict, style: str, article: dict, products: list[dict], used: list[str], fmt: str, pin_fmt: str) -> tuple[dict, str]:
    """The banner prompt and a tall Pinterest prompt for one article. `products`: [{url, title}] candidate reference photos,
    shown to Claude; `used`: concepts already given to the brand's other articles, which this one must not repeat."""
    content: list[dict] = [{"type": "text", "text": "\n".join(p for p in [
        f"Write the image prompts for the featured banner of this {b.name} blog article, and for a tall Pinterest pin of it.",
        f"Title: {article['title']}",
        f"Primary keyword: {article['primary_keyword']}" if article.get("primary_keyword") else "",
        f"Summary: {article['summary']}" if article.get("summary") else "",
        ("Sections:\n" + "\n".join(f"- {h}" for h in article["headings"])) if article.get("headings") else "",
        f"Opening text: {article['opening']}" if article.get("opening") else "",
        "",
        f"The store's visual style (from its own photos). Use it for light, palette and surfaces, not for framing:\n{style}" if style else "",
        "",
        EDITORIAL_RULES,
        "",
        f"Banner format: {fmt}. Pinterest pin format: {pin_fmt}.",
    ] if p)}]
    if products:
        content.append({"type": "text", "text": "Product photos you may use as references (by number). They are catalogue shots: take the product from them, never their framing:"})
        for i, p in enumerate(products, 1):
            content += [{"type": "text", "text": f"{i}. {p['title']}"}, _image_block(p["url"])]
    content.append({"type": "text", "text": "\n".join(p for p in [
        ("Concepts already used for this store's other articles. Yours must clearly differ from every one of them in setting, "
         "framing, viewpoint, moment and colour mood:\n" + "\n".join(f"- {u}" for u in used)) if used else "",
        "",
        "Return:",
        "- payoff: one sentence, the answer or benefit the reader gets from this article (your starting point; not shown in the prompt).",
        "- concept: one line naming the setting, framing and viewpoint, the moment, the main subject and the colour mood (kept so later articles look different).",
        "- scene: the banner prompt, 130-230 words of plain sentences for an image tool, following the art direction: the moment and how it shows "
        "the payoff, subject, setting, light, colours, surfaces and props, the framing and camera angle, lens feel, depth of field, mood. "
        "Compose for the banner format. Do not mention the size, aspect ratio or a list of things to avoid: Flowmerce adds those. "
        "Do not use the words 'AI' or 'prompt'.",
        "- pin_scene: the Pinterest prompt, 100-180 words, the same idea and products recomposed for a tall picture: a vertical layout "
        "(top-down, a tall room view, or a close detail with depth above), with calm, uncluttered space in the top quarter where a title can be "
        "added later. Same rules as scene.",
        "- references: the numbers of the product photos the scenes show: 1 or 2, never none (strict rule: every picture shows our own "
        "products and no other print). Choose the products that fit the article best and describe them as in their photos. Name such a product "
        "as 'the <product name> from the attached photo', never by its number (the person sees no numbers), and do not add an instruction to "
        "keep its print unchanged: Flowmerce adds that.",
        "- alt_text: one sentence describing what the finished banner shows, for screen readers and search engines (not a keyword list).",
        "- file_name: lowercase words joined by hyphens, ending in .jpg, describing the banner.",
    ] if p)})
    return _structured(_image_system(b, v), content, IMAGE_PROMPT_SCHEMA, "medium", max_tokens=10000)


IMAGE_CHECK_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["faithful", "looks_real", "problems"],
    "properties": {"faithful": {"type": "boolean"}, "looks_real": {"type": "boolean"}, "problems": {"type": "string"}}}


def image_check(b: BrandConfig, v: dict, refs: list[dict], image_url: str) -> tuple[dict, str]:
    """Compare an AI-made banner with the real product photos it was made from. `refs`: [{url, title}]; all by link."""
    content: list[dict] = [{"type": "text", "text": "The real product photos:"}]
    for r in refs:
        content += [{"type": "text", "text": r["title"]}, _image_block(r["url"])]
    content += [{"type": "text", "text": "The AI-made blog banner that should show those products:"}, _image_block(image_url),
                {"type": "text", "text": "\n".join([
                    "Check the banner as the brand's product manager would before it goes on the blog.",
                    "- faithful: true only if every product in the banner has the same print motifs, colours, border and scale as its photo. "
                    "Small differences of light and angle are fine; a changed, simplified or invented print is not.",
                    "- looks_real: true if it reads as a real photograph (no warped objects, melted details, extra fingers, garbled patterns or text).",
                    "- problems: what is wrong, in one or two short sentences, or \"\".",
                ])}]
    return _structured(_image_system(b, v), content, IMAGE_CHECK_SCHEMA, "low", max_tokens=4000)


LESSONS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["lessons"],
    "properties": {"lessons": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["area", "lesson", "evidence", "examples", "same_in_every_blog", "replaces"],
        "properties": {
            "area": {"type": "string", "enum": ["topics", "writing", "pictures"]},
            "lesson": {"type": "string"}, "evidence": {"type": "string"},
            "examples": {"type": "integer"}, "same_in_every_blog": {"type": "boolean"}, "replaces": {"type": ["integer", "null"]},
        }}}}}


def learn_lessons(b: BrandConfig, v: dict, signals: dict, current: list[dict], waiting: list[dict], rejected: list[dict]) -> tuple[dict, str]:
    """services/learning.py: read what the team did and propose short lessons for future topics, drafts and pictures."""
    parts = [
        f"You help {b.name}'s blog agent learn from its team. Below is what the team did with Claude's work recently: topics they "
        "chose, rejected or passed over; how they changed Claude's drafts before approving them; change and revision requests; "
        "pictures they asked to change, remade, discarded or kept; and which live blogs got the most and fewest search clicks.",
        "Find the patterns and write lessons that would make the next topics, drafts and pictures need fewer changes and do better in search.",
        "Rules for each lesson:",
        "- One clear instruction, at most two sentences, written to the AI that makes the next topic list, draft or picture prompt.",
        "- Backed by at least two separate examples below (say how many in `examples`; give the evidence briefly in `evidence`, "
        "quoting titles or requests). A single choice is not a pattern: skip it.",
        "- area: topics (which topics to suggest), writing (drafts: length, structure, tone, titles, meta fields) or pictures "
        "(scenes, styling, light, composition).",
        "- Never a lesson that would invent facts, prices or claims, or put any fabric, print or product in a picture that is not "
        "the store's own: those rules are fixed. Do not repeat what the brand documents already say.",
        "- The lessons improve the blogs; they never change their character. Never a lesson that goes against the brand's voice, or that "
        "gives a sentence, phrase, opening, heading pattern, fixed layout or fixed picture arrangement to use in every blog: readers "
        "would notice the same recipe. Say what to achieve and leave the way open; quote a sentence only as one to avoid. Set same_in_every_blog to true for a lesson that "
        "would still do this.",
        "- If a lesson in use is wrong or should be sharper, write the better one and put the old one's id in `replaces`; otherwise null.",
        "- Do not repeat lessons already in use, waiting for review, or rejected by the team. If nothing new is supported, return an empty list.",
        "- At most 8 lessons. Write in plain English.",
        "",
        "Lessons in use now (id, area, lesson):", json.dumps(current, ensure_ascii=False) if current else "(none yet)",
        "Lessons waiting for the team's review:", json.dumps(waiting, ensure_ascii=False) if waiting else "(none)",
        "Lessons the team rejected (do not propose these again):", json.dumps(rejected, ensure_ascii=False) if rejected else "(none)",
        "",
        "What the team did:", json.dumps(signals, ensure_ascii=False)[:60000],
    ]
    return _structured(_brand_system(b, v), "\n".join(parts), LESSONS_SCHEMA, "medium", max_tokens=8000)


def ping() -> dict:
    m = _get_client().models.retrieve(config.claude_model)
    return {"model": m.id}
