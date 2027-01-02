// Run with: node --test tests/   (from the frontend folder; no packages needed)
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { REDIRECTS } from '../redirects.mjs';
import {
  NAV, NAV_ITEMS, SECTION_MODULES, SETTINGS, defaultTab, firstAllowedPath, hrefOf, itemActive, moduleAllowed, moduleChangeable,
  firstOpenTab, moduleLists, moduleOf, navItemShown, pageAllowed, pagesOf, parentOf, pathMatches, settingsItems, showsSearch, tabLabel, usesRange,
} from '../src/lib/routes.mjs';

const APP = join(dirname(fileURLToPath(import.meta.url)), '..', 'src', 'app');
const pageExists = (path) => existsSync(join(APP, path.replace(/^\//, '').replace(/:id/g, '[id]').replace(/:brand/g, '[brand]'), 'page.jsx'));
const bare = (dest) => dest.split('?')[0];

test('the menu has exactly the agreed modules and pages, in order, with rarely used ones under Advanced', () => {
    const labels = (list) => (list ?? []).map((i) => i.label);
    assert.deepEqual(NAV.map((e) => [e.label, e.kind === 'module' ? labels(e.items) : null, e.kind === 'module' ? labels(e.advanced) : null]), [
        ['Home', null, null],
        ['SEO & Blog', ['Overview', 'Blog pipeline', 'Content calendar', 'Publishing', 'Articles', 'Article scorecard'], ['Topics', 'Keywords', 'Search Console', 'GA4 traffic', 'Automation', 'Learning']],
        ['Shipping', ['Overview', 'In production', 'Shipments', 'Send to Amazon', 'Hand checks'], ['Analytics']],
        ['Conversion (CRO)', ['Overview', 'Action plan', 'Site health'], ['Alarms', 'Change log']],
        ['Ads', ['Today', 'Checks', 'Overview', 'Campaigns', 'Creatives', 'ABO → CBO', 'Audiences'], ['Diagnosis', 'Rules']],
        ['Creative Strategist', ['Winners', 'To make', 'Insights', 'This week', 'Concepts', 'Video hooks', 'AI pack', 'Ad tags', 'Competitor ads', 'Customer words', 'Google', 'Product context', 'Video briefs', 'Static briefs', 'My creatives'], []],
        ['Instagram', ['Today', 'Work', 'Calendar', 'Content', 'Ideas', 'Scripting', 'Shoot & edit', 'Verification', 'Shoot days', 'Sales', 'Creators', 'Collaborations', 'Gift orders'], ['Lists']],
    ]);
    assert.deepEqual(SETTINGS.items.map((i) => i.label), ['Integrations', 'Brands', 'Data management', 'Team', 'Audit log']);
    // CRO's other pages sit in three folded groups (owner, 16 Dec 2026: "compact, keep every tool"); no other module has groups.
    assert.deepEqual(NAV.find((e) => e.id === 'cro').groups.map((g) => [g.label, labels(g.items)]), [
        ['Where they drop', ['Drop points', 'Visitor journey', 'Page attention', 'Page clicks', 'Landing pages', 'Cart & checkout']],
        ['Sales & products', ['Conversion', 'Sales', 'Products', 'Customer interest']],
        ['Ideas', ['Homepage ideas', 'Competitors']],
    ]);
    assert.deepEqual(NAV.filter((e) => e.groups).map((e) => e.id), ['cro']);
});

test('the sidebar draws the groups, each folded unless its page is open (owner, 16 Dec 2026)', async () => {
    const { readFileSync } = await import('node:fs');
    const shell = readFileSync(new URL('../src/components/Shell.jsx', import.meta.url), 'utf8');
    assert.match(shell, /const \{ items, groups, advanced \} = moduleLists\(entry, can, pagesOff, sections\);/);
    assert.match(shell, /\{groups\.map\(\(g\) => \(<NavGroup key=\{g\.id\} label=\{g\.label\} icon=\{g\.icon\} list=\{g\.items\} item=\{item\} active=\{shownHere\(g\.items\)\}/);
    // a group among the everyday pages is drawn in its place (the CRO Action plan, 16 Dec 2026)
    assert.match(shell, /\{items\.map\(\(i\) => \(i\.items \? \(<NavGroup key=\{i\.id\} label=\{i\.label\} icon=\{i\.icon\} list=\{i\.items\} item=\{item\} active=\{shownHere\(i\.items\)\}/);
    assert.match(shell, /const count = \[\.\.\.pagesOf\(items\), /);
    // a named group folds again when another page opens; Advanced only opens by itself
    assert.match(shell, /useEffect\(\(\) => \{ if \(active \|\| !advanced\) setOpen\(active\); \}, \[active, advanced\]\);/);
    assert.match(shell, /list=\{advanced\} item=\{item\} active=\{shownHere\(advanced\)\}[^>]*advanced\/>/);
    const css = readFileSync(new URL('../src/app/globals.css', import.meta.url), 'utf8');
    assert.match(css, /\.nav-module \.nav-fold \.nav-adv-toggle \{ font-size: 13px;/);
});

test('a page in a CRO group keeps its address, its name and its place in every list', async () => {
    const { TABS } = await import('../src/lib/cro.js');
    const cro = NAV.find((e) => e.id === 'cro');
    const grouped = cro.groups.flatMap((g) => g.items);
    // every CRO tab the page knows is in the sidebar once, on top, in a group or under Advanced
    const listed = [...pagesOf(cro.items), ...grouped, ...cro.advanced].map((i) => i.tab);
    assert.deepEqual([...listed].sort(), TABS.map((t) => t.key).sort());
    assert.equal(new Set(listed).size, listed.length);
    assert.equal(defaultTab('/cro'), 'overview');   // the Overview stays the page's default
    assert.equal(hrefOf(grouped.find((i) => i.tab === 'clicks')), '/cro?tab=clicks');
    assert.equal(tabLabel('/cro', 'checkout'), 'Cart & checkout');
    assert.equal(moduleOf('/cro'), 'cro');
    assert.ok(NAV_ITEMS.some((i) => i.tab === 'competitors'));
    // a group left with no page is not listed; the others keep their pages
    const lists = moduleLists({ ...cro, groups: [{ id: 'x', label: 'X', items: [{ to: '/cro', tab: 'competitors', switch: 'croCompetitors' }] }] },
        () => true, ['croCompetitors']);
    assert.deepEqual(lists.groups, []);
    assert.deepEqual(moduleLists(cro, () => true, ['croCompetitors']).groups.map((g) => g.items.length), [6, 4, 1]);
});

test('a folded group keeps only the pages of sections the person may open, and is dropped when none is left', () => {
    const entry = { id: 'creative', items: [], groups: [{ id: 'g', label: 'G', items: [{ to: '/creative', tab: 'creators', section: 'creators' }] }] };
    assert.equal(moduleLists(entry, () => true, [], ['creators']).groups.length, 1);
    assert.deepEqual(moduleLists(entry, () => true, [], ['home']).groups, []);
});

test('Team is for administrators and only where people sign in (the online workspace)', () => {
    const team = SETTINGS.items.find((i) => i.label === 'Team');
    assert.equal(team.to, '/settings/team');
    assert.equal(team.perm, 'users:manage');
    assert.equal(team.hosted, true);
    assert.deepEqual(SETTINGS.items.filter((i) => i.hosted).map((i) => i.label), ['Team']);
});

test('with Supabase sign-in, Settings is for owners and admins; Data management follows SEO & Blog', () => {
    const anything = () => true;   // permissions that allow every page, so only the sign-in rule can hide one
    const pages = (access, can = anything, signIn = true) => settingsItems(can, { signIn, access }).map((i) => i.label);
    const all = ['Integrations', 'Brands', 'Data management', 'Team', 'Audit log'];
    assert.deepEqual(pages({ role: 'owner', sections: [] }), all);
    assert.deepEqual(pages({ role: 'admin', sections: ['home'] }), all);
    assert.deepEqual(pages({ role: 'viewer', sections: ['shipping'] }), []);           // the Shipping team: no Settings link
    assert.deepEqual(pages({ role: 'viewer', sections: ['ads', 'shipping'] }), []);    // the Meta ads team
    assert.deepEqual(pages({ role: 'viewer', sections: ['seo'] }), ['Data management']);
    assert.deepEqual(pages({ role: 'manager', sections: ['seo', 'ads'] }), ['Data management']);   // not an admin either
    // The Settings link opens the first page the person sees.
    assert.equal(settingsItems(anything, { signIn: true, access: { role: 'viewer', sections: ['seo'] } })[0].to, '/settings/data');
});

test('with Supabase sign-in a typed Settings address opens only when the menu offers that page', () => {
    const opens = (path, access) => pageAllowed(path, { access, settingsPages: settingsItems(() => true, { signIn: true, access }) });
    const shippingTeam = { role: 'viewer', sections: ['shipping'] };
    const seoTeam = { role: 'viewer', sections: ['seo'] };
    assert.equal(opens('/settings/integrations', shippingTeam), false);
    assert.equal(opens('/settings/brands', shippingTeam), false);   // its data is open to all, the page is still not theirs
    assert.equal(opens('/settings/audit', seoTeam), false);
    assert.equal(opens('/settings/data', seoTeam), true);
    assert.equal(opens('/settings/data', shippingTeam), false);
    assert.equal(opens('/settings/team', { role: 'admin', sections: [] }), true);
    assert.equal(opens('/shipping', shippingTeam), true);
    assert.equal(opens('/ads', shippingTeam), false);
    // A mistyped Settings address is left to the "page not found" page, for owners and everyone else alike.
    assert.equal(opens('/settings/xyz', { role: 'owner', sections: [] }), true);
    assert.equal(opens('/settings/xyz', shippingTeam), true);
});

test('without Supabase sign-in every page opens and Settings pages keep their own permission checks', () => {
    for (const path of ['/settings/audit', '/settings/team', '/ads', '/'])
        assert.equal(pageAllowed(path, { access: null, settingsPages: [] }), true, path);
});

test('without Supabase sign-in (own computer, local sign-in, demo) the role and the place decide, as before', () => {
    const pages = (can, signIn) => settingsItems(can, { signIn, access: null }).map((i) => i.label);
    assert.deepEqual(pages(() => true, true), ['Integrations', 'Brands', 'Data management', 'Team', 'Audit log']);
    assert.deepEqual(pages(() => true, false), ['Integrations', 'Brands', 'Data management', 'Audit log']);   // no Team
    assert.deepEqual(pages((p) => p === 'view', true), ['Integrations', 'Brands', 'Data management']);
});

test('a person only gets the modules of the sections they may open; Home is one of them, Settings is not', () => {
    const open = (sections) => ['home', 'seo', 'shipping', 'cro', 'settings', null].filter((m) => moduleAllowed(m, sections));
    assert.deepEqual(open(undefined), ['home', 'seo', 'shipping', 'cro', 'settings', null]);   // your own computer, the demo
    assert.deepEqual(open(null), ['home', 'seo', 'shipping', 'cro', 'settings', null]);
    assert.deepEqual(open(['home', 'shipping']), ['home', 'shipping', 'settings', null]);
    assert.deepEqual(open([]), ['settings', null]);
    assert.deepEqual(open(['shipping']), ['shipping', 'settings', null]);   // the Shipping team: no Home
    assert.ok(moduleAllowed('creative', ['creative']) && !moduleAllowed('creative', ['ads']));   // Creative is its own section
    assert.ok(!moduleAllowed('ads', ['home', 'cro']));
    // Every module is a section, and so is Home (owner, 11 Dec 2026).
    assert.deepEqual(SECTION_MODULES, ['home', ...NAV.filter((e) => e.kind === 'module').map((e) => e.id)]);
});

test('only a "full" level lets a person change things in a module; no levels means your own computer', () => {
    const adsTeam = { ads: 'full', shipping: 'view', home: 'hidden' };
    assert.ok(moduleChangeable('ads', adsTeam));
    assert.ok(!moduleChangeable('shipping', adsTeam));
    assert.ok(!moduleChangeable('cro', adsTeam));       // left out = hidden
    assert.ok(!moduleChangeable('creative', adsTeam));  // Creative does not follow Ads any more
    assert.ok(moduleChangeable('ads', undefined) && moduleChangeable('ads', null));
    assert.ok(moduleChangeable('settings', adsTeam));   // not a section: its own permissions decide
});

test('a person without Home lands on the first module of the menu they may open', () => {
    assert.equal(firstAllowedPath(['shipping']), NAV.find((e) => e.id === 'shipping').to);
    assert.equal(firstAllowedPath(['shipping', 'ads']), NAV.find((e) => e.id === 'shipping').to);   // menu order
    assert.equal(firstAllowedPath(['ads', 'creative']), NAV.find((e) => e.id === 'ads').to);
    assert.equal(firstAllowedPath(['home']), null);   // only Home: nowhere else to go
    assert.equal(firstAllowedPath([]), null);
});

const adsMenu = (pagesOff) => {
    const { items, advanced } = moduleLists(NAV.find((e) => e.id === 'ads'), () => true, pagesOff);
    return [items.map((i) => i.label), advanced.map((i) => i.label)];
};

test('Today leads the Ads menu and Diagnosis sits under Advanced, whatever the switches (owner, 11 Dec 2026)', () => {
    const menu = [['Today', 'Checks', 'Overview', 'Campaigns', 'Creatives', 'ABO → CBO', 'Audiences'], ['Diagnosis', 'Rules']];
    assert.deepEqual(adsMenu([]), menu);
    assert.deepEqual(adsMenu(undefined), menu, 'before the frame has loaded');
    assert.deepEqual(adsMenu(['adsToday', 'adsBuyerPlan', 'adsBeforeToday']), menu, 'the retired switches change nothing');
});

test('the pages Today replaced are gone from the Ads menu', () => {
    const tabs = NAV_ITEMS.filter((i) => i.to === '/ads').map((i) => i.tab);
    for (const gone of ['actions', 'tests', 'search', 'funnel', 'start', 'fix', 'retests', 'launch', 'copytests', 'audtests', 'losing'])
        assert.ok(!tabs.includes(gone), gone);
});

test('Overview stays the Ads page\'s default tab, so /ads opens as before and Today has its own address', () => {
    assert.equal(defaultTab('/ads'), 'overview');
    assert.equal(hrefOf(NAV.find((e) => e.id === 'ads').items.find((i) => i.tab === 'today')), '/ads?tab=today');
});

const croMenu = (pagesOff) => {
    const lists = moduleLists(NAV.find((e) => e.id === 'cro'), () => true, pagesOff);
    return [...pagesOf(lists.items), ...lists.groups.flatMap((g) => g.items)].map((i) => i.label);
};

test('the Action plan is a dropdown right under the Overview with Team tasks and Experiments in it (owner, 16-17 Dec 2026)', () => {
    const cro = NAV.find((e) => e.id === 'cro');
    const on = moduleLists(cro, () => true, []).items;
    assert.deepEqual(on.map((i) => i.label), ['Overview', 'Action plan', 'Site health']);
    assert.deepEqual(on[1].items.map((i) => [i.label, i.tab]), [['Action plan', 'recommendations'], ['Team tasks', 'tasks'], ['Experiments', 'experiments']]);
    // with CRO_TEAM_TASKS off the dropdown keeps the Action plan and Experiments
    const off = moduleLists(cro, () => true, ['croTeamTasks']).items;
    assert.deepEqual(off.map((i) => i.label), ['Overview', 'Action plan', 'Site health']);
    assert.deepEqual(off[1].items.map((i) => i.tab), ['recommendations', 'experiments']);
    // a dropdown left with one page is just that page, in the same place
    const one = moduleLists({ ...cro, items: [cro.items[0], { ...cro.items[1], items: cro.items[1].items.slice(0, 2) }, cro.items[2]] }, () => true, ['croTeamTasks']).items;
    assert.deepEqual(one.map((i) => [i.label, i.tab ?? null, !!i.items]), [
        ['Overview', 'overview', false], ['Action plan', 'recommendations', false], ['Site health', 'site', false]]);
    // a group among the pages with none of its pages allowed is gone
    const none = moduleLists({ ...cro, items: [{ id: 'x', label: 'X', items: [{ to: '/cro', tab: 'tasks', switch: 'croTeamTasks' }] }] }, () => true, ['croTeamTasks']);
    assert.deepEqual(none.items, []);
    // its pages keep their names and addresses
    assert.equal(tabLabel('/cro', 'tasks'), 'Team tasks');
    assert.equal(hrefOf(on[1].items[1]), '/cro?tab=tasks');
});

test('Team tasks shows under the Action plan only while CRO_TEAM_TASKS is on', () => {
    // Managers, 10 Dec 2026: the server lists croTeamTasks in pagesOff while the switch is off.
    assert.equal(croMenu(['croTeamTasks']).includes('Team tasks'), false);
    const on = croMenu([]);
    assert.equal(on[on.indexOf('Action plan') + 1], 'Team tasks');
});

test('Competitors and Competitor ads show only while their own switches are on', () => {
    // Owner, 10 Dec 2026: the server lists croCompetitors / creativeCompetitorAds in pagesOff while each switch is off.
    assert.equal(croMenu(['croCompetitors']).includes('Competitors'), false);
    assert.equal(croMenu(['creativeCompetitorAds']).includes('Competitors'), true, 'the other switch leaves CRO alone');
    const creativeMenu = (off) => moduleLists(NAV.find((e) => e.id === 'creative'), () => true, off).items.map((i) => i.label);
    assert.equal(creativeMenu(['creativeCompetitorAds']).includes('Competitor ads'), false);
    assert.equal(creativeMenu(['croCompetitors']).includes('Competitor ads'), true);
});

test('Video and Static briefs show only while CREATIVE_VERSION_BRIEFS is on', () => {
    // Owner, 14 Dec 2026: the server lists creativeBriefs in pagesOff while the switch is off; one name hides both.
    const creativeMenu = (off) => moduleLists(NAV.find((e) => e.id === 'creative'), () => true, off).items.map((i) => i.label);
    const off = creativeMenu(['creativeBriefs']);
    assert.equal(off.includes('Video briefs') || off.includes('Static briefs'), false);
    const on = creativeMenu([]);
    assert.ok(on.includes('Video briefs') && on.includes('Static briefs'));
    assert.ok(creativeMenu(['creativeCompetitorAds']).includes('Video briefs'), 'the other Creative switch leaves briefs alone');
});

test('Winners shows only while CREATIVE_WINNERS is on, and Creative still opens on Insights', () => {
    // Owner, 22 Dec 2026: the server lists creativeWinners in pagesOff while the switch is off.
    const creativeMenu = (off) => moduleLists(NAV.find((e) => e.id === 'creative'), () => true, off).items.map((i) => i.label);
    assert.equal(creativeMenu(['creativeWinners']).includes('Winners'), false);
    assert.equal(creativeMenu([])[0], 'Winners');
    assert.equal(hrefOf({ to: '/creative', tab: 'overview' }), '/creative');
    assert.equal(hrefOf({ to: '/creative', tab: 'winners' }), '/creative?tab=winners');
});

test('Google shows only while CREATIVE_GOOGLE is on, and not to people with only My creatives', () => {
    // Owner, 31 Dec 2026: the server lists creativeGoogle in pagesOff while the switch is off. It shows costs.
    const menu = (off, sections) => moduleLists(NAV.find((e) => e.id === 'creative'), () => true, off, sections).items.map((i) => i.label);
    assert.equal(menu(['creativeGoogle']).includes('Google'), false);
    assert.ok(menu([]).includes('Google'));
    assert.equal(menu([], ['creators']).includes('Google'), false);
    assert.equal(hrefOf({ to: '/creative', tab: 'google' }), '/creative?tab=google');
});

test('To make shows only while CREATIVE_TO_MAKE is on, also to people with only My creatives', () => {
    // Owner, 22 Dec 2026: the board shows no money, so editors and designers open it. They still open on My creatives
    // while the board is off, and on the board once it is on.
    const menu = (off, sections) => moduleLists(NAV.find((e) => e.id === 'creative'), () => true, off, sections).items.map((i) => i.label);
    assert.equal(menu(['creativeToMake']).includes('To make'), false);
    assert.deepEqual(menu([], ['creators']), ['To make', 'My creatives']);
    assert.deepEqual(menu(['creativeToMake'], ['creators']), ['My creatives']);
    assert.equal(firstOpenTab('/creative', ['creators'], ['creativeToMake']), 'creators');
    assert.equal(firstOpenTab('/creative', ['creators'], []), 'board');
    assert.equal(firstOpenTab('/creative', ['creative', 'creators'], []), 'overview');
});

test('My creatives shows only while CREATIVE_CREATORS is on', () => {
    // Owner, 14 Dec 2026: the server lists creativeCreators in pagesOff while the switch is off.
    const creativeMenu = (off) => moduleLists(NAV.find((e) => e.id === 'creative'), () => true, off).items.map((i) => i.label);
    assert.equal(creativeMenu(['creativeCreators']).includes('My creatives'), false);
    assert.ok(creativeMenu([]).includes('My creatives'));
});

test('Instagram, its entry and every page, shows only while INSTAGRAM_CALENDAR is on (owner, 17 Dec 2026)', () => {
    const instagram = NAV.find((e) => e.id === 'instagram');
    const all = (off) => { const l = moduleLists(instagram, () => true, off); return [...l.items, ...l.advanced]; };
    // With INSTAGRAM_CALENDAR off the server lists every Instagram switch as off (the others need the calendar).
    const off = ['instagramCalendar', 'instagramCreatorWork', 'instagramSales', 'instagramContent', 'instagramShootDays', 'instagramGifts', 'instagramWorkPage'];
    assert.equal(navItemShown(instagram, () => true, off), false);
    assert.deepEqual(all(off), []);
    assert.ok(navItemShown(instagram, () => true, []));
    assert.equal(all(['instagramContent', 'instagramShootDays']).length, 11, 'Content off: the four work pages');
    assert.equal(all([]).length, 9, 'Content on: one board in place of the four work pages, and Shoot days');
    assert.equal(defaultTab('/instagram'), 'today');
});

test('Creators and Collaborations show only while INSTAGRAM_CREATOR_WORK is on (owner, 17 Dec 2026)', () => {
    const instagram = NAV.find((e) => e.id === 'instagram');
    const labels = (off) => moduleLists(instagram, () => true, off).items.map((i) => i.label);
    // The server lists Gift orders as off too while creator work is off (it needs the rounds).
    const off = labels(['instagramCreatorWork', 'instagramContent', 'instagramGifts', 'instagramWorkPage']);
    assert.equal(off.includes('Creators') || off.includes('Collaborations') || off.includes('Gift orders'), false);
    assert.ok(off.includes('Today') && off.includes('Verification'), 'the calendar pages stay');
    const on = labels(['instagramGifts']);
    assert.deepEqual(on.slice(-2), ['Creators', 'Collaborations']);
});

test('Gift orders show only while INSTAGRAM_GIFT_ORDERS is on, after Collaborations (owner, 21 Dec 2026)', () => {
    const instagram = NAV.find((e) => e.id === 'instagram');
    const labels = (off) => moduleLists(instagram, () => true, off).items.map((i) => i.label);
    assert.equal(labels(['instagramGifts']).includes('Gift orders'), false);
    assert.deepEqual(labels([]).slice(-2), ['Collaborations', 'Gift orders']);
});

test('Instagram > Sales shows only while INSTAGRAM_SALES is on (owner, 18 Dec 2026)', () => {
    const instagram = NAV.find((e) => e.id === 'instagram');
    const labels = (off) => moduleLists(instagram, () => true, off).items.map((i) => i.label);
    assert.equal(labels(['instagramSales']).includes('Sales'), false);
    assert.ok(labels(['instagramSales', 'instagramContent']).includes('Verification'), 'the calendar pages stay');
    const on = labels(['instagramContent', 'instagramShootDays']);
    assert.equal(on[on.indexOf('Verification') + 1], 'Sales', 'Sales follows the calendar work, before the creators');
    const board = labels(['instagramShootDays']);
    assert.equal(board[board.indexOf('Content') + 1], 'Sales', 'with Content on, Sales follows Content');
});

test('Shoot days shows right after Content, only while INSTAGRAM_CONTENT_ENGINE is on (owner, 22 Dec 2026)', () => {
    const instagram = NAV.find((e) => e.id === 'instagram');
    const labels = (off) => moduleLists(instagram, () => true, off).items.map((i) => i.label);
    assert.equal(labels(['instagramShootDays']).includes('Shoot days'), false);
    const on = labels([]);
    assert.equal(on[on.indexOf('Content') + 1], 'Shoot days');
});

test('Content replaces Ideas, Scripting, Shoot & edit and Verification only while INSTAGRAM_CONTENT_PAGE is on (owner, 21 Dec 2026)', () => {
    const instagram = NAV.find((e) => e.id === 'instagram');
    const labels = (off) => moduleLists(instagram, () => true, off).items.map((i) => i.label);
    const WORK = ['Ideas', 'Scripting', 'Shoot & edit', 'Verification'];
    const pipeline = (off) => labels(off).filter((l) => l === 'Content' || WORK.includes(l));
    assert.deepEqual(pipeline([]), ['Content']);
    assert.deepEqual(pipeline(['instagramContent']), WORK);
    // An item waiting to be retired still answers to its own switch and the role check.
    const ideas = instagram.items.find((i) => i.label === 'Ideas');
    assert.ok(navItemShown(ideas, () => true, ['instagramContent']));
    assert.equal(navItemShown(ideas, () => true, ['instagramContent', 'instagramCalendar']), false);
    assert.equal(navItemShown({ ...ideas, perm: 'x' }, () => false, ['instagramContent']), false);
    assert.equal(navItemShown(ideas, () => true, []), false);
});

test('Instagram is its own section: View only reads, only Full changes', () => {
    assert.ok(moduleAllowed('instagram', ['instagram']) && !moduleAllowed('instagram', ['creative']));
    assert.ok(moduleChangeable('instagram', { instagram: 'full' }));
    assert.ok(!moduleChangeable('instagram', { instagram: 'view' }));
    assert.equal(showsSearch('/instagram'), false);
});

test('a designer given only My creatives sees Creative with that one page, opening on it', () => {
    // Owner, 14 Dec 2026: the rest of Creative shows money, so "creators" opens one page, not the module.
    const creative = NAV.find((e) => e.id === 'creative');
    const boardOff = ['creativeToMake'];
    const menu = (sections) => moduleLists(creative, () => true, boardOff, sections).items.map((i) => i.label);
    assert.ok(moduleAllowed('creative', ['creators']) && !moduleAllowed('ads', ['creators']));
    assert.deepEqual(menu(['creators']), ['My creatives']);
    assert.equal(firstOpenTab('/creative', ['creators'], boardOff), 'creators');
    assert.ok(pageAllowed('/creative', { access: { sections: ['creators'] }, settingsPages: [] }));
    // The server gives "creators" to everyone with Creative, so they see every page and open on Insights.
    assert.equal(menu(['creative', 'creators']).length, creative.items.length - 1);
    assert.equal(firstOpenTab('/creative', ['creative', 'creators']), 'overview');
    // Creative without "creators" (a session saved before it existed): every page but My creatives.
    assert.ok(!menu(['creative']).includes('My creatives') && menu(['creative']).includes('Insights'));
    // Nobody signs in (this computer, the demo): everything, opening on the first tab.
    assert.equal(menu(undefined).length, creative.items.length - 1);
    assert.equal(firstOpenTab('/creative', undefined), 'overview');
    assert.equal(firstOpenTab('/shipping', ['creators']), defaultTab('/shipping'));
});

test('Automation lives inside SEO & Blog (Advanced), and Shipping and CRO open their own page', () => {
    assert.ok(!NAV.some((e) => e.label === 'Automation'));
    assert.equal(NAV.find((e) => e.id === 'seo').advanced.find((i) => i.label === 'Automation').to, '/automation');
    assert.equal(NAV.find((e) => e.id === 'shipping').to, '/shipping');
    assert.equal(NAV.find((e) => e.id === 'cro').to, '/cro');
});

test('a tab in the menu links to that tab and is highlighted only while it is open', () => {
    const ship = NAV.find((e) => e.id === 'shipping');
    const overview = ship.items[0];
    const checks = ship.items.find((i) => i.tab === 'checks');
    assert.equal(hrefOf(overview), '/shipping');
    assert.equal(hrefOf(checks), '/shipping?tab=checks');
    assert.ok(itemActive(overview, '/shipping', '') && !itemActive(checks, '/shipping', ''));
    assert.ok(itemActive(checks, '/shipping', 'checks') && !itemActive(overview, '/shipping', 'checks'));
    assert.ok(itemActive(NAV.find((e) => e.id === 'seo').items.find((i) => i.to === '/articles'), '/articles/4', ''));
});

test('the Article scorecard sits under Articles while Search Console stays the analytics page default (owner, 10 Dec 2026)', () => {
    const scorecard = NAV.find((e) => e.id === 'seo').items.find((i) => i.label === 'Article scorecard');
    assert.equal(hrefOf(scorecard), '/analytics?tab=articles');
    assert.equal(defaultTab('/analytics'), 'gsc');
    assert.ok(itemActive(scorecard, '/analytics', 'articles') && !itemActive(scorecard, '/analytics', ''));
    assert.equal(tabLabel('/analytics', ''), 'Search Console');
    assert.equal(tabLabel('/analytics', 'articles'), 'Article scorecard');
});

test('a page with tabs opens on its first listed tab, and the menu names the tab on screen (no tab strips on pages)', () => {
    const seo = NAV.find((e) => e.id === 'seo');
    const topics = seo.advanced.find((i) => i.tab === 'topics');
    const keywords = seo.advanced.find((i) => i.tab === 'keywords');
    assert.equal(hrefOf(topics), '/topics');
    assert.equal(hrefOf(keywords), '/topics?tab=keywords');
    assert.ok(itemActive(topics, '/topics', '') && !itemActive(keywords, '/topics', ''));
    assert.equal(hrefOf(seo.advanced.find((i) => i.tab === 'gsc')), '/analytics');
    assert.equal(tabLabel('/cro', 'landing'), 'Landing pages');
    assert.equal(tabLabel('/cro', ''), 'Overview');
    assert.equal(tabLabel('/analytics', 'ga4'), 'GA4 traffic');
    for (const e of NAV.filter((x) => x.kind === 'module'))
        assert.ok(e.blurb, `${e.label} has a one-line description for the sidebar`);
});

test('each page belongs to one module, so the sidebar can expand and highlight the right parent', () => {
    for (const p of ['/blog', '/pipeline', '/articles', '/articles/42', '/topics', '/calendar', '/publishing', '/analytics', '/automation', '/learning'])
        assert.equal(moduleOf(p), 'seo', p);
    assert.equal(moduleOf('/'), 'home');
    assert.equal(moduleOf('/shipping'), 'shipping');
    assert.equal(moduleOf('/cro'), 'cro');
    assert.equal(moduleOf('/ads'), 'ads');
    assert.equal(moduleOf('/creative'), 'creative');
    assert.equal(moduleOf('/instagram'), 'instagram');
    for (const p of ['/settings/integrations', '/settings/brands', '/settings/data', '/settings/audit'])
        assert.equal(moduleOf(p), 'settings', p);
    assert.equal(moduleOf('/nope'), null);
});

test('every menu item opens a real page, and no page appears twice', () => {
    for (const i of NAV_ITEMS)
        assert.ok(pageExists(i.to === '/' ? '' : i.to), `${i.label} -> ${i.to}`);
    // Two entries may share an address only when one leaves as the other comes, on the same switch (Today and Work).
    const swapped = (i) => i.retiredBy && NAV_ITEMS.some((other) => hrefOf(other) === hrefOf(i) && other.switch === i.retiredBy);
    const tos = NAV_ITEMS.filter((i) => !swapped(i)).map(hrefOf);
    assert.equal(new Set(tos).size, tos.length);
});

test('retired destinations are not in the menu', () => {
    const tos = NAV_ITEMS.map((i) => i.to);
    for (const gone of ['/seo', '/workspace', '/blogs', '/data', '/integrations', '/audit'])
        assert.ok(!tos.some((t) => t === gone || t.startsWith(`${gone}/`)), gone);
});

test('every old address redirects to a page that exists, and is no longer a page itself', () => {
    for (const r of REDIRECTS) {
        const dest = bare(r.destination);
        assert.ok(dest === '/' || pageExists(dest), `${r.source} -> ${r.destination}`);
        assert.ok(!pageExists(r.source.replace(/:\w+/g, (m) => (m === ':id' ? ':id' : ':brand'))) || r.source === '/', `${r.source} still has its own page`);
    }
});

test('redirects cannot loop', () => {
    const sources = new Set(REDIRECTS.map((r) => r.source));
    for (const r of REDIRECTS)
        assert.ok(!sources.has(bare(r.destination)) || bare(r.destination) === '/', `${r.source} -> ${r.destination}`);
});

test('the merged pages keep working through their old addresses', () => {
    const to = Object.fromEntries(REDIRECTS.map((r) => [r.source, r.destination]));
    assert.equal(to['/blogs'], '/articles');
    assert.equal(to['/blogs/:id'], '/articles/:id');
    assert.equal(to['/workspace/:brand'], '/articles?brand=:brand');   // the brand is selected on arrival
    assert.equal(to['/seo'], '/');
    assert.equal(to['/data'], '/settings/data');
    assert.equal(to['/integrations'], '/settings/integrations');
    assert.equal(to['/audit'], '/settings/audit');
});

test('the audit log is offered only to roles that may view it', () => {
    assert.equal(NAV_ITEMS.find((i) => i.label === 'Audit log').perm, 'audit:view');
});

test('In production is left out of the sidebar while its setting is off, and shown once it is on', () => {
    const production = NAV_ITEMS.find((i) => i.label === 'In production');
    const everyone = () => true;
    assert.equal(navItemShown(production, everyone, ['shippingProduction']), false);
    assert.equal(navItemShown(production, everyone, []), true);
    assert.equal(navItemShown(production, everyone), true, 'before the frame has loaded, nothing is hidden by a switch');
});

test('a switched-off page hides only its own item, and a role check still applies to switchable items', () => {
    // Instagram's Content is off here as well, so its four work pages show; Content itself is the only other one missing.
    const off = ['shippingProduction', 'instagramContent'];
    const shown = NAV_ITEMS.filter((i) => navItemShown(i, () => true, off)).map((i) => i.label);
    assert.deepEqual(NAV_ITEMS.filter((i) => !shown.includes(i.label)).map((i) => i.label), ['In production', 'Content']);
    const auditLog = NAV_ITEMS.find((i) => i.label === 'Audit log');
    assert.equal(navItemShown(auditLog, () => false, []), false);
    assert.equal(navItemShown({ ...auditLog, switch: 'x' }, () => true, ['x']), false);
    assert.equal(navItemShown({ ...auditLog, switch: 'x' }, () => false, []), false);
});

test('active-link matching treats a section and its children as one place, but Home only matches itself', () => {
    assert.ok(pathMatches('/articles/42', '/articles'));
    assert.ok(!pathMatches('/articles', '/articles/42'));
    assert.ok(pathMatches('/', '/', true) && !pathMatches('/articles', '/', true));
});

test('the date range shows only where figures depend on it; search is hidden in Settings', () => {
    assert.ok(usesRange('/analytics') && usesRange('/articles/7'));
    assert.ok(!usesRange('/articles') && !usesRange('/settings/data') && !usesRange('/'));
    assert.ok(showsSearch('/articles') && showsSearch('/'));
    assert.ok(!showsSearch('/settings/brands'));
});

test('Back goes to the parent list when a page was opened directly', () => {
    assert.equal(parentOf('/articles/9'), '/articles');
    assert.equal(parentOf('/settings/data'), '/');
});

test('Shipping has no date range or article search', () => {
    assert.ok(pathMatches('/shipping', '/shipping'));
    assert.equal(usesRange('/shipping'), false);
    assert.equal(showsSearch('/shipping'), false);
    assert.equal(showsSearch('/cro'), false);
    assert.equal(showsSearch('/ads'), false);
    assert.equal(showsSearch('/creative'), false);
});

test('Visitor journey and Page attention are their own CRO pages, right after Drop points (owner, 11 Dec 2026)', async () => {
    const { TABS } = await import('../src/lib/cro.js');
    const items = NAV.find((e) => e.id === 'cro').groups.find((g) => g.id === 'drop').items.map((i) => i.tab);
    assert.deepEqual(items.slice(0, 3), ['drop-points', 'journey', 'attention']);
    assert.equal(tabLabel('/cro', 'journey'), 'Visitor journey');
    assert.equal(tabLabel('/cro', 'attention'), 'Page attention');
    // The CRO page knows both tabs, so the sidebar link does not fall back to the Overview.
    assert.ok(TABS.some((t) => t.key === 'journey') && TABS.some((t) => t.key === 'attention'));
});
