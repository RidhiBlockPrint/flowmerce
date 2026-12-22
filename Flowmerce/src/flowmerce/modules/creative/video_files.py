"""Finding an ad's finished video in the company's Dropbox (Creative redesign step 4, part A, owner
22 Dec 2026; behind CREATIVE_VIDEO_DETAILS). Meta does not give our app the video itself, but the
team saves finished videos under the ad's code (CR420 ... 9.16.mp4).

One code can have several versions, so this only suggests files; a person chooses. Dropbox is only
read, and only inside the folder the blog's picker may read (DROPBOX_PICKER_ROOT).

Errors: Dropbox's own reason is told to the person (HttpError of the picker); a file that is not a
video, or too large, is refused by name (VideoError).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any, Final

from ..ads.metrics import ad_code
from ..seo.integrations import dropbox
from ..seo.services import dropbox_picker
from .video_budget import VideoError, pictures_for

SHOWN: Final = 15
MAX_BYTES: Final = 500 * 1024 * 1024
WORD = re.compile(r"[a-z]+|\d+")

File = dict[str, Any]


def _parts(text: str) -> list[str]:
    """A name as its letters and numbers, so 'RS-16', 'RS - 16' and 'RS 016' are the same."""
    return [p.lstrip("0") or "0" if p.isdigit() else p for p in WORD.findall(text.lower())]


def codes(ad_name: str) -> list[str]:
    """What to look for: the ad's own code, then the creative's (CR177_1, then CR177). None for an
    ad named without a code, such as a partnership ad: a person searches for it."""
    code = ad_code(ad_name)
    parts = _parts(code)
    if len(parts) < 2 or not parts[0].isalpha() or not parts[1].isdigit():
        return []
    family = re.match(r"[A-Za-z]+[\s-]*\d+", code)
    return list(dict.fromkeys([code, family.group(0) if family else code]))


def ranked(files: Iterable[Mapping[str, Any]], wanted: list[str]) -> list[File]:
    """The videos whose name has one of the codes: the ad's own code before the creative's, a name
    that starts with it before one that has it further on. A full-screen cut (9:16) comes first."""
    out: list[tuple[int, int, int, str, File]] = []
    for f in files:
        name = _parts(str(f["name"]))
        found = [
            (n, at) for n, code in enumerate(wanted) if (at := _place(name, _parts(code))) >= 0
        ]
        if f["type"] == "video" and found:
            n, at = found[0]
            tall = 0 if re.search(r"9\s*[.x:_]\s*16", str(f["name"]), re.I) else 1
            out.append((n, min(at, 1), tall, str(f["name"]).lower(), dict(f)))
    return [f for *_, f in sorted(out, key=lambda x: x[:4])]


def _place(name: list[str], code: list[str]) -> int:
    """Where a code stands in a name; -1 when it is not there."""
    size = len(code)
    return next((i for i in range(len(name) - size + 1) if name[i : i + size] == code), -1)


def suggested(ad_name: str) -> list[File]:
    """The files that look like this ad's video, the likeliest first."""
    wanted = codes(ad_name)
    found: dict[str, Mapping[str, Any]] = {}
    for code in wanted:
        found |= {f["path"]: f for f in dropbox_picker.find(code)["entries"]}
    return [_shown(f) for f in ranked(found.values(), wanted)[:SHOWN]]


def search(words: str) -> list[File]:
    """The videos a person searches for by name."""
    found = dropbox_picker.find(words)["entries"]
    return [_shown(f) for f in found if f["type"] == "video"][:SHOWN]


def _shown(f: Mapping[str, Any]) -> File:
    folder = str(f["path"]).rsplit("/", 1)[0]
    return {"name": f["name"], "path": f["path"], "folder": folder or "/", "size": f.get("size")}


def picture(path: str) -> bytes:
    """A small picture of a video, to tell the versions apart. Nothing but videos is shown."""
    if dropbox.kind_of(path) != "video":
        raise VideoError("That file is not a video.")
    return bytes(dropbox_picker.thumb(path, "w480h320"))


def chosen(path: str) -> File:
    """The file a person chose, as it is now: its fingerprint tells later if it was replaced."""
    where = dropbox_picker.inside(path)
    file = dropbox_picker._call(dropbox.metadata, where)
    if file["type"] != "video":
        raise VideoError("Choose a video file.")
    if int(file["size"] or 0) > MAX_BYTES:
        raise VideoError(
            f"{file['name']} is larger than 500 MB. Choose the exported ad, not the raw film."
        )
    now = dropbox_picker._call(dropbox.video_details, where)
    if now["seconds"]:
        pictures_for(now["seconds"])  # refuses one too long to read
    return {
        "file_path": file["path"],
        "file_name": str(file["name"])[:300],
        "file_size": int(file["size"] or 0),
        "file_hash": now["hash"],
        "seconds": now["seconds"],
    }
