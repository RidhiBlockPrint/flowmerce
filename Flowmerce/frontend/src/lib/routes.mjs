/**
 * The Flowmerce navigation: one list that the sidebar renders and the tests check against the real pages.
 * Employees pick a business module first, then its functions. Each module owns its own pages:
 *   - every module entry expands to its everyday pages (`items`) and a collapsed "Advanced" group (`advanced`): pages and
 *     tabs that are set up once or opened now and then (owner decision 2026-11-20: declutter every module);
 *   - a module with many pages may also put them in named groups (`groups`: { id, label, icon, items }), each folded
 *     until opened or until one of its pages is on screen (owner, 16 Dec 2026: CRO had 19 pages in a row); a group can
 *     also sit in `items` at its own place, and one left with a single page shows as that page (CRO's Action plan);
 *   - Shipping, Conversion (CRO), Ads and Creative Strategist are one page each with tabs: their entries point at a tab (`tab`), and the module
 *     entry itself (`to`) opens the page.
 * New business modules are added here as one top-level entry. Integrations are never top-level: they live in SETTINGS.
 * SEO & Blog lists its pages in the order a blog is built (owner request 2026-11-24): Overview, Blog pipeline (topic → draft →
 * schedule on one page), Content calendar, Publishing, then all Articles.
 *
 * The sidebar is the only way between a module's pages and tabs (owner request 2026-11-24): pages do not repeat it as a
 * tab strip. A page with tabs lists each tab here (`tab`); its first listed tab is the page's default (no ?tab=).
 * `blurb` is the module's one-line description under its name in the sidebar; its colour is set in globals.css
 * (.nav-module[data-mod]).
 *
 * `perm` hides an item from roles that cannot use it. `badge: 'publishing'` shows the number of publish requests that
 * need attention next to the item; `badge: 'newAds'` the ads made in the last days that have no tags yet.
 * `defaultTab: true` marks a page's default tab when an everyday item lists a later tab of that page first (owner, 10 Dec
 * 2026: Article scorecard, /analytics?tab=articles, sits under Articles while Search Console stays the page's default;
 * it comes with the SEO & Blog change).
 * `switch` hides an item while the server lists that name in `pagesOff` (/api/auth/me): a page still behind a setting
 * (owner, 7 Dec 2026: In production stays out of the sidebar until SHIPPING_PRODUCTION_PAGE is on).
 * `retiredBy` hides an item once that switch is on: a page another one replaces (owner, 21 Dec 2026: Instagram's four
 * work pages leave the sidebar once Content is on).
 */
export const NAV = [
    { id: 'home', kind: 'link', label: 'Home', to: '/', icon: 'home', end: true, blurb: 'Today across every module' },
    { id: 'seo', kind: 'module', label: 'SEO & Blog', icon: 'blogs', to: '/blog', blurb: 'Blogs and publishing', items: [
        { to: '/blog', label: 'Overview', icon: 'overview' },
        { to: '/pipeline', label: 'Blog pipeline', icon: 'edit' },
        { to: '/calendar', label: 'Content calendar', icon: 'calendar' },
        { to: '/publishing', label: 'Publishing', icon: 'publish', badge: 'publishing' },
        { to: '/articles', label: 'Articles', icon: 'blogs' },
        { to: '/analytics', tab: 'articles', label: 'Article scorecard', icon: 'trend' },
    ], advanced: [
        { to: '/topics', tab: 'topics', label: 'Topics', icon: 'topics' },
        { to: '/topics', tab: 'keywords', label: 'Keywords', icon: 'target' },
        { to: '/analytics', tab: 'gsc', label: 'Search Console', icon: 'google', defaultTab: true },
        { to: '/analytics', tab: 'ga4', label: 'GA4 traffic', icon: 'analytics' },
        { to: '/automation', label: 'Automation', icon: 'automation' },
        { to: '/learning', label: 'Learning', icon: 'sparkle' },
    ] },
    { id: 'shipping', kind: 'module', label: 'Shipping', to: '/shipping', icon: 'truck', blurb: 'Parcels on their way', items: [
        { to: '/shipping', tab: 'overview', label: 'Overview', icon: 'overview' },
        { to: '/shipping', tab: 'production', label: 'In production', icon: 'clock', switch: 'shippingProduction' },
        { to: '/shipping', tab: 'shipments', label: 'Shipments', icon: 'truck' },
        // Shopify orders sent to Amazon for fulfilment, with their tracking (Dec 2026; hidden when SHIPPING_MCF_PAGE=off)
        { to: '/shipping', tab: 'mcf', label: 'Send to Amazon', icon: 'send', switch: 'shippingMcf' },
        { to: '/shipping', tab: 'checks', label: 'Hand checks', icon: 'alert' },
    ], advanced: [
        { to: '/shipping', tab: 'analytics', label: 'Analytics', icon: 'analytics' },
    ] },
    { id: 'cro', kind: 'module', label: 'Conversion (CRO)', to: '/cro', icon: 'target', blurb: 'Visitors into orders', items: [
        // Three everyday lines on top, the rest in folded groups (owner, 16 Dec 2026: "compact, keep every tool").
        { to: '/cro', tab: 'overview', label: 'Overview', icon: 'overview' },
        // The action plan and its results first (2026-11-30): what Shopify's reports do not give. Team tasks folds under it
        // (owner, 16 Dec 2026: "team task ko action plan me dropdown me add karo"); with CRO_TEAM_TASKS off it is hidden and
        // only Action plan and Experiments are in it. Experiments moved in too (owner, 17 Dec 2026).
        { id: 'plan', label: 'Action plan', icon: 'sparkle', items: [
            { to: '/cro', tab: 'recommendations', label: 'Action plan', icon: 'sparkle' },
            { to: '/cro', tab: 'tasks', label: 'Team tasks', icon: 'users', switch: 'croTeamTasks' },
            { to: '/cro', tab: 'experiments', label: 'Experiments', icon: 'flag' },
        ] },
        // Page speed in plain words (owner, 10 Dec 2026); it was under Advanced.
        { to: '/cro', tab: 'site', label: 'Site health', icon: 'monitor' },
    ], groups: [
        { id: 'drop', label: 'Where they drop', icon: 'filter', items: [
            { to: '/cro', tab: 'drop-points', label: 'Drop points', icon: 'filter' },
            // Their own pages, next to Drop points (owner, 11 Dec 2026); they were views 7 and 8 of Landing pages.
            { to: '/cro', tab: 'journey', label: 'Visitor journey', icon: 'users' },
            { to: '/cro', tab: 'attention', label: 'Page attention', icon: 'eye' },
            // Click rates of product and listing pages, each against pages of its own kind (owner, 14 Dec 2026; docs/plans/cro-page-clicks.md).
            { to: '/cro', tab: 'clicks', label: 'Page clicks', icon: 'analytics' },
            { to: '/cro', tab: 'landing', label: 'Landing pages', icon: 'link' },
            { to: '/cro', tab: 'checkout', label: 'Cart & checkout', icon: 'store' },
        ] },
        { id: 'sales', label: 'Sales & products', icon: 'trend', items: [
            { to: '/cro', tab: 'conversion', label: 'Conversion', icon: 'target' },
            { to: '/cro', tab: 'sales', label: 'Sales', icon: 'trend' },
            { to: '/cro', tab: 'products', label: 'Products', icon: 'library' },
            // What shoppers look at, want, buy and search for (owner, 14 Dec 2026; docs/plans/cro-customer-interest.md).
            { to: '/cro', tab: 'interest', label: 'Customer interest', icon: 'star' },
        ] },
        { id: 'ideas', label: 'Ideas', icon: 'sparkle', items: [
            // Our homepage against the brands we watch, read once a week (owner, 11 Dec 2026).
            { to: '/cro', tab: 'homepage', label: 'Homepage ideas', icon: 'home' },
            // Our speed beside named competitors' (owner, 10 Dec 2026; docs/plans/competitors.md); hidden while CRO_COMPETITORS is off.
            { to: '/cro', tab: 'competitors', label: 'Competitors', icon: 'flag', switch: 'croCompetitors' },
        ] },
    ], advanced: [
        { to: '/cro', tab: 'alarms', label: 'Alarms', icon: 'clock' },
        { to: '/cro', tab: 'changes', label: 'Change log', icon: 'history' },
    ] },
    // Meta and Google Ads in one module (owner decision 2026-11-24); a tab for one platform only shows that platform.
    // Today leads (owner, 11 Dec 2026, docs/plans/ads-today.md): it replaced Actions, Tests, Search terms, Funnel (now a
    // box on Home, in the Home change) and the media buyer's numbered plan pages, which were deleted. Overview stays the page's default tab,
    // so /ads opens as before.
    { id: 'ads', kind: 'module', label: 'Ads', to: '/ads', icon: 'trend', blurb: 'Meta and Google Ads', items: [
        { to: '/ads', tab: 'today', label: 'Today', icon: 'tasks' },
        // Set-up mistakes: wrong page, offer or code, a new ad set's budget (team feedback, 12 Dec 2026).
        { to: '/ads', tab: 'checks', label: 'Checks', icon: 'alert' },
        { to: '/ads', tab: 'overview', label: 'Overview', icon: 'overview', defaultTab: true },
        { to: '/ads', tab: 'campaigns', label: 'Campaigns', icon: 'list' },
        { to: '/ads', tab: 'creatives', label: 'Creatives', icon: 'image' },
        // Out of Advanced (team feedback, 12 Dec 2026): winners to move, with the changes to make.
        { to: '/ads', tab: 'gap', label: 'ABO → CBO', icon: 'link' },
        // Who buys each product and where (team feedback, 12 Dec 2026).
        { to: '/ads', tab: 'audiences', label: 'Audiences', icon: 'users' },
    ], advanced: [
        { to: '/ads', tab: 'diagnosis', label: 'Diagnosis', icon: 'target' },
        { to: '/ads', tab: 'rules', label: 'Rules', icon: 'settings' },
    ] },
    { id: 'creative', kind: 'module', label: 'Creative Strategist', to: '/creative', icon: 'sparkle', blurb: 'AI creative, from the ad figures', items: [
        // Picture cards of what sold and why (owner, 22 Dec 2026); hidden while CREATIVE_WINNERS is off. Insights stays the
        // page Creative opens on (`defaultTab`) until the old pages are retired.
        { to: '/creative', tab: 'winners', label: 'Winners', icon: 'star', switch: 'creativeWinners' },
        // The board of work, idea to live ad (owner, 22 Dec 2026); hidden while CREATIVE_TO_MAKE is off. No money, so it
        // belongs to the My creatives section: editors and designers open it without the rest of Creative.
        { to: '/creative', tab: 'board', label: 'To make', icon: 'workspace', switch: 'creativeToMake', section: 'creators' },
        { to: '/creative', tab: 'overview', label: 'Insights', icon: 'analytics', defaultTab: true },
        { to: '/creative', tab: 'week', label: 'This week', icon: 'tasks' },
        { to: '/creative', tab: 'concepts', label: 'Concepts', icon: 'star' },
        { to: '/creative', tab: 'video', label: 'Video hooks', icon: 'video' },
        { to: '/creative', tab: 'pack', label: 'AI pack', icon: 'sparkle' },
        { to: '/creative', tab: 'tags', label: 'Ad tags', icon: 'image', badge: 'newAds' },
        // Competitors' ads logged by hand beside our own tags (owner, 10 Dec 2026); hidden while CREATIVE_COMPETITOR_ADS is off.
        { to: '/creative', tab: 'competitor-ads', label: 'Competitor ads', icon: 'eye', switch: 'creativeCompetitorAds' },
        // Why people buy, from the stores' reviews (owner, 22 Dec 2026); hidden while CREATIVE_REVIEWS is off.
        { to: '/creative', tab: 'reviews', label: 'Customer words', icon: 'users', switch: 'creativeReviews' },
        // The Google ads' own lines (owner, 31 Dec 2026): hidden while CREATIVE_GOOGLE is off.
        { to: '/creative', tab: 'google', label: 'Google', icon: 'search', switch: 'creativeGoogle' },
        { to: '/creative', tab: 'products', label: 'Product context', icon: 'sheet' },
        // The media buyer's sheets, Phase 2 (owner, 9 Dec 2026): one row per new file to make.
        { to: '/creative', tab: 'vbriefs', label: 'Video briefs', icon: 'video', switch: 'creativeBriefs' },
        { to: '/creative', tab: 'sbriefs', label: 'Static briefs', icon: 'image', switch: 'creativeBriefs' },
        // Editors' and designers' own figures, no money (owner, 14 Dec 2026); a section of its own (`section`), so a
        // designer can be given only this page. Hidden while CREATIVE_CREATORS is off.
        { to: '/creative', tab: 'creators', label: 'My creatives', icon: 'users', switch: 'creativeCreators', section: 'creators' },
    ] },
    // Instagram (owner, 17 Dec 2026; docs/plans/instagram-calendar.md): every post goes Idea → Script → Shoot → Editing →
    // Verification → Post. The whole module, its entry included (`switch`), is hidden while INSTAGRAM_CALENDAR is off.
    { id: 'instagram', kind: 'module', label: 'Instagram', to: '/instagram', icon: 'calendar', blurb: 'Post calendar and the work behind it', switch: 'instagramCalendar', items: [
        // Owner, 29 Dec 2026 (docs/plans/instagram-work-page.md): Today becomes Work, at the same address.
        { to: '/instagram', tab: 'today', label: 'Today', icon: 'tasks', switch: 'instagramCalendar', retiredBy: 'instagramWorkPage' },
        { to: '/instagram', tab: 'today', label: 'Work', icon: 'tasks', switch: 'instagramWorkPage' },
        { to: '/instagram', tab: 'calendar', label: 'Calendar', icon: 'calendar', switch: 'instagramCalendar' },
        // Owner, 21 Dec 2026 (docs/plans/instagram-content-board.md): one Content board in place of the four below.
        { to: '/instagram', tab: 'content', label: 'Content', icon: 'workspace', switch: 'instagramContent' },
        { to: '/instagram', tab: 'ideas', label: 'Ideas', icon: 'star', switch: 'instagramCalendar', retiredBy: 'instagramContent' },
        { to: '/instagram', tab: 'scripting', label: 'Scripting', icon: 'edit', switch: 'instagramCalendar', retiredBy: 'instagramContent' },
        { to: '/instagram', tab: 'shoot', label: 'Shoot & edit', icon: 'video', switch: 'instagramCalendar', retiredBy: 'instagramContent' },
        { to: '/instagram', tab: 'verification', label: 'Verification', icon: 'checkCircle', switch: 'instagramCalendar', retiredBy: 'instagramContent' },
        // Owner, 22 Dec 2026 (docs/plans/instagram-content-planner-fixes.md, 3.4): what is filmed on which day, for the phone.
        { to: '/instagram', tab: 'shoot-days', label: 'Shoot days', icon: 'video', switch: 'instagramShootDays' },
        // Part 3 phase A (owner, 18 Dec 2026; docs/plans/instagram-sales-and-creator-finder.md): what Instagram sold.
        { to: '/instagram', tab: 'sales', label: 'Sales', icon: 'trend', switch: 'instagramSales' },
        // Part 2 (owner, 17 Dec 2026; docs/plans/instagram-creators.md): influencer research and barter gifting.
        { to: '/instagram', tab: 'creators', label: 'Creators', icon: 'users', switch: 'instagramCreatorWork' },
        { to: '/instagram', tab: 'collabs', label: 'Collaborations', icon: 'send', switch: 'instagramCreatorWork' },
        // Owner, 21 Dec 2026 (docs/plans/instagram-gift-orders.md): gift orders through Amazon MCF, TEST ONLY for now.
        { to: '/instagram', tab: 'gifts', label: 'Gift orders', icon: 'truck', switch: 'instagramGifts' },
    ], advanced: [
        { to: '/instagram', tab: 'lists', label: 'Lists', icon: 'settings', switch: 'instagramCalendar' },
    ] },
];

/** A page's default tab: the first of its tabs listed in the menu (shown when the address has no ?tab=). */
export function defaultTab(to) {
    const tabs = NAV.flatMap((e) => (e.kind === 'module' ? moduleItems(e) : [])).filter((i) => i.to === to && i.tab);
    return (tabs.find((i) => i.defaultTab) ?? tabs[0])?.tab ?? 'overview';
}

/** Where a menu item goes: its page, plus `?tab=` for a tab other than the page's first one. */
export const hrefOf = (item) => (item.tab && item.tab !== defaultTab(item.to) ? `${item.to}?tab=${item.tab}` : item.to);

/** Whether a menu item is the page (and tab) on screen. `tab` is the address's ?tab= value (none = the first tab). */
export function itemActive(item, pathname, tab, end = false) {
    if (!pathMatches(pathname, item.to, end))
        return false;
    return item.tab ? (tab || defaultTab(item.to)) === item.tab : true;
}

/**
 * Whether the sidebar shows a menu item: the role may use it (`perm`), no setting has switched it off (`switch` named
 * in `pagesOff`) and the page that replaces it is not on yet (`retiredBy` named in `pagesOff`). `can` is the frame's
 * permission check; `pagesOff` the names from /api/auth/me.
 */
export function navItemShown(item, can, pagesOff = []) {
    const allowed = !item.perm || can(item.perm);
    const switchedOn = !item.switch || !pagesOff.includes(item.switch);
    const stillNeeded = !item.retiredBy || pagesOff.includes(item.retiredBy);
    return allowed && switchedOn && stillNeeded;
}

/**
 * A module's pages as the sidebar lists them: `items`, `groups` and `advanced`, each only what navItemShown allows and,
 * with per-person sign-in (`sections`), only the pages of sections the person may open: a page with its own `section`
 * needs that one, every other page its module's. A group left with no page is not listed.
 */
export function moduleLists(entry, can, pagesOff, sections) {
    const shown = (list) => (list ?? []).filter((i) => navItemShown(i, can, pagesOff ?? []) && itemSectionOpen(entry.id, i, sections));
    const groups = (entry.groups ?? []).map((g) => ({ ...g, items: shown(g.items) })).filter((g) => g.items.length);
    // A group among the everyday pages keeps its place; left with one page it is that page, with none it is gone.
    const items = (entry.items ?? []).flatMap((i) => {
        if (!i.items) return shown([i]);
        const pages = shown(i.items);
        return pages.length > 1 ? [{ ...i, items: pages }] : pages;
    });
    return { items, groups, advanced: shown(entry.advanced) };
}
/** A list's pages with any group in it opened up into its own pages. */
export const pagesOf = (list) => (list ?? []).flatMap((i) => i.items ?? [i]);
function itemSectionOpen(moduleId, item, sections) {
    const section = item.section ?? SECTION_OF[moduleId];
    return !Array.isArray(sections) || !section || sections.includes(section);
}

/** The menu's name for a page's tab, so a page can say where you are now that it has no tab strip of its own. */
export function tabLabel(to, tab) {
    const want = tab || defaultTab(to);
    for (const e of NAV)
        for (const i of e.kind === 'module' ? moduleItems(e) : [])
            if (i.to === to && i.tab === want)
                return i.label;
    return '';
}

/** A module's pages, everyday ones first, then its named groups, then its Advanced group. */
export function moduleItems(e) {
    return e.kind === 'module' ? [...pagesOf(e.items), ...(e.groups ?? []).flatMap((g) => g.items), ...(e.advanced ?? [])] : [e];
}

/** Settings is a gear at the bottom of the sidebar and opens its own set of pages. */
export const SETTINGS = {
    id: 'settings', label: 'Settings', to: '/settings/integrations', icon: 'settings', root: '/settings',
    items: [
        { to: '/settings/integrations', label: 'Integrations', icon: 'plug' },
        { to: '/settings/brands', label: 'Brands', icon: 'store' },
        // `module`: the page reads that module's addresses (here /api/data, SEO & Blog), so people who sign in with
        // their own account see it when they may open that module. Every other Settings page is for owners and admins there.
        { to: '/settings/data', label: 'Data management', icon: 'sheet', module: 'seo' },
        // `hosted`: shown only in the online workspace, where people sign in. Not on your own computer or in the demo.
        { to: '/settings/team', label: 'Team', icon: 'users', perm: 'users:manage', hosted: true },
        { to: '/settings/audit', label: 'Audit log', icon: 'audit', perm: 'audit:view' },
    ],
};

/** Every page that has a menu entry (top-level links, module pages and Settings pages). */
export const NAV_ITEMS = [
    ...NAV.flatMap(moduleItems),
    ...SETTINGS.items,
];

/** Pages where the date-range control means something (they read figures for a period). */
export const RANGE_PATHS = ['/analytics', '/articles/'];

/** Pages that do not search articles and topics, so the global search box is not shown there. */
export const NO_SEARCH_PATHS = ['/settings', '/shipping', '/cro', '/ads', '/creative', '/instagram'];

export const pathMatches = (pathname, to, end = false) => (end ? pathname === to : pathname === to || pathname.startsWith(`${to}/`));
/** Which business module a page belongs to: 'home', 'seo', 'shipping', 'cro', 'ads', 'creative', 'instagram', 'settings', or null for an unknown page. */
export function moduleOf(pathname) {
    if (pathMatches(pathname, SETTINGS.root))
        return 'settings';
    for (const e of NAV) {
        if (e.kind === 'module' ? moduleItems(e).some((i) => pathMatches(pathname, i.to)) : pathMatches(pathname, e.to, e.end))
            return e.id;
    }
    return null;
}
/**
 * Whether a person may open a module. `sections` is the list of sections they may open (view or full) in the online
 * workspace (/api/auth/me `access.sections`); without one (your own computer, the demo) everything is open. Each
 * module is its own section, Home included (owner, 11 Dec 2026); Settings is not one (see settingsItems). The server is the lock (backend seo/section_access.py); this only shapes the menu.
 */
const SECTION_OF = { home: 'home', seo: 'seo', shipping: 'shipping', cro: 'cro', ads: 'ads', creative: 'creative', instagram: 'instagram' };
// Sections that open one page of a module, not the whole of it: My creatives in Creative (owner, 14 Dec 2026). The
// server also gives "creators" to everyone with Creative (backend section_access.ALSO_OPENED_BY).
const PAGE_SECTIONS = { creators: 'creative' };
export const SECTION_MODULES = Object.keys(SECTION_OF);
export function moduleAllowed(moduleId, sections) {
    return !Array.isArray(sections) || !SECTION_OF[moduleId] || sections.includes(SECTION_OF[moduleId])
        || Object.entries(PAGE_SECTIONS).some(([section, module]) => module === moduleId && sections.includes(section));
}
/** The tab a module page opens on for this person: the page's first tab when they may open it (or nobody signs in),
 * else the first tab whose section they may open. */
export function firstOpenTab(to, sections, pagesOff = []) {
    const entry = NAV.find((e) => e.kind === 'module' && moduleItems(e).some((i) => i.to === to));
    const open = entry ? moduleItems(entry).filter((i) => i.to === to && i.tab && !pagesOff.includes(i.switch) && itemSectionOpen(entry.id, i, sections)) : [];
    return !open.length || open.some((i) => i.tab === defaultTab(to)) ? defaultTab(to) : open[0].tab;
}
/** Whether a person may change things in a module: its level is "full", or there are no levels (own computer, demo). */
export function moduleChangeable(moduleId, levels) {
    return !levels || !SECTION_OF[moduleId] || levels[SECTION_OF[moduleId]] === 'full';
}
/**
 * The Settings pages a person sees, in menu order; the Settings link opens the first. `signIn`: the online workspace,
 * where people sign in (Team exists only there). `access`: their access from /api/auth/me, or null (your own
 * computer, local sign-in, the demo). With it, Settings pages are for owners and admins, as the server rules
 * (backend seo/section_access.py); a page with a `module` follows that module instead. Before this, everyone saw
 * every Settings page and the server refused them (owner, 11 Dec 2026).
 */
export function settingsItems(can, { signIn, access }) {
    return SETTINGS.items.filter((i) => navItemShown(i, can) && (!i.hosted || signIn) && settingsItemOpen(i, access));
}
const SETTINGS_ROLES = ['owner', 'admin'];
function settingsItemOpen(item, access) {
    if (!access || SETTINGS_ROLES.includes(access.role))
        return true;   // owners and admins open everything, as on the server
    return Boolean(item.module) && moduleAllowed(item.module, access.sections);
}
/**
 * Whether the page at `pathname` opens, or the frame shows its "not given" note instead. A module page opens when its
 * section is the person's. With per-person sign-in (`access`) a Settings page opens only when it is one of
 * `settingsPages` (settingsItems), because the server refuses the others' addresses; without it, Settings pages keep
 * their own permission checks.
 */
export function pageAllowed(pathname, { access, settingsPages }) {
    const settingsPage = SETTINGS.items.find((i) => pathMatches(pathname, i.to));   // none: a mistyped address, "not found"
    if (access && settingsPage)
        return settingsPages.includes(settingsPage);
    return moduleAllowed(moduleOf(pathname), access?.sections);
}
/** Where a person lands when they may not open Home: the first module of the menu they may open, or null. */
export function firstAllowedPath(sections) {
    const entry = NAV.find((e) => e.id !== 'home' && moduleAllowed(e.id, sections));
    return entry ? entry.to : null;
}
export const usesRange = (pathname) => RANGE_PATHS.some((p) => (p.endsWith('/') ? pathname.startsWith(p) : pathMatches(pathname, p)));
export const showsSearch = (pathname) => !NO_SEARCH_PATHS.some((p) => pathMatches(pathname, p));

/** Where Back goes when this tab has no earlier page (it was opened directly). */
export function parentOf(pathname) {
    if (pathname.startsWith('/articles/'))
        return '/articles';
    return '/';
}
