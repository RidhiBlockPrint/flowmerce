"""Save every AI picture to Dropbox (owner request 2026-12-01).

A copy of each picture Flowmerce generates (blog banners, lifestyle scenes, Pinterest tall pictures, including pictures that
fail the print check) goes to <DROPBOX_BLOG_FOLDER>/<brand name>/<year-month>/<file name>, for the team to find in one place.
The pictures that blogs use are still the Shopify Files copies; Dropbox is the team's archive, so a Dropbox problem can never
break a blog. archive() never raises: a failure is logged and shown on the Integrations page, and the blog carries on."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

from ..config import config
from ..integrations import dropbox
from ..integrations.status import mark_error, mark_success
from .brands import brand

log = logging.getLogger(__name__)


def _safe(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", name or "").strip(" .-") or "picture"


def folder_for(brand_id: str, when: datetime | None = None) -> str:
    """The Dropbox folder for a brand's pictures made in a month."""
    d = when or datetime.now(timezone.utc)
    return f"{dropbox.clean_folder(config.dropbox_blog_folder)}/{_safe(brand(brand_id).name)}/{d:%Y-%m}"


def archive(brand_id: str, file_name: str, data: bytes) -> str:
    """Save one picture. Returns its Dropbox path, or "" when Dropbox is not connected or the save failed."""
    if not dropbox.configured():
        return ""
    try:
        folder = folder_for(brand_id)
        dropbox.ensure_folder(folder)
        path = dropbox.upload(f"{folder}/{_safe(file_name)}", data)
    except Exception as e:  # noqa: BLE001 - the archive must never stop a blog
        log.warning("Picture not saved to Dropbox (%s): %s", file_name, e)
        try:
            mark_error("dropbox", brand_id, "live", e)
        except Exception:  # noqa: BLE001
            log.exception("Could not record the Dropbox failure")
        return ""
    mark_success("dropbox", brand_id, "live", {"lastPath": path})
    return path
