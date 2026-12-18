// Run with: node --test tests/cro-speed.test.mjs   (from the frontend folder; no packages needed)
// CRO Site health in plain words (owner, 10 Dec 2026): the one place for speed words (lib/speed.js), figures next to
// a limit never rounded onto the wrong side, change and fix lines, and the demo answer the tab reads.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { DEVICES, FIELD_KEYS, LAB_KEYS, MEASURES, RATING, SCORE_WORDS, TAP_STATE, benchAdvice, benchAnswer, benchFigure, bestNames, changeText, fixText, fmtMeasure, fmtSeconds, fmtShift, goodIs, judgeFrom, limitText, ordinal, placeText, rivalsText, sayMeasure, tapAnswer } from '../src/lib/speed.js';
import { RATING as CRO_RATING, VITALS, fmtVital } from '../src/lib/cro.js';
import { demoRequest } from '../src/demo/index.js';

test('every measurement has plain words, Google\'s full name and a line for shoppers', () => {
    for (const k of [...FIELD_KEYS, ...LAB_KEYS]) {
        const m = MEASURES[k];
        assert.ok(m.label && m.name && m.shoppers, k);
    }
    assert.deepEqual(FIELD_KEYS, ['lcp', 'inp', 'cls', 'fcp', 'ttfb']);
    assert.ok(LAB_KEYS.every((k) => FIELD_KEYS.includes(k) || MEASURES[k].lab));
});

test('the owner\'s sentences', () => {
    assert.equal(sayMeasure('lcp', 2100), 'Main content shows in 2.10 s');
    assert.equal(sayMeasure('inp', 200), 'Page reacts to a tap in 0.20 s');
    assert.equal(sayMeasure('cls', 0.16), 'Page jumps while loading: 0.16');
    assert.equal(sayMeasure('cls', 0), 'Page jumps while loading: none');
    assert.equal(sayMeasure('nope', 1), '');
});

test('figures round up, so one just over a limit never shows as the limit (2.5 s, 4.0 s, 0.1, 0.25)', () => {
    assert.equal(fmtSeconds(2500), '2.50 s');   // exactly the limit: good, and shown as the limit
    assert.equal(fmtSeconds(2501), '2.51 s');   // rated "needs work": must not read 2.50 s
    assert.equal(fmtSeconds(2505), '2.51 s');   // 2.505.toFixed(2) would give 2.50
    assert.equal(fmtSeconds(2499), '2.50 s');   // good, and not above the limit
    assert.equal(fmtSeconds(4000), '4.00 s');
    assert.equal(fmtSeconds(4001), '4.01 s');
    assert.equal(fmtSeconds(200), '0.20 s');
    assert.equal(fmtSeconds(201), '0.21 s');
    assert.equal(fmtSeconds(4126.4), '4.13 s');
    assert.equal(fmtSeconds(1100), '1.10 s');   // 1.1 * 100 is 110.00000000000001 in JavaScript
    assert.equal(fmtShift(0.07), '0.07');       // 0.07 * 100 is 7.000000000000001
    assert.equal(fmtShift(0.101), '0.11');
    assert.equal(fmtShift(0.251), '0.26');
    assert.equal(fmtShift('0.10'), '0.10');      // Google sends CLS as text
    assert.equal(fmtSeconds(0), '0.00 s');
    assert.equal(fmtSeconds(null), '—');
    assert.equal(fmtSeconds(undefined), '—');
    assert.equal(fmtSeconds('x'), '—');
    assert.equal(fmtSeconds(''), '—');
    assert.equal(fmtShift(0.1), '0.10');
    assert.equal(fmtShift(0.25), '0.25');
    assert.equal(fmtShift(null), '—');
    assert.equal(fmtMeasure('cls', 0.123), '0.13');
    assert.equal(fmtMeasure('ttfb', 695), '0.70 s');
    assert.equal(fmtMeasure('ttfb', 800), '0.80 s');
    assert.equal(fmtMeasure('fcp', 1800), '1.80 s');
});

test('the limits line comes from the server\'s limits, and nothing without them', () => {
    const limits = { lcp: { good: 2500, poor: 4000 }, cls: { good: 0.1, poor: 0.25 } };
    assert.equal(limitText('lcp', limits), 'Good: 2.50 s or less · poor above 4.00 s');
    assert.equal(limitText('cls', limits), 'Good: 0.10 or less · poor above 0.25');
    assert.equal(limitText('tbt', limits), '');
    assert.equal(limitText('lcp', undefined), '');
});

test('a change says slower or faster, more or less jumping, and nothing without a comparison', () => {
    assert.equal(changeText('lcp', 120), '0.12 s slower than before');
    assert.equal(changeText('inp', -12), '0.01 s faster than before');   // a change rounds to the nearest
    assert.equal(changeText('cls', 0.02), '0.02 more jumping than before');
    assert.equal(changeText('cls', -0.05), '0.05 less jumping than before');
    assert.equal(changeText('lcp', 0), 'no change vs before');
    assert.equal(changeText('inp', -4), '4 ms faster than before');    // never "0.00 s faster"
    assert.equal(changeText('lcp', 4), '4 ms slower than before');
    assert.equal(changeText('lcp', 5), '0.01 s slower than before');
    assert.equal(changeText('cls', 0.001), 'under 0.01 more jumping than before');
    assert.equal(changeText('lcp', null), null);
    assert.equal(changeText('lcp', undefined), null);
});

test('a fix reads in plain words with Google\'s biggest single saving, never the savings added up', () => {
    assert.equal(fixText({ id: 'image-delivery-insight', title: 'Improve image delivery', savings: { LCP: 150 } }),
        "Photos are bigger than they need to be · Google's estimate: main content could show about 0.15 s sooner");
    assert.equal(fixText({ id: 'x', title: 'Render blocking', savings: { LCP: 300, FCP: 300, TBT: 100 } }),
        "Render blocking · Google's estimate: main content could show about 0.30 s sooner");
    assert.equal(fixText({ id: 'bootup-time', savings: { TBT: 1200, CLS: 0.2 } }),
        "Scripts take too long to run (often apps and tracking tags) · Google's estimate: page could be busy about 1.20 s less");
    assert.equal(fixText({ id: 'new-audit', title: "Google's own words", savings: {} }), "Google's own words");
    assert.equal(fixText({}), 'A fix Google suggests');
});

test('ratings and lab score words cover Google\'s three bands; phones come first', () => {
    for (const k of ['good', 'needs_improvement', 'poor']) assert.ok(RATING[k].label && RATING[k].lane && SCORE_WORDS[k], k);
    assert.deepEqual(DEVICES.map((d) => d.key), ['mobile', 'desktop']);
});

test('the Overview\'s speed words are the same ones, still importable from lib/cro', () => {
    assert.equal(CRO_RATING, RATING);
    assert.deepEqual(VITALS.map((v) => v.key), ['lcp', 'inp', 'cls']);
    assert.equal(fmtVital('lcp', 1416), '1.42 s');
    assert.equal(fmtVital('lcp', 2504), '2.51 s');   // the tables round up too: rated "needs work", not shown as 2.50
    assert.equal(fmtVital('cls', 0.101), '0.11');
    assert.equal(fmtVital('cls', 0.1), '0.10');
    assert.equal(fmtVital('inp', 200), '200 ms');
});

test('the demo Site health answer has what the tab reads: five measures, lab tests and the Chrome report', async () => {
    const d = await demoRequest('GET', '/cro/site-health?brand=ridhi&from=2026-11-10&to=2026-12-07&compare=previous');
    const phone = d.devices.Mobile;
    for (const k of FIELD_KEYS) assert.ok(phone[k] && 'p75' in phone[k] && 'rating' in phone[k], k);
    assert.ok(phone.lcp_median > 0 && phone.lcp_median < phone.lcp.p75);
    for (const k of FIELD_KEYS) assert.ok(d.limits[k].good < d.limits[k].poor, k);
    assert.equal(phone.inp.rating, 'needs_improvement');     // 218 ms
    const pages = d.speed.lab.pages;
    assert.equal(pages[0].path, '/');
    assert.equal(pages[0].devices.mobile.status, 'did_not_finish');
    assert.ok(pages.every((p) => p.devices.mobile && p.devices.desktop));
    assert.equal(d.speed.field.desktop.status, 'ok');
    assert.deepEqual(d.speed_notes, {});
});

test('the speed tile and tables speak plain words: no LCP, INP or CLS on screen (owner, 11 Dec 2026)', async () => {
    const { plainVital } = await import('../src/lib/speed.js');
    for (const v of VITALS) {
        assert.ok(v.short && !/\b(LCP|INP|CLS)\b/.test(v.short), `${v.key} has a plain short label`);
        assert.ok(!/\b(LCP|INP|CLS)\b/.test(v.label), `${v.key} label has no abbreviation`);
        assert.ok(v.help.includes(v.key.toUpperCase()), `Google's name stays in the hover text for ${v.key}`);
    }
    // Times in seconds, rounded up like every speed figure; a tap's milliseconds become seconds too.
    assert.equal(plainVital('lcp', 1466), '1.47 s');
    assert.equal(plainVital('inp', 152), '0.16 s');
    assert.equal(plainVital('inp', 200), '0.20 s');   // exactly Google's limit stays on the good side
    // A page's jumps as a word from its rating; the number only when there is no rating.
    assert.equal(plainVital('cls', 0, 'good'), 'Hardly');
    assert.equal(plainVital('cls', 0.15, 'needs_improvement'), 'A bit');
    assert.equal(plainVital('cls', 0.3, 'poor'), 'A lot');
    assert.equal(plainVital('cls', 0.123, undefined), '0.13');
    assert.equal(plainVital('lcp', null, 'good'), '—');
});

// "Us against the benchmark" (owner, 18 Dec 2026; docs/plans/cro-speed-benchmark.md)
const LIMITS = { lcp: { good: 2500, poor: 4000 }, inp: { good: 200, poor: 500 }, cls: { good: 0.1, poor: 0.25 }, fcp: { good: 1800, poor: 3000 }, ttfb: { good: 800, poor: 1800 } };
const bench = (over) => ({ good: 5, of: 6, fix: { device: 'mobile', key: 'inp' }, rows: [{ device: 'desktop', key: 'inp', us: 131 }, { device: 'mobile', key: 'inp', us: 228 }], ...over });

test('the benchmark answer says how many figures are good and what to fix first, with our figure and the limit', () => {
    assert.equal(benchAnswer(bench(), LIMITS), '5 of 6 main figures are good. Fix first: on phones, the page reacts to a tap in 228 ms; good is 200 ms or less.');
    assert.equal(benchAnswer(bench({ good: 1, of: 3, fix: { device: 'desktop', key: 'lcp' }, rows: [{ device: 'desktop', key: 'lcp', us: 2501 }] }), LIMITS),
        '1 of 3 main figures is good. Fix first: on computers, the main content shows in 2.51 s; good is 2.50 s or less.');
    assert.match(benchAnswer(bench({ fix: { device: 'mobile', key: 'cls' }, rows: [{ device: 'mobile', key: 'cls', us: 0.3 }] }), LIMITS), /the page jumps while loading by 0\.30; good is 0\.10 or less\.$/);
    assert.equal(benchAnswer(bench({ good: 6, fix: null }), LIMITS), 'All 6 main figures are good.');
    assert.equal(benchAnswer(bench({ good: 1, of: 1, fix: null }), LIMITS), 'The one main figure Google has is good.');
    assert.equal(benchAnswer(bench({ good: 0, of: 0, fix: null, rows: [] }), LIMITS), 'Google has too few Chrome page loads to judge the store yet.');
});

test('benchmark figures: a tap in whole milliseconds and never rounded onto the good side', () => {
    assert.equal(benchFigure('inp', 200), '200 ms');
    assert.equal(benchFigure('inp', 200.2), '201 ms');
    assert.equal(benchFigure('lcp', 890), '0.89 s');
    assert.equal(benchFigure('cls', 0), '0.00');   // "none" beside a name would read as no competitor
    assert.equal(benchFigure('cls', 0.101), '0.11');
    assert.equal(benchFigure('inp', null), '—');
    assert.equal(goodIs('inp', LIMITS), '200 ms or less');
    assert.equal(goodIs('cls', LIMITS), '0.10 or less');
    assert.equal(goodIs('lcp', undefined), '');
});

test('our place and the best competitor in words', () => {
    assert.deepEqual([1, 2, 3, 4, 11, 12, 13, 21, 22, 101, 111].map(ordinal), ['1st', '2nd', '3rd', '4th', '11th', '12th', '13th', '21st', '22nd', '101st', '111th']);
    assert.equal(placeText({ place: 5, place_of: 6 }), '5th of 6');
    assert.equal(placeText({ place: null, place_of: null }), '');
    assert.equal(bestNames(['Pomegranate']), 'Pomegranate');
    assert.equal(bestNames(['John Robshaw', 'Les Indiennes', 'Saffron Marigold']), 'John Robshaw and 2 more');
    assert.equal(bestNames([]), '');
});

test('advice only for a figure that is not good; phone taps point to the section below only when it is there', () => {
    assert.equal(benchAdvice({ key: 'inp', device: 'mobile', rating: 'good' }, { tap: true }), null);
    assert.equal(benchAdvice({ key: 'inp', device: 'mobile', rating: null }, { tap: true }), null);
    const tapAdvice = (device, tap) => benchAdvice({ key: 'inp', device, rating: 'needs_improvement' }, { tap });
    assert.match(tapAdvice('mobile', true), /Why taps are slow on phones/);
    assert.doesNotMatch(tapAdvice('mobile', false), /Why taps/);
    assert.doesNotMatch(tapAdvice('desktop', true), /Why taps/);
    for (const key of FIELD_KEYS) assert.ok(benchAdvice({ key, device: 'desktop', rating: 'poor' }), key);
    const lcp = { key: 'lcp', device: 'mobile', rating: 'poor' };
    assert.match(benchAdvice(lcp, { lab: true }), /The lab test below/);
    assert.doesNotMatch(benchAdvice(lcp, { tap: true }), /lab test/);   // never points to a card that is not there
});

test('the info mark says whose figures and from when, also for one brand or none with a figure', () => {
    const day = (d) => `<${d}>`;
    assert.equal(rivalsText({ competitors: 5, competitors_to: '2026-12-12' }, day), ' Competitors: the same record, 28 days to <2026-12-12>, for the 5 brands ticked "compare speed" on Competitors. Our place counts only those with a figure.');
    assert.match(rivalsText({ competitors: 1, competitors_to: null }, day), /^ Competitors: the same record, for the 1 brand ticked/);
    assert.equal(rivalsText({ competitors: 0, competitors_to: null }, day), '');
    assert.equal(rivalsText({ competitors: null, competitors_to: null }, day), '');
});

test('the demo benchmark agrees with itself and with the demo Chrome report', async () => {
    const d = await demoRequest('GET', '/cro/site-health?brand=ridhi');
    const b = d.benchmark;
    const main = b.rows.filter((r) => r.main);
    assert.deepEqual([b.good, b.of], [main.filter((r) => r.rating === 'good').length, main.length]);
    for (const r of b.rows) assert.equal(r.us, d.speed.field[r.device][r.key].p75, `${r.device} ${r.key}`);
    assert.match(benchAnswer(b, d.limits), /^5 of 6 .* on phones, the page reacts to a tap in 218 ms/);
});

// "Why taps are slow on phones" (owner, 16 Dec 2026; docs/plans/cro-tap-checks.md)
const tap = (inp, competitors = { with_figure: 0, faster: 0 }) => ({ inp, goal: 200, competitors });

test('the tap answer says our figure against Google\'s 200 ms and how many competitors are faster', () => {
    assert.match(tapAnswer(tap(225, { with_figure: 4, faster: 4 })), /^On phones, our pages react to a tap in 225 ms; good is 200 ms or less\. All 4 competitors we track with a figure are faster\./);
    assert.match(tapAnswer(tap(225, { with_figure: 4, faster: 1 })), / 1 of the 4 competitors we track with a figure is faster\./);
    assert.match(tapAnswer(tap(225, { with_figure: 4, faster: 0 })), / 0 of the 4 competitors .* are faster\./);
    assert.match(tapAnswer(tap(200)), /in 200 ms; that is good\. \(Google/);   // exactly the limit is good
    assert.doesNotMatch(tapAnswer(tap(225)), /competitors/);                       // none with a figure: not mentioned
    assert.equal(tapAnswer(tap(null)), 'Google has no phone tap figure for the store yet.');
});

test('a fix marked Done is judged 28 days later, across a month and a year end', () => {
    assert.equal(judgeFrom('2026-12-18'), '2027-01-15');
    assert.equal(judgeFrom('2027-02-01'), '2027-03-01');
    assert.equal(judgeFrom('2028-02-01'), '2028-02-29');   // a leap year
});

test('every checklist state has a word, never colour alone', () => {
    assert.deepEqual(Object.keys(TAP_STATE), ['red', 'amber']);
    for (const s of Object.values(TAP_STATE)) assert.ok(s.label && s.lane);
});

test('the demo Site health has the tap section: red items first, each reason with where and who', async () => {
    const d = await demoRequest('GET', '/cro/site-health?brand=ridhi');
    const t = d.tap;
    assert.ok(t.inp > t.goal && t.trend.length > 1);
    assert.equal(t.items[0].state, 'red');
    assert.ok(t.items.every((i) => i.key.startsWith('tap_check:') && i.reasons.every((r) => r.fix && r.where && r.who)));
    assert.ok(t.tools.some((x) => x.needed) && t.tools.some((x) => !x.needed));
});

