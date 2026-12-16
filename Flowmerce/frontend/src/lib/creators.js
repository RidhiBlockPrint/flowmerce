/* Creative > My creatives (owner, 14 Dec 2026): plain helpers for the page, with no money anywhere. The figures
 * come from the server (backend creative/creators.py); these only place them on the hold graph and word them. */

/** The Made by filter a page opens on: the person's own ads when they sign in, else every ad. */
export const defaultMaker = (signedIn) => (signedIn ? 'me' : '');

/** Why no ad can show a maker: on this computer nobody signs in, so there is no Settings → Team to pick from. */
export const noTeamText = (signedIn) => (signedIn
    ? 'Nobody is in Settings → Team yet: add the editors and designers there to set who made each ad.'
    : 'Settings → Team is not set up on this computer, so who made each ad shows only where people sign in.');

/** A percent from the server ("12.5"), or a dash when there is none. */
export const pctText = (v, digits = 1) => (v === null || v === undefined ? '—' : `${Number(v).toFixed(digits)}%`);

/** Seconds as "m:ss" ("0:07", "1:05"); a dash when there is none. */
export function clockText(seconds) {
    if (seconds === null || seconds === undefined) return '—';
    const s = Math.max(0, Math.round(seconds));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

/** Where one figure sits against the team's: 'above' its high quarter, 'below' its low quarter, else 'usual';
 * null without a figure or a team usual. `spread` is { low, mid, high } from the server. */
export function compared(value, spread) {
    if (value === null || value === undefined || !spread) return null;
    if (value >= spread.high) return 'above';
    if (value <= spread.low) return 'below';
    return 'usual';
}

export const COMPARED_TEXT = { above: 'Better than most', usual: 'Usual', below: 'Lower than most' };

/** A hold point's place on the video: its clock time when the video's length is known, else its share of the
 * video ("50%"). */
export const pointLabel = (p) => (p.second === null || p.second === undefined ? `${Math.round(p.at * 100)}%` : clockText(p.second));

/**
 * The hold graph's lines in a `width` × `height` box with `pad` around it: the ad's own share still watching at
 * each point and the team's middle share. x is the point's place in the video (0 to 95%, Meta's last point),
 * y the share (100% at the top, 0 at the bottom). A line with fewer than two points is left out ('').
 */
export function holdLines(own, team, { width = 320, height = 160, pad = 24 } = {}) {
    const last = Math.max(0.95, ...[...(own ?? []), ...(team ?? [])].map((p) => p.at));
    const x = (at) => pad + (at / last) * (width - 2 * pad);
    const y = (share) => pad + (1 - Math.min(100, Math.max(0, share)) / 100) * (height - 2 * pad);
    const line = (points) => ((points ?? []).length < 2 ? ''
        : points.map((p, i) => `${i ? 'L' : 'M'}${x(p.at).toFixed(1)} ${y(p.share).toFixed(1)}`).join(' '));
    return {
        own: line(own),
        team: line(team),
        ticks: (own ?? []).map((p) => ({ x: x(p.at), label: pointLabel(p) })),
        grid: [100, 50, 0].map((share) => ({ y: y(share), label: `${share}%` })),
    };
}

/** The Made by filter's choices: "My ads" for a signed-in person, every ad, then the team and "Not set", each with
 * how many of the period's ads they made. */
export function makerChoices(makers, signedIn) {
    const people = (makers ?? []).map((m) => [m.id, `${m.name} · ${m.ads}`]);
    return [...(signedIn ? [['me', 'My ads']] : []), ['', 'Everyone'], ...people];
}
