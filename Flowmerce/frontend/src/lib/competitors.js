/*
 * Competitors (owner, 10 Dec 2026; docs/plans/competitors.md): plain helpers for CRO > Competitors and Creative
 * Strategist > Competitor ads, kept apart from the screens so node tests can check them.
 */
import { fmtVital } from './cro.js';

/** Why a website has no speed figures, in the team's words. */
export const MISSING = {
    no_website: 'No website yet: add it in Edit list to compare speed.',
    not_read_yet: 'Not read yet: Google is asked once a week after the switch and key are set.',
    no_data: 'Google publishes no speed for this site (too few Chrome visitors).',
    error: 'Google could not be asked last time; it tries again next week.',
};

export const DEVICES = [
    { key: 'phone', label: 'Phone' },
    { key: 'desktop', label: 'Desktop' },
];

export const KINDS = [
    { key: 'direct', label: 'Direct competitor' },
    { key: 'inspiration', label: 'Inspiration' },
];

export const COMPETES = [
    { key: 'both', label: 'Both brands' },
    { key: 'ridhi', label: 'Ridhi' },
    { key: 'cpc', label: 'Cotton Print Club' },
];

/** The playbook asks for ads that have run 30-90 days: those are worth studying. */
export const LONG_RUNNING_DAYS = 30;

/** A site's loading time (LCP p75, ms) on a device, or null when Google has none. */
export function loadMs(site, device = 'phone') {
    const v = site?.devices?.[device]?.lcp?.p75;
    return v === null || v === undefined ? null : Number(v);
}

/**
 * The answer line on top of CRO > Competitors: how fast our store(s) load on phones and how many compared competitors
 * are faster. Null when our store has no figures yet. "Faster" means a lower loading time (LCP).
 */
export function speedAnswer(sites) {
    const ours = sites.filter((s) => s.ours && loadMs(s) !== null);
    const theirs = sites.filter((s) => !s.ours && loadMs(s) !== null);
    if (!ours.length) return null;
    const parts = ours.map((s) => {
        const rivals = theirs.filter((t) => competesWith(t, s.key));
        const faster = rivals.filter((t) => loadMs(t) < loadMs(s)).length;
        const tail = !rivals.length ? ''
            : faster === 0 ? '; no competitor with figures is faster'
                : `; ${faster} of ${rivals.length} competitor${rivals.length === 1 ? '' : 's'} with figures ${faster === 1 ? 'is' : 'are'} faster`;
        return `${s.name} loads in ${fmtVital('lcp', loadMs(s))}${tail}`;
    });
    return `On phones, ${parts.join('. ')}.`;
}

/** Whether a competitor's row counts for our store `key` ('ridhi', 'cpc'): on All, each store is compared with its own. */
const competesWith = (row, key) => !row.competes_with || row.competes_with === 'both' || row.competes_with === key;

/** The text that replaces a site's figures when it has none. */
export function missingText(site) {
    if (site.status === 'ok') return '';
    const base = MISSING[site.status] ?? MISSING.not_read_yet;
    const why = site.status === 'error' ? site.devices?.phone?.message : '';
    return why ? `${base} (${why})` : base;
}

/** Meta's public Ad Library search for a brand, US ads (the playbook's research link). */
export function adLibraryLink(name) {
    const q = encodeURIComponent(String(name ?? '').trim());
    return `https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=US&q=${q}&search_type=keyword_unordered&media_type=all`;
}

/** Days from the day an ad was first seen running to `today` (both YYYY-MM-DD); null when unknown. */
export function runningDays(firstSeen, today) {
    if (!firstSeen || !today) return null;
    const days = Math.round((Date.parse(`${today}T00:00:00Z`) - Date.parse(`${firstSeen}T00:00:00Z`)) / 86_400_000);
    return Number.isFinite(days) ? Math.max(days, 0) : null;
}

/** Whether an ad has run long enough to study, by the playbook's rule. */
export const isLongRunning = (days) => days !== null && days >= LONG_RUNNING_DAYS;

/** A share (0-1) as a whole percent; '—' when there is none (e.g. our ads carry no offer tag). */
export function sharePct(v) {
    return v === null || v === undefined ? '—' : `${Math.round(v * 100)}%`;
}

/** Competitors filtered by the Edit list's search box and group (pure). */
export function filterList(rows, { text = '', group = '' } = {}) {
    const t = text.trim().toLowerCase();
    return rows.filter((r) => (!group || r.playbook_group === group)
        && (!t || r.name.toLowerCase().includes(t) || (r.website ?? '').includes(t)));
}

/** How many competitors are ticked "compare speed" for a brand of ours ('ridhi' or 'cpc'). */
export function comparedFor(rows, brand) {
    return rows.filter((r) => r.active && r.compare_speed && (r.competes_with === brand || r.competes_with === 'both')).length;
}

/** The empty Add form of the Competitor ads tab. */
export function emptyAd() {
    return {
        competitor_id: '', ad_link: '', screenshot_path: '', first_seen: '', hook_type: '', hook_text: '', angle: '',
        proof: '', offer: '', cta: '', format: '', category: '', landing_page: '', note: '',
    };
}

/**
 * The tag value most competitor ads carry, and the one most of ours carry, from one field's shares (pure). A side
 * whose top share is tied has no leader: a tie is not called a lead.
 */
export function leaders(rows) {
    const top = (key) => {
        const [first, second] = rows.filter((r) => (r[key] ?? 0) > 0).sort((a, b) => b[key] - a[key]);
        return first && !(second && second[key] === first[key]) ? first : undefined;
    };
    const t = top('theirs_share');
    const o = top('ours_share');
    return { theirs: t ? { value: t.value, share: t.theirs_share } : null, ours: o ? { value: o.value, share: o.ours_share } : null };
}
