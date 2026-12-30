// Run with: node --test tests/cro-overview.test.mjs   (from the frontend folder; no packages needed)
// The CRO Overview's drawing helpers (src/lib/cro.js): the conversion gauge's scale and the CSV download, and the
// "Net sales by day" chart staying removed, and the Shopper journey's percentages and Impressions step (owner, 16 Dec 2026).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as cro from '../src/lib/cro.js';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const { conversionBand, conversionScale, toCsv } = cro;

test('conversion scale: average, usual band and the rank of a day', () => {
    // The real Ridhi history behind the approved design: 28 days ending Thu 19 Nov 2026.
    const h = [1.94, 1.35, 1.64, 1.12, 1.32, 1.63, 1.82, 1.65, 2.07, 1.96, 1.81, 2.2, 1.67, 1.86, 2.16, 2.18, 1.85, 2.03, 2.02, 2.05, 2.28, 1.89, 1.97, 1.90, 1.88, 2.13, 2.51, 2.33];
    const s = conversionScale(h, 2.33);
    assert.equal(s.days, 28);
    assert.ok(Math.abs(s.avg - 1.9) < 0.01);
    assert.equal(s.beats, 26);                                   // only 2.51 and the day itself are not below it
    assert.ok(s.lo <= 1.12 && s.hi >= 2.51);
    assert.equal(conversionBand(2.33, s), 'high');
    assert.equal(conversionBand(1.9, s), 'mid');
    assert.equal(conversionBand(1.12, s), 'low');
    assert.equal(conversionBand(null, s), null);
});

test('conversion scale ignores missing days and needs some history', () => {
    assert.equal(conversionScale([], 2), null);
    assert.equal(conversionScale([null, undefined], 2), null);
    const s = conversionScale([2, null, 2], null);
    assert.equal(s.days, 2);
    assert.equal(s.beats, null);
});

test('CSV quotes cells with commas and quotes, and leaves blanks for missing values', () => {
    assert.equal(toCsv([['Day', 'Note'], ['2026-11-19', 'a, "b"'], ['2026-11-18', null]]), 'Day,Note\n2026-11-19,"a, ""b"""\n2026-11-18,');
});

test('the Overview has no "Net sales by day" chart, and no longer reads what only the chart used', () => {
    const view = readFileSync(new URL('../src/views/Cro.jsx', import.meta.url), 'utf8');
    const parts = readFileSync(new URL('../src/components/croOverview.jsx', import.meta.url), 'utf8');
    const css = readFileSync(new URL('../src/app/globals.css', import.meta.url), 'utf8');
    assert.doesNotMatch(view + parts, /SalesChart/);
    // the calendar's events and the change log shaded and marked only the chart
    const overview = view.slice(view.indexOf('function OverviewTab'), view.indexOf('function OverviewLoading'));
    assert.ok(overview.length > 1000, 'OverviewTab found');
    assert.doesNotMatch(overview, /\/calendar|\/cro\/change-log/);
    // the orders blocks still read the days, without the days before that only the chart drew
    assert.match(overview, /trend: `\/cro\/sales-trend\$\{qs\(\{ brand: wanted\.brand, from: wFromT, to: wanted\.to, compare: 'none' \}\)\}`/);
    assert.match(overview, /<OrdersCard block=\{d\.metrics\.orders\} days=\{days\}\/>/);
    // its helpers and styles went with it
    for (const name of ['salesWindow', 'niceAxis', 'eventLabelRows']) assert.equal(cro[name], undefined, name);
    assert.doesNotMatch(css, /^\.ov-(chart|brush|evlab|peak|tip|swatch|win|table-wrap)\b/m);
});

const overviewSrc = () => readFileSync(new URL('../src/components/croOverview.jsx', import.meta.url), 'utf8');

test('Shopper journey: every step after Visited shows its share of the step before as a figure', () => {
    const src = overviewSrc();
    assert.match(src, /label: 'Add to cart'[^\n]*prev: \(t\) => t\.sessions, of: 'of sessions'/);
    assert.match(src, /label: 'Checkout'[^\n]*prev: \(t\) => t\.added_to_cart, of: 'of carts'/);
    assert.match(src, /label: 'Purchases'[^\n]*prev: \(t\) => t\.reached_checkout, of: 'of checkouts'/);
    assert.match(src, /label: 'Sessions'[^\n]*prev: \(\) => null/);   // no step before it, so no share
    assert.match(src, /export const stepShare = \(v, p\) => \(p \? pct\(Math\.max\(0, Math\.min\(1, v \/ p\)\) \* 100, 1\) : null\);/);
    assert.match(src, /share=\{s\.k === 'v' \? '100%' : stepShare\(v, p\)\}/);
    assert.match(src, /share=\{stepShare\(s\.value\(t\), s\.prev\(t\)\)\} of=\{s\.of\}/);   // Home's small one
});

test('Shopper journey: the Impressions step comes first, only when the answer is switched on', () => {
    const src = overviewSrc();
    assert.match(src, /\{seen\?\.on \? <Step className=\" before\" label=\"Impressions\"[^\n]*of=\"came to store\"[^\n]*: null\}\r?\n\s*\{STEPS\.map/);
    assert.match(src, /\{seen\?\.on \? <SmallStep label=\"Impressions\"[^\n]*of=\"came to store\"\/> : null\}\r?\n\s*\{STEPS\.map/);
    assert.match(src, /const seenShare = \(s\) => \(s\.click_rate !== null \? pct\(s\.click_rate, 1\) : null\);/);
    assert.match(src, /width=\{seen\.click_rate\}/);   // the bar says what the figure says, no longer always full
    // clicks and landing page views out of showings are not a CTR (owner, 19 Dec 2026), here or on Drop points
    assert.doesNotMatch(src.replace(/\/\*[\s\S]*?\*\//g, ''), /CTR/);
    assert.match(readFileSync(new URL('../src/components/croDropPoints.jsx', import.meta.url), 'utf8'), /showings led to a visit<\/span>/);
    // why its numbers differ from Ads Manager's
    assert.match(src, /Shopify's figures for all visitors\. Ads Manager counts only visitors from ads, so its numbers are different\./);
    // Google comes late: on "Yesterday" it says "not in yet", never a bare 0; no date line when Google was not read
    assert.match(src, /const notInYet = \(x, s\) => x\.key === 'search' && x\.read && s\.search_to && !x\.impressions;/);
    // the split by source is behind the title's info mark; the box itself names only a source that is still missing
    assert.match(src, /JOURNEY_INFO \+ \(seen\?\.on \? ` \$\{seenDetail\(seen\)\}` : ''\)/);
    assert.match(src, /export const seenNote = \(s\) => s\.sources\.filter\(\(x\) => !x\.read \|\| notInYet\(x, s\)\)\.map\(\(x\) => seenSourceText\(x, s\)\)\.join\(' · '\) \|\| 'Before the store';/);
    assert.doesNotMatch(src, /<span className="muted xs">Google comes 2-3 days late/);
    // the card says "Google" and "late"; the info mark names blog pages and says "not in yet", then the day Google reaches
    assert.match(src, /const name = x\.key === 'ads' \? 'Meta' : full && s\.search_pages !== 'all' \? 'Google \(blog pages\)' : 'Google';/);
    assert.match(src, /if \(!x\.read\) return `\$\{name\} not read`;\r?\n\s*if \(notInYet\(x, s\)\) return `\$\{name\} \$\{full \? 'not in yet' : 'late'\}`;/);
    assert.match(src, /const late = s\.search_to && googleRead \? ` Google comes 2-3 days late: in up to \$\{fmtDay\(s\.search_to\)\}\.` : '';/);
    assert.match(src, /return `\$\{s\.sources\.map\(\(x\) => seenSourceText\(x, s, true\)\)\.join\(' · '\)\}\.\$\{late\}`;/);
    // Best hours: small fixed boxes, the card no longer stretched to the one beside it (owner, 17 Dec 2026)
    const css = readFileSync(new URL('../src/app/globals.css', import.meta.url), 'utf8');
    assert.match(css, /\.ov-stack \{ gap: 18px; \}/);
    // alone in its column (Best pages now moved into Top pages, 19 Dec 2026) it grows, and its day rows grow with it (reviewer, 17 Dec 2026)
    assert.match(css, /\.ov-stack > \.ov-heat-card:last-child \.hm-row \+ \.hm-row \{ flex: 1 1 auto; align-items: stretch; \}/);
    assert.match(css, /\.ov-stack > \.ov-heat-card:last-child \.hm-row \+ \.hm-row \.hm-c \{ height: auto; min-height: 16px; \}/);
    assert.match(css, /\.ov-stack > \.ov-heat-card:last-child \.heatmap-wrap \{ flex: 1 1 auto; display: flex; \}/);
    assert.doesNotMatch(css, /\.ov-heat-card \{|\.ov-two > \.ov-heat-card/);   // not stretched, not cut short
    assert.doesNotMatch(css, /\.ov-heat-card \.hm-row \+ \.hm-row/);
    assert.match(css, /\.hm-c \{ display: block; height: 16px;/);
    // no figure from any source (Google not in yet, Meta not read): a dash, not a 0
    assert.match(src, /export const seenCount = \(s\) => \(s\.sources\.some\(\(x\) => x\.read && !notInYet\(x, s\)\) \? fmtInt\(s\.impressions\) : '—'\);/);
    assert.equal(src.match(/count=\{seenCount\(seen\)\}/g).length, 2);   // the CRO page's box and Home's
    const page = readFileSync(new URL('../src/views/Cro.jsx', import.meta.url), 'utf8');
    assert.match(page, /seen: `\/cro\/journey-seen\$\{qs\(wanted\)\}`,/);
    // under the day strip, above the three cards (owner, 19 Dec 2026), and on its own when the sales report failed
    assert.match(page, /const journey = \(<JourneyCard t=\{conv\.data\?\.total\} seen=\{seen\.data\}\r?\n[^\n]*onTab\('conversion'\)\}>See full funnel →<\/button>\}\/>\);/);
    const strip = page.indexOf('<DayStrip days'), card = page.indexOf('{journey}'), trio = page.indexOf('<div className="ov-trio">');
    assert.ok(strip > 0 && strip < card && card < trio, 'strip, journey, three cards');
    assert.match(page, /\{q\.error \? journey : null\}/);
    assert.match(page, /const all = \[[^\]]*, bounce, seen\];/);
});

const day = (sessions, added_to_cart, reached_checkout, completed_checkout) => ({ sessions, added_to_cart, reached_checkout, completed_checkout });

test('Shopper journey: the answer in one line, the losses and where the biggest one is (30 Dec 2026)', () => {
    // the figures of the picture that was agreed
    const a = cro.journeyAnswer(day(20466, 1277, 842, 550));
    assert.equal(a.text, 'Out of 100 visitors, 6 add to cart and about 3 buy.');
    assert.equal(a.loss, 'Biggest loss: 19,189 visitors never add to cart.');
    assert.deepEqual([a.left, a.worst], [{ v: 19189, c: 435, k: 292 }, 'v']);
    // red follows the biggest loss, it is not fixed on Sessions
    assert.equal(cro.journeyAnswer(day(1000, 900, 200, 150)).loss, 'Biggest loss: 700 carts never reach checkout.');
    assert.equal(cro.journeyAnswer(day(1000, 900, 850, 100)).worst, 'k');
});

test('Shopper journey: the card draws the answer, each loss, and red on the step the answer names', () => {
    const src = overviewSrc();
    assert.match(src, /<p className="ov-journey-answer">\{answer\.text\}\{answer\.loss \? <> <b>\{answer\.loss\}<\/b><\/> : null\}<\/p>/);
    assert.match(src, /className=\{s\.k === answer\.worst \? ' worst' : ''\}/);
    assert.match(src, /`\$\{fmtInt\(answer\.left\[s\.k\]\)\} left`/);
    const css = readFileSync(new URL('../src/app/globals.css', import.meta.url), 'utf8');
    assert.match(css, /\.ov-journey \.worst \.ov-step-note \{[^}]*color: var\(--crit\)/);
});

test('Shopper journey: the answer at the edges: none, one, fewer than one in 100, few visits, nobody lost', () => {
    const text = (...d) => cro.journeyAnswer(day(...d)).text;
    assert.equal(text(1000, 0, 0, 0), 'Out of 100 visitors, none add to cart and none buy.');
    assert.equal(text(1000, 14, 12, 10), 'Out of 100 visitors, 1 adds to cart and about 1 buys.');
    assert.equal(text(1000, 9, 7, 5), 'Out of 100 visitors, fewer than 1 adds to cart and fewer than 1 buys.');
    assert.equal(text(100, 7, 3, 2), 'Out of 100 visitors, 7 add to cart and about 2 buy.');
    assert.equal(text(99, 7, 3, 2), 'Out of 99 visitors, 7 added to cart and 2 bought.');   // too few for "out of 100"
    assert.equal(cro.journeyAnswer(day(1, 0, 0, 0)).loss, 'Biggest loss: 1 visitor never adds to cart.');
    assert.deepEqual([cro.journeyAnswer(day(5, 5, 5, 5)).worst, cro.journeyAnswer(day(5, 5, 5, 5)).loss], [null, null]);
    assert.equal(cro.journeyAnswer(day(5, 5, 6, 5)).left.c, 0);   // more checkouts than carts (Shop Pay): never a minus
});

test('Top pages: one table, Most visited and Best converting, five pages each (owner, 19 Dec 2026)', async () => {
    const src = overviewSrc();
    assert.match(src, /const PAGE_LISTS = \[\{ key: 'top', label: 'Most visited' \}, \{ key: 'best', label: 'Best converting' \}\];/);
    assert.match(src, /useState\('top'\)/);
    assert.match(src, /const rows = d\[list\] \?\? \[\];/);
    const table = src.slice(src.indexOf('<table className="ov-pages">'), src.indexOf('</table>', src.indexOf('<table className="ov-pages">')));
    assert.deepEqual([...table.matchAll(/<th [^>]*>([^<]+)<\/th>/g)].map((m) => m[1]), ['Page', 'Sessions', 'Bounce rate', 'Add to cart rate', 'Conv. rate', 'Change']);
    const order = ['pageName(p.path)', 'fmtInt(p.sessions)', 'pct(p.bounce_rate, 1)', 'pct(p.added_to_cart_rate, 1)', 'pct(p.conversion_rate, 1)', 'v={p.conversion_change_pts}'].map((x) => table.indexOf(x));
    assert.ok(order.every((at, n) => at > 0 && (!n || at > order[n - 1])), 'each figure under its own heading');
    // the store's bounce rate stays above the table; no page with a sale yet says so
    assert.match(src, /Store bounce rate <b/);
    assert.match(src, /No page has \{fmtInt\(d\.min_sessions\)\} sessions and a purchase in these days yet\./);
    // the front page reads "Homepage" (owner: "page ka name he nhi aa raha")
    assert.match(src, /export const pageName = \(path\) => \(path === '\/' \? 'Homepage' : path\);/);
    const styles = readFileSync(new URL('../src/app/globals.css', import.meta.url), 'utf8');
    // one line per page; on a phone the address has its own line, the figures under it
    assert.match(styles, /\.ov-page-path \{ width: 100%; max-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; \}/);
    assert.match(styles, /\.ov-pages tr > :first-child \{ grid-column: 1 \/ -1; \}/);
    assert.match(styles, /\.ov-page-path \{ max-width: none; white-space: normal; overflow-wrap: anywhere; \}/);
    const page = readFileSync(new URL('../src/views/Cro.jsx', import.meta.url), 'utf8');
    assert.match(page, /<div className="col ov-stack"><HeatmapCard q=\{heat\}\/><\/div>\r?\n\s*<TrendsRow q=\{trends\}\/>/);
    assert.doesNotMatch(page, /BestPagesCard|LandingBounceCard|best-pages|\/cro\/best/);
    resetDemo();
    const r = await demoRequest('GET', '/cro/landing-bounce?brand=ridhi');
    assert.equal(r.best.length, 5);
    const rates = r.best.map((x) => x.conversion_rate);
    assert.deepEqual(rates, [...rates].sort((a, b) => b - a));
    assert.ok(r.best.every((x) => x.conversion_rate > 0 && x.sessions >= r.min_sessions));
});

test('Impressions demo answer: the shape of service.journey_seen, Google late, clicks a share of showings', async () => {
    resetDemo();
    const r = await demoRequest('GET', '/cro/journey-seen?brand=ridhi&from=2026-01-01&to=2099-01-01');
    assert.equal(r.on, true);
    assert.deepEqual(r.sources.map((x) => x.key), ['search', 'ads']);
    assert.equal(r.impressions, r.sources[0].impressions + r.sources[1].impressions);
    assert.equal(r.clicks, r.sources[0].clicks + r.sources[1].clicks);
    assert.ok(r.impressions > 0 && r.click_rate > 0 && r.click_rate < 100);
    assert.ok(r.search_to && r.search_to < r.window.to);   // Google 3 days late in the demo
    const day = await demoRequest('GET', `/cro/journey-seen?brand=ridhi&from=${r.window.to}&to=${r.window.to}`);
    assert.equal(day.sources[0].impressions, 0);           // the last day: Google not in yet
    assert.ok(day.sources[1].impressions > 0);
});
