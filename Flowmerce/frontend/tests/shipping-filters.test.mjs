// Run with: node --test tests/shipping-filters.test.mjs   (from the frontend folder; no packages needed)
// On a phone the Shipments drop-downs fold behind one Filters button that counts the filters set (owner, 8 Dec 2026),
// so a filtered list never looks like the full one.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { activeFilterCount } from '../src/lib/shipping.js';

const DEFAULTS = { carrier: '', channel: '', status: '', days: '', sort: 'priority' };

test('the full list counts no filters', () => {
    assert.equal(activeFilterCount(DEFAULTS), 0);
});

test('each drop-down set away from its default counts once', () => {
    assert.equal(activeFilterCount({ ...DEFAULTS, carrier: 'DHL' }), 1);
    assert.equal(activeFilterCount({ ...DEFAULTS, channel: 'tiktok' }), 1);
    assert.equal(activeFilterCount({ ...DEFAULTS, status: 'in_transit' }), 1);
    assert.equal(activeFilterCount({ ...DEFAULTS, days: '7' }), 1);
});

test('all four filters set count four', () => {
    assert.equal(activeFilterCount({ carrier: 'DHL', channel: 'tiktok', status: 'in_transit', days: '30', sort: 'priority' }), 4);
});

test('a sort is never counted: it hides no order', () => {
    assert.equal(activeFilterCount({ ...DEFAULTS, sort: 'oldest' }), 0);
    assert.equal(activeFilterCount({ ...DEFAULTS, sort: undefined }), 0);
    assert.equal(activeFilterCount({ carrier: 'DHL', channel: '', status: '', days: '', sort: 'order' }), 1);
});
