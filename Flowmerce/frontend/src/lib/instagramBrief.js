/**
 * The words and small rules of an Instagram post's Edit brief box (owner, 22 Dec 2026;
 * docs/plans/instagram-edit-brief.md). Pure, so node --test covers them. The brief itself, and every rule about it, is
 * the server's (backend instagram/brief.py): this decides only what the box shows and sends.
 */
/** Seconds between two looks while a brief is being written. */
export const LOOK_AGAIN_SECONDS = 20;
export const BRIEF_STAGES = ['shoot', 'editing'];
const GIGABYTE = 1024 ** 3;

/** Whether the box belongs on this post: the server sends `edit_brief` only for a Reel and only while switched on. */
export function hasBriefBox(page) {
    return !!page.edit_brief && page.post.format === 'reel' && !page.post.archived;
}

export function isOpen(version) {
    return version?.state === 'queued' || version?.state === 'running';
}

/** [words, tone] for the box's closed line, from the newest version ({} when there is none). */
export function briefLine(newest) {
    if (!newest?.state) return ['Not written yet', 'neutral'];
    if (newest.state === 'failed') return ['Stopped', 'crit'];
    if (isOpen(newest)) return ['Being written', 'warn'];
    return [`Version ${newest.version} ready`, 'ok'];
}

/** What a brief being written is doing now. */
export function progressText(version) {
    return version.state === 'queued' ? 'Waiting for its turn.' : `${version.step || 'Starting'}…`;
}

/** The real length of a choice: a reel ends on a whole bar, so "about 20" is 19.2 seconds at 100 beats a minute. */
export function realSeconds(options, seconds, bpm) {
    return options.lengths.find((x) => x.seconds === seconds && x.bpm === bpm)?.real_seconds ?? seconds;
}

export function chosenClips(clips, left) {
    return clips.filter((c) => !left.includes(c.id));
}

/** Why the ticked clips cannot be sent yet, or ''. The server checks the same, and the clips' length. */
export function clipsProblem(chosen, limits) {
    const [least, most] = limits.clips;
    if (chosen.length < least || chosen.length > most) return `Tick ${least} to ${most} clips (${chosen.length} now).`;
    const size = chosen.reduce((sum, c) => sum + c.size, 0);
    return size > limits.gigabytes * GIGABYTE ? `The ticked clips are ${(size / GIGABYTE).toFixed(1)} GB: at most ${limits.gigabytes} GB at once.` : '';
}

export function sizeText(bytes) {
    return bytes >= GIGABYTE ? `${(bytes / GIGABYTE).toFixed(1)} GB` : `${Math.max(1, Math.round(bytes / 1024 ** 2))} MB`;
}

/** What Write edit brief sends: the ticked files by their id and Dropbox fingerprint, never the folder's link. */
export function askBody({ id, folder, chosen, confirmed, seconds, bpm, note }) {
    return { id, folder, clips: chosen.map((c) => ({ id: c.id, hash: c.hash })), confirmed, seconds, bpm, note: note.trim() };
}

/** What Ask for a change sends; the length only when another one is picked. */
export function changeBody({ id, change, seconds }) {
    return { id, change: change.trim(), ...(seconds ? { seconds } : {}) };
}

/** A safe file name for Download. */
export function briefFileName(title, version) {
    const name = title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60).replace(/-+$/, '');
    return `edit-brief-${name || 'reel'}-v${version}.md`;
}
