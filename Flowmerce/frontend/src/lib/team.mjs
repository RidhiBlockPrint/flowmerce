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
