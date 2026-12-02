// Run with: node --test tests/cro-actions.test.mjs   (from the frontend folder; no packages needed)
// CRO 2026-11-30: owners and due dates, the morning brief, and Ads x landing pages, in the demo answers the screens read
// (same shapes as modules/cro/api.py).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const get = (p) => demoRequest('GET', p);

test('an action gets an owner and a due date; a late one is overdue', async () => {
    resetDemo();
    const r = await get('/cro/recommendations?brand=ridhi');
    assert.equal(r.owners_available, true);
    const quilts = r.recommendations.find((x) => x.key === 'landing_fix:/collections/quilts');
    assert.equal(quilts.owner, 'Design team');
    assert.equal(quilts.overdue, true);   // seeded two days late
    const other = r.recommendations.find((x) => !x.owner);
    const saved = await demoRequest('POST', '/cro/recommendations/owner?brand=ridhi', { key: other.key, owner: ' Ads ', due_date: '2099-01-01' });
    assert.deepEqual(saved, { key: other.key, owner: 'Ads', due_date: '2099-01-01' });
    const again = (await get('/cro/recommendations?brand=ridhi')).recommendations.find((x) => x.key === other.key);
    assert.equal(again.owner, 'Ads');
    assert.equal(again.overdue, false);
    await assert.rejects(demoRequest('POST', '/cro/recommendations/owner?brand=ridhi', { key: other.key, due_date: '5 Dec' }), (e) => e.status === 400);
});

test('ads x landing pages flag the page the ad money lands on, and it joins the action plan', async () => {
    resetDemo();
    const d = await get('/cro/ads-landing?brand=ridhi');
    assert.equal(d.available, true);
    const quilts = d.pages.find((p) => p.path === '/collections/quilts');
    assert.equal(quilts.verdict, 'fix_page');
    assert.ok(quilts.impact > 0 && quilts.better_page === '/products/aquamarine-blue-quilt');
    assert.equal(d.pages.find((p) => p.path === '/pages/our-story').verdict, 'no_page_data');
    assert.ok(d.flagged_spend >= quilts.spend);
    const r = await get('/cro/recommendations?brand=ridhi');
    const q = r.recommendations.find((x) => x.key === 'landing_fix:/collections/quilts');   // ad figures join the page's own fix
    assert.ok(q.segment.endsWith('paid by Meta ads') && q.evidence_list.some((e) => e.includes('Meta spend')));
    assert.ok(!r.recommendations.some((x) => x.key === 'ads_page_fix:/collections/quilts'));
});

test('the morning brief has yesterday, what needs a look and today\'s actions', async () => {
    resetDemo();
    const b = await get('/cro/brief?brand=ridhi');
    assert.ok(b.headline.startsWith('Yesterday: '));
    assert.ok(b.text.includes('*Do today*') && b.text.includes('1. '));
    assert.ok(b.needs_a_look.some((x) => x.includes('overdue')));
    assert.equal(b.do_today.length, 3);
});

test('the D2C playbook lists ideas from leading brands as actions that are measured when done', async () => {
    resetDemo();
    const r = await get('/cro/recommendations?brand=ridhi');
    const book = r.recommendations.filter((x) => x.kind === 'playbook');
    assert.equal(book.length, 7);
    for (const x of book) assert.ok(x.key.startsWith('playbook:') && x.where && x.seen_at && x.impact === null && x.steps.length, x.key);
    const gift = book.find((x) => x.key === 'playbook:gift_threshold');
    assert.equal(gift.experiment_metric, 'aov');
    const res = await demoRequest('POST', '/cro/recommendations/status?brand=ridhi',
        { key: gift.key, status: 'done', track: { metric: 'aov', title: gift.title, days: 21 } });
    assert.equal(res.tracking.state, 'tracking');
});
