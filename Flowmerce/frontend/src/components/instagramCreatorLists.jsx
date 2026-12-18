'use client';
/*
 * Instagram > Lists, the creators' part (owner, 17 Dec 2026; docs/plans/instagram-creators.md): niches, where creators
 * are found and how they are contacted; the score weights (they must add up to 100); the red-flag cut-offs; the
 * timings of reminders, re-checks and code windows; and the five message templates with their warnings (claims not
 * confirmed, parts of the agreement and brief still missing). Shown on Lists while INSTAGRAM_CREATOR_WORK is on, and
 * read only when "Open creator lists" is pressed (GET /api/instagram/creator-work/lists). One save (PUT) carries the
 * version read: a save from an older copy is refused and the lists are read again. New weights re-score every
 * creator; new timings move the reminders of every open round at once.
 */
import { useState } from 'react';
import { api, useApi } from '../lib/api';
import { useChangeable } from '../lib/app';
import { TEMPLATE_LABEL, weightsTotal } from '../lib/instagramCreators';
import { CREATOR_SQL } from './instagramCreators';
import { ItemList } from './instagramLists';
import { IgError } from './instagramWork';
import { useToast } from './overlays';
import { Button, Card, Field, LoadingBlock, Pill } from './ui';

const KINDS = [['niche', 'Niches'], ['found_via', 'Found via'], ['channel', 'Contact by']];
// Shares are stored as fractions (0.002) and typed as percents (0.2).
const CUT_OFFS = [
    ['engagement_min', 'Engagement below (%)', true], ['engagement_min_followers', '… at followers from', false],
    ['views_min', 'Reel views below (% of followers)', true], ['numbers_max_age_days', 'Numbers older than (days)', false],
    ['sponsored_max', 'Sponsored posts above (%)', false],
];
const TIMINGS = [
    ['warm_up_days', 'Warm-up before contact'], ['follow_up_1_days', 'Follow-up 1 after contact'], ['follow_up_2_days', 'Follow-up 2 after follow-up 1'],
    ['arrival_check_days', 'Arrival check after gift'], ['content_due_days', 'Content due after gift'], ['reminder_gap_days', 'Each gentle reminder'],
    ['recheck_days', 'Re-check a creator after'], ['code_window_days', 'Code orders count for'],
];

export function CreatorListsCard() {
    const [opened, setOpened] = useState(false);
    if (!opened) {
        return (<Card className="span-12" title="Creator lists" sub="Niches, score weights, red-flag cut-offs, timings and message templates for Creators and Collaborations."
          actions={<Button icon="users" onClick={() => setOpened(true)}>Open creator lists</Button>}/>);
    }
    return <CreatorLists/>;
}

function CreatorLists() {
    const q = useApi('/instagram/creator-work/lists', { remember: false });
    if (q.error) return <div className="span-12"><IgError error={q.error} onRetry={q.reload} file={CREATOR_SQL}/></div>;
    if (!q.data) return <div className="span-12"><LoadingBlock rows={6}/></div>;
    return <CreatorListsForm key={q.data.creator_lists_version} page={q.data} onSaved={(d) => q.setData(d)} onReload={q.reload}/>;
}

function percentsIn(thresholds) {
    return Object.fromEntries(CUT_OFFS.map(([k, , pct]) => [k, String(pct ? +(thresholds[k] * 100).toFixed(4) : thresholds[k])]));
}

function CreatorListsForm({ page, onSaved, onReload }) {
    const toast = useToast();
    const canChange = useChangeable('instagram');
    const start = {
        lists: Object.fromEntries(KINDS.map(([k]) => [k, page.lists[k]])), weights: page.weights,
        cutOffs: percentsIn(page.thresholds), timings: page.timings, templates: page.templates,
    };
    const [draft, setDraft] = useState(start);
    const [saving, setSaving] = useState(false);
    const set = (part, value) => setDraft((d) => ({ ...d, [part]: value }));
    const differs = (part) => JSON.stringify(draft[part]) !== JSON.stringify(start[part]);
    const total = weightsTotal(draft.weights);
    const save = async () => {
        const body = { creator_lists_version: page.creator_lists_version };
        for (const [k] of KINDS) if (JSON.stringify(draft.lists[k]) !== JSON.stringify(start.lists[k])) body[k] = draft.lists[k];
        if (differs('weights') || differs('cutOffs')) {
            body.weights = Object.fromEntries(Object.entries(draft.weights).map(([k, v]) => [k, Number(v)]));
            body.thresholds = Object.fromEntries(CUT_OFFS.map(([k, , pct]) => [k, Number(draft.cutOffs[k]) / (pct ? 100 : 1)]));
        }
        if (differs('timings')) body.timings = Object.fromEntries(Object.entries(draft.timings).map(([k, v]) => [k, v === '' ? '' : Number(v)]));
        if (differs('templates')) body.templates = draft.templates;
        setSaving(true);
        try { onSaved(await api.put('/instagram/creator-work/lists', body)); toast.ok('Creator lists saved.'); }
        catch (e) { toast.error(new Error(`Creator lists: ${e.message}`)); if (e.status === 409) onReload(); }
        finally { setSaving(false); }
    };
    const changed = ['lists', 'weights', 'cutOffs', 'timings', 'templates'].some(differs);
    const ro = !canChange;
    return (<>
      <Card className="span-12" title="Creator lists" sub="Shared by both brands. An item taken out is archived: creators and rounds that use it keep its name.">
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 16 }}>
          {KINDS.map(([kind, title]) => (<section key={kind} aria-label={title}>
            <h3 className="card-title" style={{ marginBottom: 8 }}>{title}</h3>
            <ItemList items={draft.lists[kind]} readOnly={ro} onChange={(items) => set('lists', { ...draft.lists, [kind]: items })}/>
          </section>))}
        </div>
      </Card>
      <Card className="span-6" title={<>Score weights <Pill tone={total === 100 ? 'ok' : 'crit'}>{total} of 100</Pill></>} sub="How much each 0-5 rating counts. They must add up to 100.">
        <div className="row-wrap" style={{ gap: 8 }}>{page.criteria.map((c) => (<Field key={c.key} label={c.label}>
          <input className="input sm" type="number" min={0} max={100} style={{ width: 72 }} aria-label={`${c.label} weight`} readOnly={ro}
            value={draft.weights[c.key]} onChange={(e) => set('weights', { ...draft.weights, [c.key]: e.target.value })}/></Field>))}</div>
      </Card>
      <Card className="span-6" title="Red-flag cut-offs" sub="A creator past one of these shows a red flag.">
        <div className="row-wrap" style={{ gap: 8 }}>{CUT_OFFS.map(([k, label]) => (<Field key={k} label={label}>
          <input className="input sm" inputMode="decimal" style={{ width: 110 }} aria-label={label} readOnly={ro}
            value={draft.cutOffs[k]} onChange={(e) => set('cutOffs', { ...draft.cutOffs, [k]: e.target.value })}/></Field>))}</div>
      </Card>
      <Card className="span-12" title="Timings, in days" sub="A reminder that falls on a day off moves to the next working day.">
        <div className="row-wrap" style={{ gap: 8 }}>{TIMINGS.map(([k, label]) => (<Field key={k} label={label}>
          <input className="input sm" type="number" min={0} max={365} style={{ width: 80 }} aria-label={label} readOnly={ro}
            value={draft.timings[k]} onChange={(e) => set('timings', { ...draft.timings, [k]: e.target.value })}/></Field>))}</div>
      </Card>
      <Card className="span-12" title="Message templates" sub="Filled in on a creator or round as plain text to copy: {name}, {product}, {brand} and {handle} are filled in; other {words} are for you to write.">
        <div className="col" style={{ gap: 12 }}>{Object.keys(TEMPLATE_LABEL).map((k) => (<div key={k} className="col" style={{ gap: 4 }}>
          <Field label={TEMPLATE_LABEL[k]} counter={{ n: draft.templates[k].length, max: 5000 }}>
            <textarea className="input" rows={k === 'agreement' || k === 'brief' ? 8 : 3} maxLength={5000} aria-label={`${TEMPLATE_LABEL[k]} template`} readOnly={ro}
              value={draft.templates[k]} onChange={(e) => set('templates', { ...draft.templates, [k]: e.target.value })}/></Field>
          {(page.template_warnings?.[k] ?? []).map((w) => <span key={w.key} className="small"><Pill tone="warn">Check</Pill> {w.text}</span>)}
        </div>))}</div>
      </Card>
      {canChange ? (<div className="span-12 row" style={{ gap: 8 }}>
        <Button variant="primary" icon="check" loading={saving} disabled={saving || !changed || total !== 100} onClick={save}>Save creator lists</Button>
        {changed ? <span className="muted small">Not saved yet. Warnings update after saving.</span> : null}
      </div>) : null}
    </>);
}
