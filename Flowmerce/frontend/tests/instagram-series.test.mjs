// Run with: node --test tests/instagram-series.test.mjs   (from the frontend folder; no packages needed)
// Instagram weekly series and best-sellers (owner, 18 Dec 2026: "Build both"): the plain helpers behind the Lists card,
// the calendar's Fill month and a post's Best-sellers. Which days get a post is the server's rule
// (backend tests/unit/instagram/test_week_series.py); these pin what the screens ask and say.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
    BEST_SELLER_PERIODS, WEEKDAY_NAMES, bestSellersPath, fillQuestion, monthName, newSeries, seriesBrands,
} from '../src/lib/instagram.js';

test('the best-sellers periods are the three the server takes, this year first', () => {
    assert.deepEqual(BEST_SELLER_PERIODS.map(([k]) => k), ['year', '90', '30']);
});

test('the best-sellers address names the brand and the period', () => {
    assert.equal(bestSellersPath('ridhi', 'year'), '/instagram/best-sellers?brand=ridhi&period=year');
    assert.equal(bestSellersPath('a&b', '30'), '/instagram/best-sellers?brand=a%26b&period=30', 'values are escaped');
});

test('the week runs Monday 1 to Sunday 7, as the server counts', () => {
    assert.deepEqual(WEEKDAY_NAMES[0], [1, 'Monday']);
    assert.deepEqual(WEEKDAY_NAMES[6], [7, 'Sunday']);
});

test('Lists shows the top bar brand week, or both on All', () => {
    assert.deepEqual(seriesBrands('cpc'), ['cpc']);
    assert.deepEqual(seriesBrands('ridhi'), ['ridhi']);
    assert.deepEqual(seriesBrands('all'), ['ridhi', 'cpc']);
    assert.deepEqual(seriesBrands(undefined), ['ridhi', 'cpc']);
});

test('a new series starts on Monday at noon with the first format and purpose, no pillar', () => {
    const lists = { format: [{ key: 'carousel' }], purpose: [{ key: 'community' }] };
    assert.deepEqual(newSeries(lists), { weekday: 1, name: '', format: 'carousel', purpose: 'community', pillar: null, time: '12:00' });
    assert.equal(newSeries({}).format, 'reel', 'a Reel while the lists are not there');
});

const counted = (changes) => ({ added: 0, first_day: null, from_day: '2027-01-01', too_soon: 0, ...changes });

test('Fill month says how many posts it adds and from which day', () => {
    const text = fillQuestion(counted({ added: 5, first_day: '2027-01-01' }), 'Cotton Print Club', 'January 2027');
    assert.match(text, /^Add 5 posts to January 2027 for Cotton Print Club, from 1 Jan/);
    assert.doesNotMatch(text, /left out/);
    assert.match(fillQuestion(counted({ added: 1, first_day: '2027-01-04' }), 'Cotton Print Club', 'January 2027'), /^Add 1 post to/);
});

test('Fill month says when every day already has its series', () => {
    assert.match(fillQuestion(counted({}), 'Ridhi Block Print', 'December 2026'), /^Nothing to add for Ridhi Block Print in December 2026/);
});

test('Fill month says how many series days are too soon to fill', () => {
    assert.match(fillQuestion(counted({ too_soon: 2 }), 'Cotton Print Club', 'December 2026'), /2 series days are left out: too soon/);
    assert.match(fillQuestion(counted({ added: 1, first_day: '2026-12-25', too_soon: 1 }), 'Cotton Print Club', 'December 2026'), /^Add 1 post.*1 series day is left out/);
});

test('Fill month says when no days are left in the month', () => {
    assert.match(fillQuestion(counted({ from_day: null }), 'Ridhi Block Print', 'November 2026'), /^No days are left to fill in November 2026/);
});

test('a month is named in full', () => {
    assert.equal(monthName('2027-01'), 'January 2027');
    assert.equal(monthName('2026-12'), 'December 2026');
});
