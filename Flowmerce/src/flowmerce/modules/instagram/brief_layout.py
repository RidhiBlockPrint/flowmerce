"""An edit brief as text: what an editor reads, what a team member gives to Claude on their own
computer (owner, 22 Dec 2026; docs/plans/instagram-edit-brief.md, section 4), and the same edit as
a prompt for Higgsfield's footage editor (owner, 29 Dec 2026; docs/plans/instagram-day-plan.md).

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

HOW_TO: Final = f"""## How to use this brief

- **Editor (CapCut, Premiere, any app):** put the music on the timeline first, with its drop where \
section 4 says. Add the shots from section 2, then the words. Before each cut, look up to \
{LOOK_AROUND} frames either side of every action in bold, and move the cut if the action is not \
exactly there.
- **Claude on your computer** (it needs this file, the clips, the music and FFmpeg, which is \
free). Say:
  > Edit this reel exactly as this brief says, using FFmpeg. Use the JSON at the end for the \
numbers. Do not change the original clips. Convert each clip to {FPS} frames a second before \
counting frames. Before cutting, look at the pictures and listen up to {LOOK_AROUND} frames either \
side of each marked moment, and move the cut if the action is not exactly there. When finished, \
check the length, show me one still from every shot, and tell me anything you could not follow."""

PICTURE: Final = (
    f"1080 x 1920 (9:16), {FPS} frames a second. Fill the frame, crop the centre.",
    "Hard cuts only. No fades, spins, flashes, filters or speed changes.",
    "Small brightness and white-balance matching only. The print must keep its true colours.",
)
SETTINGS: Final = (
    f"Before cutting, look up to {LOOK_AROUND} frames either side of every action in bold. The "
    "times come from an AI and can be a few frames off: move the cut so the action is exactly "
    "there.",
    *PICTURE,
    f"Clip frames count from 0 once a clip is at {FPS} frames a second (second = frame / {FPS}).",
)
# What an AI editor is told before anything else (owner, 29 Dec 2026: the team edits in Higgsfield).
# It edits the team's own clips; it never makes a picture, a person, a cloth or a word of its own.
HIGGSFIELD_RULES: Final = (
    "Use only the attached clips and the attached music. Do not generate any footage, person, "
    'cloth, pattern, voice or music, and do not restyle, recolour, upscale or "improve" the '
    "pictures.",
    "Add only the words listed under Words on screen, exactly as written: no other text, logo, "
    "sticker, subtitle or effect.",
    "If a clip does not show what a shot asks for, stop and tell me. Do not use other footage "
    "instead and do not make it up.",
    "Every time below is in seconds: reel times count from the start of the reel, clip times "
    "from the start of that clip.",
    f"Look up to {LOOK_AROUND / FPS:.1f} seconds either side of every action marked EXACT and "
    "move the cut so the action is exactly there.",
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

# What whoever edits can see in the reel itself, then what only a person at the company can know.
EDIT_CHECKS: Final = (
    "The action on the main drop happens exactly when the music comes in. Watch it three times "
    "with sound.",
    "Nobody is heard talking.",
    "No face, phone screen or readable paper can be seen, and nobody who may be a child.",
    "The making is shown in its real order, and the print's colours are true.",
    "Words about something the clips do not show are on a plain card, never over other cloth.",
    "Words are readable on a phone and not under Instagram's buttons.",
)
PERSON_CHECKS: Final = (
    "Everyone who can be seen agreed to be filmed.",
    "The music is cleared for a business account.",
)
CHECKS: Final = (*EDIT_CHECKS, *PERSON_CHECKS)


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


def higgsfield_text(title: str, brand: str, plan: Mapping[str, Any]) -> str:
    """The same edit as a plain prompt for Higgsfield's footage editor, pasted in with the clips and
    the music: what it must not make up first, then every time in seconds (its clips may not be at
    30 frames a second) and lists instead of tables. What only a person can do (choosing a track,
    licences, consent) stays in the editor's brief."""
    r = rows(plan)
    shots = [_shot_line(row, s, plan) for row, s in zip(r["shots"], plan["shots"], strict=True)]
    none_marked = "- Nothing marked. Leave out any face, phone screen or readable paper."
    parts = [
        f'Edit the attached clips into one Instagram Reel for {brand}: "{_one_line(title)}". '
        f"{plan['seconds']:.1f} seconds, {len(shots)} shots, {plan['bpm']} beats a minute.",
        f"The idea: {plan['idea']}",
        f"Rules\n{_bullets([*HIGGSFIELD_RULES, *PICTURE])}",
        "Shots, in this order (reel time, then the part of the clip to use)\n" + "\n".join(shots),
        f"Words on screen\n{_bullets([_words_line(w) for w in plan['words']], '- None.')}\n"
        f"{_bullets(r['style'])}",
        f"Music\n{_bullets(_music_plain(plan))}",
        f"Do not use\n{_bullets(r['leave_out'], none_marked)}",
        f"Before you finish, check\n{_bullets([*r['to_check'], *EDIT_CHECKS])}",
    ]
    return "\n\n".join(parts) + "\n"


def _shot_line(row: Row, s: Row, plan: Mapping[str, Any]) -> str:
    """One shot for an AI editor: where it stands in the reel, which seconds of which clip."""
    if s["clip"] == CARD:
        return f"{row['n']}. {row['time']}: plain card. {row['see']}"
    seen = [row["see"], *(_moment_plain(_moment_in_seconds(m, plan)) for m in s["moments"])]
    first, last = s["in"] / FPS, (s["in"] + s["frames"]) / FPS
    return f"{row['n']}. {row['time']}: {row['clip']}, {first:.2f}-{last:.2f} s. {' '.join(seen)}"


def _moment_plain(m: Row) -> str:
    if not m["beat"]:
        return f"{m['text']}."
    return f"{'EXACT, THE DROP' if m['drop'] else 'EXACT'}: {m['text']}."


def _moment_in_seconds(m: Row, plan: Mapping[str, Any]) -> Row:
    reel, clip = m["reel_frame"] / FPS, m["clip_frame"] / FPS
    return _marked(m, plan, f"{m['event']} at {reel:.2f} s of the reel ({clip:.2f} s of the clip)")


def _music_plain(plan: Mapping[str, Any]) -> list[str]:
    """The music for an AI editor: the attached track and no other, its moments in seconds."""
    m = plan["music"]
    first, last = m["silence"]
    second = [f"Second drop at {m['second_drop'] / FPS:.2f} s."] if m["second_drop"] else []
    return [
        "Use the attached track and no other. If it does not fit this edit, stop and tell me.",
        f"Main drop at {m['drop'] / FPS:.2f} s: put the track's own drop exactly here.",
        f"Silence from {first / FPS:.2f} to {(last + 1) / FPS:.2f} s: cut the music out "
        "completely, even if the track plays on.",
        *second,
        _stretch(plan),
        *SOUND[1:],
    ]


def _words_line(w: Row) -> str:
    place = _caption(w)["place"]
    shown = f"{w['from'] / FPS:.2f}-{(w['to'] + 1) / FPS:.2f} s"
    return f'{shown}, {place.lower()}: "{" / ".join(w["lines"])}"'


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
        "to_check": list(plan["unsure"]),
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
    text = f"{m['event']} at reel frame {m['reel_frame']} (clip frame {m['clip_frame']})"
    return _marked(m, plan, text)


def _marked(m: Row, plan: Mapping[str, Any], text: str) -> Row:
    """One marked action, said as `text`; `beat` when it lands on a beat, so it has to be exact."""
    if m["code"] not in _on_the_beat(plan):
        return {"text": text, "drop": False, "beat": False}
    drop = abs(m["reel_frame"] - plan["music"]["drop"]) <= 1
    rough = "" if m["close"] else ", timed roughly: check it first"
    return {"text": f"{text}{rough}", "drop": drop, "beat": True}


def _on_the_beat(plan: Mapping[str, Any]) -> set[str]:
    return {s["lands"] for s in plan["shots"] if s.get("lands")}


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
    tempo = f"{_stretch(plan)} Otherwise choose another track."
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


def _stretch(plan: Mapping[str, Any]) -> str:
    return (
        f"If the tempo is within 3 beats a minute of {plan['bpm']}, stretch it to fit without "
        "changing the pitch."
    )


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
        out.append(f"**{m['text']}{drop}**." if m["beat"] else f"{m['text']}.")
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
        f"**Spare shots** (nobody timed these exactly)\n\n{_bullets(spare, '- None.')}"
    )


def _checks_text(lines: list[str]) -> str:
    return "## 6. Check before posting\n\n" + "\n".join(f"- [ ] {_one_line(x)}" for x in lines)


def _one_line(value: str) -> str:
    return " ".join(str(value).replace("|", "/").split())
