// Run with: node --test tests/instagram-work-page.test.mjs   (from the frontend folder; no packages needed)
// Instagram's Edit and Remove, the Work page and the props lists (owner, 29 Dec 2026; docs/plans/instagram-work-page.md):
// the sidebar shows Work or Today, never both; removing asks first and never deletes; props have no Done button.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { NAV, hrefOf, navItemShown } from '../src/lib/routes.mjs';

const read = (name) => readFileSync(new URL(`../src/components/instagram${name}.jsx`, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const actions = read('CardActions');

test('Work takes the place of Today at the same address, and never beside it', () => {
    const items = NAV.find((e) => e.id === 'instagram').items;
    const shown = (off) => items.filter((i) => navItemShown(i, () => true, off) && i.tab === 'today').map((i) => i.label);
    assert.deepEqual(shown(['instagramWorkPage']), ['Today'], 'off');
    assert.deepEqual(shown([]), ['Work'], 'on');
    assert.deepEqual(shown(['instagramCalendar', 'instagramWorkPage']), [], 'the module off');
    assert.deepEqual(items.filter((i) => i.tab === 'today').map(hrefOf), ['/instagram', '/instagram']);
});

test('Remove asks first and hides: nothing here deletes', () => {
    assert.match(actions, /onClick=\{\(\) => setAsking\(true\)\}/, 'the button only asks');
    assert.match(actions, /<ConfirmDialog [^\n]*onConfirm=\{remove\}/);
    assert.match(actions, /api\.patch\(`\/instagram\/\$\{what\}s\/\$\{item\.id\}`, \{ archived, version: item\.version \}\)/);
    assert.doesNotMatch(actions, /api\.(del|delete)\b/);
});

test('Edit starts from the stored post and is refused from an older copy without losing what was typed', () => {
    assert.match(actions, /version: q\.data\.post\.version/);
    assert.match(actions, /if \(e\.status === 409\) q\.reload\(\);/);
    assert.doesNotMatch(actions.slice(actions.indexOf('function EditPost')), /setTyped\(\{\}\)/);
});

test('every post row, calendar card and open idea has the buttons', () => {
    assert.match(read('Work'), /<CardActions post=\{\{ id: item\.post_id, title: item\.title, version: item\.version \}\}/);
    assert.match(read('Calendar'), /cards\.tools \? <div className="ig-card-box">\{card\}<CardActions /);
    assert.match(read('Calendar'), /<CardActions post=\{p\} onSaved=\{cards\.onSaved\}\/>/);
    assert.match(read('Ideas'), /\{archived \? null : <RemoveButton what="idea" item=\{i\} onSaved=\{saved\}\/>\}/);
});

test('a props task has no Done or Skip: nothing stores one', () => {
    assert.match(read('Work'), /buttons=\{<>\{isProps \? null : buttons\}\{edits\}<\/>\}/);
});

test("a day's stock is read only when asked for", () => {
    assert.match(read('ShootDays'), /useApi\(asked \? `\/instagram\/props/);
});

test('an open props list is read again when the page is (a post moved or saved)', () => {
    assert.match(read('ShootDays'), /<DayProps card=\{card\} /);
    assert.match(read('ShootDays'), /if \(drawn\.current !== card\) \{ drawn\.current = card; if \(asked\) readAgain\.current\(\); \}/);
});

test('the kind buttons say when older late steps are left out of their counts', () => {
    assert.match(read('Today'), /older=\{q\.data\.late_total - q\.data\.groups\.late\.length\}/);
    assert.match(read('Today'), /\{older > 0 \? <span [^\n]*not counted here/);
});
