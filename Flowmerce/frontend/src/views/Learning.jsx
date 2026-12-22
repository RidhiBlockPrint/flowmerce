'use client';
/**
 * Learning (SEO & Blog): what Flowmerce learned from the team's own choices (backend services/learning.py).
 * Once a week per brand Flowmerce reads the topics the team chose and rejected, the edits made to AI drafts, the
 * pictures remade or discarded and the search results, and proposes short lessons. A lesson reaches the topic,
 * writing and picture prompts only after a person approves it. One request on open: GET /learning.
 */
import { useState } from 'react';
import { api, useApi, qs } from '../lib/api';
import { useApp, useBrandParam } from '../lib/app';
import { fmtDateTime, timeAgo } from '../lib/format';
import { Button, Card, Empty, ErrorState, LoadingBlock, PageHead, Pill, BrandTag } from '../components/ui';
import { useToast } from '../components/overlays';

const AREA_TONE = { topics: 'info', writing: 'neutral', pictures: 'outline' };

export default function Learning() {
    const brand = useBrandParam();
    const { can, brands } = useApp();
    const q = useApi(`/learning${qs({ brand })}`);
    if (q.error)
        return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data)
        return <LoadingBlock/>;
    const d = q.data;
    return (<>
      <PageHead title="Learning" sub={`Flowmerce reads the team's choices once every ${d.everyDays} days and proposes lessons. A lesson is used in topic, writing and picture prompts only after you approve it.`}/>
      <div className="col gap-16">
        {d.brands.map((b) => <BrandLearning key={b.brand} b={b} areas={d.areas} showBrand={d.brands.length > 1} brands={brands} can={can} reload={q.reload}/>)}
      </div>
    </>);
}

function BrandLearning({ b, areas, showBrand, brands, can, reload }) {
    const toast = useToast();
    const [busy, setBusy] = useState(null);
    const waiting = b.lessons.filter((x) => x.status === 'proposed');
    const inUse = b.lessons.filter((x) => x.status === 'approved');
    const aside = b.lessons.filter((x) => x.status === 'rejected' || x.status === 'retired');
    const decide = can('topic:decide');
    const lookNow = async () => {
        setBusy('run');
        try {
            const r = await api.post('/learning/run', { brand: b.brand });
            r.run?.status === 'failed' ? toast.error(r.run.message) : toast.ok(r.run?.message || 'Done.');
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(null);
            reload();
        }
    };
    const act = async (id, decision, lesson) => {
        setBusy(`${decision}:${id}`);
        try {
            await api.post(`/learning/lessons/${id}`, lesson === undefined ? { decision } : { decision, lesson });
            toast.ok({ approve: 'Approved: used from the next prompt on.', reject: 'Rejected: it will not be proposed again.', retire: 'Retired: no longer used.', restore: 'Back in Waiting for your review.' }[decision]);
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(null);
            reload();
        }
    };
    const lr = b.lastRun;
    const sub = lr ? `Last looked ${timeAgo(lr.started_at)}: ${(lr.message || lr.status).replace(/\.$/, '')}. Next look ${fmtDateTime(b.nextRunAt)}.` : 'Not looked yet. The first look reads the last 90 days.';
    return (<Card title={<span className="row">{showBrand ? <BrandTag id={b.brand} brands={brands}/> : null}What Flowmerce learned</span>} sub={sub} actions={can('workflow:run') ? <Button icon="sparkle" loading={busy === 'run'} onClick={lookNow} title="One Claude call, about $0.40. Nothing is spent when there are too few new choices.">Look now</Button> : null}>
      <div className="col gap-16">
        <section className="col gap-12">
          <h3 className="learn-head">Waiting for your review <Pill tone={waiting.length ? 'warn' : 'neutral'}>{waiting.length}</Pill></h3>
          {waiting.length ? waiting.map((x) => <Waiting key={x.id} x={x} areas={areas} decide={decide} busy={busy} act={act}/>) : <p className="muted small">Nothing waiting. New lessons appear here after the weekly look.</p>}
        </section>
        <section className="col gap-12">
          <h3 className="learn-head">In use <Pill tone="ok">{inUse.length}</Pill></h3>
          {inUse.length ? Object.keys(areas).filter((a) => inUse.some((x) => x.area === a)).map((a) => (<div key={a} className="col gap-4">
              <div className="faint small">{areas[a]}</div>
              {inUse.filter((x) => x.area === a).map((x) => (<div key={x.id} className="learn-row">
                  <span className="learn-text">{x.lesson}<Caution text={x.caution}/></span>
                  {decide ? <Button size="sm" variant="ghost" icon="x" loading={busy === `retire:${x.id}`} onClick={() => act(x.id, 'retire')}>Retire</Button> : null}
                </div>))}
            </div>)) : <Empty icon="sparkle" title="No lessons in use yet">Approve a lesson above, or write one below.</Empty>}
          {decide ? <AddLesson brand={b.brand} areas={areas} reload={reload}/> : null}
        </section>
        {aside.length ? (<details className="learn-aside">
            <summary className="muted small">Rejected and retired ({aside.length})</summary>
            <div className="col gap-4 mt-8">
              {aside.map((x) => (<div key={x.id} className="learn-row">
                  <Pill tone="neutral">{x.status === 'rejected' ? 'Rejected' : 'Retired'}</Pill>
                  <span className="learn-text muted">{areas[x.area]}: {x.lesson}</span>
                  {decide ? <Button size="sm" variant="ghost" icon="undo" loading={busy === `restore:${x.id}`} onClick={() => act(x.id, 'restore')}>Restore</Button> : null}
                </div>))}
            </div>
          </details>) : null}
      </div>
    </Card>);
}

/** Why a person should read this lesson twice (backend learning.caution). Nothing when there is no reason. */
function Caution({ text }) {
    return text ? <span className="learn-caution small"><Pill tone="warn">Check carefully</Pill> {text}</span> : null;
}

function Waiting({ x, areas, decide, busy, act }) {
    const [text, setText] = useState(x.lesson);
    const edited = text.trim() !== x.lesson;
    return (<div className="learn-card">
      <div className="row-wrap">
        <Pill tone={AREA_TONE[x.area]}>{areas[x.area] ?? x.area}</Pill>
        {x.replaces_id ? <Pill tone="warn">Replaces an older lesson</Pill> : null}
        <span className="faint small">{x.evidence}{x.examples ? ` · ${x.examples} examples` : ''}</span>
      </div>
      <Caution text={x.caution}/>
      {decide ? <textarea className="textarea" rows={2} value={text} onChange={(e) => setText(e.target.value)} aria-label="Lesson"/> : <p>{x.lesson}</p>}
      {decide ? (<div className="row-wrap">
          <Button size="sm" variant="primary" icon="check" loading={busy === `approve:${x.id}`} disabled={text.trim().length < 10} onClick={() => act(x.id, 'approve', edited ? text.trim() : undefined)}>{edited ? 'Approve with my wording' : 'Approve'}</Button>
          <Button size="sm" variant="ghost" icon="x" loading={busy === `reject:${x.id}`} onClick={() => act(x.id, 'reject')}>Reject</Button>
        </div>) : null}
    </div>);
}

function AddLesson({ brand, areas, reload }) {
    const toast = useToast();
    const [area, setArea] = useState('topics');
    const [text, setText] = useState('');
    const [busy, setBusy] = useState(false);
    const add = async () => {
        setBusy(true);
        try {
            await api.post('/learning/lessons', { brand, area, lesson: text.trim() });
            setText('');
            toast.ok('Added: used from the next prompt on.');
            reload();
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(false);
        }
    };
    return (<div className="learn-add">
      <select className="select sm" value={area} onChange={(e) => setArea(e.target.value)} aria-label="About">
        {Object.entries(areas).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
      <input className="input sm" value={text} onChange={(e) => setText(e.target.value)} placeholder="Write a lesson yourself, e.g. Never suggest topics about bath towels." aria-label="New lesson" onKeyDown={(e) => { if (e.key === 'Enter' && text.trim().length >= 10) add(); }}/>
      <Button size="sm" icon="plus" loading={busy} disabled={text.trim().length < 10} onClick={add}>Add</Button>
    </div>);
}
