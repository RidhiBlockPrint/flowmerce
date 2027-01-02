'use client';
/* Creative Strategist > Winners (step 3 of the Creative redesign, owner 22 Dec 2026; CREATIVE_WINNERS): one picture
 * card per creative, copies counted together: what it sold, why (its tags) and, for a video, where viewers left. One
 * request when the page opens (/api/creative/winners); the tag lists are read only when Edit tags is pressed.
 * Faded (owner, 22 Dec 2026; CREATIVE_FADED): a second request, once the cards show, says which losers sold well before
 * these dates; when it fails they stay Losers and the page says so.
 * Fix this ad (owner, 31 Dec 2026; CREATIVE_FIX_ADS): the cards' own request also says whether to keep, fix or stop
 * remaking each ad; a loser's verdict waits for the second request, which may turn it into "Bring it back". When that
 * request fails the verdict shows as it was. "Make the fix" that is refused shows the server's reason.
 * Errors: a page that cannot be read says so with Retry; a tag that cannot be saved keeps the box open and says why;
 * a picture Meta no longer serves shows as "No picture". Nothing is ever changed in Meta. */
import { useEffect, useMemo, useRef, useState } from 'react';
import { api, LoadGateContext, qs, useApi } from '../lib/api';
import { useApp } from '../lib/app';
import { boardChangeable } from '../lib/creativeBoard';
import { changeLine, confirmedCard, differences, FIX_RESULTS, hasFixResult, isFixResult, keepsViewersLine, lessonLine, offersVersion, verdictWords, worthFixing } from '../lib/creativeFix';
import { leftLine, notesButton } from '../lib/creativeVideoDetails';
import { addDays, fmtInt } from '../lib/format';
import { fmtMoney } from '../lib/shipping';
import { Icon } from './Icon';
import { VideoNotes } from './creativeVideoDetails';
import { EditAdTags, tagLabel, tagsChanged, VerdictPill } from './creativeTags';
import { Button, Empty, ErrorState, LoadingBlock, Paged, Pill } from './ui';
import { Dialog, useToast } from './overlays';

const CARDS = 15;   // a page (owner, 2 Dec 2026)
const RUNNING_DAYS = 3;   // as the server's: an ad shown within so many days of the newest figures is running
const KINDS = [['', 'All'], ['video', 'Video'], ['static', 'Static']];
const RESULTS = [['', 'All results'], ['winner', 'Winners'], ['average', 'Average'], ['loser', 'Losers']];
const WHY = [['hook_type', 'Hook'], ['visual_style', 'Look'], ['offer', 'Offer'], ['audience', 'For'], ['product_type', 'Product'],
    ['print', 'Print'], ['color', 'Color']];
/** The four parts of a video: its share of viewers who stay, and how an editor calls it. */
const PARTS = [['p1', '0–25%', 'opening'], ['p2', '25–50%', 'second quarter'], ['p3', '50–75%', 'middle'], ['p4', '75–95%', 'ending']];

/** The result a card shows: a loser that sold well before these dates has faded. */
export const resultOf = (c, faded) => (c.verdict === 'loser' && faded[c.adId] ? 'faded' : c.verdict);
/** The results to choose from; Faded only once it is known which ads faded, To fix and Stop while those are worked out. */
export const resultsWith = (known, fixes) => [...RESULTS, ...(known ? [['faded', 'Faded']] : []), ...(fixes ? FIX_RESULTS : [])];
/** Whether a card belongs under the chosen result. */
const under = (c, result, faded) => !result || (isFixResult(result) ? hasFixResult(c, result) : resultOf(c, faded) === result);

const isVideo = (c) => c.format === 'video';
const kindOf = (c) => (isVideo(c) ? 'video' : 'static');
const times = (v) => (v === null || v === undefined ? '—' : `${v}x`);
const percent = (v) => `${Math.round(v)}%`;

export function AdPicture({ src, name, video }) {
    const [gone, setGone] = useState(false);
    // eslint-disable-next-line @next/next/no-img-element
    const picture = src && !gone ? <img src={src} alt={`Ad: ${name}`} loading="lazy" referrerPolicy="no-referrer" onError={() => setGone(true)}/>
        : <span className="cw-nopic"><Icon name="image"/> No picture from Meta</span>;
    return <div className="cw-picture">{picture}{video ? <span className="cw-kind"><Icon name="video" size="sm"/> Video</span> : null}</div>;
}

/** What to fix in a video, said from its weakest part; from its strong ones when none is weak. */
export function viewersLine(video, usual) {
    const word = Object.fromEntries(PARTS.map(([k, , w]) => [k, w]));
    if (video.gap) {
        const { part } = video.gap;
        return `Fix the ${word[part]}: ${percent(video.parts[part].share)} stay through it, ${percent(usual[part])} is usual here.`;
    }
    const strong = PARTS.filter(([k]) => video.parts[k]?.level === 'strong').map(([k]) => word[k]);
    if (strong.length) return `Keep the ${strong.join(' and the ')}: better than your other videos.`;
    return 'No part is clearly weaker than your other videos.';
}

function Viewers({ video, usual, line }) {
    return (<div className="cw-viewers">
      <span className="cw-label">Where viewers left</span>
      <div className="cw-parts">{PARTS.map(([k, label, word]) => {
          const p = video.parts[k];
          return (<div key={k} className={`cw-part ${video.gap?.part === k ? 'weakest' : p?.level ?? 'none'}`}
              title={p ? `${percent(p.share)} of viewers stay through the ${word}${usual[k] === null ? '' : `; ${percent(usual[k])} is usual here`}` : `Too few viewers reached the ${word}`}>
              <b>{p ? percent(p.share) : '—'}</b><span>{label}</span></div>);
      })}</div>
      {line ? <p className="small">{viewersLine(video, usual)}</p> : null}
    </div>);
}

/** The tags that say why it sold, and whether a person has checked them. */
function Why({ c }) {
    const known = WHY.filter(([k]) => c.why[k]);
    return (<div className="cw-why">
      <span className="cw-label">Why <Pill tone={c.checked ? 'ok' : 'warn'}>{c.checked ? 'Checked by a person' : c.tagged ? 'Claude\u2019s tags, not checked' : 'Not tagged yet'}</Pill></span>
      {c.tags.hook_text ? <p className="cw-hook">&ldquo;{c.tags.hook_text}&rdquo;</p> : null}
      {known.length ? <dl>{known.map(([k, label]) => <div key={k}><dt>{label}</dt><dd>{tagLabel(c.why[k])}</dd></div>)}</dl> : null}
      {c.productTitle ? <p className="small muted">{c.productTitle}</p> : null}
    </div>);
}

/** Whether to keep, fix or stop remaking the ad, what it is lacking and which winner to learn from. */
function Verdict({ c, checking, teacher }) {
    if (checking) return <div className="cw-verdict"><p className="small muted" role="status">Checking earlier sales&hellip;</p></div>;
    const [title, text, tone] = verdictWords(c.fix, c);
    const { learnFrom: w, point } = c.fix;
    const openings = point === 'p1' && c.notes?.opening && teacher?.notes?.opening ? [['This ad opens', c.notes], ['The winner opens', teacher.notes]] : [];
    return (<div className={`cw-verdict ${tone}`}>
      <p><b>{title}.</b> {text}</p>
      {worthFixing(c.fix) ? (<>
          <p className="small"><b>Learn from:</b> {w ? <>{w.postUrl ? <a href={w.postUrl} target="_blank" rel="noreferrer">{w.name}</a> : w.name}. </> : null}{lessonLine(c.fix)}</p>
          {differences(c.fix).map(([what, mine, theirs]) => <p key={what} className="small muted">{what}: this ad “{tagLabel(mine)}”, the winner “{tagLabel(theirs)}”.</p>)}
          {openings.map(([label, n]) => <p key={label} className="small"><b>{label}:</b> {n.opening}{n.checked ? '' : ' (not checked)'}</p>)}
          <p className="small">{changeLine(c.fix)}</p></>) : null}
    </div>);
}

function WinnerCard({ c, sold, usual, money, demo, now, checking, teacher, fixing, onEdit, onVersion, onFix, onVideo }) {
    const left = checking ? null : leftLine(c.notes);
    const fixable = onFix && !checking && worthFixing(c.fix);
    const figures = [['Purchases', fmtInt(c.purchases)], ['Spend', money(c.spend)], ['ROAS', times(c.roas)], ['Per purchase', money(c.cpa)]];
    return (<article className="card cw-card" aria-label={c.name}>
      <AdPicture src={c.thumbnailUrl} name={c.name} video={isVideo(c)}/>
      <div className="cw-body">
        <div className="row-wrap cw-pills"><VerdictPill verdict={sold ? 'faded' : c.verdict}/>{now ? <Pill tone={c.running ? 'info' : 'neutral'}>{c.running ? 'Running' : 'Not running'}</Pill> : null}{c.copies > 1 ? <Pill>{fmtInt(c.copies)} copies</Pill> : null}</div>
        <h3 className="cw-name" title={c.name}>{c.name}</h3>
        <dl className="cw-figures">{figures.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
        {sold ? <p className="small"><b>Sold well before these dates:</b> {fmtInt(sold.purchases)} purchases, ROAS {times(sold.roas)}. Refresh it, don&rsquo;t drop the idea.</p> : null}
        {c.marketplace ? <p className="small muted">Sells on {c.marketplace}: Meta does not see those sales.</p> : null}
        {c.fix ? <Verdict c={c} checking={checking} teacher={teacher}/> : null}
        <Why c={c}/>
        {c.video ? <Viewers video={c.video} usual={usual} line={!checking && keepsViewersLine(c)}/> : isVideo(c) ? <p className="small muted">Too few viewers to say where they left.</p> : null}
        {left ? <p className="small">{left}</p> : null}
        <div className="cw-actions">
          {fixable ? <Button size="sm" variant="primary" icon="plus" loading={fixing === c.adId} disabled={demo || Boolean(fixing)} onClick={() => onFix(c)}>Make the fix</Button> : null}
          {onVersion && !checking && offersVersion(c) ? <Button size="sm" variant={fixable ? 'secondary' : 'primary'} icon="plus" disabled={demo} onClick={() => onVersion(c)}>Make a new version</Button> : null}
          {c.postUrl ? <a className="btn sm" href={c.postUrl} target="_blank" rel="noreferrer">Open the ad <Icon name="external" size="sm"/></a> : null}
          {onVideo && isVideo(c) ? <Button size="sm" variant="ghost" icon="video" onClick={() => onVideo(c)}>{notesButton(c.notes)}</Button> : null}
          <Button size="sm" variant="ghost" icon="edit" disabled={demo} onClick={() => onEdit(c)}>{c.checked ? 'Edit tags' : 'Check tags'}</Button>
        </div>
      </div>
    </article>);
}

/** The versions that can be made of one ad; the one chosen becomes a card on To make. */
function NewVersion({ brand, ad, openCard, onClose }) {
    const { me } = useApp();
    const q = useApi(`/creative/board/choices${qs({ brand, ad: ad.adId })}`, { remember: false });
    const toast = useToast();
    const [busy, setBusy] = useState(null);
    const start = async (v) => {
        setBusy(v.id);
        try {
            openCard((await api.post(`/creative/board${qs({ brand })}`, { source: 'version', id: v.id, adId: ad.adId })).id);
        }
        catch (e) {
            toast.error(e);
            setBusy(null);
        }
    };
    return (<Dialog title="Make a new version" sub={ad.name} onClose={onClose}>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !q.data ? <LoadingBlock rows={4}/> : q.data.choices.length ? (<div className="cb-choices">
          {q.data.choices.map((v) => (<div key={v.id}><span><b>{v.title}</b><span className="small muted" style={{ display: 'block' }}>{v.id.startsWith('video:') ? 'Video' : 'Static'}</span></span>
              {v.cardId ? <Button size="sm" onClick={() => openCard(v.cardId)}>Open</Button>
                  : <Button size="sm" variant="primary" loading={busy === v.id} disabled={Boolean(busy) || !boardChangeable(me.access?.levels)} onClick={() => start(v)}>Start</Button>}</div>))}
        </div>) : <Empty icon="image" title="No version to make">A catalogue ad shows the store&rsquo;s own product pictures, and versions already in Meta are not offered again.</Empty>}
    </Dialog>);
}

function Choice({ label, options, value, onChange, countOf }) {
    const box = useRef(null);
    // On a phone the choices scroll sideways: bring the chosen one into view, as when To make links to To fix.
    useEffect(() => {
        const chosen = box.current.querySelector('[aria-pressed="true"]');
        if (chosen) box.current.scrollLeft += chosen.getBoundingClientRect().right - box.current.getBoundingClientRect().right + 8;
    }, [value, options.length]);
    return (<div ref={box} className="seg sm" role="group" aria-label={label}>
      {options.map(([k, l]) => <button key={k} type="button" aria-pressed={k === value} onClick={() => onChange(k)}>{l} · {fmtInt(countOf(k))}</button>)}
    </div>);
}

/** `kind` and `result` are kept in the address, so Back returns to the same cards. */
export function WinnersTab(props) {
    const { brand, range, dates } = props;
    const q = useApi(`/creative/winners${qs({ brand, from: range.from, to: range.to })}`);
    if (q.error) return <>{dates}<ErrorState error={q.error} onRetry={q.reload}/></>;
    if (!q.data) return <>{dates}<LoadingBlock rows={6}/></>;
    // Outside the page's load gate: the cards show at once and never wait for the earlier sales.
    return <LoadGateContext.Provider value={null}><Winners {...props} q={q}/></LoadGateContext.Provider>;
}

/** The cards once they are read (`q`), marked as Faded when the earlier sales arrive. */
function Winners({ q, brand, range, today, kind, result, setFilter, dates, openCard }) {
    const d = q.data;
    // Of the dates on screen, so a mark never belongs to other cards.
    const before = useApi(d.fadedMarks ? `/creative/winners/faded${qs({ brand, from: d.from, to: d.to })}` : null);
    const marks = before.data && before.data.from === d.from && before.data.to === d.to ? before.data.faded : null;
    const faded = useMemo(() => marks ?? {}, [marks]);
    const { me } = useApp();
    const [editing, setEditing] = useState(null);
    const [versioning, setVersioning] = useState(null);
    const [watching, setWatching] = useState(null);   // the ad whose video box is open
    const [fixing, setFixing] = useState(null);   // the ad whose fix is being started
    const toast = useToast();
    const boardOn = !(me.pagesOff ?? []).includes('creativeToMake');
    // Dates that ended earlier cannot say whether an ad runs now.
    const now = range.to >= addDays(today, -RUNNING_DAYS);
    // A loser's verdict waits for the earlier sales, unless they cannot be read.
    const unsure = Boolean(d.fixes && d.fadedMarks && !marks && !before.error);
    const isChecking = (c) => unsure && c.verdict === 'loser';
    const confirmed = marks ? before.data.fixes : null;
    const cards = useMemo(() => (confirmed ? d.cards.map((c) => confirmedCard(c, confirmed[c.adId])) : d.cards), [d.cards, confirmed]);
    const ofKind = useMemo(() => cards.filter((c) => !kind || kindOf(c) === kind), [cards, kind]);
    const shown = useMemo(() => ofKind.filter((c) => under(c, result, faded)), [ofKind, result, faded]);
    const money = (v) => (v === null || v === undefined ? '—' : fmtMoney(v, d.currency || 'USD'));
    const saved = () => { tagsChanged(); q.reload(); };
    const waiting = (result === 'faded' || isFixResult(result)) && d.fadedMarks && !marks && !before.error;
    const makeFix = async (c) => {
        setFixing(c.adId);
        try {
            openCard((await api.post(`/creative/board${qs({ brand })}`, { source: 'version', adId: c.adId, fix: { from: d.from, to: d.to } })).id);
        }
        catch (e) {
            toast.error(e);
            setFixing(null);
        }
    };
    return (<>
      <div className="cc-toolbar mb-16">
        {dates}
        <Choice label="Video or static" options={KINDS} value={kind} onChange={(k) => setFilter({ kind: k })} countOf={(k) => cards.filter((c) => !k || kindOf(c) === k).length}/>
        <Choice label="Result" options={resultsWith(marks, d.fixes && !unsure)} value={result} onChange={(k) => setFilter({ result: k })} countOf={(k) => ofKind.filter((c) => under(c, k, faded)).length}/>
      </div>
      <p className="small muted mb-12">A winner has at least {fmtInt(d.minPurchases)} purchases and a ROAS of {times(d.rule.target_roas)} or more, copies of the same ad counted together.
        {d.tooEarly ? ` ${fmtInt(d.tooEarly)} more had under ${money(d.rule.min_spend)} spend or too few views to judge.` : ''}
        {marks ? ` Faded ads lost in these dates but had ${fmtInt(d.minPurchases)} or more purchases before them, at break-even or better.` : ''}</p>
      {before.error ? <p className="small mb-12">The earlier sales could not be read, so ads that faded show as losers{d.fixes ? ': one told to stop or fix may have sold well before' : ''}. <Button size="sm" onClick={before.reload} icon="refresh">Retry</Button></p> : null}
      {waiting ? <LoadingBlock rows={6}/> : shown.length ? (<Paged rows={shown} size={CARDS} resetKey={`${kind}|${result}|${range.from}|${range.to}`}>
          {(page) => <div className="cw-grid">{page.map((c) => <WinnerCard key={c.adId} c={c} sold={c.verdict === 'loser' ? faded[c.adId] : null} usual={d.usual} money={money} demo={d.source === 'demo'} now={now} checking={isChecking(c)} teacher={cards.find((w) => w.adId === c.fix?.learnFrom?.adId)} fixing={fixing} onEdit={setEditing} onVersion={boardOn ? setVersioning : null} onFix={boardOn && boardChangeable(me.access?.levels) ? makeFix : null} onVideo={d.videoDetails ? setWatching : null}/>)}</div>}
        </Paged>) : <div className="card"><Empty icon="image" title="No ads match">{cards.length ? 'Choose another result or kind.' : 'No ad in these dates had enough spend to judge. Try a longer period.'}</Empty></div>}
      {editing ? <EditAdTags brand={brand} ad={editing} details={d.tagDetails} onClose={() => setEditing(null)} onSaved={saved}/> : null}
      {watching ? <VideoNotes brand={brand} ad={watching} onClose={() => setWatching(null)} onChanged={q.reload}/> : null}
      {versioning ? <NewVersion brand={brand} ad={versioning} openCard={openCard} onClose={() => setVersioning(null)}/> : null}
    </>);
}
