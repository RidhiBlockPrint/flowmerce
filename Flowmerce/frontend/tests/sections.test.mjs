// Run with: node --test tests/   (from the frontend folder; no packages needed)
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { compareSections, describeChange, putBackSection, splitSections } from '../src/lib/sections.mjs';

const OLD = '<p>Intro</p><h2>Runners</h2><p>A runner.</p><h2>Napkins</h2><p>Fold them.</p>';

test('splitSections keeps every character and names the opening ""', () => {
    const s = splitSections(OLD);
    assert.deepEqual(s.map((x) => x.key), ['', 'runners', 'napkins']);
    assert.equal(s.map((x) => x.html).join(''), OLD);
    assert.deepEqual(splitSections('<h2>A</h2><p>1</p><h2>A</h2>').map((x) => x.key), ['a', 'a#2']);
});

test('compareSections finds a changed, a removed and an added section', () => {
    const now = '<p>Intro</p><h2>Runners</h2><p>A long runner.</p><h2>Stockings</h2><p>Hang.</p>';
    const d = compareSections(OLD, now);
    assert.deepEqual(d.map((x) => [x.key, x.kind]), [['runners', 'changed'], ['napkins', 'removed'], ['stockings', 'added']]);
    assert.deepEqual(d[0].removed, ['A runner.']);
    assert.deepEqual(d[0].added, ['A long runner.']);
    assert.deepEqual(compareSections(OLD, OLD), []);
});

test('putBackSection puts back one section only', () => {
    const now = '<p>Intro changed</p><h2>Runners</h2><p>Wrong.</p><h2>Napkins</h2><p>Fold them.</p>';
    assert.equal(putBackSection(now, OLD, 'runners'), '<p>Intro changed</p><h2>Runners</h2><p>A runner.</p><h2>Napkins</h2><p>Fold them.</p>');
    assert.equal(putBackSection(now, OLD, ''), '<p>Intro</p><h2>Runners</h2><p>Wrong.</p><h2>Napkins</h2><p>Fold them.</p>');
});

test('putBackSection returns a deleted section to its place and takes out an added one', () => {
    const deleted = '<p>Intro</p><h2>Napkins</h2><p>Fold them.</p>';
    assert.equal(putBackSection(deleted, OLD, 'runners'), OLD);
    const added = OLD + '<h2>Extra</h2><p>x</p>';
    assert.equal(putBackSection(added, OLD, 'extra'), OLD);
});

test('describeChange names the field or the section', () => {
    const L = { title: 'Title', body_html: 'Text' };
    assert.equal(describeChange({ title: 'a', body_html: OLD }, { title: 'b', body_html: OLD }, L), 'Title');
    assert.equal(describeChange({ title: 'a', body_html: OLD }, { title: 'a', body_html: OLD.replace('Fold', 'Press') }, L), 'Text in “Napkins”');
    assert.equal(describeChange({ title: 'a', body_html: OLD }, { title: 'a', body_html: OLD.replace('<p>A runner.</p>', '<p>A runner.</p><img src="x.jpg">') }, L), 'Picture in “Runners”');
    assert.equal(describeChange({ title: 'a', body_html: OLD }, { title: 'a', body_html: '<p>Intro</p><h2>Napkins</h2><p>Fold them.</p>' }, L), 'Deleted section “Runners”');
});
