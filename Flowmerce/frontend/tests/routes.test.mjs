// Run with: node --test tests/   (from the frontend folder; no packages needed)
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { REDIRECTS } from '../redirects.mjs';
import { NAV, NAV_ITEMS, SETTINGS, defaultTab, hrefOf, itemActive, moduleLists, moduleOf, navItemShown, parentOf, pathMatches, showsSearch, tabLabel, usesRange } from '../src/lib/routes.mjs';

const APP = join(dirname(fileURLToPath(import.meta.url)), '..', 'src', 'app');
const pageExists = (path) => existsSync(join(APP, path.replace(/^\//, '').replace(/:id/g, '[id]').replace(/:brand/g, '[brand]'), 'page.jsx'));
const bare = (dest) => dest.split('?')[0];

test('the menu has exactly the agreed modules and pages, in order, with rarely used ones under Advanced', () => {
    const labels = (list) => (list ?? []).map((i) => i.label);
    assert.deepEqual(NAV.map((e) => [e.label, e.kind === 'module' ? labels(e.items) : null, e.kind === 'module' ? labels(e.advanced) : null]), [
        ['Home', null, null],
        ['SEO & Blog', ['Overview', 'Blog pipeline', 'Content calendar', 'Publishing', 'Articles'], ['Topics', 'Keywords', 'Search Console', 'GA4 traffic', 'Traffic by article', 'Automation', 'Learning']],
        ['Shipping', ['Overview', 'In production', 'Shipments', 'Hand checks'], ['Analytics']],
        ['Conversion (CRO)', ['Overview', 'Site health', 'Action plan', 'Experiments', 'Drop points', 'Visitor journey', 'Page attention', 'Homepage ideas', 'Conversion', 'Landing pages', 'Cart & checkout', 'Products', 'Sales'], ['Alarms', 'Change log']],
        ['Ads', ['Today', 'Overview', 'Campaigns', 'Creatives'], ['Diagnosis', 'ABO to CBO gap', 'Rules']],
        ['Creative Strategist', ['Insights', 'This week', 'Concepts', 'Video hooks', 'AI pack', 'Ad tags', 'Product context'], []],
    ]);
    assert.deepEqual(SETTINGS.items.map((i) => i.label), ['Integrations', 'Brands', 'Data management', 'Audit log']);
});

const adsMenu = (pagesOff) => {
    const { items, advanced } = moduleLists(NAV.find((e) => e.id === 'ads'), () => true, pagesOff);
    return [items.map((i) => i.label), advanced.map((i) => i.label)];
};

test('Today leads the Ads menu and Diagnosis sits under Advanced, whatever the switches (owner, 11 Dec 2026)', () => {
    const menu = [['Today', 'Overview', 'Campaigns', 'Creatives'], ['Diagnosis', 'ABO to CBO gap', 'Rules']];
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
    for (const p of ['/settings/integrations', '/settings/brands', '/settings/data', '/settings/audit'])
        assert.equal(moduleOf(p), 'settings', p);
    assert.equal(moduleOf('/nope'), null);
});

test('every menu item opens a real page, and no page appears twice', () => {
    for (const i of NAV_ITEMS)
        assert.ok(pageExists(i.to === '/' ? '' : i.to), `${i.label} -> ${i.to}`);
    const tos = NAV_ITEMS.map(hrefOf);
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
    const off = ['shippingProduction'];
    const shown = NAV_ITEMS.filter((i) => navItemShown(i, () => true, off)).map((i) => i.label);
    assert.deepEqual(NAV_ITEMS.filter((i) => !shown.includes(i.label)).map((i) => i.label), ['In production']);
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
    const items = NAV.find((e) => e.id === 'cro').items.map((i) => i.tab);
    const at = items.indexOf('drop-points');
    assert.deepEqual(items.slice(at, at + 3), ['drop-points', 'journey', 'attention']);
    assert.equal(tabLabel('/cro', 'journey'), 'Visitor journey');
    assert.equal(tabLabel('/cro', 'attention'), 'Page attention');
    // The CRO page knows both tabs, so the sidebar link does not fall back to the Overview.
    assert.ok(TABS.some((t) => t.key === 'journey') && TABS.some((t) => t.key === 'attention'));
});
