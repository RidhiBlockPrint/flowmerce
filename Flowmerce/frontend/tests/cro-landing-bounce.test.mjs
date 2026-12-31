// Run with: node --test tests/cro-landing-bounce.test.mjs   (from the frontend folder; no packages needed)
// CRO Overview › Top pages (owner, 19 Dec 2026; "Bounce rate" of 14 Dec and "Best pages now" of 17 Dec in one table): the
// Overview asks for it in its one combined request, and the demo answers in the shape of /api/cro/landing-bounce.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const get = (p) => demoRequest('GET', p);
const cro = readFileSync(new URL('../src/views/Cro.jsx', import.meta.url), 'utf8');
const overview = readFileSync(new URL('../src/components/croOverview.jsx', import.meta.url), 'utf8');

test('the Overview reads the card in its one combined request, for the chosen days', () => {
    assert.match(cro, /bounce: `\/cro\/landing-bounce\$\{qs\(wanted\)\}`/);
    // the card waits with the rest, so the page changes at once
    assert.match(cro, /const all = \[[^\]]*\bbounce, seen\]/);
    // one card reads it, opening the Landing pages tab
    assert.match(cro, /<TopPagesCard q=\{bounce\} to=\{rq\.to\} onOpen=\{\(\) => onTab\('landing'\)\}\/>/);
    assert.equal((cro.match(/q=\{bounce\}/g) ?? []).length, 1);
});

test('the card text is 14 px or more', () => {
    const start = overview.indexOf('export function TopPagesCard');
    const end = overview.indexOf('/* ------------------------------------------------------------------ best hours */');
    const card = overview.slice(start, end);
    assert.ok(start > 0 && end > start);
    for (const m of card.matchAll(/fontSize: (\d+)/g)) assert.ok(Number(m[1]) >= 14, `fontSize ${m[1]}`);
    assert.doesNotMatch(card, /className="[^"]*\b(xs|small)\b/);
});

test('the card says when the days before could not be read, and shows its dates', () => {
    const start = overview.indexOf('export function TopPagesCard');
    const card = overview.slice(start, start + 6000);
    assert.match(card, /d\.errors\?\.pages_prev \? <p[^>]*>No change shown: Shopify did not answer/);
    assert.match(card, /daysText\(d\.window\.from, d\.window\.to\)/);
    assert.match(overview, /const daysText = \(from, to\) => \(from === to \? fmtDay\(from\)/);
});

test('the demo answers in the shape of /api/cro/landing-bounce, from the Landing pages answer', async () => {
    resetDemo();
    const d = await get('/cro/landing-bounce?brand=ridhi');
    const full = await get('/cro/landing-pages?brand=ridhi');
    assert.equal(d.top.length, 5);
    assert.deepEqual(d.top.map((p) => p.path), full.pages.slice(0, 5).map((p) => p.path));
    for (const p of d.top) assert.deepEqual(Object.keys(p).sort(), ['added_to_cart_rate', 'bounce_change_pts', 'bounce_flag', 'bounce_rate', 'conversion_change_pts', 'conversion_rate', 'page_type', 'path', 'previous_bounce_rate', 'previous_conversion_rate', 'sessions']);
    // both lists fill the same columns
    for (const p of d.best) assert.deepEqual(Object.keys(p), Object.keys(d.top[0]));
    assert.ok(d.rose.every((p) => p.bounce_flag));
    assert.equal(d.rose_count, full.pages.filter((p) => p.bounce_flag).length);
    assert.ok(d.rose_count >= 1, 'one page rose, so the demo shows the warning line');
    const visits = full.pages.reduce((a, p) => a + p.sessions, 0);
    assert.equal(d.all.sessions, visits);
    assert.ok(Math.abs(d.all.bounce_rate - full.pages.reduce((a, p) => a + p.sessions * p.bounce_rate, 0) / visits) < 0.01);
    assert.equal(d.bounce_flag_pts, 5);
    assert.deepEqual(d.window, full.window);
    assert.deepEqual(d.errors, {});
});

// ------------------------------------------------- compact top row (owner, 16 Dec 2026: "smaller, still clear")
test('the top row is compact: smaller numbers and charts, labels kept at their size', () => {
    const css = readFileSync(new URL('../src/app/globals.css', import.meta.url), 'utf8').replace(/\r\n/g, '\n');
    const rule = (sel) => css.match(new RegExp(`^${sel.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')} \\{([^}]*)\\}`, 'm'))?.[1] ?? '';
    assert.match(rule('.ov-trio .ov-card'), /padding: 14px 16px;/);
    assert.match(rule('.ov-trio .ov-big'), /font-size: 32px;/);
    assert.match(rule('.ov-trio .ov-gauge'), /max-width: 270px;/);
    assert.match(rule('.ov-trio .ov-vbars'), /height: 90px;/);
    assert.match(rule('.ov-trio .ov-blocks'), /height: 100px;/);
    // ten blocks of 7 px with 3 px between them fit the 100 px column, so the busiest day is not cut off
    assert.match(rule('.ov-trio .ov-blk'), /height: 7px;/);
    assert.match(rule('.ov-trio .ov-bcol'), /gap: 3px;/);
    assert.match(rule('.ov-trio .ov-money svg'), /width: 90px; height: 90px;/);
    assert.match(rule('.ov-trio .ov-vitals svg'), /width: 42px; height: 42px;/);
    assert.match(css, /^\.ov-trio \{ gap: 14px; \}$/m);
    assert.match(css, /^\.ov-trio \.ov-side \{ gap: 14px; \}$/m);
    // only the top row: the general rules, used by other pages too, are unchanged
    assert.match(rule('.ov-big'), /font-size: 40px;/);
    assert.match(rule('.ov-card'), /padding: 18px 20px;/);
    // labels are not made smaller
    assert.equal(/\.ov-trio [^{]*(\.lbl|-lg|\.k|\.ov-gchip|\.ov-vtip)[^{]*\{[^}]*font-size/.test(css), false);
    assert.match(overview, /<div className="ov-big num" style=\{\{ fontSize: 38 \}\}>/);
    // the cards sit 8 px under their date line, not 18 (the page's gap less 10)
    assert.match(cro, /<div className="muted small" style=\{\{ marginBottom: -10 \}\}>\{d\.timezone\} time/);
    assert.match(overview, /<span className="ov-big num" style=\{\{ fontSize: 26 \}\}>/);
    assert.match(overview, /<span className="ov-big num" style=\{\{ fontSize: 28 \}\}>/);
});
