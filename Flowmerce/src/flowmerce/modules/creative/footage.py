"""Creative Strategist > To make: the clips and pictures of a brief, found in the company's Dropbox
(Creative redesign step 4, part B, owner 22 Dec 2026; behind CREATIVE_FOOTAGE;
docs/plans/creative-material.md).

A card keeps only where a file is and its name (creative_card.footage); the file stays in Dropbox,
which is only read, and only inside the folder the blog's picker may read (DROPBOX_PICKER_ROOT).
A file moved or renamed in Dropbox later is not followed: its picture is then missing here.

Errors: loudly to the person, with Dropbox's own reason (HttpError of the picker) or what to do
(BoardError). A change is stored by cards.change, so two people cannot overwrite each other.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Final

from ..seo.integrations import dropbox
from ..seo.services import dropbox_picker
from . import product_facts
from .board import BoardError
from .config import footage_on
from .versions import NotReadyError

SHOWN: Final = 15
MOST: Final = 30
KINDS: Final = ("image", "video")

Row = dict[str, Any]
Change = tuple[Row, str]


def search(words: str) -> list[Row]:
    """Pictures and videos whose name has these words."""
    found = dropbox_picker.find(words)["entries"]
    return [_file(f) for f in found if f["type"] in KINDS][:SHOWN]


def _file(f: Mapping[str, Any]) -> Row:
    return {"path": f["path"], "name": str(f["name"])[:300], "type": f["type"]}


def picture(brand: str, card_id: str, path: str, may_search: bool) -> bytes:
    """A small picture of a picture or video. A person who only reads the board sees those attached
    to its cards, nothing else of the company's Dropbox."""
    from . import cards

    if not may_search:
        attached = cards._card(brand, card_id).get("footage") or []
        if path not in {f["path"] for f in attached}:
            raise BoardError("That file is not on this brief.")
    if dropbox.kind_of(path) not in KINDS:
        raise BoardError("That file is not a picture or a video.")
    return bytes(dropbox_picker.thumb(path, "w480h320"))


# ------------------------------------------------------------------------------ on a card
def shown(brand: str, card: Mapping[str, Any]) -> Row | None:
    """The material of a card; None while CREATIVE_FOOTAGE is off. `ready` is false until the SQL
    file has added the columns."""
    if not footage_on():
        return None
    return {
        "ready": "footage" in card,
        "files": card.get("footage") or [],
        "product": product_facts.of_brief(brand, product_of(card)),
    }


def product_of(card: Mapping[str, Any]) -> str | None:
    """The product a person chose for this card, else the one its idea came with."""
    return card.get("product_handle") or (card.get("brief") or {}).get("productHandle")


def changed(card: Mapping[str, Any], value: Any, by: str) -> Change:
    """Attach a file ({"add": path}) or take one off ({"remove": path})."""
    _open(card)
    files = list(card.get("footage") or [])
    asked = value if isinstance(value, Mapping) else {}
    if asked.get("remove"):
        left = [f for f in files if f["path"] != asked["remove"]]
        if len(left) == len(files):
            raise BoardError("That file is not on this brief any more: reload the page.")
        name = next(f["name"] for f in files if f["path"] == asked["remove"])
        return {"footage": left}, f"Taken off: {name}"
    file = _file(
        dropbox_picker._call(dropbox.metadata, dropbox_picker.inside(str(asked.get("add") or "")))
    )
    if file["type"] not in KINDS:
        raise BoardError("Choose a picture or a video.")
    if any(f["path"] == file["path"] for f in files):
        raise BoardError(f"{file['name']} is on this brief already.")
    if len(files) >= MOST:
        raise BoardError(f"A brief holds {MOST} files: take one off first.")
    new = {**file, "by": by, "at": datetime.now(UTC).isoformat()}
    return {"footage": [*files, new]}, f"Attached: {file['name']}"


def product_chosen(brand: str, card: Mapping[str, Any], value: Any) -> Change:
    """Choose the product, or read the same one again."""
    _open(card)
    product = product_facts.read(brand, str(value or ""))
    return {"product_handle": product["handle"]}, f"Product: {product['title']}"


def _open(card: Mapping[str, Any]) -> None:
    if not footage_on():
        raise BoardError("Footage and product facts are switched off (CREATIVE_FOOTAGE).")
    if "footage" not in card:
        raise NotReadyError(product_facts.MISSING)
