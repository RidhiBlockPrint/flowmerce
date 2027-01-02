'use client';
/* Creative Strategist > To make: the one-page brief of a card (owner, 22 Dec 2026; CREATIVE_TO_MAKE): what to change, the
 * words, the photos, who makes it and by when, and the step to the next stage. One request; every save sends the state it
 * was made from, so two people cannot overwrite each other. NO MONEY. Errors: every refused save shows the server's
 * reason and keeps what was typed. While CREATIVE_TEST_PLAN is on the card also says how its ad is tested and what became
 * of it: the server sends the budget and the sales only to people with Creative Strategist access. */
import { useState } from 'react';
import Link from 'next/link';
import { api, qs, useApi } from '../lib/api';
import { useApp } from '../lib/app';
import { fmtDateTime } from '../lib/format';
import { boardChangeable, changeOf, dueNote, moveLabel, needsLine, STAGE_NAME, testNote } from '../lib/creativeBoard';
import { lessonLine, verdictWords } from '../lib/creativeFix';
import { Footage, ProductFacts } from './creativeFootage';
import { CustomerWords } from './creativeReviews';
import { CheckedPill, ShotList } from './creativeVideoDetails';
import { AdPicture } from './creativeWinners';
import { Icon } from './Icon';
import { Button, Card, ErrorState, Field, LoadingBlock, Pill } from './ui';
import { useToast } from './overlays';

const WORDS_MAX = 4000;
const NOTE_MAX = 2000;
const PART_NAME = { footage: 'Footage', voiceover: 'Voiceover', text: 'On-screen text', music: 'Music', end_card: 'End card', photo: 'Photo', headline: 'Headline', layout: 'Layout', offer: 'Offer line' };
const partName = (k) => PART_NAME[k] ?? k;
const WORDS_STATE = { none: ['No words yet', 'neutral'], draft: ['Not approved yet', 'warn'], approved: ['Approved', 'ok'] };

export function CardBrief({ brand, id, today, notes, onClose }) {
    const { me } = useApp();
    const q = useApi(`/creative/board/${encodeURIComponent(id)}${qs({ brand })}`);
    const toast = useToast();
    const [busy, setBusy] = useState(null);   // the change being saved
    const c = q.data;
    const save = async (what) => {
        setBusy(Object.keys(what)[0]);
        try {
            q.setData(await api.patch(`/creative/board/${encodeURIComponent(id)}${qs({ brand })}`, changeOf(c, what)));
            return true;
        }
        catch (e) {
            toast.error(e);
            return false;
        }
        finally {
            setBusy(null);
        }
    };
    const back = <Button size="sm" variant="ghost" icon="chevronLeft" onClick={onClose}>Back to the board</Button>;
    if (q.error) return <>{back}<div className="mt-12"><ErrorState error={q.error} onRetry={q.reload}/></div></>;
    if (!c) return <>{back}<LoadingBlock rows={8}/></>;
    const locked = !boardChangeable(me.access?.levels) || Boolean(busy);
    return (<>
      <div className="row-wrap mb-12" style={{ gap: 10 }}>{back}<Pill tone={c.stage === 'live' ? 'ok' : 'info'}>{STAGE_NAME[c.stage]}</Pill></div>
      <div className="cb-brief">
        <div className="col" style={{ gap: 16 }}>
          <WhatToMake c={c} locked={locked} save={save}/>
          <Words key={`${c.words ?? ''}`} c={c} locked={locked} busy={busy} save={save}/>
          {c.video ? <Card title="The original, shot by shot" actions={<CheckedPill checked={c.video.checked}/>}><ShotList details={c.video}/></Card> : null}
          {c.material ? (<>
              <Footage brand={brand} c={c} locked={locked} busy={busy} save={save}/>
              <ProductFacts brand={brand} c={c} locked={locked} busy={busy} save={save}/></>) : null}
          {c.brief.production ? <Production c={c} notes={notes}/> : null}
          {c.test ? <TestPlan c={c} today={today}/> : null}
          {c.material ? null : <div className="cb-history-card"><History lines={c.history}/></div>}
        </div>
        <div className="col" style={{ gap: 16 }}>
          <Work c={c} today={today} locked={locked} busy={busy} save={save}/>
          <Card title="What the words may claim"><ul className="cc-list ok" style={{ margin: 0 }}>{c.claims.map((x) => <li key={x}>{x}</li>)}</ul></Card>
          {c.customer ? <CustomerWords w={c.customer}/> : null}
          {c.material ? <div className="cb-history-card"><History lines={c.history}/></div> : <Material c={c}/>}
        </div>
      </div>
    </>);
}

function WhatToMake({ c, locked, save }) {
    const b = c.brief;
    const facts = [['First 3 seconds', b.firstSeconds], ['Why', b.why], ['Product', b.product], ['You need', b.needs], ['Sizes', b.sizes], ['File name', b.fileName], ['Offer', b.offer]].filter(([, v]) => v);
    return (<Card title={c.title} sub={b.ad ? `From ${b.ad.name}` : 'A new ad'}>
      <div className={b.ad ? 'cb-what' : undefined}>
        {b.ad ? <AdPicture src={c.adPicture} name={b.ad.name} video={b.kind === 'video'}/> : null}
        <div className="col" style={{ gap: 14, minWidth: 0 }}>
          {b.fix ? <FixPart fix={b.fix}/> : null}
          {b.type === 'new_ad' && c.stage === 'brief' ? (<div className="seg sm" role="group" aria-label="Video or static" style={{ alignSelf: 'flex-start' }}>
              {[['video', 'Video'], ['static', 'Static']].map(([k, l]) => <button key={k} type="button" aria-pressed={b.kind === k} disabled={locked} onClick={() => (b.kind === k ? null : save({ kind: k }))}>{l}</button>)}
            </div>) : null}
          <div><span className="cw-label">{b.type === 'new_ad' ? 'The idea' : `The one change: ${b.change}`}</span>
            <dl className="cb-facts">{b.changes.map((x) => <div key={x.what}><dt>{partName(x.what)}</dt><dd>{x.text}</dd></div>)}</dl></div>
          {b.keep.length ? <p className="small" style={{ margin: 0 }}><b>Keep the same:</b> {b.keep.map(partName).join(', ')}.</p> : null}
          <dl className="cb-facts">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
        </div>
      </div>
    </Card>);
}

/** Why this ad is remade: what it is lacking, and the winner to look at (CREATIVE_FIX_ADS). */
function FixPart({ fix }) {
    const [title, text] = verdictWords(fix);
    const w = fix.learnFrom;
    return (<dl className="cb-facts" style={{ margin: 0 }}>
      <div><dt>Why remake it</dt><dd><b>{title}.</b> {text}</dd></div>
      <div><dt>Learn from</dt><dd>{w ? <>{w.postUrl ? <a href={w.postUrl} target="_blank" rel="noreferrer">{w.name} <Icon name="external" size="sm"/></a> : w.name}. </> : null}{lessonLine(fix)}
        {w?.opening ? <span style={{ display: 'block' }}>It opens: {w.opening.text}{w.opening.checked ? '' : ' (not checked)'}</span> : null}</dd></div>
    </dl>);
}

/** The words: typed here, approved here. What is typed stays when a save is refused. */
function Words({ c, locked, busy, save }) {
    const [text, setText] = useState(c.words ?? '');
    const changed = text.trim() !== (c.words ?? '');
    const [label, tone] = WORDS_STATE[c.wordsStatus];
    const closed = c.stage === 'live' || c.stage === 'dropped';
    return (<Card title="Words" actions={<Pill tone={tone} title={c.approvedBy ? `By ${c.approvedBy}` : undefined}>{label}</Pill>}>
      <Field label={c.brief.kind === 'video' ? 'On-screen text or script' : 'Headline and text'} counter={{ n: text.length, max: WORDS_MAX }}>
        <textarea className="input" rows={5} value={text} maxLength={WORDS_MAX} disabled={closed} onChange={(e) => setText(e.target.value)}/></Field>
      {c.problems.length && !changed ? <div className="callout warn mt-12"><span className="small"><b>To fix before approving:</b> {c.problems.join(' ')}</span></div> : null}
      {closed ? null : (<div className="row-wrap mt-12" style={{ gap: 8 }}>
          <Button size="sm" variant={changed ? 'primary' : 'secondary'} loading={busy === 'words'} disabled={locked || !changed} onClick={() => save({ words: text })}>Save words</Button>
          {c.wordsStatus === 'draft' ? <Button size="sm" variant={changed ? 'secondary' : 'primary'} icon="check" loading={busy === 'approve'} disabled={locked || changed || Boolean(c.approveNote)} onClick={() => save({ approve: true })}>Approve words</Button> : null}
          {c.wordsStatus === 'draft' && c.approveNote && !changed ? <span className="small muted">{c.approveNote}</span> : null}
          {changed ? <span className="small muted">Changed words are approved again.</span> : null}
        </div>)}
      {c.brief.ad?.primaryText || c.brief.ad?.headline ? (<details className="small mt-12"><summary>The original ad&rsquo;s words</summary>
          {c.brief.ad.headline ? <p><b>{c.brief.ad.headline}</b></p> : null}<p style={{ whiteSpace: 'pre-line' }}>{c.brief.ad.primaryText}</p></details>) : null}
    </Card>);
}

/** Who, when, and the step to the next stage. */
function Work({ c, today, locked, busy, save }) {
    const [due, setDue] = useState(c.due ?? '');
    const [note, setNote] = useState(c.note ?? '');
    const late = dueNote(c.due, c.stage, today);
    const closed = c.stage === 'live' || c.stage === 'dropped';
    const waiting = c.stage === 'brief' || c.stage === 'making' ? needsLine(c.missing) : '';
    // Someone who left the team keeps showing on their old work.
    const people = c.ownerId && !c.people.some((p) => p.id === c.ownerId) ? [{ id: c.ownerId, name: c.owner }, ...c.people] : c.people;
    return (<Card title="Who and when" actions={late ? <Pill tone={late[1]}>{late[0]}</Pill> : null}>
      <div className="col" style={{ gap: 12 }}>
        <Field label="Owner" hint={people.length ? undefined : 'The team list could not be read: reload the page.'}>
          <select className="select" value={c.ownerId ?? ''} disabled={locked || closed} onChange={(e) => save({ owner: e.target.value || null })}>
            <option value="">Choose a person</option>{people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
        <Field label="Due date"><input className="input" type="date" value={due} disabled={locked || closed} onChange={(e) => setDue(e.target.value)}
            onBlur={async () => { if (due !== (c.due ?? '') && !await save({ due: due || null })) setDue(c.due ?? ''); }}/></Field>
        <Field label="Note" counter={{ n: note.length, max: NOTE_MAX }}><textarea className="input" rows={2} value={note} maxLength={NOTE_MAX} disabled={closed} onChange={(e) => setNote(e.target.value)}/></Field>
        {note.trim() !== (c.note ?? '') ? <Button size="sm" loading={busy === 'note'} disabled={locked} onClick={() => save({ note })}>Save note</Button> : null}
        {waiting ? <p className="small" style={{ margin: 0 }}>{waiting}</p> : null}
        {c.moves.length ? <div className="row-wrap" style={{ gap: 8 }}>{c.moves.map((to, i) => (<Button key={to} size="sm" variant={i === 0 ? 'primary' : 'ghost'} loading={busy === 'move'}
            disabled={locked || (['making', 'review'].includes(to) && c.stage !== 'review' && c.missing.length > 0)} onClick={() => save({ move: to })}>{moveLabel(c.stage, to)}</Button>))}</div> : null}
        <NewAd c={c} locked={locked} busy={busy} save={save}/>
      </div>
    </Card>);
}

/** How the ad is tested, and what became of it once it is live. */
function TestPlan({ c, today }) {
    const { result, tested, when, where, money } = c.test;
    const note = testNote(result, today);
    const facts = [['What is tested', tested], ['First answer', result ? null : when], ['Test campaign', where?.campaign], ['New ad set', where?.ad_set], ['A winner moves to', where?.graduates_to]].filter(([, v]) => v);
    return (<Card title={c.stage === 'live' ? 'The test' : 'Test plan'} actions={note ? <Pill tone={note[1]}>{note[0]}</Pill> : null}>
      <div className="col" style={{ gap: 12 }}>
        {result?.viewers ? <p style={{ margin: 0 }}><b>{result.viewers}</b></p> : null}
        {result?.beside ? <p className="small muted" style={{ margin: 0 }}>The two ads ran at different times and to different people: a hint, not proof.</p> : null}
        {result?.stage === 'early' ? <p className="small" style={{ margin: 0 }}>Nobody has been shown the new ad yet.</p> : null}
        {result?.stage === 'unclear' && result.shop ? <p className="small" style={{ margin: 0 }}>It sends people to {result.shop}, and Meta does not see what is bought there.</p> : null}
        {result?.again ? <p className="small" style={{ margin: 0 }}><b>Make a new version.</b>{c.brief.ad ? <> The next one to try is under <Link href="/creative?tab=board&stage=idea">Idea</Link>.</> : null}</p> : null}
        {result?.money?.length ? <Lines title="So far" lines={result.money}/> : null}
        <dl className="cb-facts" style={{ margin: 0 }}>{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
        {money.length ? <Lines title="Budget and rule" lines={money}/> : null}
      </div>
    </Card>);
}

function Lines({ title, lines }) {
    return <div><span className="cw-label">{title}</span><ul className="cc-list" style={{ margin: '6px 0 0', paddingLeft: 0 }}>{lines.map((x) => <li key={x}>{x}</li>)}</ul></div>;
}

/** The ad made from this card: found by its code in Meta, or linked here. */
function NewAd({ c, locked, busy, save }) {
    const [adId, setAdId] = useState('');
    if (c.stage === 'live') {
        return (<div className="small"><b>Live in Meta:</b> {c.liveAdName ?? `ad ${c.liveAdId}`}
          {c.linkedByHand ? <> <Button size="sm" variant="ghost" loading={busy === 'liveAd'} disabled={locked} onClick={() => save({ liveAd: null })}>Take the link off</Button></> : <span className="muted"> (found by its code)</span>}</div>);
    }
    if (c.stage !== 'making' && c.stage !== 'review') return null;
    return (<div><Field label="Is the new ad in Meta?" hint={c.code ? `An ad named ${c.code} is found by itself after the next Meta read. Named another way? Paste its Ad ID.` : 'Paste its Ad ID from Ads Manager.'}>
        <input className="input" inputMode="numeric" value={adId} maxLength={30} placeholder="Ad ID" disabled={locked} onChange={(e) => setAdId(e.target.value)}/></Field>
      <div className="mt-12"><Button size="sm" loading={busy === 'liveAd'} disabled={locked || !adId.trim()} onClick={() => save({ liveAd: adId.trim() })}>Link the new ad</Button></div></div>);
}

function Material({ c }) {
    const { ad, photos, landingPage } = c.brief;
    if (!ad && !photos.length) return null;   // a new idea has no ad to take a product from
    return (<Card title="Product photos">
      {photos.length ? <div className="cb-photos">{photos.map((p) => (<a key={p.url} href={p.url} target="_blank" rel="noreferrer">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={p.url} alt={p.title} loading="lazy" referrerPolicy="no-referrer"/><span className="small">{p.title}</span></a>))}</div>
          : <p className="small muted" style={{ margin: 0 }}>The original ad had no product tagged when this was started, so there is no photo here. Tag products on Ad tags to get them on the next card.</p>}
      {landingPage ? <p className="small" style={{ margin: '10px 0 0' }}><a href={landingPage} target="_blank" rel="noreferrer">Page the ad opens <Icon name="external" size="sm"/></a></p> : null}
    </Card>);
}

function Production({ c, notes }) {
    return <Card title="Shot and production notes" sub="As the AI pack wrote them">
      {c.productionProblems.length ? <div className="callout warn mb-12"><span className="small"><b>Do not use as written:</b> {c.productionProblems.join(' ')}</span></div> : null}
      {notes(c.brief.production)}
    </Card>;
}

function History({ lines }) {
    if (!lines.length) return null;
    return (<Card title="What was done"><ul className="cb-history">{lines.map((h, i) => (<li key={`${h.at}-${i}`}><span>{h.what}</span><span className="small muted">{h.by_user}, {fmtDateTime(h.at)}</span></li>))}</ul></Card>);
}
