'use client';
/* CRO Page attention (owner, managers' meeting of 10 Dec 2026; docs/plans/cro-journey.md parts 1 and 2): how visitors
 * behave on each page in Microsoft Clarity's figures. Every figure comes from /api/cro/page-attention
 * (modules/cro/attention.py), built from the Clarity rows already stored each day: no call to Clarity.
 * Made for someone who knows nothing about these figures (owner, 25 Dec 2026; docs/plans/cro-attention-simple.md): the
 * answer in one sentence, three plain questions, the pages to check with what to do, then all pages in four columns. A
 * page's other figures (scroll, time, code errors, the days before, the team's changes) open under its name. A page is
 * put on the list by the server: clearly worse than the pages like it, or than before. The words come from lib/cro.js.
 * Text is 15px or more. The picked days and the days compared with come from the bar above (views/Cro.jsx).
 * Error strategy: read only; a failed read or a missing Clarity project shows a notice in Updates. */
import { Fragment, useState } from 'react';
import { qs, useApi } from '../lib/api';
import { fmtDate, fmtInt } from '../lib/format';
import { ATTENTION_DEVICES, ATTENTION_PROBLEMS, CLARITY_FIRST, attentionAnswer, attentionCause, attentionChecks, attentionFilters, attentionName, attentionResult, attentionRows, attentionTiles, attentionTodo, changedText, compareLine, likeIt, pageAddress, secondsText, shareText } from '../lib/cro';
import { CroEmpty, CroGate } from './cro';
import { InfoMark } from './croOverview';
import { Notice } from './notices';

const NOTE_TITLE = { clarity: 'Page attention not shown.', links: 'Open in Clarity not set up.', changes: 'Changed pages not marked.' };
const TEXT = { fontSize: 15, lineHeight: 1.55 };
const SOFT = { ...TEXT, color: 'var(--ink-2)' };
const H2 = { fontSize: 20, fontWeight: 650, margin: 0 };
const PILL = { fontSize: 15, height: 'auto', padding: '3px 10px', whiteSpace: 'nowrap' };
const TONE = { crit: 'var(--crit)', ok: 'var(--ok)' };
const FIRST = 10;   // pages in the table before "Show all"
const PLAIN = ['See where they click', 'Watch their visits'];

/** A choice of a few, as the shared Seg but at the page's readable size (the shared one is 12 px). */
function Choice({ label, options, value, onChange }) {
    return (<div className="seg" role="group" aria-label={label} style={{ flexWrap: 'wrap', maxWidth: '100%' }}>
      {options.map((o) => <button key={o.key} type="button" aria-pressed={o.key === value} onClick={() => onChange(o.key)} style={{ fontSize: 15, height: 34, padding: '0 14px' }}>{o.label}</button>)}
    </div>);
}

/** CRO > Page attention (its own sidebar page since 11 Dec 2026): one request, when opened and when other days are picked. */
export function PageAttention({ rq }) {
    const q = useApi(`/cro/page-attention${qs(rq)}`);
    const [device, setDevice] = useState('all');
    return (<CroGate query={q}>
      {(d) => {
        const rows = attentionRows(d.pages, device, d.min_visits);
        const answer = attentionAnswer(rows, device);
        const checks = attentionChecks(rows);
        const line = compareLine(d.compare);
        return (<>
        {Object.entries(d.notes ?? {}).map(([k, msg]) => <Notice key={k} tone="info" title={NOTE_TITLE[k] ?? 'Not shown.'}>{msg}</Notice>)}
        {d.pages.length ? (<>
          <section className="card" style={{ padding: 20 }}>
            <div className="row" style={{ justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, flexWrap: 'wrap' }}>
              <div style={{ flex: '1 1 320px', minWidth: 0 }}>
                <h2 style={{ fontSize: 24, lineHeight: 1.3, fontWeight: 700, margin: 0, color: TONE[answer.tone] ?? 'var(--ink)' }}>{answer.title}</h2>
                <p style={{ fontSize: 16, lineHeight: 1.5, margin: '6px 0 0' }}>{answer.sub}</p>
              </div>
              <Choice label="Device" options={ATTENTION_DEVICES} value={device} onChange={setDevice}/>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 230px), 1fr))', gap: 12, marginTop: 16 }}>
              {attentionTiles(d, device, rows).map((t) => (<div key={t.key} style={{ border: '1px solid var(--line)', borderRadius: 12, padding: '12px 14px' }}>
                <div style={SOFT}>{t.ask}</div>
                <div style={{ fontSize: 22, lineHeight: 1.3, fontWeight: 700, margin: '2px 0', color: TONE[t.tone] ?? 'var(--ink)' }}>{t.answer}</div>
                <div style={SOFT}>{t.line}</div>
              </div>))}
            </div>
            <p style={{ ...SOFT, margin: '14px 0 0' }}>{line ?? `${fmtDate(d.from)} – ${fmtDate(d.to)}.`} <InfoMark text={`From Microsoft Clarity, once a day. A page is on the list only when it is clearly worse than the pages like it (product lists with product lists, product pages with product pages) or clearly worse than before, by more than chance. Pages under ${d.min_visits} visits are not judged. Page visits count a visitor once on each page they see. Clarity shows that visitors came back, not why.`}/></p>
          </section>
          {checks.length ? (<section className="card" style={{ padding: 20 }}>
            <h2 style={H2}>Check {checks.length === 1 ? 'this page' : 'these pages'} first</h2>
            <ol style={{ listStyle: 'none', margin: '14px 0 0', padding: 0, display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 340px), 1fr))', gap: 12 }}>
              {checks.map((row, i) => <Check key={row.path} n={i + 1} row={row} d={d} device={device}/>)}
            </ol>
          </section>) : null}
          <AllPages d={d} device={device} rows={rows}/>
        </>) : <CroEmpty icon="inbox" title="Too little data">No page has enough Clarity visits in these dates. Pick more days. Clarity&rsquo;s figures start on {fmtDate(CLARITY_FIRST)}.</CroEmpty>}
        </>);
      }}
    </CroGate>);
}

/** One page to check: what is wrong in a sentence, the page beside what it is judged against, the likely cause, what to do. */
function Check({ n, row, d, device }) {
    const [{ k, similar, before }, ...also] = row.look;
    const p = row.f.problems[k];
    const cause = before !== null ? attentionCause('worse', d.changed?.[row.path], d.compare) : null;
    const word = (key) => ATTENTION_PROBLEMS.find((x) => x.key === key).label;
    const bars = [['This page', p.rate, 'var(--crit)'], [likeIt(row.kind, k), similar, 'var(--muted)'], ['This page before', before, 'var(--muted)']].filter(([, r]) => r !== null);
    const digits = new Set(bars.map(([, r]) => shareText(r))).size < bars.length ? 1 : 0;   // "1.4%" and "0.6%", never "1%" twice
    return (<li style={{ border: '1px solid var(--line)', borderRadius: 12, padding: '14px 16px', minWidth: 0 }}>
      <div style={{ fontSize: 18, fontWeight: 700, lineHeight: 1.35 }}>{n}. {attentionName(row.path)}</div>
      <div style={{ ...SOFT, overflowWrap: 'anywhere' }}>{row.path}</div>
      <p style={{ fontSize: 16, lineHeight: 1.5, margin: '8px 0 10px' }}>{word(k)}: <b>{fmtInt(p.went)} of {fmtInt(p.of)} visits</b></p>
      {bars.map(([label, rate, color]) => (<div key={label} style={{ marginTop: 8 }}>
        <div className="row" style={{ ...TEXT, justifyContent: 'space-between', gap: 8 }}><span>{label}</span><b>{shareText(rate, digits)}</b></div>
        <div style={{ height: 10, borderRadius: 5, background: 'var(--line-2)', overflow: 'hidden' }}><div style={{ height: '100%', width: `${rate * 100}%`, background: color }}/></div>
      </div>))}
      {also.map((x) => <p key={x.k} style={{ ...TEXT, margin: '12px 0 0' }}><b>Also:</b> {word(x.k).toLowerCase()}, {fmtInt(row.f.problems[x.k].went)} of {fmtInt(row.f.problems[x.k].of)} visits</p>)}
      {cause ? <p style={{ ...TEXT, margin: '12px 0 0' }}><b>{cause.label}:</b> {cause.text}</p> : null}
      <p style={{ ...TEXT, margin: '12px 0 0' }}><b>What to do:</b> {cause?.marked ? 'If the change caused it, undo it. ' : ''}{attentionTodo(row.kind, row.path, k, device)}</p>
      {d.clarity ? <div style={{ ...TEXT, marginTop: 10 }}><ClarityLinks links={d.clarity} home={d.home} path={row.path} words={PLAIN}/></div> : null}
    </li>);
}

/** Every page in four columns, busiest first; a page's name opens the rest of its figures. */
function AllPages({ d, device, rows }) {
    const on = Boolean(d.compare?.on);
    const [filter, setFilter] = useState('all');
    const [open, setOpen] = useState(null);
    const [all, setAll] = useState(false);
    const picked = on && filter !== 'all' ? attentionRows(d.pages, device, d.min_visits, filter) : rows;
    const shown = all ? picked : picked.slice(0, FIRST);
    return (<section className="card" style={{ padding: '20px 0 0' }}>
      <div className="row" style={{ justifyContent: 'space-between', gap: 12, flexWrap: 'wrap', padding: '0 20px 14px' }}>
        <div><h2 style={H2}>All pages</h2><p style={{ ...SOFT, margin: '4px 0 0' }}>{on && filter !== 'all' ? 'Biggest change first' : 'Busiest first'}. Click a page for the rest of its figures.</p></div>
        {on ? <Choice label="Change" options={attentionFilters(d.counts, device, d.pages.length)} value={filter} onChange={setFilter}/> : null}
      </div>
      {shown.length ? (<div className="table-wrap"><table className="t compact" style={TEXT}>
        <thead><tr><th style={TEXT}>Page</th><th className="r hide-sm" style={TEXT}>Visits</th><th className="r" style={{ ...TEXT, whiteSpace: 'normal' }}>Came straight back</th><th style={TEXT}>In short</th></tr></thead>
        <tbody>{shown.map((row) => {
            const result = attentionResult(row);
            const isOpen = open === row.path;
            return (<Fragment key={row.path}><tr>
              <td style={TEXT}><button type="button" className="link-btn" aria-expanded={isOpen} title={row.path} onClick={() => setOpen(isOpen ? null : row.path)} style={{ textAlign: 'left', overflowWrap: 'anywhere' }}>{attentionName(row.path)}</button></td>
              <td className="r num hide-sm" style={TEXT}>{fmtInt(row.f.visits)}</td>
              <td className="r num" style={row.few ? SOFT : TEXT}>{row.few ? '—' : shareText(row.f.problems.quick_backs?.rate)}</td>
              <td style={TEXT}>{result.tone ? <span className={`pill ${result.tone}`} style={PILL}>{result.text}</span> : <span style={SOFT}>{result.text}</span>}</td>
            </tr>{isOpen ? <tr><td colSpan={4} style={{ paddingTop: 0 }}><More row={row} d={d}/></td></tr> : null}</Fragment>);
        })}</tbody>
      </table></div>) : <p style={{ ...TEXT, margin: 0, padding: '0 20px' }}>{`No page is clearly ${filter} than before on this device.`}</p>}
      <div className="row" style={{ ...SOFT, gap: 12, flexWrap: 'wrap', padding: '12px 20px 16px' }}>
        {picked.length > FIRST ? <button type="button" className="btn" aria-expanded={all} style={{ fontSize: 15, height: 38 }} onClick={() => setAll(!all)}>{all ? `Show the first ${FIRST}` : `Show all ${picked.length} pages`}</button> : null}
        <span>{`${fmtInt(d.too_few)} more page${d.too_few === 1 ? ' has' : 's have'} under ${d.min_visits} visits, too few to judge${d.more ? `; ${fmtInt(d.more)} quieter pages are not listed` : ''}.`}</span>
      </div>
    </section>);
}

/** The rest of one page's figures, each with what it was before and, for quick backs, what the pages like it have. */
function More({ row, d }) {
    const { f, before, beside, few } = row;
    const cause = row.change?.verdict === 'better' ? attentionCause('better', d.changed?.[row.path], d.compare) : null;
    const was = (text) => (before && before.visits ? ` · before ${text}` : '');
    const share = (g, k, counts) => {
        const p = g.problems[k];
        if (p?.rate === null || p?.rate === undefined) return '—';
        return p.went ? `${shareText(p.rate)}${counts ? ` (${fmtInt(p.went)} of ${fmtInt(p.of)})` : ''}` : 'none';
    };
    const depth = (g) => (g.scroll === null ? '—' : `${Math.round(g.scroll)}% of the page`);
    const lines = [
        ['Address', row.path, null],
        ['Visits', `${fmtInt(f.visits)}${before ? ` · before ${fmtInt(before.visits)}` : ''}${few ? ' · too few to judge the page' : ''}`, null],
        ...ATTENTION_PROBLEMS.map((x) => [x.label, `${share(f, x.key, true)}${x.key === 'quick_backs' && beside?.quick_backs ? ` · ${likeIt(row.kind, x.key).toLowerCase()} ${shareText(beside.quick_backs.rate)}` : ''}${was(before ? share(before, x.key) : '')}`, x.help]),
        ['Scrolled down', `${depth(f)}${was(before ? depth(before) : '')}`, 'How far down the page visitors went, on average.'],
        ['Time on the page', `${secondsText(f.time_s)}${f.active_s !== null ? `, ${secondsText(f.active_s)} of it active` : ''}${was(before ? secondsText(before.time_s) : '')}`, 'Clarity does not say whether this is per visit; it is shown as per visit.'],
    ];
    const marked = changedText(d.changed, row.path);
    return (<div style={{ ...TEXT, padding: '12px 14px', borderRadius: 8, background: 'var(--surface-2)', whiteSpace: 'normal' }}>
      {lines.map(([label, text, help]) => <div key={label} style={{ marginTop: 4, overflowWrap: 'anywhere' }}><b>{label}:</b> {text}{help ? <> <InfoMark text={help}/></> : null}</div>)}
      {cause ? <div style={{ marginTop: 4 }}><b>{cause.label}:</b> {cause.text}{cause.marked ? ' Keep the change, and try the same on similar pages.' : ''}</div>
          : marked ? <div style={{ marginTop: 4 }}><b>Team:</b> {marked}</div> : null}
      {d.clarity ? <div style={{ marginTop: 10 }}><ClarityLinks links={d.clarity} home={d.home} path={row.path} words={PLAIN}/></div> : null}
    </div>);
}

/**
 * Open heatmap / Watch recordings for one page. Clarity documents no link that opens one page's heatmap or recordings
 * (checked 11 Dec 2026), so the link opens the project's page and the page's address is copied for Clarity's URL box.
 */
export function ClarityLinks({ links, home, path, words = ['Open heatmap', 'Watch recordings'] }) {
    const [copied, setCopied] = useState(false);
    if (!links) return null;
    const address = pageAddress(home, path);
    const copy = () => {
        navigator.clipboard?.writeText(address).then(() => setCopied(true), () => setCopied(false));
    };
    const tip = `Opens Clarity in a new tab and copies ${address}: paste it into Clarity's URL filter and pick the device.`;
    return (<span className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
      <a className="link-btn" href={links.heatmaps} target="_blank" rel="noopener noreferrer" title={tip} onClick={copy}>{words[0]}</a>
      <a className="link-btn" href={links.recordings} target="_blank" rel="noopener noreferrer" title={tip} onClick={copy}>{words[1]}</a>
      {copied ? <span style={{ fontSize: 15, color: 'var(--ink-2)' }}>Address copied</span> : null}
    </span>);
}
