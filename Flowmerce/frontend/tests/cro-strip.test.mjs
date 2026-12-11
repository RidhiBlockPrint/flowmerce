// Run with: node --test tests/cro-strip.test.mjs   (from the frontend folder; no packages needed)
// The CRO Overview's top strip by day, week or month (src/lib/cro.js, owner 7 Dec 2026): weeks or months picked in the
// date picker turn the 14-day strip into 12 weeks (week on week) or 12 months (month on month).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { groupStrip, shiftDay, stripFrom, stripReady, stripUnit, tileDays } from '../src/lib/cro.js';

const TODAY = '2026-12-07';   // a Monday

test('the strip unit follows the picked range', () => {
    assert.equal(stripUnit('yesterday'), 'day');
    assert.equal(stripUnit('last-7-days'), 'day');
    assert.equal(stripUnit('last-4-weeks'), 'week');
    assert.equal(stripUnit('wtd'), 'week');
    assert.equal(stripUnit('last-3-months'), 'month');
    assert.equal(stripUnit('mtd'), 'month');
    assert.equal(stripUnit('this_month'), 'month');
    assert.equal(stripUnit('q-2026-3'), 'month');
    assert.equal(stripUnit('last-1-years'), 'month');
    assert.equal(stripUnit('custom'), 'day');
    assert.equal(stripUnit('custom', 'week'), 'week');   // a week tile picked keeps the strip in weeks
    assert.equal(stripUnit('last-4-weeks', 'day'), 'day');     // the strip's own switch wins over the picker
    assert.equal(stripUnit('yesterday', 'month'), 'month');
    assert.equal(stripUnit('yesterday', 'bogus'), 'day');
});

test('the strip reads 14 days, 13 weeks or 12 months, never past the 366-day limit', () => {
    assert.equal(stripFrom('day', TODAY), '2026-11-24');
    assert.equal(stripFrom('week', TODAY), '2026-09-13');   // a Sunday, 12 weeks before this week's Sunday
    assert.equal(stripFrom('month', TODAY), '2026-01-01');
});

const daysFrom = (from, to, f) => {
    const out = [];
    for (let d = from; d <= to; d = shiftDay(d, 1)) out.push(f(d));
    return out;
};

test('weeks: orders added up, week on week, the unfinished week against the same days before', () => {
    const rows = daysFrom(stripFrom('week', TODAY), TODAY, (date) => ({ date, orders: date >= '2026-11-29' ? 20 : 10, sessions: 1000, cvr: 1 }));
    const w = groupStrip(rows, 'week', TODAY);
    assert.equal(w.length, 12);
    assert.equal(w[0].from, '2026-09-20');
    assert.equal(w[0].change, 0);                       // the extra 13th week read gives the first one a comparison
    const [last2, last] = w.slice(-2);
    assert.deepEqual([last2.from, last2.to, last2.orders, last2.change], ['2026-11-29', '2026-12-05', 140, 100]);
    assert.deepEqual([last.from, last.to, last.partial, last.orders], ['2026-12-06', TODAY, true, 40]);
    assert.deepEqual([last.base, last.compared], [20, { now: 20, days: 1 }]);   // today left out: Sun 6 Dec vs Sun 29 Nov
    assert.equal(last.change, 0);
    assert.equal(last.cvr, 1);
});

test('months: month on month, the oldest has no comparison, conversion weighted by visits', () => {
    const rows = daysFrom(stripFrom('month', TODAY), TODAY, (date) => ({ date, orders: 1, sessions: date.endsWith('-01') ? 300 : 100, cvr: date.endsWith('-01') ? 2 : 1 }));
    const m = groupStrip(rows, 'month', TODAY);
    assert.equal(m.length, 12);
    assert.equal(m[0].change, null);
    assert.equal(m[1].orders, 28);                      // February
    assert.ok(Math.abs(m[1].change - ((28 - 31) / 31) * 100) < 1e-9);
    assert.equal(m[11].orders, 7);                      // December so far, today included
    assert.equal(m[11].base, 6);                        // compared on 1-6 December against 1-6 November
    assert.ok(Math.abs(m[11].cvr - (2 * 300 + 6 * 100) / 900) < 1e-9);
});

test('this period leaves today out of the comparison (owner 7 Dec 2026: Dec read ▲59.8% when it was about +90%)', () => {
    // 7 Dec has only 2 orders so far; a whole 7 Nov had 60. Complete days: 1-6 Dec (579) against 1-6 Nov (305).
    const rows = daysFrom('2026-11-01', TODAY, (date) => {
        if (date === TODAY) return { date, orders: 2 };
        if (date === '2026-11-07') return { date, orders: 60 };
        return { date, orders: date >= '2026-12-01' ? (date === '2026-12-01' ? 99 : 96) : (date === '2026-11-01' ? 55 : 50) };
    });
    const dec = groupStrip(rows, 'month', TODAY).at(-1);
    assert.equal(dec.orders, 581);
    assert.deepEqual([dec.compared, dec.base], [{ now: 579, days: 6 }, 305]);
    assert.ok(Math.abs(dec.change - ((579 - 305) / 305) * 100) < 1e-9);
});

test('on the first day of a period there is no complete day yet, so no change is shown', () => {
    const rows = daysFrom('2026-11-01', '2026-12-01', (date) => ({ date, orders: 10 }));
    const dec = groupStrip(rows, 'month', '2026-12-01').at(-1);
    assert.deepEqual([dec.orders, dec.change], [10, null]);
});

test('a period ending today (last day of the month) is still compared without today', () => {
    const rows = daysFrom('2026-10-01', '2026-11-30', (date) => ({ date, orders: date === '2026-11-30' ? 1 : 10 }));
    const nov = groupStrip(rows, 'month', '2026-11-30').at(-1);
    assert.deepEqual([nov.partial, nov.compared, nov.base, nov.change], [false, { now: 290, days: 29 }, 290, 0]);
});

test('a period whose figures start part-way is left out, so it never makes a huge jump', () => {
    const rows = daysFrom('2026-09-24', TODAY, (date) => ({ date, orders: 5, sessions: 100, cvr: 1 }));
    const m = groupStrip(rows, 'month', TODAY);
    assert.deepEqual(m.map((p) => p.from), ['2026-10-01', '2026-11-01', '2026-12-01']);
    assert.equal(m[0].change, null);
    assert.ok(Math.abs(m[1].change - ((150 - 155) / 155) * 100) < 1e-9);
});

const days = (from, n) => Array.from({ length: n }, (_, i) => ({ date: shiftDay(from, i) }));
const ROWS = days('2026-11-01', 37);   // 1 Nov to 7 Dec

test('a picked week shows exactly its seven days on the Home tiles', () => {
    const shown = tileDays(ROWS, { period: 'custom', from: '2026-11-29', to: '2026-12-05' }, 7);
    assert.deepEqual(shown.map((d) => d.date), days('2026-11-29', 7).map((d) => d.date));
});

test('a picked month shows all its days, not the latest few', () => {
    const shown = tileDays(ROWS, { period: 'custom', from: '2026-11-01', to: '2026-11-30' }, 6);
    assert.equal(shown.length, 30);
    assert.equal(shown[29].date, '2026-11-30');
});

test('this week picked early on shows only its own finished day, not the week before', () => {
    const shown = tileDays(days('2026-11-20', 17), { period: 'custom', from: '2026-12-06', to: '2026-12-12' }, 6);
    assert.deepEqual(shown.map((d) => d.date), ['2026-12-06']);
});

test('a preset or one picked day keeps the latest rows', () => {
    assert.equal(tileDays(ROWS, { period: '30d', from: '2026-11-07', to: '2026-12-06' }, 7).length, 7);
    assert.equal(tileDays(ROWS, { period: 'custom', from: '2026-12-05', to: '2026-12-05' }, 6).at(-1).date, '2026-12-07');
});

test('a preset keeps the whole ad spend line when asked for every row', () => {
    assert.equal(tileDays(ROWS, { period: '30d' }, ROWS.length).length, 37);
});

test('while a switch to Month loads, the 13 weeks still held are not drawn as 3 months', () => {
    assert.equal(stripReady(stripFrom('week', TODAY), 'month', TODAY), false);
    assert.equal(stripReady(stripFrom('day', TODAY), 'week', TODAY), false);
    assert.equal(stripReady(stripFrom('month', TODAY), 'day', TODAY), false);   // nor a year drawn as 340 day tiles
    for (const unit of ['day', 'week', 'month']) assert.equal(stripReady(stripFrom(unit, TODAY), unit, TODAY), true, unit);
    assert.equal(stripReady(undefined, 'day', TODAY), false);   // no answer yet
});
