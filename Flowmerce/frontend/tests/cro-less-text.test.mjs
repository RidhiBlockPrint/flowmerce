// Run with: node --test tests/cro-less-text.test.mjs   (from the frontend folder; no packages needed)
// CRO: less text, same design (owner, 30 Dec 2026, after the managers' meeting): no subtitle that repeats its title, one
// sentence of reason with the rest in its fold, and the explanations behind the info mark. What a person must not miss
// (approvals, stale checks, missing data) stays on the page.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { afterFirst, firstSentence } from '../src/lib/cro.js';

const code = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
const cro = code('views/Cro.jsx');
const comp = (n) => code(`components/${n}.jsx`);
/** The code without what the info marks hold: the words that show on the page. */
const shown = (src) => src.replace(/<InfoMark text=(\{`[\s\S]*?`(\.trim\(\))?\}|"[^"]*"|\{[^{}]*\})\/>/g, '');

test('a reason splits into its first sentence and the rest, and nothing is lost', () => {
    const why = 'Cyber Monday is over, but this code still works. In the last 7 days 96 of 287 orders used it. Our offer is XMAS15.';
    assert.equal(firstSentence(why), 'Cyber Monday is over, but this code still works.');
    assert.equal(afterFirst(why), 'In the last 7 days 96 of 287 orders used it. Our offer is XMAS15.');
    assert.equal(`${firstSentence(why)} ${afterFirst(why)}`, why);
    assert.equal(firstSentence('It converts at 1.35% now'), 'It converts at 1.35% now');   // a decimal point ends nothing
    assert.equal(afterFirst('One sentence only.'), '');
    assert.equal(afterFirst('  Spaces first. Then more. '), 'Then more.');
    // a heading quoted from the page is never cut in half (found in review, 30 Dec 2026)
    const quoted = 'The main photo says "Cyber Monday is here! Up to 30% off". Cyber Monday is over.';
    assert.equal(firstSentence(quoted), 'The main photo says "Cyber Monday is here! Up to 30% off".');
    assert.equal(afterFirst(quoted), 'Cyber Monday is over.');
    assert.equal(firstSentence('It says “Sale! Now on.” Change it.'), 'It says “Sale! Now on.”');
    assert.equal(firstSentence('A 60" cloth. It sells.'), 'A 60" cloth. It sells.');   // never closed: all of it
    for (const none of [null, undefined, '']) assert.deepEqual([firstSentence(none), afterFirst(none)], ['', '']);
});

test('Quick fixes: a folded line with one sentence of why, everything else inside, the rules behind the info mark', () => {
    const d = comp('croDecisions');
    const row = d.slice(d.indexOf('function Decision('));
    const [line, inside] = row.split('</summary>');
    assert.match(line, /<b>\{x\.title\}<\/b><span>\{firstSentence\(x\.why\)\}<\/span>/);
    assert.match(line, /Ask manager/);
    assert.match(line, /Do this first/);
    assert.doesNotMatch(line, /<Button|SetAsideBar/);   // the buttons wait inside
    for (const kept of [/<b>Why:<\/b> \{afterFirst\(x\.why\)\}/, /<b>Not sure yet:<\/b> \{x\.unsure\}/, /x\.steps\.map/, /Seen on \{fmtDay\(x\.seen\)\}, not checked since\./, /<SetAsideBar /, /<b>Who:<\/b>/])
        assert.match(inside, kept);
    assert.doesNotMatch(row, /<details[^>]* open/);
    assert.match(d, /Could not be checked now:/);
    assert.match(d, /<InfoMark text=\{ABOUT\}\/>/);
    assert.match(d, /const ABOUT = 'Flowmerce does not change the store\./);
});

test('the plan\'s actions start folded, with "Check first" and the whole diagnosis inside', () => {
    assert.doesNotMatch(cro, /open=\{i === 0/);
    assert.match(cro, /<span className="act2-line">\{firstSentence\(a\.diagnosis\)\}<\/span>/);   // the reason in one line, in sight while folded
    assert.match(cro, /\{a\.confidence === 'Low' \? /);   // the tags are inside, but not this warning
    assert.match(cro, /afterFirst\(a\.diagnosis\) \? <p className="act2-math">\{afterFirst\(a\.diagnosis\)\}<\/p>/);
    assert.match(cro, /<b>Check first:<\/b> \{a\.assumptions\}/);
    // Claude warns about too few orders in the summary, so all of it shows
    assert.match(cro, /<p className="act-summary">\{plan\.summary\}<\/p>/);
});

test('sentences that repeat or explain are not on the page', () => {
    const page = shown([cro, ...['croHomepage', 'croPageClicks', 'croPageChanges', 'croSiteHealth', 'croCompetitors', 'croGoalPace', 'croInterest', 'croTasks'].map(comp)].join('\n'));
    for (const gone of ['How visitors become orders, and what to do next', 'Most figures here match Shopify Analytics', 'Did our homepage changes work?',
        'is not a fair test', 'GA4 counts the page opened next', 'Every brand, ours included', 'Click a page for its deep dive', 'Click an action to open'])
        assert.ok(!page.includes(gone), gone);
});

test('the chosen days are said once: on the picker, and again only where a report has other days', () => {
    const bar = comp('cro').match(/export function RangeBar[\s\S]*?\n\}/)[0];
    assert.doesNotMatch(bar, /fmtDate|rangeDays/);
    assert.match(bar, /value\.to >= today \? <div className="muted small">Today is still running/);
    assert.match(comp('croDates'), /title=\{fmtSpan\(value\.from, value\.to\)\}/);   // the exact dates stay one hover away
    assert.doesNotMatch(cro, /period_label/);
    assert.equal(cro.match(/<WindowNote [^>]*extra=/g).length, 1);   // Sales says other days in its first card only
    assert.match(cro, /const context = d\.window\.to === rq\.to \? null : /);
    assert.match(cro, /\{d\.window\.to === to \? null : <span className="cro-ctx">/);
    assert.match(cro, /differs \? `Shopify figures for \$\{span\(w\.from, w\.to\)\} \(today is not complete yet\)`/);
    assert.match(comp('croOverview'), /d\.window && d\.window\.to !== to \? <p/);
    assert.match(comp('croJourney'), /sub=\{j\.period\.from === rq\.from && j\.period\.to === rq\.to \? null : /);
});

test('Orders: the day letters stand under their own columns, also in the small top row', () => {
    const css = readFileSync(new URL('../src/app/globals.css', import.meta.url), 'utf8');
    const px = (sel, prop) => css.match(new RegExp(`(?:^|[}\\n] ?)${sel.replaceAll('.', '\\.')} \\{[^}]*\\b${prop}: (\\d+)px`))?.[1];
    for (const top of ['', '.ov-trio ']) {
        assert.ok(px(`${top}.ov-bcol`, 'width'), top);
        assert.equal(px(`${top}.ov-bdays span`, 'width'), px(`${top}.ov-bcol`, 'width'));
        assert.equal(px(`${top}.ov-bdays`, 'gap'), px(`${top}.ov-blocks`, 'gap'));
    }
});

test('the explanations are kept behind info marks, not lost', () => {
    assert.match(comp('croHomepage'), /<InfoMark text="Each change is checked for 14 days[^"]*is not a fair test/);
    assert.match(comp('croPageChanges'), /<InfoMark text=\{`Each page we changed[^`]*is not a fair test/);
    assert.match(comp('croBundles'), /<InfoMark text="Cancelled orders are left out\."/);
    assert.match(comp('croJourney'), /<InfoMark text="On a product page the product view rate is always near 100%/);
    assert.match(comp('croSiteHealth'), /'Also measured, not compared with competitors'/);
    assert.match(comp('croGoalPace'), /<InfoMark text=\{`Sales so far ÷ the share of the month/);
    assert.match(comp('croSiteHealth'), /<InfoMark text=\{`\$\{MEASURES\[k\]\.name\}\. \$\{MEASURES\[k\]\.shoppers\}`\}\/>/);
    assert.match(comp('croCompetitors'), /Every brand, ours included, is measured the same way/);
});
