"""Screenshots of competitor ads in Supabase Storage (owner, 10 Dec 2026;
docs/plans/competitors.md).

The bucket `competitor-ads` is private (new-database-sql/competitors.sql): only the server reads and
writes it with the service-role key, and the page shows a picture through Flowmerce's own route.
The browser shrinks a pasted picture before sending it, so one is usually 100-200 KB; the server
still refuses anything over MAX_BYTES or that is not a JPEG, PNG or WebP picture by its first bytes.

Error strategy: a picture that cannot be used fails loudly (ScreenshotError, saying what to do); a
storage failure is raised as StorageError naming the picture. Every call has a time limit and up to
3 attempts (waits 1 s, 3 s), only after a network failure or a 5xx answer; a retry refused as a
duplicate means the first attempt stored it, so it counts as saved. Saving twice is safe because a
picture's name is new each time and the ad keeps only the one it was saved with.
"""

from __future__ import annotations

import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final

import httpx

from ..shipping.config import shipping_config

BUCKET: Final = "competitor-ads"
MAX_BYTES: Final = 2 * 1024 * 1024  # the bucket's own limit too
TIMEOUT_SECONDS: Final = 30.0
RETRY_PAUSES: Final = (1.0, 3.0)
# content type -> file ending
TYPES: Final[dict[str, str]] = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
PATH: Final = re.compile(r"(rbp|cpc)/[0-9a-f]{32}\.(jpg|png|webp)")


class ScreenshotError(ValueError):
    """A picture that cannot be stored; the message says what to do."""


class StorageError(RuntimeError):
    """Supabase Storage failed; the message names the picture."""


@dataclass(frozen=True)
class Storage:
    """Where pictures go: the Supabase project and key, and (for tests) the transport and wait."""

    url: str
    key: str
    transport: httpx.BaseTransport | None = None
    sleep: Callable[[float], None] = field(default=time.sleep)


def storage() -> Storage:
    """The project's storage, with the same address and key as the database."""
    cfg = shipping_config()
    return Storage(cfg.url, cfg.key)


def picture_type(content_type: str, data: bytes) -> str:
    """The file ending for a picture, checked by its size and first bytes, not only its label."""
    kind = content_type.split(";")[0].strip().lower()
    if kind not in TYPES or not _looks_like(kind, data):
        raise ScreenshotError("Paste or choose a JPEG, PNG or WebP picture of the ad.")
    if len(data) > MAX_BYTES:
        raise ScreenshotError("The picture is over 2 MB: crop it or take a smaller screenshot.")
    return TYPES[kind]


def save(store: str, data: bytes, content_type: str, st: Storage) -> str:
    """Store a picture in the brand's folder and return its path (e.g. 'rbp/<id>.jpg')."""
    path = f"{store.lower()}/{uuid.uuid4().hex}.{picture_type(content_type, data)}"
    headers = {"Content-Type": content_type.split(";")[0].strip().lower(), "x-upsert": "false"}
    _send(st, "POST", f"/object/{BUCKET}/{path}", path, headers, data)
    return path


def read(path: str, st: Storage) -> tuple[bytes, str]:
    """A stored picture and its content type. Raises ScreenshotError for a path that is not one of
    ours, StorageError when it cannot be read."""
    if not PATH.fullmatch(path):
        raise ScreenshotError("No such picture.")
    res = _send(st, "GET", f"/object/authenticated/{BUCKET}/{path}", path, {}, None)
    ending = path.rsplit(".", 1)[1]
    kind = next(k for k, v in TYPES.items() if v == ending)
    return res.content, kind


def _looks_like(kind: str, data: bytes) -> bool:
    if kind == "image/jpeg":
        return data[:3] == b"\xff\xd8\xff"
    if kind == "image/png":
        return data[:8] == b"\x89PNG\r\n\x1a\n"
    return data[:4] == b"RIFF" and data[8:12] == b"WEBP"


def _already_saved(res: httpx.Response) -> bool:
    """A retried upload refused as a duplicate: the first attempt stored the picture before its
    answer was lost, and the name is new each time, so it is ours. Supabase answers 409, or 400
    with "Duplicate" in the body."""
    return res.status_code == 409 or (res.status_code == 400 and "Duplicate" in res.text)


def _send(
    st: Storage, method: str, url: str, path: str, headers: dict[str, str], body: bytes | None
) -> httpx.Response:
    """One storage call with up to 3 attempts after a network failure or a 5xx."""
    if not (st.url and st.key):
        raise StorageError("Supabase is not configured (SUPABASE_URL), so pictures cannot be kept.")
    auth = {"apikey": st.key, "Authorization": f"Bearer {st.key}", **headers}
    last = f"Could not reach Supabase Storage for picture {path}."
    with httpx.Client(
        base_url=f"{st.url}/storage/v1", timeout=TIMEOUT_SECONDS, transport=st.transport
    ) as http:
        for attempt, pause in enumerate((0.0, *RETRY_PAUSES)):
            if attempt:
                st.sleep(pause)
            try:
                res = http.request(method, url, headers=auth, content=body)
            except httpx.HTTPError as e:
                last = f"Could not reach Supabase Storage for picture {path} ({type(e).__name__})."
                continue
            if res.status_code < 300 or (attempt and _already_saved(res)):
                return res
            last = (
                f"Supabase Storage answered {res.status_code} for picture {path}: {res.text[:150]}"
            )
            if res.status_code < 500:
                break
    raise StorageError(last)
