// Run with: node --test tests/access-on-screen.test.mjs   (from the frontend folder; no packages needed)
// What the screens leave out for a person who signs in through Supabase (owner, 11 Dec 2026): Settings pages that
// are not theirs, and in Shipping at "view" (for example the Meta ads team) the buttons that change something. The
// server refuses all of it anyway (backend seo/section_access.py). Read from the source because the screens are JSX,
// so these pin which controls are left out and where the answer comes from, not how they look. The rules themselves
// (settingsItems, pageAllowed, moduleChangeable) are tested in routes.test.mjs.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const app = read('../src/lib/app.jsx');
const shell = read('../src/components/Shell.jsx');
const data = read('../src/views/DataReports.jsx');
const page = read('../src/views/Shipping.jsx');
const parts = read('../src/components/shipping.jsx');

/** The source of one component, from its `function Name(` to the next top-level function. */
function component(src, name) {
    const start = src.search(new RegExp(`^(export (default )?)?function ${name}\\(`, 'm'));
    assert.ok(start >= 0, `${name} is in the source`);
    const next = src.slice(start + 1).search(/^(export (default )?)?function /m);
    return next < 0 ? src.slice(start) : src.slice(start, start + 1 + next);
}
const names = (src) => [...src.matchAll(/^(?:export (?:default )?)?function (\w+)\(/gm)].map((m) => m[1]);
/** The components in a file that send a change to the server themselves. */
const senders = (src) => names(src).filter((name) => /api\.(post|patch|put|del)\(/.test(component(src, name)));

// ---------------- Settings ----------------

test('the hooks ask the shared rules: the section level, and the Settings pages for this person', () => {
    assert.match(app, /export function useChangeable\(moduleId\) \{\n {4}const \{ me \} = useApp\(\);\n {4}return moduleChangeable\(moduleId, me\.access\?\.levels\);\n\}/);
    assert.match(app, /export function useSettingsPages\(\) \{\n {4}const \{ me, can \} = useApp\(\);\n {4}return settingsItems\(can, \{ signIn: !me\.localOperator && !IS_DEMO, access: me\.access \}\);\n\}/);
});

test('the frame lists only the person\'s Settings pages, links to the first, and locks a typed address to another', () => {
    assert.match(shell, /const settingsPages = useSettingsPages\(\);/);
    assert.match(shell, /<SettingsNav items=\{settingsPages\}\/>/);
    assert.match(shell, /\{inSettings \|\| !settingsPages\.length \? null : <NavItem to=\{settingsPages\[0\]\.to\} /, 'no link when no page is left');
    assert.match(shell, /\{pageAllowed\(loc\.pathname, \{ access: me\.access, settingsPages \}\)\n/);
    assert.doesNotMatch(shell, /SETTINGS\.(to|items)\b/, 'nothing lists or links Settings pages around the rule');
});

test('Data management offers the audit workbook only to people who see the Audit log page', () => {
    const exporter = component(data, 'Exporter');
    assert.match(exporter, /const auditOpen = useSettingsPages\(\)\.some\(\(p\) => p\.to === '\/settings\/audit'\);/);
    assert.match(exporter, /kinds\.filter\(\(k\) => k\.key !== 'audit' \|\| auditOpen\)/);
    assert.doesNotMatch(exporter, /can\('audit:view'\)/, 'the role alone would offer it to an SEO & Blog manager');
});

// ---------------- Shipping at "view" ----------------

test('the Shipping pieces that send changes are the ones listed here (a new one must decide about "view" too)', () => {
    assert.deepEqual(senders(page), ['Shipping', 'AmazonSource', 'FedExSource', 'DhlSource']);
    assert.deepEqual(senders(parts), ['OrderActions', 'TeamMark', 'ImportPreview']);
});

test('every Shipping piece that leaves something out asks about Shipping itself', () => {
    const askers = [page, parts].flatMap((src) => names(src).map((n) => [n, component(src, n)])).filter(([, s]) => /\bcanChange\b/.test(s));
    assert.deepEqual(askers.map(([n]) => n), ['Shipping', 'SyncCard', 'AmazonSource', 'FedExSource', 'DhlSource', 'ChecksTab', 'ParcelPanel', 'OrderDrawer']);
    for (const [n, s] of askers)
        assert.match(s, /const canChange = useChangeable\('shipping'\);/, `${n} asks about Shipping, not another section`);
});

test('the page leaves out Refresh now, Sync MCF, Check FedEx and Check DHL for "view"', () => {
    for (const [name, label] of [['Shipping', 'Refresh now'], ['AmazonSource', 'Sync MCF sheet now'], ['FedExSource', 'Check FedEx now'], ['DhlSource', 'Check DHL now']])
        assert.match(component(page, name), new RegExp(`canChange \\? (<div className="mt-8">)?<Button [^\\n]*>${label}</Button>`), `${label} is shown only to "full"`);
});

test('no text tells a "view" person to press one of those buttons', () => {
    const lines = page.split('\n').filter((l) => /Refresh now|Sync MCF sheet now|Check FedEx now|Check DHL now/.test(l));
    assert.ok(lines.length >= 7, 'the four buttons and the three texts');
    for (const line of lines)
        assert.match(line, /canChange \?/, line.trim().slice(0, 90));
});

test('the hand checks leave out the tracking-sheet check, which is sent as a change', () => {
    assert.match(component(page, 'ChecksTab'), /\{canChange \? <ImportPreview brand=\{brand\}\/> : null\}/);
    assert.doesNotMatch(page.replace('{canChange ? <ImportPreview', ''), /<ImportPreview/, 'no other place shows it');
});

test('the order drawer shows what the team recorded, without buttons, and no team-mark picker', () => {
    assert.match(component(parts, 'OrderDrawer'), /\{canChange \? <OrderActions [^\n]*\/> : <TeamRecord annotation=\{d\.annotation\}\/>\}/);
    assert.match(component(parts, 'ParcelPanel'), /\{canChange && p\.trackingId && [^\n]*<TeamMark /);
    const record = component(parts, 'TeamRecord');
    assert.doesNotMatch(record, /<Button|<input|<select|api\./, 'the read-only card has nothing to press or type in');
    for (const [fact, pattern] of [
        ['checked or not', /a\.reviewedAt \? `Checked \$\{timeAgo\(a\.reviewedAt\)\}` : 'Not checked yet'/],
        ['who checked it', /Checked by \{a\.reviewedBy\}\./],
        ['the escalation flag', /\{a\.flagged \? <Pill tone="warn">Flagged for escalation<\/Pill> : null\}/],
        ['the outcome', /<OutcomeLine annotation=\{a\}\/>/],
        ['the notes', /<TeamNotes notes=\{a\.notes\}\/>/],
    ])
        assert.match(record, pattern, `the read-only card still shows ${fact}`);
});
