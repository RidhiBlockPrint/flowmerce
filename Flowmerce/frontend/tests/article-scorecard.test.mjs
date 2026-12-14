// Run with: node --test tests/article-scorecard.test.mjs   (from the frontend folder; no packages needed)
// The article scorecard's words (src/lib/scorecard.js, owner 10 Dec 2026) and the demo's answers to its two routes.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { PICTURE_LABEL, inlineKinds, pictureSummary, salesNote, salesText } from '../src/lib/scorecard.js';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const NO_INLINE = { ai_banner: 0, ai_lifestyle: 0, catalogue: 0, not_recorded: 0 };

test('the picture summary names the featured picture and adds how many pictures the text has', () => {
    assert.equal(pictureSummary({ featured: 'ai_banner', inline: { ...NO_INLINE, ai_lifestyle: 3, catalogue: 1 } }), 'AI banner · 4 in text');
    assert.equal(pictureSummary({ featured: 'not_recorded', inline: NO_INLINE }), 'Not recorded');
    assert.equal(pictureSummary({ featured: 'none', inline: { ...NO_INLINE, catalogue: 1 } }), 'No picture · 1 in text');
});

test('an unknown or missing featured kind reads as no picture, never as a made-up kind', () => {
    assert.equal(pictureSummary({ featured: undefined, inline: undefined }), PICTURE_LABEL.none);
});

test('the kinds of pictures in the text come largest first and leave out kinds with none', () => {
    assert.deepEqual(inlineKinds({ ...NO_INLINE, catalogue: 1, ai_lifestyle: 3 }), ['3 AI lifestyle pictures', '1 catalogue photo']);
    assert.deepEqual(inlineKinds({ ...NO_INLINE, ai_lifestyle: 1, not_recorded: 10 }), ['10 not recorded', '1 AI lifestyle picture']);
    assert.deepEqual(inlineKinds(NO_INLINE), []);
    assert.deepEqual(inlineKinds(undefined), []);
});

test('sales show money and orders only while blog sales are switched on and read', () => {
    assert.equal(salesText({ revenueCents: 12500, orders: 1 }, true), '$125 · 1 order');
    assert.equal(salesText({ revenueCents: 0, orders: 0 }, true), '$0 · 0 orders');
    assert.equal(salesText({ revenueCents: 12500, orders: 1 }, false), '—');
    assert.equal(salesText({ revenueCents: null, orders: null }, true), '—');
});

test('the sales note says why sales are blank, and nothing once they are measured', () => {
    assert.match(salesNote(false, true), /switched on/);
    assert.match(salesNote(true, false), /first read/);
    assert.equal(salesNote(true, true), null);
});

test('the demo scorecard list carries the summary figures and the drawer the full lists', async () => {
    resetDemo();
    const list = (await demoRequest('GET', '/analytics/scorecards?brand=ridhi')).brands[0];
    const row = list.rows[0];
    assert.ok(list.rows.length >= 4 && list.salesOn === true);
    assert.deepEqual(Object.keys(row.madeOf).sort(), ['featured', 'headings', 'inline', 'linksIn', 'linksOut', 'products', 'words']);
    const card = await demoRequest('GET', `/articles/${row.id}/scorecard`);
    assert.equal(card.article.id, row.id);
    assert.equal(card.article.madeOf.products.length, row.madeOf.products);
    assert.equal(card.article.madeOf.linkedFrom.length, row.madeOf.linksIn);
});

test('the demo refuses a scorecard for an article that is not published', async () => {
    resetDemo();
    const drafts = await demoRequest('GET', '/articles?status=draft&limit=1');
    await assert.rejects(demoRequest('GET', `/articles/${drafts.rows[0].id}/scorecard`), /not published/);
});
