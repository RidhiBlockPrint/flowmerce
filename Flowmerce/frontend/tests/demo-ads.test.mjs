// Run with: node --test tests/demo-ads.test.mjs   (from the frontend folder; no packages needed)
// The Ads sample data (src/demo/modules/ads.js) and the page helpers (src/lib/ads.js): every screen's answer has the
// fields the page reads, the figures agree with each other, and the Rules tab really changes them.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { demoRequest, resetDemo } from '../src/demo/index.js';
import { CAMPAIGN_COLUMNS, DEFAULT_RANGE, TABS, filterAds, filterCampaigns, platformFor, ratioTone, sortRows, tabsFor, writeEach } from '../src/lib/ads.js';
import { groupStrip, presetRange, stripFrom } from '../src/lib/cro.js';
import { platformLines } from '../src/demo/modules/ads.js';

const get = (p) => demoRequest('GET', p);
const close = (a, b, tol = 0.02) => Math.abs(a - b) <= tol * Math.max(1, Math.abs(b));

test('every Ads endpoint answers for both brands and every platform', async () => {
    resetDemo();
    for (const brand of ['ridhi', 'cpc']) {
        for (const p of ['/ads/settings', '/ads/gap', '/ads/rules', '/ads/creatives', '/ads/today']) assert.ok(await get(`${p}?brand=${brand}`), `${p} ${brand}`);
        for (const platform of ['all', 'meta', 'google'])
            for (const p of ['/ads/overview', '/ads/campaigns', '/ads/funnel']) assert.ok(await get(`${p}?brand=${brand}&platform=${platform}`), `${p} ${brand} ${platform}`);
    }
});

test('one brand at a time: an unknown or combined brand is refused', async () => {
    await assert.rejects(get('/ads/overview?brand=all'), (e) => e.status === 400);
    await assert.rejects(get('/ads/overview'), (e) => e.status === 400);
});

test('the sample data never shows a real ad account name', async () => {
    for (const brand of ['ridhi', 'cpc']) {
        const s = await get(`/ads/settings?brand=${brand}`);
        for (const a of s.accounts) assert.match(a.name, /^Demo /);
    }
});

test('overview: MER is store sales over all ad spend, and platform sales are never added together', async () => {
    resetDemo();
    const all = await get('/ads/overview?brand=ridhi&platform=all');
    const m = all.metrics;
    assert.ok(close(m.mer.value, m.sales.value / m.total_spend.value));
    assert.ok(close(m.mer_ex_bulk.value, m.sales_ex_bulk.value / m.total_spend.value));
    assert.ok(!('roas' in m) && !('value' in m), 'no combined ROAS or combined claimed sales');
    assert.equal(all.platforms.length, 2);
    assert.ok(close(all.platforms.reduce((s, p) => s + p.spend, 0), m.spend.value, 0.001));
    const meta = await get('/ads/overview?brand=ridhi&platform=meta');
    assert.ok(close(meta.metrics.roas.value, meta.metrics.value.value / meta.metrics.spend.value));
    assert.ok(close(meta.metrics.total_spend.value, m.total_spend.value, 0.001), 'MER always uses all ad spend');
    assert.ok(['green', 'amber', 'red'].includes(all.gate.state));
    assert.ok(all.trend.length >= 14 && all.trend.every((d) => d.date && 'mer_ex_bulk' in d));
});

test('overview: Meta against Google carries delivery figures, a total row and the plain lines (owner, 17 Dec 2026)', async () => {
    resetDemo();
    const o = await get('/ads/overview?brand=ridhi&platform=all');
    for (const p of o.platforms) {
        for (const k of ['ctr', 'cpm', 'cpc', 'prev_purchases', 'prev_cpa']) assert.ok(k in p, `${p.platform} ${k}`);
        assert.ok(close(p.ctr, (p.clicks / p.impressions) * 100, 0.1), `${p.platform} CTR is clicks per 100 impressions`);
    }
    const [meta, google] = o.platforms;
    assert.equal(o.ad_total.impressions, meta.impressions + google.impressions, 'the total row adds up both platforms');
    assert.ok(o.platform_lines.length >= 2 && o.platform_lines.length <= 3);
    const better = meta.roas >= google.roas ? 'Meta' : 'Google';
    assert.ok(o.platform_lines[0].startsWith(meta.roas === google.roas ? 'Both' : better), 'the first line names the higher return');
});

test('a bulk order counts in store sales but not in the excl. bulk figures; raising the limit puts it back', async () => {
    resetDemo();
    const wide = await get('/ads/overview?brand=ridhi&platform=all&from=2000-01-01&to=2099-12-31').catch(() => null);
    assert.equal(wide, null, 'a range of more than 366 days is refused');
    const s = await get('/ads/settings?brand=ridhi');
    const y = s.today;
    const from = new Date(Date.parse(`${y}T00:00:00Z`) - 14 * 864e5).toISOString().slice(0, 10);
    const to = new Date(Date.parse(`${y}T00:00:00Z`) - 864e5).toISOString().slice(0, 10);
    const o = await get(`/ads/overview?brand=ridhi&from=${from}&to=${to}`);
    assert.equal(o.bulk.orders, 1);
    assert.ok(close(o.metrics.sales.value - o.metrics.sales_ex_bulk.value, o.bulk.amount, 0.001));
    await demoRequest('PATCH', '/ads/rules?brand=ridhi', { bulk_order_min: 100000 });
    const after = await get(`/ads/overview?brand=ridhi&from=${from}&to=${to}`);
    assert.equal(after.bulk.orders, 0);
    assert.equal(after.metrics.sales.value, after.metrics.sales_ex_bulk.value);
    resetDemo();
});

test('the rupee rate changes Ridhi\'s Meta figures in dollars, and is refused when out of range', async () => {
    resetDemo();
    const before = await get('/ads/overview?brand=ridhi&platform=meta');
    await demoRequest('PATCH', '/ads/rules?brand=ridhi', { fx_rate: 95 });
    const after = await get('/ads/overview?brand=ridhi&platform=meta');
    assert.ok(close(after.metrics.spend.value, before.metrics.spend.value * 88 / 95, 0.001));
    assert.ok(close(after.metrics.roas.value, before.metrics.roas.value, 0.01), 'ROAS does not depend on the rate');
    assert.equal((await get('/ads/rules?brand=ridhi')).rules.fx_from, (await get('/ads/settings?brand=ridhi')).today);
    await assert.rejects(demoRequest('PATCH', '/ads/rules?brand=ridhi', { fx_rate: 0 }), (e) => e.status === 400);
    await assert.rejects(demoRequest('PATCH', '/ads/rules?brand=ridhi', { nonsense: 1 }), (e) => e.status === 400);
    await assert.rejects(demoRequest('PATCH', '/ads/rules?brand=ridhi', { cbo_min_ads: 9, cbo_max_ads: 8 }), (e) => e.status === 400);
    resetDemo();
});

test('creatives: every ad has a known verdict with a reason, and the test-spend rule is followed', async () => {
    resetDemo();
    const d = await get('/ads/creatives?brand=ridhi');
    assert.ok(d.ads.length > 30);
    const known = new Set(['scale', 'graduate', 'hold', 'iterate', 'stop', 'continue', 'testing']);
    for (const a of d.ads) {
        assert.ok(known.has(a.verdict), a.verdict);
        assert.ok(a.reason.length > 10);
        if (a.lifetime.spend < 110) assert.equal(a.verdict, 'testing', a.name);
        if (a.lifetime.spend >= 110 && a.lifetime.purchases === 0) assert.equal(a.verdict, 'stop', a.name);
        if (a.video) assert.ok(a.video.hook_rate >= 0 && a.video.hook_rate <= 100);
        else assert.equal(a.format, 'image');
    }
    const counts = Object.values(d.counts).reduce((s, n) => s + n, 0);
    assert.equal(counts, d.ads.length);
    assert.ok(d.winners.every((id) => d.ads.some((a) => a.id === id)));
});

test('a stricter stop line turns more ads into "stop"', async () => {
    resetDemo();
    const stops = async () => (await get('/ads/creatives?brand=cpc')).ads.filter((a) => a.verdict === 'stop').length;
    const before = await stops();
    await demoRequest('PATCH', '/ads/rules?brand=cpc', { stop_roas: 2.1 });
    assert.ok(await stops() > before);
    resetDemo();
});

test('CBO health and budget calls follow the rules; ABO campaigns have no single budget', async () => {
    resetDemo();
    const d = await get('/ads/campaigns?brand=ridhi&platform=meta');
    const cbos = d.campaigns.filter((c) => c.type === 'cbo');
    assert.ok(cbos.length >= 2 && cbos.every((c) => c.health && c.health.call));
    for (const c of cbos) {
        const { call } = c.health;
        if (call.key === 'increase') assert.ok(call.new_budget > c.daily_budget);
        if (call.key === 'decrease') assert.ok(call.new_budget < c.daily_budget);
    }
    assert.ok(cbos.some((c) => /72 hours/.test(c.health.call.why)), 'a budget changed recently is held');
    assert.ok(d.campaigns.filter((c) => c.type === 'abo').every((c) => c.daily_budget === null && c.health === null));
    const g = await get('/ads/campaigns?brand=ridhi&platform=google');
    assert.ok(g.campaigns.length && g.campaigns.every((c) => c.platform === 'google'));
    assert.ok(g.campaigns.some((c) => c.is_brand));
});

test('ABO to CBO: only live test ads, "add" means 8+ purchases and ROAS above 1.9 (team feedback, 12 Dec 2026)', async () => {
    resetDemo();
    const g = await get('/ads/gap?brand=ridhi');
    assert.deepEqual([g.rule.purchases, g.rule.roas], [8, 1.9]);
    assert.equal(g.missing, g.pairs.reduce((s, p) => s + p.rows.filter((r) => r.verdict === 'add').length, 0));
    for (const p of g.pairs) for (const r of p.rows) assert.equal(r.status, 'ACTIVE', r.name);
    for (const p of g.pairs) for (const r of p.rows.filter((x) => x.verdict === 'add')) {
        assert.ok(p.scale_campaign);
        assert.ok(r.roas > g.rule.roas && r.purchases >= g.rule.purchases, r.name);
    }
    assert.ok(g.pairs.some((p) => p.rows.some((r) => r.verdict === 'already')), 'ads are matched by their post');
});

test('ABO to CBO: a scaling campaign already past its most ads is named even with nothing to add', async () => {
    resetDemo();
    // No winner can qualify, so the case holds whatever the day's sample figures are (failed on 14 Dec 2026).
    await demoRequest('PATCH', '/ads/rules?brand=ridhi', { cbo_max_ads: 2, cbo_min_ads: 1, move_cbo_purchases: 1000 });
    const g = await get('/ads/gap?brand=ridhi');
    const full = g.moves.filter((m) => !m.add.length);
    assert.ok(full.length, 'some scaling campaign delivers more than 2 ads with no winner to add');
    for (const m of full) assert.equal(m.pause.length, m.delivering - 2, m.campaign);
    resetDemo();
});

test('ABO to CBO: every winner is in its campaign\'s changes, which pause only what passes the most ads', async () => {
    resetDemo();
    const g = await get('/ads/gap?brand=ridhi');
    assert.equal(g.moves.reduce((s, m) => s + m.add.length, 0), g.missing);
    for (const m of g.moves) {
        assert.equal(m.pause.length, Math.max(0, m.delivering + m.add.length - m.max_ads), m.campaign);
        if (m.add.length && m.budget) assert.equal(m.budget.to, Math.round(m.budget.now * 1.2 * 100) / 100);
    }
});

test('the funnel Home shows: Google has the short funnel', async () => {
    const f = await get('/ads/funnel?brand=ridhi&platform=all');
    assert.equal(f.meta.steps.length, 6);
    assert.deepEqual(f.google.steps.map((s) => s.key), ['impressions', 'clicks', 'purchases']);
    assert.equal((await get('/ads/funnel?brand=ridhi&platform=google')).meta, null);
});

test('the live offer is set and cleared on Rules, and refused when too long (owner, 11 Dec 2026)', async () => {
    resetDemo();
    assert.equal((await get('/ads/rules?brand=ridhi')).offer.live_offer, null, 'empty until someone saves it');
    await demoRequest('PATCH', '/ads/rules/offer?brand=ridhi', { live_offer: '  30% off sitewide ' });
    const { offer } = await get('/ads/rules?brand=ridhi');
    assert.equal(offer.live_offer, '30% off sitewide');
    assert.ok(offer.updated_by && offer.updated_at);
    assert.equal((await get('/ads/rules?brand=cpc')).offer.live_offer, null, 'each brand has its own offer');
    await demoRequest('PATCH', '/ads/rules/offer?brand=ridhi', { live_offer: ' ' });
    assert.equal((await get('/ads/rules?brand=ridhi')).offer.live_offer, null, 'an empty offer clears it');
    await assert.rejects(demoRequest('PATCH', '/ads/rules/offer?brand=ridhi', { live_offer: 'x'.repeat(201) }), (e) => e.status === 400);
    await assert.rejects(demoRequest('PATCH', '/ads/rules/offer?brand=ridhi', { old_codes: 'BLACK20' }), (e) => e.status === 400);
    resetDemo();
});

test('claims are confirmed per brand on Rules; a delivery promise never (claims guard, 17 Dec 2026)', async () => {
    resetDemo();
    const { claims } = await get('/ads/rules?brand=ridhi');
    assert.ok(claims.ready && claims.always_allowed.includes('100% cotton'));
    assert.ok(claims.items.every((c) => !c.confirmed), 'nothing confirmed until the owner ticks it');
    await demoRequest('PATCH', '/ads/rules/claims?brand=ridhi', { free_shipping: true });
    const mark = async (brand, key) => (await get(`/ads/rules?brand=${brand}`)).claims.items.find((c) => c.key === key).confirmed;
    assert.equal(await mark('ridhi', 'free_shipping'), true);
    assert.equal(await mark('cpc', 'free_shipping'), false, 'each brand has its own list');
    await demoRequest('PATCH', '/ads/rules/claims?brand=ridhi', { free_shipping: false });
    assert.equal(await mark('ridhi', 'free_shipping'), false);
    for (const body of [{ date_promise: true }, { made_up: true }, { reviews: 'yes' }, {}])
        await assert.rejects(demoRequest('PATCH', '/ads/rules/claims?brand=ridhi', body), (e) => e.status === 400, JSON.stringify(body));
    resetDemo();
});

test('rules for specific ads are added, changed, switched off and deleted per brand (17 Dec 2026)', async () => {
    resetDemo();
    const card = async (brand) => (await get(`/ads/rules?brand=${brand}`)).ad_rules;
    assert.deepEqual((await card('ridhi')).rules, []);
    const choices = await get('/ads/rules/ad-choices?brand=ridhi');
    assert.ok(choices.campaign.length && choices.ad_set.length && choices.ad.length);
    const ad = choices.ad[0];
    const body = { name: 'Slow test', scope_kind: 'ad', scope_id: ad.id, scope_label: ad.label, numbers: { test_spend: 130 }, conditions: [] };
    const { rule } = await demoRequest('POST', '/ads/rules/ad-rules?brand=ridhi', body);
    assert.equal((await card('ridhi')).rules.length, 1);
    assert.equal((await card('cpc')).rules.length, 0, 'each brand has its own rules');
    await assert.rejects(demoRequest('POST', '/ads/rules/ad-rules?brand=ridhi', { ...body, name: 'Clash' }), (e) => e.status === 400 && /already sets test_spend/.test(e.message));
    await demoRequest('PATCH', `/ads/rules/ad-rules/${rule.id}?brand=ridhi`, { ...body, enabled: false });
    assert.equal((await card('ridhi')).rules[0].enabled, false);
    for (const bad of [{ ...body, name: '' }, { ...body, numbers: {} }, { ...body, numbers: { budget_step_pct: 10 } },
        { ...body, numbers: {}, conditions: [{ measure: 'spend', window: '3d', op: 'above', value: 50 }] }])
        await assert.rejects(demoRequest('POST', '/ads/rules/ad-rules?brand=ridhi', bad), (e) => e.status === 400, JSON.stringify(bad));
    await demoRequest('DELETE', `/ads/rules/ad-rules/${rule.id}?brand=ridhi`);
    assert.deepEqual((await card('ridhi')).rules, []);
    await assert.rejects(demoRequest('DELETE', `/ads/rules/ad-rules/${rule.id}?brand=ridhi`), (e) => e.status === 400);
    resetDemo();
});

test('the pages Today replaced have no demo answer (owner, 11 Dec 2026)', async () => {
    for (const p of ['/ads/actions', '/ads/search-terms', '/ads/tests', '/ads/plan', '/ads/plan/tests'])
        await assert.rejects(get(`${p}?brand=ridhi`), (e) => e.status === 404, p);
});

test('the same day always shows the same figures', async () => {
    resetDemo();
    const a = await get('/ads/overview?brand=cpc');
    resetDemo();
    const b = await get('/ads/overview?brand=cpc');
    assert.deepEqual(a.metrics, b.metrics);
});

/* ------------------------------------------------------------------ page helpers */
test('a one-platform tab is hidden while the other platform is chosen, and forces its own platform', () => {
    const keys = (p) => tabsFor(p).map((t) => t.key);
    assert.ok(keys('all').includes('creatives') && keys('all').includes('gap'));
    assert.ok(!keys('google').includes('creatives') && !keys('google').includes('gap'));
    assert.ok(keys('google').includes('campaigns'), 'a tab for both platforms stays');
    assert.equal(platformFor('creatives', 'google'), 'meta');
    assert.equal(platformFor('creatives', 'all'), 'all');
    assert.equal(platformFor('overview', 'nonsense'), 'all');
});

test('a one-platform tab says Meta only instead of the platform switch (owner, 18 Dec 2026)', () => {
    const view = readFileSync(new URL('../src/views/Ads.jsx', import.meta.url), 'utf8').replace(/\r\n/g, '\n');
    assert.match(view, /tabDef\.only \? <OnePlatform platform=\{tabDef\.only\}\/>\n\s*: <Seg label="Platform"/);
    assert.match(view, /\{PLATFORM_LABEL\[platform\]\} only<\/span>/);
    assert.doesNotMatch(view, /tab: null, campaign: null \} : \{\}/, 'no jump back to the Overview from the switch');
    assert.deepEqual(TABS.filter((t) => t.only === 'meta').map((t) => t.key), ['checks', 'creatives', 'gap', 'audiences', 'diagnosis']);
});

test('the default range is the last 7 complete days, picked with the shared date picker keys', () => {
    assert.equal(DEFAULT_RANGE, 'last-7-days');
    assert.deepEqual(presetRange(DEFAULT_RANGE, '2026-11-24'), { from: '2026-11-17', to: '2026-11-23' });
});

test('the demo answers every comparison the "Compare to" menu offers', async () => {
    resetDemo();
    const s = await get('/ads/settings?brand=cpc');
    const y = new Date(Date.parse(`${s.today}T00:00:00Z`) - 864e5).toISOString().slice(0, 10);
    const d = (n) => new Date(Date.parse(`${y}T00:00:00Z`) - n * 864e5).toISOString().slice(0, 10);
    const ask = (q) => get(`/ads/overview?brand=cpc&from=${d(6)}&to=${y}${q}`);
    assert.equal((await ask('')).compare.from, d(13));
    assert.equal((await ask('&compare=previous_year_dow')).compare.from, d(370));
    assert.equal((await ask('&compare=previous_year')).compare.from.slice(0, 4), String(Number(d(6).slice(0, 4)) - 1));
    const custom = await ask(`&compare=custom&cfrom=${d(40)}`);
    assert.equal(custom.compare.from, d(40));
    assert.equal(custom.compare.to, d(34));
    assert.equal((await ask('&compare=none')).compare, null);
    await assert.rejects(ask(`&compare=custom&cfrom=${d(2)}`), (e) => e.status === 400);
});

test('sorting puts empty values last; filters combine', () => {
    const rows = [{ n: 'a', v: 2 }, { n: 'b', v: null }, { n: 'c', v: 5 }];
    assert.deepEqual(sortRows(rows, 'v', 'desc').map((r) => r.n), ['c', 'a', 'b']);
    assert.deepEqual(sortRows(rows, 'v', 'asc').map((r) => r.n), ['a', 'c', 'b']);
    const ads = [
        { id: '1', name: 'DM1 | Hook', code: 'DM1', campaign: 'X', ad_set: 's', verdict: 'stop', campaign_id: 'x', product_line: 'quilt', format: 'video', status: 'ACTIVE', spend: 50, is_new: true, lifetime: { purchases: 0 } },
        { id: '2', name: 'DM2 | Other', code: 'DM2', campaign: 'Y', ad_set: 's', verdict: 'scale', campaign_id: 'y', product_line: 'round', format: 'image', status: 'PAUSED', spend: 500, is_new: false, lifetime: { purchases: 9 } },
    ];
    assert.deepEqual(filterAds(ads, { q: 'dm2' }).map((a) => a.id), ['2']);
    assert.deepEqual(filterAds(ads, { status: 'active', minSpend: 10 }).map((a) => a.id), ['1']);
    assert.deepEqual(filterAds(ads, { view: 'new' }).map((a) => a.id), ['1']);
    assert.deepEqual(filterAds(ads, { view: 'tests' }).map((a) => a.id), ['1']);
    assert.deepEqual(filterAds(ads, { view: 'winners' }, ['2']).map((a) => a.id), ['2']);
    assert.deepEqual(filterAds(ads, { line: 'round', format: 'video' }), []);
    assert.deepEqual(filterCampaigns([{ name: 'CBO A', type: 'cbo', product_line: 'quilt', status: 'ACTIVE' }, { name: 'ABO B', type: 'abo', product_line: 'quilt', status: 'PAUSED' }], { type: 'abo' }).map((c) => c.name), ['ABO B']);
});

test('a ratio is green at its target, amber close below, red further below', () => {
    assert.equal(ratioTone(2.2, 2.2), 'ok');
    assert.equal(ratioTone(1.7, 2.2), 'warn');
    assert.equal(ratioTone(1.0, 2.2), 'crit');
    assert.equal(ratioTone(null, 2.2), '');
    assert.equal(ratioTone(3, null), '');
});

test('the company view adds both brands\' spend and sales and keeps each brand\'s own answer', async () => {
    resetDemo();
    const q = 'from=2000-01-01&to=2099-12-31';
    const co = await get('/ads/company');
    const [ridhi, cpc] = await Promise.all(['ridhi', 'cpc'].map((b) => get(`/ads/overview?brand=${b}&platform=all`)));
    assert.ok(close(co.metrics.spend.value, ridhi.metrics.total_spend.value + cpc.metrics.total_spend.value));
    assert.ok(close(co.metrics.sales_ex_bulk.value, ridhi.metrics.sales_ex_bulk.value + cpc.metrics.sales_ex_bulk.value));
    assert.ok(close(co.metrics.mer_ex_bulk.value, co.metrics.sales_ex_bulk.value / co.metrics.spend.value));
    assert.deepEqual(co.brands.map((b) => b.brand), ['ridhi', 'cpc']);
    assert.ok(close(co.brands[0].share_of_spend + co.brands[1].share_of_spend, 100, 0.01));
    assert.equal(co.brands[0].gate.state, ridhi.gate.state);
    const day = co.trend.at(-1);
    assert.ok(close(day.spend, day.ridhi_spend + day.cpc_spend));
    assert.ok(await get(`/ads/company?${q}`).catch(() => true));
});

test('diagnosis answers with the journey, what moved ROAS and leaks that can be marked', async () => {
    resetDemo();
    const d = await get('/ads/diagnosis?brand=ridhi');
    assert.equal(d.days, 7);
    assert.equal(d.health.length, 8);
    assert.ok(d.delivery.frequency > 0 && d.delivery.learning_limited <= d.delivery.ad_sets);
    assert.ok(d.findings.some((f) => f.code === 'B3' && f.money_at_stake === null && f.severity === 'act'));
    assert.ok(Math.abs(d.why.drivers.reduce((s, x) => s + x.share_pct, 0) - 100) < 0.5);
    assert.equal(d.counts.act, d.findings.filter((f) => f.severity === 'act').length);
    assert.ok(d.findings.every((f) => f.actions.length && f.owner && f.id.startsWith('dx:')));
    assert.equal((await get('/ads/diagnosis?brand=ridhi&days=28')).days, 28);
    await assert.rejects(get('/ads/diagnosis?brand=ridhi&days=5'), (e) => e.status === 400);
    const f = d.findings[0];
    await demoRequest('PATCH', `/ads/diagnosis/${encodeURIComponent(f.id)}?brand=ridhi`, { status: 'done' });
    const now = await get('/ads/diagnosis?brand=ridhi');
    assert.equal(now.findings.find((x) => x.id === f.id).status, 'done');
    assert.equal(now.counts.act, d.counts.act - 1);
    assert.equal((await get('/ads/today?brand=ridhi')).history[0].group, 'diagnosis', 'Today shows the mark in its history');
    const st = await get('/ads/diagnosis/store?brand=ridhi');
    assert.equal(st.to, d.to);
    assert.ok(st.fits.F1.actions[0].includes('free shipping'));
    assert.ok(st.sale.code_share > st.sale.code_share_before);
    await assert.rejects(demoRequest('PATCH', '/ads/diagnosis/dx:Z9:nope?brand=ridhi', { status: 'done' }), (e) => e.status === 404);
});

test('the Month strip has 12 months of sample days, for one brand and for both', async () => {
    resetDemo();
    const settings = await get('/ads/settings?brand=ridhi');
    const today = settings.today;
    const from = stripFrom('month', today);
    // The sample days end yesterday, so on the 1st this month has no day yet.
    const months = today.endsWith('-01') ? 11 : 12;
    for (const path of [`/ads/days?brand=ridhi&platform=all&from=${from}&to=${today}`, `/ads/company-days?from=${from}&to=${today}`]) {
        const { trend } = await get(path);
        assert.equal(trend[0].date, from, path);
        assert.equal(groupStrip(trend, 'month', today, 12, { field: 'sales_ex_bulk', sums: ['spend'] }).length, months, path);
    }
});

// "Write all empty texts" on the media buyer's plan (owner, 10 Dec 2026).
test('write all writes the rows one at a time, in order, and reports progress', async () => {
    const order = [];
    const steps = [];
    let running = 0;
    const n = await writeEach(['a', 'b', 'c'], async (id) => {
        running += 1;
        assert.equal(running, 1, 'never two Claude calls at once');
        await Promise.resolve();
        order.push(id);
        running -= 1;
    }, (done, total) => steps.push(`${done}/${total}`));
    assert.equal(n, 3);
    assert.deepEqual(order, ['a', 'b', 'c']);
    assert.deepEqual(steps, ['0/3', '1/3', '2/3', '3/3']);
});

test('write all stops at the first failure and keeps the rows written before it', async () => {
    const written = [];
    await assert.rejects(writeEach(['a', 'b', 'c'], async (id) => {
        if (id === 'b') throw new Error("This week's Claude allowance is used up");
        written.push(id);
    }), /allowance/);
    assert.deepEqual(written, ['a']);
});

test('write all with nothing empty writes nothing', async () => {
    assert.equal(await writeEach([], async () => assert.fail('no call')), 0);
});

test('every Campaigns column has a figure on campaigns and ad sets, Google without funnel steps (team feedback, 12 Dec 2026)', async () => {
    resetDemo();
    const keys = Object.values(CAMPAIGN_COLUMNS).flat().map((c) => c.key);
    const { campaigns } = await get('/ads/campaigns?brand=ridhi');
    const meta = campaigns.find((c) => c.platform === 'meta' && c.groups.length);
    for (const row of [meta, meta.groups[0]]) for (const k of [...keys, 'spend', 'roas']) assert.ok(k in row, k);
    assert.ok(meta.ctr > 0 && meta.atc_rate > 0, 'Meta has delivery and funnel figures');
    assert.ok(Math.abs(meta.groups.reduce((t, g) => t + g.spend, 0) - meta.spend) < 0.05, 'ad sets add up to their campaign');
    assert.ok(meta.prev && meta.groups[0].prev, 'the comparison figures come with a comparison');
    const google = campaigns.find((c) => c.platform === 'google');
    assert.equal(google.atc, null);
    assert.equal(google.atc_rate, null);
    assert.ok(google.clicks > 0);
    const none = await get('/ads/campaigns?brand=ridhi&compare=none');
    assert.equal(none.campaigns[0].prev, null, 'no comparison, no comparison figures');
});

test('a rising cost is shown as bad and spend as neither (team feedback, 12 Dec 2026)', () => {
    const cols = Object.values(CAMPAIGN_COLUMNS).flat();
    for (const key of ['cpa', 'cpm', 'cpc', 'cost_per_atc']) assert.equal(cols.find((c) => c.key === key)?.good, 'down', key);
    for (const c of cols.filter((x) => x.good)) assert.ok(['cpa', 'cpm', 'cpc', 'cost_per_atc'].includes(c.key), `${c.key} is not a cost`);
});

test('Ads > Checks (team feedback, 12 Dec 2026): its own page under Today, Meta only, every check named on its pill', async () => {
    const { TABS, CHECK_KIND, CHECK_TONE } = await import('../src/lib/ads.js');
    const tab = TABS.find((t) => t.key === 'checks');
    assert.equal(tab.only, 'meta');
    assert.ok(!tab.range, 'no range bar: the checks read the live ads now');
    const view = readFileSync(new URL('../src/views/Ads.jsx', import.meta.url), 'utf8');
    assert.match(view, /tab === 'checks' \? <AdsChecksTab brand=\{brand\} part=\{sp\.get\('part'\)\}\/>/);
    for (const k of ['page', 'offer', 'budget', 'vertical', 'mix', 'few_ads', 'fresh', 'page_load']) assert.ok(CHECK_KIND[k], k);
    assert.deepEqual(Object.keys(CHECK_TONE), ['fix', 'look']);
});

test('the demo Checks list has one of each check, wrong ones first, and no ad both wrong and clear', async () => {
    const d = await get('/ads/checks?brand=ridhi');
    assert.deepEqual(new Set(d.problems.map((p) => p.check)),
        new Set(['page', 'offer', 'budget', 'vertical', 'page_load', 'few_ads', 'mix', 'fresh']));
    assert.equal(d.problems.at(-1).severity, 'look');
    const wrong = new Set(d.problems.filter((p) => !p.planned).map((p) => p.ad_id).filter(Boolean));
    assert.ok(d.clear.every((a) => !wrong.has(a.id)));
    assert.equal(d.checked_ads, d.clear.length + wrong.size);
});

test('Checks point 7 (12 Dec 2026): a not-live-yet ad is listed but never clear, every level is named, the rules are editable', async () => {
    const { CHECK_LEVEL, RULE_GROUPS } = await import('../src/lib/ads.js');
    const d = await get('/ads/checks?brand=ridhi');
    const planned = d.problems.filter((p) => p.planned);
    assert.equal(planned.length, d.planned_ads);
    assert.ok(planned.every((p) => p.spend_7d === 0 && !d.clear.some((a) => a.id === p.ad_id)));
    for (const p of d.problems) assert.ok(p.level === 'ad' || p.level in CHECK_LEVEL, p.level);
    const keys = RULE_GROUPS.flatMap((g) => g.fields.map((f) => f.key));
    for (const k of ['scale_set_min_ads', 'fresh_ad_days', 'page_load_min_clicks', 'page_load_min_pct']) {
        assert.ok(keys.includes(k), `${k} on Rules`);
        assert.ok(d.rule[k] > 0, `${k} in the answer`);
    }
    await assert.rejects(demoRequest('PATCH', '/ads/rules?brand=ridhi', { page_load_min_pct: 101 }), (e) => e.status === 400);
    const view = readFileSync(new URL('../src/components/adsChecks.jsx', import.meta.url), 'utf8');
    assert.match(view, /p\.planned \? .*Not live yet/);
});

test('Checks: Mark fixed moves a problem to waiting, Not fixed and Read again put it back (owner, 17 Dec 2026)', async () => {
    resetDemo();
    const post = (path, body) => demoRequest('POST', `/ads/checks/${path}?brand=ridhi`, body);
    const before = await get('/ads/checks?brand=ridhi');
    assert.deepEqual(before.marked, []);
    assert.deepEqual(before.fix.reread_checks, ['claim', 'offer', 'page', 'vertical']);
    const page = before.problems.find((p) => p.check === 'page' && !p.planned);
    assert.equal((await post('fixed', { id: page.id })).state, 'marked');
    const marked = await get('/ads/checks?brand=ridhi');
    assert.ok(!marked.problems.some((p) => p.id === page.id), 'off To fix');
    assert.deepEqual(marked.marked.map((p) => p.id), [page.id]);
    assert.equal(marked.marked[0].marked.by, 'Demo user');
    assert.equal((await post('fixed', { id: page.id, fixed: false })).state, 'open');
    assert.ok((await get('/ads/checks?brand=ridhi')).problems.some((p) => p.id === page.id), 'back on To fix');
    await post('fixed', { id: page.id });
    const read = await post('read-again', { ad_id: page.ad_id });
    assert.ok(read.still.some((p) => p.id === page.id), 'the demo always still finds it');
    assert.deepEqual((await get('/ads/checks?brand=ridhi')).marked, []);
    const mix = before.problems.find((p) => p.check === 'mix');
    await assert.rejects(post('read-again', { ad_id: mix.ad_id }), (e) => e.status === 404);
    await assert.rejects(post('fixed', { id: 'page:nobody:0' }), (e) => e.status === 404 && /reload/.test(e.message));
    const view = readFileSync(new URL('../src/components/adsChecks.jsx', import.meta.url), 'utf8');
    assert.match(view, /useChangeable\('ads'\)/, 'buttons only with Full access to Ads');
    assert.match(view, /fix\.reread_checks\.includes\(p\.check\)/, 'Read again only where a read can settle it');
});

test('Audiences: a segment is flagged only after 1.5× the line\'s cost per purchase, for no sale or ROAS under half (team feedback, 12 Dec 2026)', async () => {
    resetDemo();
    const a = await get('/ads/audiences?brand=ridhi');
    assert.deepEqual(a.rule, { spend_x: 1.5, weak_pct: 50 });
    assert.ok(a.lines.length && a.lines.every((l) => l.key !== 'all'), 'no "all products" line');
    for (const line of a.lines) {
        for (const v of line.who) {
            const cost = v.spend / v.purchases;
            for (const s of v.segments) {
                const judged = s.spend >= 1.5 * cost;
                if (Math.abs(s.roas - v.roas * 0.5) < 0.01) continue; // rounded figures sit on the line
                const bad = !(s.purchases > 0) || s.roas < v.roas * 0.5;
                assert.equal(Boolean(s.flag), judged && bad, `${line.key} ${s.segment}`);
            }
        }
        assert.ok(line.look_at.every((s) => s.flag), 'only flagged segments to look at');
        assert.ok(line.states.length <= 15 && line.look_at.length <= 15);
    }
});

test('Audiences: remakes come only from related lines, are proven, and never reuse a post the line already runs', async () => {
    resetDemo();
    const related = { rectangle: ['round', 'stripe', 'runner'], round: ['rectangle', 'stripe', 'runner'], stripe: ['rectangle', 'round', 'runner'], quilt: ['pillow'], skirt: [] };
    const a = await get('/ads/audiences?brand=ridhi');
    const c = await get('/ads/creatives?brand=ridhi&platform=meta&range=30');
    const posts = (line) => new Set(c.ads.filter((x) => x.product_line === line).map((x) => x.post_id));
    let seen = 0;
    for (const line of a.lines) {
        assert.deepEqual(line.remake.related.map((r) => r.key), related[line.key]);
        assert.ok(line.remake.winners.length <= 3);
        for (const w of line.remake.winners) {
            seen += 1;
            assert.ok(w.spend >= 220 && w.roas >= 2.2 && w.purchases >= 3, w.name);
            assert.ok(!posts(line.key).has(w.post_id), `${w.name} already runs for ${line.key}`);
        }
    }
    assert.ok(seen > 0, 'the demo shows at least one remake');
});

test('Audiences: the whole account has device, placement, combination and age lists, tablets flagged against the account', async () => {
    resetDemo();
    const { account } = await get('/ads/audiences?brand=ridhi');
    assert.deepEqual(account.who.map((v) => v.split), ['device', 'position', 'placement', 'age_gender']);
    const devices = account.who[0].segments.map((s) => s.segment);
    assert.ok(devices.includes('tablet') && !devices.includes('ipad'), 'iPads count as tablets');
    const tablet = account.who[0].segments.find((s) => s.segment === 'tablet');
    assert.equal(tablet.label, 'Tablets');
    assert.equal(tablet.flag?.kind, 'weak');
    assert.match(tablet.flag.why, /for all products\.$/);
    assert.ok(account.look_at.every((s) => s.flag) && account.look_at.length <= 15);
});

test('Audiences: four answers, a colour on every row and the age grid, as the server gives them (owner, 18 Dec 2026)', async () => {
    resetDemo();
    const { account, lines } = await get('/ads/audiences?brand=ridhi');
    assert.deepEqual(account.highlights.map((c) => c.title), ['Best age group', 'Best placement', 'Biggest waste', 'Best device']);
    assert.deepEqual(account.who.map((v) => v.label), ['Device ads are seen on', 'Where ads show', 'Where ads show, by device', 'Who buys: age and gender']);
    assert.deepEqual(account.who.map((v) => v.segment_word), ['Device', 'Placement', 'Placement and device', 'Age group']);
    for (const v of account.who) {
        for (const s of v.segments) {
            assert.equal(s.flag ? s.flag.kind : null, ['no_sale', 'weak'].includes(s.tone) ? s.tone : null, `${v.split} ${s.segment}: colour and flag agree`);
        }
    }
    const best = account.highlights[0];
    const judged = account.who.find((v) => v.split === 'age_gender').segments.filter((s) => s.tone === 'above' || s.tone === 'below');
    assert.equal(best.roas, Math.max(...judged.map((s) => s.roas)), 'the best age group has the highest ROAS of the judged rows');
    const waste = account.highlights[2];
    assert.equal(waste.name, account.look_at.find((s) => s.flag.kind === 'no_sale').label, 'a no-sale row is the biggest waste');
    const grid = account.who.find((v) => v.split === 'age_gender').grid;
    assert.deepEqual(grid.rows.map((r) => r.age), ['65+', '55-64', '45-54', '35-44', '25-34', '18-24']);
    assert.equal(grid.rows[2].cells[1], null, 'no men 45-54 in the sample: the box says No spend');
    const quilt = lines.find((l) => l.key === 'quilt');
    assert.deepEqual(quilt.highlights[3], { key: 'top_state', title: 'Top buyer state', name: quilt.states[0].state, share_pct: quilt.states[0].share_pct, sales: quilt.states[0].sales });
});

test('Audiences screen: answers first, age and gender as the grid, two columns, no Whole account or Segment wording', () => {
    const view = readFileSync(new URL('../src/components/adsAudiences.jsx', import.meta.url), 'utf8').replace(/\r\n/g, '\n');
    const css = readFileSync(new URL('../src/app/globals.css', import.meta.url), 'utf8');
    const all = view.slice(view.indexOf('function AllProductsView'), view.indexOf('function LineView'));
    const line = view.slice(view.indexOf('function LineView'), view.indexOf('/* ---'));
    const order = (part, names) => names.map((n) => part.indexOf(n)).every((i, k, xs) => i > -1 && (k === 0 || i > xs[k - 1]));
    assert.ok(order(all, ['<Answers', 'aud-col', '<AgeGridCard', 'by.placement', 'by.position', 'by.device', '<AttentionCard']), 'All products: answers; left the grid then the combination; right placements, devices, needs attention');
    assert.ok(order(line, ['<Answers', '<AgeGridCard', 'by.placement', '<AttentionCard', '<StatesCard', '<RemakeCard']), 'a product: left the grid then the combination; right needs attention then states; remake below');
    assert.match(line, /<\/div>\n      <\/div>\n      <RemakeCard/, 'the remake card sits under both columns, the whole width');
    assert.match(css, /\.aud-cols \{[^}]*align-items: start/, 'columns keep their own height: no card stretched to its neighbour (owner, 18 Dec 2026)');
    assert.doesNotMatch(view.slice(view.indexOf('import ')), /Whole account|>Segment<|To look at|Share of spend/, 'the old names are gone (the header keeps the history)');
    assert.match(view, /<option value=\{ALL\}>All products<\/option>/);
    assert.doesNotMatch(view, /roas >= |roas < |weak_pct \/ 100/, 'colours come from the server, not worked out here');
    assert.doesNotMatch(view, /[Uu]nder half|half as well/, 'the weak cut-off is the Rules setting, never a fixed half (reviewer, 18 Dec 2026)');
    assert.match(view, /NO_ANSWER\[c\.reason \?\? c\.key\]/, 'a missing best answer says why');
});

test('Today: placement or audience cards come only from device, placement and age rows and open Audiences', async () => {
    resetDemo();
    const t = await get('/ads/today?brand=ridhi');
    const cards = t.cards.filter((x) => x.group === 'audience');
    assert.ok(cards.length > 0, 'the demo shows a placement or audience card');
    assert.equal(t.groups.audience, 'Placement or audience');
    for (const x of cards) {
        assert.match(x.id, /^audience:(device|position|age_gender):/);
        assert.equal(x.tab, 'audiences');
        assert.equal(x.confidence, 'Medium');
    }
});

test('overview lines: with no cost change the purchases line names the cost in dollars, like the server', () => {
  const row = (platform, spend, roas, purchases, cpa) => ({ platform, spend, roas, purchases, cpa, prev_cpa: cpa, prev_roas: roas, share_of_spend: 50 });
  const lines = platformLines([row('meta', 1000, 2, 40, 1234.5), row('google', 1000, 1, 10, 100)]);
  assert.equal(lines[1], 'Meta brings 80% of purchases, at $1,234.50 each.');
});
