/**
 * Settings → Team, the screen's own small rules (owner, 11 Dec 2026), kept apart from the JSX so they run
 * under `node --test`. The server (backend seo/team.py) checks every rule again; these only decide what the
 * page asks for and shows.
 */

/** The role the Role box starts on: the person's own named role or Admin, else none chosen yet. */
export function startingAccess(person) {
    const access = person?.access ?? '';
    return access === 'owner' ? '' : access;
}

/**
 * What an edit sends. The role goes only when the administrator picked a different one, so fixing a
 * name or a store never gives someone a role (or Admin) they did not have. You never send your own role.
 */
export function personChanges(person, form) {
    const changes = { name: form.name.trim(), stores: form.allStores ? 'all' : form.storeIds };
    const picked = form.access && form.access !== startingAccess(person);
    return picked && !person.you ? { ...changes, access: form.access } : changes;
}

/** "Full: Ads · View only: Shipping" from a role's levels, in the page's section order. */
export function levelsSummary(levels, sections) {
    const parts = ['full', 'view'].map((lv) => {
        const names = sections.filter((s) => levels[s.key] === lv).map((s) => s.label);
        return names.length ? `${lv === 'full' ? 'Full' : 'View only'}: ${names.join(', ')}` : null;
    }).filter(Boolean);
    return parts.length ? parts.join(' · ') : 'Nothing';
}

/** Where a new person signs in: the app's own sign-in page, under its folder on the shared domain. */
export function signInAddress(origin, basePath) {
    return `${origin}${basePath ?? ''}/login`;
}

/**
 * Whether Settings → Team is the online page (roles per section, people with their own sign-in in Flowmerce's own
 * table; owner, 12 Dec 2026; ADR 0014). Otherwise it is the local list.
 */
export function isOnlineTeam(me) {
    return me?.identity === 'flowmerce';
}

/**
 * The Team page's sentences about sign-ins. Nothing is shared with other apps, and the password given here works
 * straight away until the person changes it themselves (owner, 12 Dec 2026).
 */
export const TEAM_WORDING = {
    peopleSub: 'Each person has their own sign-in. The owner is not changed on this page.',
    ownerCell: 'Owner',
    deleteNote: 'They are signed out now, cannot sign in again and leave this list. This cannot be undone, but you can add them again as a new person. Their name stays on past work. To stop them for a while only, use Switch off.',
    resetNote: 'Their current password stops working and they are signed out of Flowmerce everywhere. The new one works straight away.',
    handoverNote: 'They sign in with this straight away. If they want, they change it later: account menu (bottom left) → Change password.',
};
