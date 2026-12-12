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
 * Whether Settings → Team is the online page (roles per section, people with their own sign-in): with Supabase
 * sign-in, and with Flowmerce's own sign-in (owner, 12 Dec 2026; ADR 0014). Otherwise it is the local list.
 */
export function isOnlineTeam(me) {
    return me?.identity === 'supabase' || me?.identity === 'flowmerce';
}

/**
 * The Team page's sentences that depend on where sign-ins are kept: `signIn` is the page's own answer
 * ("flowmerce" or "supabase"). With Flowmerce's own sign-in nothing is shared with other apps, and the password
 * given here works straight away until the person changes it themselves (owner, 12 Dec 2026).
 */
export function teamWording(signIn) {
    if (signIn === 'flowmerce') {
        return {
            peopleSub: 'Each person has their own sign-in. The owner is not changed on this page.',
            ownerCell: 'Owner',
            resetNote: 'Their current password stops working and they are signed out of Flowmerce everywhere. The new one works straight away.',
            handoverNote: 'They sign in with this straight away. If they want, they change it later: account menu (bottom left) → Change password.',
        };
    }
    return {
        peopleSub: 'Each person has their own sign-in. The owner is changed in Supabase only.',
        ownerCell: 'In Supabase',
        resetNote: 'Their current password stops working and they are signed out of Flowmerce. The sign-in is shared by every app on the ERP project, so the new password applies there too.',
        handoverNote: 'They can choose their own password after signing in: account menu (bottom left) → Change password.',
    };
}
