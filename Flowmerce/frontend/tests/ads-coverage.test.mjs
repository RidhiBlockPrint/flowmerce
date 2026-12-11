// Run with: node --test tests/ads-coverage.test.mjs   (from the frontend folder; no packages needed)
// Home's Ads tiles (owner, 8 Dec 2026): days before the stored ad history are "no ad data", never $0 of spend.
// adsCoverage says whether the chosen days are all, partly or not at all inside the stored history.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { adsCoverage } from '../src/lib/ads.js';

const answer = (from, to, dataFrom) => ({ from, to, data_from: dataFrom });

test('a month wholly before the stored history has no ad data', () => {
    assert.deepEqual(adsCoverage(answer('2026-05-01', '2026-05-31', '2026-06-01')), { state: 'none', from: '2026-06-01' });
});

test('days that end on the first stored day are partly covered', () => {
    assert.equal(adsCoverage(answer('2026-05-03', '2026-06-01', '2026-06-01')).state, 'part');
});

test('days that start on the first stored day are wholly covered', () => {
    assert.equal(adsCoverage(answer('2026-06-01', '2026-06-30', '2026-06-01')).state, 'all');
});

test('one day, the day before the history starts, has no ad data', () => {
    assert.equal(adsCoverage(answer('2026-05-31', '2026-05-31', '2026-06-01')).state, 'none');
});

test('an answer without a first day (older server, demo data) is shown as before', () => {
    assert.equal(adsCoverage(answer('2026-05-01', '2026-05-31', null)).state, 'all');
    assert.equal(adsCoverage(answer('2026-05-01', '2026-05-31', undefined)).state, 'all');
    assert.equal(adsCoverage(null).state, 'all');
});
