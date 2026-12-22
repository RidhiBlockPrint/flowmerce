"""An edit brief as text: what an editor reads, and what a team member gives to Claude on their own
computer (owner, 22 Dec 2026; docs/plans/instagram-edit-brief.md, section 4).

Everything comes from one checked plan (brief_rules.py), so the tables and the numbers at the end
cannot disagree; `rows` gives the screen the same lines the text is made of. The fixed parts (size,
caption style, safe edges, loudness, the checklist) are written here and never by an AI. Pure: text
in, text out.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, Final

from .brief_rules import CARD, FPS

Row = dict[str, Any]
CREAM, BROWN = "#F6EFE3", "#423021"
LOOK_AROUND: Final = 6  # frames either side of a marked moment that whoever edits looks at
CHECKED: Final = {
    "twice": "checked twice",
    "second": "the two timings differed: check it",
    "": "not rechecked: check it",
}

HOW_TO: Final = f"""## How to use this brief

- **Editor (CapCut, Premiere, any app):** put the music on the timeline first, with its drop where \
section 4 says. Add the shots from section 2, then the words.
- **Claude on your computer** (it needs this file, the clips, the music and FFmpeg, which is \
free). Say:
  > Edit this reel exactly as this brief says, using FFmpeg. Use the JSON at the end for the \
numbers. Do not change the original clips. Convert each clip to {FPS} frames a second before \
counting frames. Before cutting, look at the pictures and listen up to {LOOK_AROUND} frames either \
side of each marked moment, and move the cut if the action is not exactly there. When finished, \
check the length, show me one still from every shot, and tell me anything you could not follow."""

SETTINGS: Final = (
    f"1080 x 1920 (9:16), {FPS} frames a second. Fill the frame, crop the centre.",
    "Hard cuts only. No fades, spins, flashes, filters or speed changes.",
    "Small brightness and white-balance matching only. The print must keep its true colours.",
    f"Clip frames count from 0 once a clip is at {FPS} frames a second (second = frame / {FPS}).",
)
STYLE: Final = (
    f"Georgia Bold, size 70 (78 on a card), dark brown {BROWN} on a cream box {CREAM}, centred.",
    "Bottom of the box 540 pixels above the bottom edge, 90 pixels clear at the left and 130 at "
    "the right, so Instagram's buttons do not cover it. Words appear and go on a cut, with no "
    "animation.",
    "Do not add or change any words. They come from the post.",
)
SOUND: Final = (
    "Instagram's own royalty-free Sound Collection, or a track the company has a licence for. A "
    "person chooses it: Flowmerce has not heard any music.",
    "Keep a clip's own sound only for a clear knock or touch, and mute it everywhere else.",
    "Finished loudness about -14 LUFS, peaks no higher than -1 dB.",
)

CHECKS: Final = (
    "The action on the main drop happens exactly when the music comes in. Watch it three times "
    "with sound.",
    "Nobody is heard talking.",
    "No face, phone screen or readable paper can be seen, and nobody who may be a child.",
    "The making is shown in its real order, and the print's colours are true.",
    "Words about something the clips do not show are on a plain card, never over other cloth.",
    "Words are readable on a phone and not under Instagram's buttons.",
    "Everyone who can be seen agreed to be filmed.",
    "The music is cleared for a business account.",
)


def to_check(plan: Mapping[str, Any]) -> list[str]:
    """What a person must look at in this brief: the moments not timed twice alike, then what
    Claude was unsure of."""
    out = []
    for shot in plan["shots"]:
        for m in shot["moments"]:
            if m["checked"] == "twice" or m["code"] not in _on_the_beat(plan):
                continue
            out.append(f"Shot {shot['n']}, {m['event']}: {_how_sure(m)}.")
    return out + list(plan["unsure"])


def text(title: str, brand: str, plan: Mapping[str, Any]) -> str:
    """The whole brief as Markdown."""
    r = rows(plan)
    parts = [
        f"# Edit brief: {_one_line(title)}",
        f"{brand} · Instagram Reel · **{plan['seconds']:.1f} seconds** ({plan['frames']} frames) · "
        f"{len(plan['shots'])} shots · {plan['bpm']} beats a minute",
        f"**The idea in one line:** {plan['idea']}",
        HOW_TO,
        f"## 1. Settings\n\n{_bullets(r['settings'])}",
        _shots_text(r["shots"]),
        _words_text(r["words"], r["style"]),
        _music_text(r["music"]),
        _not_used_text(r["leave_out"], r["spare"]),
        _checks_text([*r["to_check"], *r["checks"]]),
        "## 7. The same edit as numbers\n\nFrames are at 30 a second. `in` is the first clip "
        "frame, `frames` how many; `at` is where it starts in the reel.\n\n```json\n"
        + json.dumps(numbers(plan), ensure_ascii=False, indent=1)
        + "\n```",
    ]
    return "\n\n".join(parts) + "\n"


def numbers(plan: Mapping[str, Any]) -> Row:
    """The edit for a script."""
    return {
        "size": [1080, 1920],
        "fps": FPS,
        "bpm": plan["bpm"],
        "frames": plan["frames"],
        "shots": [_shot_numbers(s) for s in plan["shots"]],
        "words": [{k: w[k] for k in ("from", "to", "lines", "card")} for w in plan["words"]],
        "music": {k: plan["music"][k] for k in ("drop", "second_drop", "silence")},
    }


def _shot_numbers(s: Row) -> Row:
    out = {"n": s["n"], "at": s["at"], "frames": s["frames"]}
    if s["clip"] == CARD:
        return {**out, "card": CREAM}
    moments = [{k: m[k] for k in ("clip_frame", "reel_frame", "event")} for m in s["moments"]]
    return {**out, "clip": s["clip"], "in": s["in"], "zoom": s["zoom"], "moments": moments}


# ------------------------------------------------------------- the rows the text and screen share
def rows(plan: Mapping[str, Any]) -> Row:
    """The brief line by line, as the screen and the paper show it."""
    return {
        "idea": plan["idea"],
        "seconds": plan["seconds"],
        "frames": plan["frames"],
        "bpm": plan["bpm"],
        "settings": [_beat_line(plan), *SETTINGS],
        "shots": [_shot(s, plan) for s in plan["shots"]],
        "words": [_caption(w) for w in plan["words"]],
        "style": list(STYLE),
        "music": _music(plan),
        "leave_out": [f"{_one_line(x['clip'])}: {x['why']}" for x in plan["leave_out"]],
        "spare": [
            f"{_one_line(x['clip'])} from clip frame {x['from']}: {x['see']}" for x in plan["spare"]
        ],
        "to_check": to_check(plan),
        "checks": list(CHECKS),
    }


def _beat_line(plan: Mapping[str, Any]) -> str:
    beat = plan["beat_frames"]
    return f"1 beat = {beat} frames = {beat / FPS:.2f} s; 1 bar = 4 beats; {plan['bars']} bars."


def _shot(s: Row, plan: Mapping[str, Any]) -> Row:
    last = s["at"] + s["frames"] - 1
    out = {
        "n": s["n"],
        "reel": f"{s['at']}-{last}",
        "time": f"{s['at'] / FPS:.2f}-{(last + 1) / FPS:.2f} s",
    }
    if s["clip"] == CARD:
        see = f"Flat cream {CREAM}, words only. {s['see']}".strip()
        return {**out, "clip": "Plain card", "frames": "-", "see": see, "moments": []}
    zoom = f" Zoom to {round(s['zoom'] * 100)}%." if s["zoom"] != 1 else ""
    return {
        **out,
        "clip": _one_line(s["clip"]),
        "frames": f"{s['in']}-{s['in'] + s['frames'] - 1}",
        "see": f"{s['see']}{zoom}",
        "moments": [_moment(m, plan) for m in s["moments"]],
    }


def _moment(m: Row, plan: Mapping[str, Any]) -> Row:
    """One marked action; `sure` says how it was timed, for the ones the beat depends on."""
    text = f"{m['event']} at reel frame {m['reel_frame']} (clip frame {m['clip_frame']})"
    if m["code"] not in _on_the_beat(plan):
        return {"text": text, "drop": False, "sure": ""}
    drop = abs(m["reel_frame"] - plan["music"]["drop"]) <= 1
    return {"text": text, "drop": drop, "sure": _how_sure(m)}


def _how_sure(m: Row) -> str:
    """How a moment on the beat was timed; both timings when the two models differed."""
    words = CHECKED.get(m["checked"], CHECKED[""])
    if m["checked"] == "second" and m.get("first_frame") is not None:
        return f"{words}, clip frame {m['clip_frame']} or {m['first_frame']}"
    return words


def _on_the_beat(plan: Mapping[str, Any]) -> set[str]:
    return {s["lands"]["moment"] for s in plan["shots"] if s.get("lands")}


def _caption(w: Row) -> Row:
    place = "Centre of the card" if w["card"] else "Lower third"
    return {"reel": f"{w['from']}-{w['to']}", "lines": w["lines"], "place": place}


def _music(plan: Mapping[str, Any]) -> Row:
    m = plan["music"]
    first, last = m["silence"]
    drops = [
        f"Main drop: frame {_when(m['drop'])}. Put the track's own drop exactly here.",
        f"Silence: frames {first} to {last}. Cut the music out completely, even if the track "
        "plays on.",
    ]
    if m["second_drop"]:
        drops.append(f"Second drop: frame {_when(m['second_drop'])}.")
    tempo = (
        f"If the tempo is within 3 beats a minute of {plan['bpm']}, stretch it to fit without "
        "changing the pitch. Otherwise choose another track."
    )
    return {
        "look_for": f"{m['look_for']} Best at {plan['bpm']} beats a minute.",
        "search_words": m["search_words"],
        "drops": drops,
        "notes": [SOUND[0], tempo, *SOUND[1:]],
        "bars": [
            {"bar": b["bar"], "reel": f"{b['from']}-{b['to']}", "music": b["music"]}
            for b in m["bars"]
        ],
    }


def _when(frame: int) -> str:
    return f"{frame} ({frame / FPS:.2f} s)"


# --------------------------------------------------------------------------- the rows as Markdown
def _table(head: list[str], lines: list[list[Any]]) -> str:
    rule = ["---"] * len(head)
    return "\n".join("| " + " | ".join(map(str, line)) + " |" for line in [head, rule, *lines])


def _bullets(lines: list[str], none: str = "") -> str:
    return "\n".join(f"- {x}" for x in lines) or none


def _shots_text(shots: list[Row]) -> str:
    head = ["#", "Reel frames", "Reel time", "Clip", "Clip frames", "What we see, what matters"]
    lines = [[s["n"], s["reel"], s["time"], s["clip"], s["frames"], _seen_text(s)] for s in shots]
    return (
        "## 2. Shot by shot\n\nBoth ends are included. The frame that matters is the one to line "
        "up.\n\n" + _table(head, lines)
    )


def _seen_text(shot: Row) -> str:
    out = [shot["see"]]
    for m in shot["moments"]:
        drop = ": THE DROP" if m["drop"] else ""
        out.append(f"**{m['text']}{drop}** ({m['sure']})." if m["sure"] else f"{m['text']}.")
    return " ".join(out)


def _words_text(words: list[Row], style: list[str]) -> str:
    lines = [[w["reel"], f"**{' / '.join(w['lines'])}**", w["place"]] for w in words]
    table = _table(["Reel frames", "Words (line breaks as shown)", "Place"], lines)
    return f"## 3. Words on screen\n\n{table}\n\n{_bullets(style)}"


def _music_text(m: Row) -> str:
    search = ", ".join(f'"{w}"' for w in m["search_words"]) or "-"
    bars = _table(
        ["Bar", "Reel frames", "Music"], [[b["bar"], b["reel"], b["music"]] for b in m["bars"]]
    )
    return (
        f"## 4. Music and beat drops\n\n**What to look for:** {m['look_for']}\n\n"
        f"**Search words:** {search}\n\n{_bullets([*m['drops'], *m['notes']])}\n\n{bars}"
    )


def _not_used_text(leave_out: list[str], spare: list[str]) -> str:
    none = "- Nothing marked. Look for faces and papers yourself."
    return (
        f"## 5. Do not use, and spare shots\n\n**Do not use**\n\n{_bullets(leave_out, none)}\n\n"
        f"**Spare shots** (their timing was not rechecked)\n\n{_bullets(spare, '- None.')}"
    )


def _checks_text(lines: list[str]) -> str:
    return "## 6. Check before posting\n\n" + "\n".join(f"- [ ] {_one_line(x)}" for x in lines)


def _one_line(value: str) -> str:
    return " ".join(str(value).replace("|", "/").split())
