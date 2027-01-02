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
const cro = read('../src/views/Cro.jsx');
const croTasks = read('../src/components/croTasks.jsx');
const croHome = read('../src/components/croHomepage.jsx');
const croRivals = read('../src/components/croCompetitors.jsx');
const ads = read('../src/views/Ads.jsx');
const adsToday = read('../src/components/adsToday.jsx');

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

// ---------------- CRO and Ads at "view" (owner, 14 Dec 2026) ----------------
// The same rule as Shipping: a person at "view" sees the figures, statuses and owners, without the buttons that change
// them. Pieces that only open from a hidden button (the experiment form, the Assign box, "We did this", the competitor
// dialog) need no check of their own.

test('the CRO and Ads pieces that send changes are the ones listed here (a new one must decide about "view" too)', () => {
    assert.deepEqual(senders(cro), ['CroPage', 'GoalBar', 'OrderValuesCard', 'AiAdvice', 'StoreNotes', 'RecommendationsTab', 'ExperimentsTab',
        'ExperimentForm', 'AlarmsTab', 'RuleRow', 'NewRuleCard', 'ChangeLogTab']);
    assert.deepEqual(senders(croTasks), ['AssignDialog', 'useTaskStatus', 'TeamCard']);
    assert.deepEqual(senders(croHome), ['CheckAgain', 'MakeIdeas', 'MarkButton', 'DidThis', 'WatchList']);
    assert.deepEqual(senders(croRivals), ['CompetitorDialog']);
    assert.deepEqual(senders(ads), ['OverviewTab', 'DiagnosisTab', 'RulesTab', 'LiveOfferCard']);
    assert.deepEqual(senders(adsToday), ['AdsTodayTab']);
});

test('every CRO piece asks about CRO and every Ads piece about Ads', () => {
    for (const [src, module, expected] of [
        [cro, 'cro', ['CroPage', 'GoalBar', 'OrderValuesCard', 'AiAdvice', 'StoreNotes', 'RecommendationsTab', 'ExperimentsTab', 'AlarmsTab', 'RuleRow', 'NewRuleCard', 'ChangeLogTab']],
        [croTasks, 'cro', ['TeamTasksPage']], [croHome, 'cro', ['CheckAgain', 'ClaudeIdeas', 'ClaudeIdeaRow', 'IdeaRow', 'MarkButton', 'WatchList']], [croRivals, 'cro', ['CompetitorsPage']],
        [ads, 'ads', ['OverviewTab', 'DiagnosisTab', 'RulesTab', 'LiveOfferCard']], [adsToday, 'ads', ['AdsTodayTab']],
    ]) {
        const askers = names(src).filter((n) => /useChangeable\(/.test(component(src, n)));
        assert.deepEqual(askers, expected);
        for (const n of askers)
            assert.match(component(src, n), new RegExp(`const canChange = useChangeable\\('${module}'\\);`), `${n} asks about ${module}`);
    }
});

test('CRO leaves out Sync now, Claude\'s refresh, the goal, notes, experiments, alarms and change log buttons for "view"', () => {
    assert.match(component(cro, 'CroPage'), /\{canChange \? <Button icon="refresh" [^\n]*>Sync now<\/Button> : null\}/);
    assert.match(component(cro, 'GoalBar'), /if \(!g\.data \|\| \(!goal && !canChange\)\)\n {8}return null;/, 'no goal editor for "view"');
    assert.match(component(cro, 'GoalBar'), /\{canChange \? <button [^\n]*>Change<\/button> : null\}/);
    assert.match(component(cro, 'OrderValuesCard'), /actions=\{!canChange \? /);
    assert.match(component(cro, 'StoreNotes'), /const editing = canChange && \(/, 'empty notes do not open the editor for "view"');
    assert.match(component(cro, 'ExperimentsTab'), /\{form \|\| !canChange \? null : <Button [^\n]*>New experiment<\/Button>\}/);
    assert.match(component(cro, 'ExperimentCard'), /\{canChange \? <div className="row"[^\n]*aria-label=\{`Edit /);
    assert.match(component(cro, 'AlarmsTab'), /\{canChange \? <Button size="sm" onClick=\{\(\) => act\(/);
    assert.match(component(cro, 'RuleRow'), /\{!canChange \? null : editing \?/);
    assert.match(component(cro, 'NewRuleCard'), /if \(!canChange\)\n {8}return null;/);
    assert.match(component(cro, 'ChangeLogTab'), /\{canChange \? <Card title=\{<>Log a store change /);
    assert.match(component(cro, 'ChangeLogTab'), /\{canChange \? <Button [^\n]*title="Remove this entry"/);
});

test('a "view" person never asks Claude for a new plan, even the automatic first ask (it spends the Claude budget)', () => {
    const advice = component(cro, 'AiAdvice');
    assert.match(advice, /if \(canChange && data && data\.configured && !data\.fresh/);
    assert.match(advice, /actions=\{data\.configured && canChange \? <Button /);
});

test('the Action plan keeps statuses and owners readable but not changeable for "view"', () => {
    const tab = component(cro, 'RecommendationsTab');
    assert.match(tab, /canSave=\{d\.statuses_available && canChange\}/);
    assert.match(tab, /canAssign=\{canChange && /);
    assert.match(tab, /onOpenAssign=\{canChange && tasksOn \? /);
    assert.match(tab, /onTaskStatus=\{canChange \? /);
    assert.match(tab, /const startExperiment = canChange \? onExperiment : null;/);
    const card = component(cro, 'RecCard');
    assert.match(card, /\{onOpenAssign \? <Button [^\n]*icon="users"/);
    assert.match(card, /\{onExperiment \? <Button [^\n]*>Start experiment<\/Button> : null\}/);
    assert.match(component(croTasks, 'TaskStatusSeg'), /disabled=\{saving \|\| !onStatus\}/, 'a status bar with nothing to call is read-only');
});

test('team tasks, homepage marks, watched brands and competitors hide their changes for "view"', () => {
    assert.match(component(croTasks, 'TeamTasksPage'), /onStatus=\{canChange \? \(s\) => change\.set\(t, s\) : null\}/);
    assert.match(component(croTasks, 'TeamCard'), /: canChange \? <Button [^\n]*>Edit team<\/Button> : null\}/);
    assert.match(component(croHome, 'MarkButton'), /return canChange \? <Button /, 'one place hides every mark');
    assert.match(component(croHome, 'IdeaRow'), /\{!canChange \? null : open \? <DidThis /);
    assert.match(component(croHome, 'ClaudeIdeaRow'), /\{!canChange \? null : open \? <DidThis /);
    assert.match(component(croHome, 'CheckAgain'), /\{canChange \? <Button icon="refresh" /);
    assert.match(component(croHome, 'ClaudeIdeas'), /\{ideas\.switched_on && canChange \? <MakeIdeas /, 'Make new ideas spends the Claude budget');
    assert.match(component(croHome, 'WatchList'), /\{canChange \? <div className="row mt-16"/);
    assert.match(component(croRivals, 'CompetitorsPage'), /actions=\{canChange \? <Button [^\n]*>Edit list<\/Button> : null\}/);
});

test('Ads leaves out the goal pencil, diagnosis marks, rule and offer saving, and Today\'s marks for "view"', () => {
    assert.match(component(ads, 'OverviewTab'), /onSave=\{canChange \? saveGoal : null\}/);
    assert.match(read('../src/components/adsOverview.jsx'), /\{editing \|\| !onSave \? null : <Button /);
    assert.match(component(ads, 'DiagnosisTab'), /f\.status === 'open' \? \(!canChange \? null : <>/);
    assert.match(component(ads, 'DiagnosisTab'), /\{canChange \? <Button [^\n]*>Reopen<\/Button> : null\}/);
    assert.match(component(ads, 'RulesTab'), /actions=\{!canChange \? null : /);
    assert.match(component(ads, 'RulesTab'), /disabled=\{!canChange\}/);
    assert.match(component(ads, 'LiveOfferCard'), /actions=\{canChange \? <Button /);
    const today = component(adsToday, 'AdsTodayTab');
    assert.match(today, /onMark=\{canChange \? \(change\) => mark\(c, change\) : null\}/);
    assert.match(today, /onMark=\{canChange \? mark : null\}/);
    assert.match(component(adsToday, 'TodayCard'), /\{onMark \? <>/);
    assert.match(component(adsToday, 'Marked'), /\{onMark \? <Button [^\n]*>Undo<\/Button> : null\}/);
});

test('no CRO text tells a "view" person to press a button they do not have', () => {
    const hints = [[croRivals, 'Edit list'], [croTasks, 'Edit team'], [croTasks, 'Assign&rdquo; on an Action plan card'],
        [cro, 'Start one here'], [croHome, 'press &ldquo;Make new ideas']];
    for (const [src, words] of hints) {
        const lines = src.split('\n').filter((l) => l.includes(words) && !/<Button|aria-label|^\s*(\/?\*|\/\/)/.test(l));
        assert.ok(lines.length, `the text naming ${words} is in the source`);
        for (const line of lines)
            assert.match(line, /canChange \? /, line.trim().slice(0, 90));
    }
});

// ---------------- Instagram at "view" (owner, 17 Dec 2026) ----------------

const ig = Object.fromEntries(['Calendar', 'Ideas', 'Lists', 'Post', 'PostStage', 'Work', 'Creators', 'Collabs', 'CreatorLists', 'Sales', 'CardActions'].map((n) => [n, read(`../src/components/instagram${n}.jsx`)]));

test('the Instagram pieces that send changes are the ones listed here (a new one must decide about "view" too)', () => {
    assert.deepEqual(Object.fromEntries(Object.entries(ig).map(([n, src]) => [n, senders(src)])), {
        Calendar: [], Ideas: ['IdeaDialog'], Lists: ['ListsForm'],
        Post: ['MoveOffer', 'WarningItems', 'stepSaver', 'archiveSaver', 'SendBack', 'PostFields', 'NewPostDialog'],
        // The calmer post panel (18 Dec 2026): its words; steps and Archive go through Post's stepSaver and archiveSaver.
        PostStage: ['StagePost'], Work: ['StepRow'],
        // Part 2 (17 Dec 2026): the creator and round panels save through useRecordSave, in Creators.
        Creators: ['AddCreatorDialog', 'useRecordSave', 'Rounds', 'Danger'], Collabs: [], CreatorLists: ['CreatorListsForm'],
        // Part 3 (18 Dec 2026): Sales, the tracked links and the post's link only read and copy; nothing is saved.
        Sales: [],
        // Edit and Remove on every post and idea (29 Dec 2026).
        CardActions: ['useArchive', 'EditPost'],
    });
});

test('every Instagram piece that leaves something out asks about Instagram itself', () => {
    const askers = Object.values(ig).flatMap((src) => names(src).map((n) => [n, component(src, n)])).filter(([, s]) => /useChangeable\(/.test(s));
    assert.deepEqual(askers.map(([n]) => n), ['CalendarPage', 'IdeaBank', 'ListsForm', 'PostBody', 'StagePost', 'StepRow', 'CreatorsPage', 'CreatorBody', 'CollabBody', 'CreatorListsForm', 'CardActions', 'RemoveButton']);
    for (const [n, s] of askers)
        assert.match(s, /const canChange = useChangeable\('instagram'\);/, `${n} asks about Instagram, not another section`);
});

test('Instagram leaves out New post, New idea, idea edits, list saving, step marks and post saving for "view"', () => {
    assert.match(component(ig.Calendar, 'CalendarPage'), /actions=\{canChange \? \(<div[^]*?<FillMonthButton[^]*?>New post<\/Button>\s*<\/div>\) : null\}/);
    assert.match(component(ig.Calendar, 'MonthGrid'), /\{canChange && day >= today \? <button /, 'the + on a day');
    assert.match(component(ig.Ideas, 'IdeaBank'), /\{canChange \? <Button [^\n]*>New idea<\/Button> : null\}/);
    assert.match(component(ig.Ideas, 'IdeaBank'), /\{canChange \? \(<div className="row" style=\{\{ gap: 6 \}\}>\n\s*\{!archived \? <Button [^\n]*>Put in calendar/);
    assert.match(component(ig.Lists, 'ListsForm'), /\{canChange \? \(<div className="span-12 row"[^\n]*\n\s*<Button [^\n]*>Save lists<\/Button>/);
    assert.match(component(ig.Work, 'StepRow'), /\{canChange \? \(<span className="row"[^\n]*\n\s*<Button [^\n]*>Done<\/Button>/);
    assert.match(component(ig.Post, 'PostFields'), /\{canChange \? \(<div className="row"[^\n]*\n\s*<Button [^\n]*>Save changes<\/Button>/);
    assert.match(component(ig.Post, 'PostFields'), /const ro = !canChange;/);
    assert.match(component(ig.Post, 'Steps'), /\{canChange \? <SendBack /, 'send back');
    assert.match(component(ig.Post, 'WarningItems'), /\{canChange \? <input type="checkbox"/, 'the Read tick');
    assert.match(component(ig.Post, 'PostBody'), /\{canChange && p\.move_to \? <MoveOffer /, 'Move to, when at risk');
    assert.match(component(ig.Post, 'PostFields'), /<Footage value=\{draft\.assets\} readOnly=\{ro\}/, 'footage links');
    assert.match(component(ig.Post, 'Footage'), /if \(readOnly\) \{\n\s*return \(<Field label="Footage and edit links">/, 'links only shown');
    assert.match(component(ig.Ideas, 'IdeaBank'), /\{canChange \? \(<div className="row"[^]*?>Copy<\/Button>\n\s*<\/div>\) : null\}/, 'Copy');
});

test('Edit and Remove leave out both buttons for "view", and while INSTAGRAM_WORK_PAGE is off (owner, 29 Dec 2026)', () => {
    for (const n of ['CardActions', 'RemoveButton'])
        assert.match(component(ig.CardActions, n), /if \(!on \|\| !canChange\) return null;/, n);
    assert.match(component(ig.Calendar, 'CalendarPage'), /\{workPage \? <Button [^\n]*>Removed<\/Button> : null\}/);
    assert.match(component(ig.Calendar, 'CalendarPage'), /tools: workPage && canChange/);
});

test('Send back keeps the choice and the note when the server refuses it (18 Dec 2026)', () => {
    assert.match(component(ig.Post, 'useSave'), /return true;\n[^]*?return false;/, 'a save answers whether it worked');
    assert.match(component(ig.Post, 'SendBack'), /\.then\(\(saved\) => \{ if \(saved\) \{ setBackTo\(''\); setNote\(''\); \} \}\)/);
});

test('the calmer post panel leaves out every change for "view" (owner, 18 Dec 2026)', () => {
    const stage = ig.PostStage;
    assert.match(component(stage, 'StagePost'), /ro: !canChange/, 'every field read only');
    assert.match(component(stage, 'StagePost'), /\{canChange && Object\.keys\(changed\)\.length \? \(<div className="ig-save-bar">/, 'Save changes');
    assert.match(component(stage, 'StepNow'), /if \(!canChange\) return <span className="muted small">/, 'Done, Skip, person, date and Send back');
    assert.match(component(stage, 'Peek'), /\{canChange && p\.move_to \? <MoveOffer /, 'Move to, in the panel');
    assert.match(component(stage, 'FullPost'), /\{canChange && p\.move_to \? <MoveOffer /, 'Move to, on the full post');
    assert.match(component(stage, 'FullPost'), /\{canChange \? <span><Button variant="ghost" icon=\{p\.archived/, 'Archive');
    assert.match(component(stage, 'ArchivedLine'), /\{canChange \? <Button size="sm" icon="undo"/, 'Bring back');
    for (const [what, pattern] of [['words', /readOnly=\{ro\} onChange/], ['lists', /disabled=\{ro\} optional/], ['products', /<Products [^\n]*readOnly=\{ro\}/],
        ['links', /<Footage value=\{draft\.assets\} readOnly=\{ro\}/], ['AI flags', /checked=\{draft\.ai_media\} disabled=\{ro\}/]]) {
        assert.match(component(stage, 'FieldControl'), pattern, what);
    }
});

test('Creators and Collaborations leave out every change for "view" (owner, 17 Dec 2026)', () => {
    assert.match(component(ig.Creators, 'CreatorsPage'), /\{canChange \? <Button [^\n]*>Add creator<\/Button> : null\}/);
    assert.match(component(ig.Creators, 'CreatorBody'), /\{canChange \? <Danger /, 'Do not work with and Forget');
    assert.match(component(ig.Creators, 'CreatorBody'), /<Rounds page=\{page\} canChange=\{canChange && !c\.do_not_work\}/, 'no new round for a Do not work with creator');
    assert.match(component(ig.Creators, 'Rounds'), /\{canChange \? <div className="row"/, 'start a round');
    assert.match(component(ig.Creators, 'CreatorForm'), /const ro = !canChange;/);
    assert.match(component(ig.Creators, 'CreatorForm'), /\{canChange \? \(<div className="row"[^\n]*\n\s*<Button [^\n]*>Save<\/Button>/);
    assert.match(component(ig.Collabs, 'Stages'), /readOnly=\{!canChange\}/, 'stage dates');
    assert.match(component(ig.Collabs, 'Stages'), /onBlur=/, 'a stage date saves when the box is left, never per keystroke');
    assert.doesNotMatch(component(ig.Collabs, 'Stages'), /onChange=/);
    for (const label of ['Today', 'Skip', 'Undo skip'])
        assert.match(component(ig.Collabs, 'Stages'), new RegExp(`\\{canChange && [^\\n]*>${label}<\\/Button> : null\\}`), label);
    assert.match(component(ig.Collabs, 'CollabForm'), /const ro = !canChange;/);
    assert.match(component(ig.Collabs, 'CollabForm'), /\{canChange \? \(<div className="row"[^\n]*\n\s*<Button [^\n]*>Save<\/Button>/);
    assert.match(component(ig.Collabs, 'Reshare'), /if \(!canChange\) return null;/, 'Plan a reshare');
    assert.match(component(ig.CreatorLists, 'CreatorListsForm'), /\{canChange \? \(<div className="span-12 row"[^\n]*\n\s*<Button [^\n]*>Save creator lists<\/Button>/);
});
