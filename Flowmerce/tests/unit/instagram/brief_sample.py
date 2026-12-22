"""The edit brief made by hand on 22 Dec 2026, as test data: ten shots of one Cotton Print Club
reel, with the moments checked frame by frame. Clip names are kept; lengths are rounded and the
words are the post's own. `CHOICE` is what Claude would answer; `SHOTS` and `WORDS` are the
brief's own numbers, which the rules must give back exactly."""

from __future__ import annotations

from typing import Any

from flowmerce.modules.instagram.brief_rules import CARD, Clip

HOOK = "Hand block printed and digital printed: what's the difference?"
SCREEN = (
    "Hand block printing transfers a design using a carved block. Digital printing uses a "
    "different printing method. Both can create beautiful patterns. Check each product's "
    "description. Save this print guide."
)


def _clip(code: str, name: str, seconds: float, *frames: tuple[int, str, str]) -> Clip:
    moments = {
        f"{code}M{n}": {"t": f / 30, "event": event, "kind": kind}
        for n, (f, event, kind) in enumerate(frames, 1)
    }
    return Clip(code, name, seconds, moments)


CLIPS = {
    c.code: c
    for c in (
        _clip("C1", "IMG_1229.mov", 4.0, (36, "the carved face is fully visible", "reveal")),
        _clip("C2", "IMG_1188.mov", 7.0),
        _clip("C3", "IMG_1158.mov", 5.0, (28, "the block touches the colour", "impact")),
        _clip("C4", "IMG_1143.mov", 6.0, (16, "the fist hits the block", "impact")),
        _clip(
            "C5",
            "IMG_1155.mov",
            16.0,
            (40, "the fist hits the block", "impact"),
            (58, "the pink flowers are fully uncovered", "reveal"),
            (110, "the block lands again", "impact"),
        ),
        _clip("C6", "IMG_1156.mov", 8.0),
        _clip("C7", "IMG_1148.mov", 5.0),
        _clip("C8", "IMG_1176.mov", 14.0),
    )
}


def _shot(
    clip: str, beats: int, moment: str = "", lands_on: int = 0, frame: int = 0, zoom: float = 1.0
) -> dict[str, Any]:  # noqa: E501
    return {
        "clip": clip, "beats": beats, "moment": moment, "lands_on": lands_on,
        "from_second": frame / 30, "zoom": zoom, "see": "What is seen.",
    }  # fmt: skip


def choice(**changes: Any) -> dict[str, Any]:
    """Claude's answer that gives the sample; a test changes the part it is about."""
    return {
        "idea": "Quiet craft, one knock, silence, then colour.",
        "shots": [
            _shot("C1", 3, "C1M1", 1),
            _shot("C2", 2, frame=6),
            _shot("C3", 2, "C3M1", 1),
            _shot("C4", 3, "C4M1", 1),
            _shot("C5", 4, "C5M2", 2),
            _shot("C5", 2, "C5M3", 1, zoom=1.3),
            _shot(CARD, 4),
            _shot("C6", 4, frame=149),
            _shot("C7", 4, frame=15),
            _shot("C8", 4, frame=322),
        ],
        "words": [
            _words(0, 5, "Hand block printed and", "digital printed:", "what's the difference?"),
            _words(5, 5, "Hand block printing", "transfers a design", "using a carved block."),
            _words(16, 4, "Digital printing uses", "a different", "printing method."),
            _words(20, 4, "Both can create", "beautiful patterns."),
            _words(24, 4, "Check each product's", "description."),
            _words(28, 4, "Save this print guide."),
        ],
        "drop_beat": 12,
        "silence_beats": 1,
        "second_drop_beat": 20,
        "music": {
            "look_for": "Warm plucked strings and hand drums.",
            "search_words": ["acoustic percussion"],
            "bars": [{"bar": b, "music": f"What bar {b} does"} for b in range(1, 9)],
        },
        "leave_out": [],
        "spare": [{"clip": "C6", "from_second": 1.0, "see": "Flowers close up"}],
        "unsure": ["Is the white sheet behind the block blank?"],
        **changes,
    }


def _words(start: int, beats: int, *lines: str) -> dict[str, Any]:
    return {"start_beat": start, "beats": beats, "lines": list(lines)}


# at, frames, clip, first clip frame: section 7 of the hand-made brief.
SHOTS = [
    (0, 54, "IMG_1229.mov", 18),
    (54, 36, "IMG_1188.mov", 6),
    (90, 38, "IMG_1158.mov", 10),
    (128, 52, "IMG_1143.mov", 0),
    (180, 72, "IMG_1155.mov", 22),
    (252, 36, "IMG_1155.mov", 92),
    (288, 72, CARD, None),
    (360, 72, "IMG_1156.mov", 149),
    (432, 72, "IMG_1148.mov", 15),
    (504, 72, "IMG_1176.mov", 322),
]
