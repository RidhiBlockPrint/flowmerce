"""The rules of an Instagram edit brief (owner, 22 Dec 2026; docs/plans/instagram-edit-brief.md,
section 5): from Claude's choices to exact frame numbers, and the checks no brief may break.

Claude only chooses: which clip, how many beats it lasts, and which marked moment lands on which
beat. Every frame number is worked out here, so the tables, the text and the numbers for a script
cannot disagree. Frames count at 30 a second; a clip's frames count from 0.

Pure: no network, no database, no clock. A plan that breaks a rule comes back with every reason in
plain words (`Problems`), which Claude gets once to put it right.
"""

from __future__ import annotations

import math
import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

Row = dict[str, Any]
FPS: Final = 30
BEATS_A_BAR: Final = 4
# Tempos whose beat is a whole number of frames at 30 a second (20, 18 and 15).
TEMPOS: Final = (90, 100, 120)
LENGTHS: Final = (15, 20, 30)
DEFAULT_TEMPO: Final = 100
DEFAULT_LENGTH: Final = 20
CARD: Final = "card"
MAX_SHOT_BEATS: Final = 8
MAX_WORDS_AT_ONCE: Final = 12
MIN_WORDS_SECONDS: Final = 1.0
SECONDS_A_WORD: Final = 0.25
SILENCE_BEATS: Final = (1, 2)
ZOOMS: Final = (1.0, 1.15, 1.3)
OFF_BEAT_FRAMES: Final = 3  # a cut may be this far off its beat when the clip leaves no other way
AGREE_FRAMES: Final = 3  # two timings of one moment within this are the same moment
MAX_RECHECKED: Final = 10  # moments, in at most this many clips
MAX_RECHECKED_CLIPS: Final = 4


@dataclass(frozen=True)
class Grid:
    """The reel's beat grid: whole bars, so it never ends in the middle of one."""

    bpm: int
    bars: int

    @property
    def beat(self) -> int:
        """Frames in one beat."""
        return FPS * 60 // self.bpm

    @property
    def beats(self) -> int:
        return self.bars * BEATS_A_BAR

    @property
    def frames(self) -> int:
        return self.beats * self.beat

    @property
    def seconds(self) -> float:
        return self.frames / FPS


def grid(seconds: int, bpm: int) -> Grid:
    """The whole bars nearest to the length asked for; a tie takes the shorter reel."""
    if bpm not in TEMPOS or seconds not in LENGTHS:
        raise ValueError("Choose 15, 20 or 30 seconds and 90, 100 or 120 beats a minute.")
    return Grid(bpm, max(1, math.ceil(seconds * bpm / 60 / BEATS_A_BAR - 0.5)))


def frame_at(seconds: float) -> int:
    """The clip frame nearest to a time in seconds."""
    return math.floor(seconds * FPS + 0.5)


@dataclass(frozen=True)
class Clip:
    """What a brief may know about one confirmed clip. `moments` maps a code (C1M2) to {t, event,
    kind, checked, and first_t when the second timing differed}; `avoid` lists {from, to, why}: a
    face, a child, papers, a screen."""

    code: str
    name: str
    seconds: float
    moments: Mapping[str, Row]
    avoid: tuple[Row, ...] = ()

    @property
    def frames(self) -> int:
        return math.floor(self.seconds * FPS + 1e-6)


@dataclass
class Problems:
    """Why a plan cannot be shown yet, in words Claude and a person can act on."""

    found: list[str] = field(default_factory=list)

    def add(self, text: str) -> None:
        self.found.append(text)


def built(
    choice: Mapping[str, Any], clips: Mapping[str, Clip], g: Grid, allowed_words: Collection[str]
) -> tuple[Row, list[str]]:
    """The finished plan from Claude's choices, and every rule it breaks (an empty list when it may
    be shown)."""
    problems = Problems()
    shots = _shots(choice.get("shots") or [], clips, g, problems)
    plan: Row = {
        "bpm": g.bpm,
        "bars": g.bars,
        "beat_frames": g.beat,
        "frames": g.frames,
        "seconds": round(g.seconds, 1),
        "idea": _line(choice.get("idea")),
        "shots": shots,
        "words": _words(choice.get("words") or [], shots, g, allowed_words, problems),
        "music": _music(choice, shots, g, problems),
        "leave_out": _leave_out(choice.get("leave_out") or [], clips),
        "spare": _spare(choice.get("spare") or [], clips),
        "unsure": [_line(x) for x in (choice.get("unsure") or []) if _line(x)][:10],
    }
    return plan, problems.found


def retimed(plan: Mapping[str, Any], clips: Mapping[str, Clip]) -> Row:
    """The plan after the second timing: each shot is moved so its moment still lands on its beat.
    A shot that cannot move that far inside its clip keeps the first timing and says so. When the
    shots then break a rule (a moved cut can reach into a neighbour's face), nothing is moved."""
    unsure = list(plan["unsure"])
    beat = plan["beat_frames"]
    stuck: set[int] = set()
    while True:
        placed = [
            {**s, "at": s["beat"] * beat, "frames": s["beats"] * beat, "in": _start(s, clips, beat)}
            if s["clip"] != CARD and s["n"] not in stuck
            else {**s, "at": s["beat"] * beat, "frames": s["beats"] * beat, **_as_before(s, beat)}
            for s in plan["shots"]
        ]
        shots = _fitted(placed, clips)
        new = {s["n"] for s in shots if s["clip"] != CARD and _breaks(s, clips[s["code"]])} - stuck
        if not new:
            break
        stuck |= new
    if any(s["clip"] != CARD and _breaks(s, clips[s["code"]]) for s in shots):
        unsure.append("The second timing did not fit this plan: check every key moment by eye.")
        return {**plan, "unsure": unsure}
    unsure += [
        f"Shot {n} could not be moved to the second timing: look at its moment."
        for n in sorted(stuck)
    ]
    problems = Problems()
    _drop_has_action(plan["music"]["drop"], shots, problems)
    if problems.found:
        unsure.append("After the second timing nothing lands exactly on the main drop: move it.")
    return {**plan, "shots": shots, "unsure": unsure}


def still_fits(plan: Mapping[str, Any], clips: Mapping[str, Clip]) -> bool:
    """Whether a stored plan still matches what is known about its clips: a clip watched again
    since then may have other moments under the same names, or a face nobody had seen."""
    shots = [s for s in plan["shots"] if s["clip"] != CARD]
    return all(
        s["code"] in clips
        and not _breaks(s, clips[s["code"]])
        and all(
            clips[s["code"]].moments.get(m["code"], {}).get("event") == m["event"]
            for m in s["moments"]
        )
        for s in shots
    )


def _start(shot: Row, clips: Mapping[str, Clip], beat: int) -> int:
    """The shot's first clip frame on its beat, from where its moment is timed now."""
    lands = shot.get("lands")
    if not lands:
        return int(_as_before(shot, beat)["in"])
    moment = clips[shot["code"]].moments[lands["moment"]]
    return frame_at(moment["t"]) - (int(lands["at"]) - int(shot["beat"]) * beat)


def _as_before(shot: Row, beat: int) -> Row:
    """The shot's first clip frame as planned, before its cut was moved off the beat."""
    return {} if shot["clip"] == CARD else {"in": shot["in"] - (shot["at"] - shot["beat"] * beat)}


def _breaks(shot: Row, clip: Clip) -> bool:
    problems = Problems()
    _inside(shot, clip, problems)
    return bool(problems.found)


# ------------------------------------------------------------------------------------------- shots
def _shots(
    chosen: Iterable[Any], clips: Mapping[str, Clip], g: Grid, problems: Problems
) -> list[Row]:
    """The shots end to end from frame 0: a gap or an overlap cannot be written."""
    out: list[Row] = []
    beat = 0
    for n, c in enumerate(chosen, 1):
        beats = _whole(c.get("beats"))
        if not 1 <= beats <= MAX_SHOT_BEATS:
            problems.add(f"Shot {n} must last 1 to {MAX_SHOT_BEATS} beats.")
            beats = max(1, min(MAX_SHOT_BEATS, beats))
        shot = _shot(n, c, beat, beats, clips, g, problems)
        if shot:
            out.append(shot)
        beat += beats
    if beat != g.beats:
        problems.add(f"The shots last {beat} beats together; the reel has exactly {g.beats}.")
    out = _fitted(out, clips)
    for shot in out:
        if shot["clip"] != CARD:
            _inside(shot, clips[shot["code"]], problems)
    return out


def _fitted(shots: list[Row], clips: Mapping[str, Clip]) -> list[Row]:
    """The shots with a cut moved up to OFF_BEAT_FRAMES where a clip starts too late or ends too
    early for its beat. The action inside still lands on its beat, and the neighbour fills in."""
    out = [dict(s) for s in shots]
    for a, b in zip(out, out[1:], strict=False):
        if b["clip"] != CARD and 0 < -b["in"] <= OFF_BEAT_FRAMES:
            _move_cut(a, b, -b["in"])
        elif a["clip"] != CARD:
            over = a["in"] + a["frames"] - clips[a["code"]].frames
            if 0 < over <= OFF_BEAT_FRAMES:
                _move_cut(a, b, -over)
    for shot in out:
        if shot["clip"] != CARD:
            shot["moments"] = _moments_in(shot, clips[shot["code"]])
    return out


def _move_cut(a: Row, b: Row, by: int) -> None:
    """Move the cut between two shots by some frames: what one gains, the other gives."""
    a["frames"] += by
    b["at"] += by
    b["frames"] -= by
    if b["clip"] != CARD:
        b["in"] += by


def _shot(
    n: int, c: Row, beat: int, beats: int, clips: Mapping[str, Clip], g: Grid, problems: Problems
) -> Row | None:
    code = str(c.get("clip") or "")
    shot: Row = {
        "n": n,
        "at": beat * g.beat,
        "frames": beats * g.beat,
        "beat": beat,
        "beats": beats,
        "see": _line(c.get("see")),
    }
    if code == CARD:
        return {**shot, "clip": CARD, "code": CARD, "moments": []}
    clip = clips.get(code)
    if clip is None:
        problems.add(f"Shot {n} names the clip {code[:20] or '(none)'}, which may not be used.")
        return None
    zoom = c.get("zoom") if c.get("zoom") in ZOOMS else 1.0
    shot |= {"clip": clip.name, "code": code, "zoom": zoom}
    shot["in"] = _first_frame(n, c, shot, clip, g, problems)
    return shot


def _first_frame(n: int, c: Row, shot: Row, clip: Clip, g: Grid, problems: Problems) -> int:
    """The clip frame the shot starts on: worked back from the moment that lands on a beat, or the
    second Claude asked for when nothing has to land."""
    wanted = str(c.get("moment") or "")
    if not wanted:
        return frame_at(_number(c.get("from_second")))
    moment = clip.moments.get(wanted)
    if moment is None:
        problems.add(f"Shot {n} lands the moment {wanted[:20]}, which {clip.code} does not have.")
        return 0
    lands_on = _whole(c.get("lands_on"))
    if not 0 <= lands_on < shot["beats"]:
        problems.add(f"Shot {n}: {wanted} must land on a beat inside the shot, 0 is its first.")
        lands_on = 0
    shot["lands"] = {"moment": wanted, "at": shot["at"] + lands_on * g.beat}
    return frame_at(moment["t"]) - lands_on * g.beat


def _moments_in(shot: Row, clip: Clip) -> list[Row]:
    """The clip's marked moments seen in the shot, in both countings."""
    last = shot["in"] + shot["frames"] - 1
    return [
        {
            "code": code,
            "clip_frame": frame_at(m["t"]),
            "reel_frame": shot["at"] + frame_at(m["t"]) - shot["in"],
            "event": m["event"],
            "kind": m["kind"],
            "checked": m.get("checked", ""),
            "first_frame": frame_at(m["first_t"]) if "first_t" in m else None,
        }
        for code, m in clip.moments.items()
        if shot["in"] <= frame_at(m["t"]) <= last
    ]


def _inside(shot: Row, clip: Clip, problems: Problems) -> None:
    first, last = shot["in"], shot["in"] + shot["frames"] - 1
    if first < 0 or last >= clip.frames:
        problems.add(
            f"Shot {shot['n']} needs frames {first} to {last} of {clip.code}, which has only 0 to "
            f"{clip.frames - 1}. Make it shorter, or land its moment on another beat."
        )
    for a in clip.avoid:
        if first <= frame_at(a["to"]) and last >= frame_at(a["from"]):
            problems.add(
                f"Shot {shot['n']} shows {clip.code} between {a['from']:.1f} and {a['to']:.1f} s, "
                f"which may not be used ({a['why']})."
            )


# ------------------------------------------------------------------------------------------- words
def plain(text: str) -> str:
    """Words only, lower case, for comparing what is on screen with what the post says."""
    return " ".join(re.findall(r"[\w'%$&]+", text.replace("\u2019", "'").lower()))


def _words(
    chosen: Iterable[Any], shots: list[Row], g: Grid, allowed: Collection[str], problems: Problems
) -> list[Row]:
    known = [f" {plain(a)} " for a in allowed if plain(a)]
    out: list[Row] = []
    for n, w in enumerate(chosen, 1):
        lines = [_line(x) for x in (w.get("lines") or []) if _line(x)]
        start, beats = _whole(w.get("start_beat")), _whole(w.get("beats"))
        text = plain(" ".join(lines))
        if not text:
            continue
        if not any(f" {text} " in k for k in known):
            problems.add(f'Words {n}, "{" ".join(lines)[:80]}", are not words of the post.')
        if start < 0 or beats < 1 or start + beats > g.beats:
            problems.add(f"Words {n} must start and end inside the reel's {g.beats} beats.")
            continue
        _readable(n, len(text.split()), beats * g.beat / FPS, problems)
        first, last = start * g.beat, (start + beats) * g.beat - 1
        out.append({"from": first, "to": last, "lines": lines, "card": _on_card(first, shots)})
    out.sort(key=lambda w: int(w["from"]))
    for a, b in zip(out, out[1:], strict=False):
        if b["from"] <= a["to"]:
            problems.add(f'"{b["lines"][0]}" starts before "{a["lines"][0]}" has gone.')
    for s in shots:
        if s["clip"] == CARD and not any(_together(w, s) for w in out):
            problems.add(f"Shot {s['n']} is a plain card without words.")
    return out


def _together(words: Row, shot: Row) -> bool:
    """Whether these words are on screen during the shot."""
    return bool(words["from"] < shot["at"] + shot["frames"] and words["to"] >= shot["at"])


def _readable(n: int, count: int, seconds: float, problems: Problems) -> None:
    if count > MAX_WORDS_AT_ONCE:
        problems.add(f"Words {n}: {count} words at once; at most {MAX_WORDS_AT_ONCE}.")
    needed = max(MIN_WORDS_SECONDS, count * SECONDS_A_WORD)
    if seconds < needed - 1e-9:
        problems.add(f"Words {n} stay {seconds:.1f} s; {count} words need {needed:.1f} s.")


def _on_card(frame: int, shots: list[Row]) -> bool:
    return any(s["clip"] == CARD and s["at"] <= frame < s["at"] + s["frames"] for s in shots)


# ------------------------------------------------------------------------------------------- music
def _music(choice: Mapping[str, Any], shots: list[Row], g: Grid, problems: Problems) -> Row:
    drop_beat, silence = _whole(choice.get("drop_beat")), _whole(choice.get("silence_beats"))
    if silence not in SILENCE_BEATS:
        problems.add("The silence before the drop must last 1 or 2 beats.")
        silence = SILENCE_BEATS[0]
    if not silence < drop_beat < g.beats:
        problems.add("The drop must come after its silence and before the reel ends.")
        drop_beat = min(max(drop_beat, silence + 1), g.beats - 1)
    drop = drop_beat * g.beat
    _drop_has_action(drop, shots, problems)
    second = _whole(choice.get("second_drop_beat"))
    said = choice.get("music") or {}
    told = {_whole(b.get("bar")): _line(b.get("music")) for b in said.get("bars") or []}
    if missing := [str(b) for b in range(1, g.bars + 1) if not told.get(b)]:
        problems.add(f"Say what the music does in bar {', '.join(missing)}.")
    return {
        "drop": drop,
        "silence": [drop - silence * g.beat, drop - 1],
        "second_drop": second * g.beat if drop_beat < second < g.beats else None,
        "look_for": _line(said.get("look_for")),
        "search_words": [_line(x) for x in (said.get("search_words") or []) if _line(x)][:8],
        "bars": [
            {
                "bar": b,
                "from": (b - 1) * BEATS_A_BAR * g.beat,
                "to": b * BEATS_A_BAR * g.beat - 1,
                "music": told.get(b, ""),
            }
            for b in range(1, g.bars + 1)
        ],
    }


def _drop_has_action(drop: int, shots: Iterable[Row], problems: Problems) -> None:
    """The main drop falls on something seen: a marked moment within one frame of it."""
    seen = [m["reel_frame"] for s in shots for m in s["moments"]]
    if not any(abs(at - drop) <= 1 for at in seen):
        problems.add("Nothing happens on the main drop: land a marked moment exactly on it.")


# ------------------------------------------------------------------------------- the second timing
def to_recheck(plan: Mapping[str, Any]) -> list[Row]:
    """The moments the beats depend on, the drops first: at most MAX_RECHECKED in at most
    MAX_RECHECKED_CLIPS clips. Each is {shot, code, clip_code, clip_frame, event}."""
    drops = [plan["music"]["drop"], plan["music"]["second_drop"]]
    found = []
    for shot in plan["shots"]:
        lands = (shot.get("lands") or {}).get("moment")
        for m in shot["moments"]:
            if m["code"] == lands or m["reel_frame"] in drops:
                found.append((m["reel_frame"] != drops[0], m["reel_frame"], shot, m))
    found.sort(key=lambda x: (x[0], x[1]))
    clips: list[str] = []
    out: list[Row] = []
    for _, _, shot, m in found:
        if any(o["code"] == m["code"] for o in out):
            continue
        if shot["code"] not in clips:
            if len(clips) == MAX_RECHECKED_CLIPS:
                continue
            clips.append(shot["code"])
        out.append({"shot": shot["n"], "clip_code": shot["code"], **m})
    return out[:MAX_RECHECKED]


def settled(first: float, second: float) -> tuple[float, str]:
    """The time to use for a moment timed twice, and how sure it is: "twice" when both agree, else
    "second" (the second model was right on all ten moments of the test, 22 Dec 2026)."""
    if abs(first - second) * FPS <= AGREE_FRAMES + 1e-6:
        return first, "twice"
    return second, "second"


# ------------------------------------------------------------------------------------------- small
def _leave_out(chosen: Iterable[Any], clips: Mapping[str, Clip]) -> list[Row]:
    """What the editor must not use: Claude's reasons, and every stretch the log marks."""
    out = [
        {"clip": clips[c["clip"]].name, "why": _line(c.get("why"))}
        for c in chosen
        if c.get("clip") in clips and _line(c.get("why"))
    ]
    for clip in clips.values():
        for a in clip.avoid:
            out.append(
                {"clip": f"{clip.name}, {a['from']:.1f} to {a['to']:.1f} s", "why": a["why"]}
            )
    return out


def _spare(chosen: Iterable[Any], clips: Mapping[str, Clip]) -> list[Row]:
    out = []
    for c in chosen:
        clip = clips.get(str(c.get("clip") or ""))
        if clip is None:
            continue
        start = min(max(0.0, _number(c.get("from_second"))), clip.seconds)
        if any(a["from"] <= start <= a["to"] for a in clip.avoid):
            continue
        out.append({"clip": clip.name, "from": frame_at(start), "see": _line(c.get("see"))})
    return out[:6]


def _line(value: Any) -> str:
    """One line of plain text; a table's column mark cannot break the brief's tables."""
    return " ".join(str(value or "").replace("|", "/").split())[:400]


def _whole(value: Any) -> int:
    try:
        return int(value)
    except TypeError, ValueError:
        return -1


def _number(value: Any) -> float:
    try:
        number = float(value)
    except TypeError, ValueError:
        return 0.0
    return number if math.isfinite(number) else 0.0
