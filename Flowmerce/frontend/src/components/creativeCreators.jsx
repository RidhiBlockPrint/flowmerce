'use client';
/* Creative > My creatives (owner, 14 Dec 2026): video editors and graphic designers see how the ads they made do,
 * beside the team's usual, so they can see what to fix. NO MONEY anywhere: no spend, sales, ROAS or cost, by the
 * owner's rule; the server sends none (backend creative/creators.py). Opening the tab is one request; opening an ad
 * is one more (its first and last day shown over its whole life). Who made each ad is set on Ad tags
 * (creativeMakers.jsx). Errors: a failed read shows on the page with Retry. */
import { useEffect, useState } from 'react';
import { qs, useApi } from '../lib/api';
import { fmtDay, fmtInt } from '../lib/format';
import { COMPARED_TEXT, clockText, compared, defaultMaker, holdLines, makerChoices, noTeamText, pctText } from '../lib/creators';
import { Button, Card, Empty, ErrorState, LoadingBlock, Pill, Skeleton } from './ui';
import { Drawer } from './overlays';
import { Icon } from './Icon';
import { Thumb, tagLabel } from './creativeTags';
import { useSignedIn } from './creativeMakers';

const FORMATS = [['', 'All formats'], ['video', 'Videos'], ['image', 'Pictures']];
const HOOKS = [['', 'Any hook'], ['strong', 'Strong hook'], ['usual', 'Usual hook'], ['weak', 'Weak hook']];
const STATUSES = [['', 'Running or stopped'], ['running', 'Running'], ['stopped', 'Stopped']];
const SORTS = [['newest', 'Newest first'], ['hook', 'Hook rate'], ['conversion', 'Conversion rate'], ['watch', 'Average watch'], ['reach', 'Times shown']];
const BAND = { strong: ['ok', 'Strong'], usual: ['neutral', 'Usual'], weak: ['crit', 'Weak'] };
const TONE = { above: 'ok', usual: 'neutral', below: 'crit' };
const SEARCH_WAIT_MS = 350;   // wait for typing to stop before asking the server

function Select({ label, value, options, onChange }) {
    return (<select className="select sm" style={{ width: 'auto' }} aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
      {options.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
    </select>);
}

export function CreatorsTab({ brand, range }) {
    const signedIn = useSignedIn();
    const [ask, setAsk] = useState({ format: '', hook: '', status: '', maker: defaultMaker(signedIn), sort: 'newest', page: 0 });
    const [typed, setTyped] = useState('');
    const [words, setWords] = useState('');
    const [open, setOpen] = useState(null);
    useEffect(() => { const t = setTimeout(() => setWords(typed.trim()), SEARCH_WAIT_MS); return () => clearTimeout(t); }, [typed]);
    useEffect(() => { setAsk((a) => ({ ...a, page: 0 })); }, [words, range.from, range.to, brand]);
    const set = (patch) => setAsk((a) => ({ ...a, page: 0, ...patch }));
    const q = useApi(`/creative/creators${qs({ brand, from: range.from, to: range.to, ...ask, q: words })}`);
    const d = q.data;
    return (<>
      {d && !d.teamListed && d.source !== 'demo' ? <p className="small muted mb-12">{noTeamText(signedIn)}</p> : null}
      {d ? <HookGroups hooks={d.hooks}/> : null}
      <div className="toolbar">
        <Select label="Made by" value={ask.maker} options={makerChoices(d?.makers, signedIn)} onChange={(maker) => set({ maker })}/>
        <Select label="Format" value={ask.format} options={FORMATS} onChange={(format) => set({ format })}/>
        <Select label="Hook" value={ask.hook} options={HOOKS} onChange={(hook) => set({ hook })}/>
        {d?.statusKnown === false ? null : <Select label="Running or stopped" value={ask.status} options={STATUSES} onChange={(status) => set({ status })}/>}
        <Select label="Sort" value={ask.sort} options={SORTS} onChange={(sort) => set({ sort })}/>
        <input className="input sm" style={{ width: 200 }} placeholder="Search ad name" aria-label="Search ad name" value={typed} onChange={(e) => setTyped(e.target.value)}/>
        {d ? <span className="small muted" style={{ marginLeft: 'auto' }}>{fmtInt(d.total)} ads</span> : null}
      </div>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !d ? <LoadingBlock rows={8}/> : (<div className="card flush">
        <div className="table-wrap"><table className="t compact">
          <thead><tr><th/><th>Ad</th><th>Made by</th><th>Shown</th><th className="r">Hook rate</th><th className="r">Avg watch</th><th className="r">Click rate</th><th className="r">Conversion</th></tr></thead>
          <tbody>{d.ads.map((a) => <AdRow key={a.adId} a={a} usual={d.usual[a.format]} onOpen={() => setOpen(a)}/>)}</tbody>
        </table></div>
        {!d.ads.length ? <Empty icon="image" title="No ads match">{d.total === 0 && !ask.maker && !words ? 'No ads were shown in this period.' : 'Change the filters or the period.'}</Empty> : null}
        <ServerPager d={d} onPage={(page) => setAsk((a) => ({ ...a, page }))}/>
      </div>)}
      {open && d ? <AdDrawer brand={brand} a={open} usual={d.usual[open.format]} minImpressions={d.minImpressions} onClose={() => setOpen(null)}/> : null}
    </>);
}

/** One ad: its picture, name, maker, dates in the period and figures, each coloured against the team. */
function AdRow({ a, usual, onOpen }) {
    const cell = (key, text) => {
        const where = a.judged ? compared(a[key], usual?.[key]) : null;
        return <td className="r" style={where && where !== 'usual' ? { color: `var(--${TONE[where]})`, fontWeight: 600 } : undefined} title={where ? COMPARED_TEXT[where] : undefined}>{text}</td>;
    };
    return (<tr className="clickable" onClick={onOpen}>
      <td style={{ width: 52, minWidth: 52 }}><Thumb src={a.thumbnailUrl} alt={a.name}/></td>
      <td className="title-cell" style={{ minWidth: 220 }}><span className="ttl" title={a.name}>{a.name}</span>
        <span className="sub">{a.format === 'video' ? 'Video' : 'Picture'}{a.band ? <> · <Pill tone={BAND[a.band][0]}>{BAND[a.band][1]} hook</Pill></> : null}{a.judged ? null : ' · too early to judge'}</span></td>
      <td className="small nowrap">{a.madeBy?.name ?? <span className="faint">Not set</span>}</td>
      <td className="small nowrap">{a.firstShown ? `${fmtDay(a.firstShown)} – ${fmtDay(a.lastShown)}` : '—'}{a.running === null ? null : <div className="faint xs">{a.running ? 'Running' : 'Stopped'}</div>}</td>
      {cell('hookRate', pctText(a.hookRate))}
      {cell('avgWatch', a.avgWatch === null ? '—' : `${a.avgWatch} s`)}
      {cell('ctr', pctText(a.ctr, 2))}
      {cell('conversionRate', pctText(a.conversionRate))}
    </tr>);
}

function ServerPager({ d, onPage }) {
    if (d.pages <= 1) return null;
    const from = d.page * d.pageRows + 1;
    return (<div className="card-foot row" style={{ justifyContent: 'space-between' }}>
      <span className="small muted">{fmtInt(from)}–{fmtInt(Math.min(d.total, from + d.pageRows - 1))} of {fmtInt(d.total)} ads</span>
      <span className="row" style={{ gap: 8 }}>
        <Button size="sm" variant="ghost" icon="chevronLeft" disabled={d.page === 0} onClick={() => onPage(d.page - 1)}>Previous</Button>
        <span className="small muted">Page {d.page + 1} of {d.pages}</span>
        <Button size="sm" variant="ghost" disabled={d.page >= d.pages - 1} onClick={() => onPage(d.page + 1)}>Next</Button>
      </span>
    </div>);
}

/** The hook types that stop the most and the fewest people, from the team's videos in the period. */
function HookGroups({ hooks }) {
    if (!hooks.best.length && !hooks.worst.length) return null;
    const list = (groups) => (<ul className="small" style={{ margin: 0, paddingLeft: 18 }}>
      {groups.map((g) => <li key={g.hookType}><b>{tagLabel(g.hookType)}</b>: {pctText(g.hookRate)} stop, {g.avgWatch === null ? '—' : `${g.avgWatch} s`} watched · {g.ads} videos</li>)}
    </ul>);
    return (<div className="grid cols-2 mb-12">
      <Card title="Openings that stop the most people" sub="The team's videos in these dates, by hook type">{list(hooks.best)}</Card>
      <Card title="Openings that stop the fewest" sub="Try a different opening before reusing these">{hooks.worst.length ? list(hooks.worst) : <span className="small muted">Not enough tagged videos yet.</span>}</Card>
    </div>);
}

/** One ad in full: link, dates over its whole life, figures against the team, the hold graph and what to look at. */
function AdDrawer({ brand, a, usual, minImpressions, onClose }) {
    const life = useApi(`/creative/creators/ad${qs({ brand, ad: a.adId })}`);
    const rows = [
        ['Hook rate', 'hookRate', pctText(a.hookRate), 'Of the times it was shown, how often the first quarter was watched'],
        ['Average watch', 'avgWatch', a.avgWatch === null ? '—' : `${a.avgWatch} s`, 'How long a play lasted, on average'],
        ['Watched to the end', 'endHold', pctText(a.endHold), 'Of the plays, how many reached 95% of the video'],
        ['Click rate', 'ctr', pctText(a.ctr, 2), 'Of the people shown it, how many clicked the link'],
        ['Added to cart', 'cartRate', pctText(a.cartRate), 'Of the clicks, how many added to cart'],
        ['Conversion rate', 'conversionRate', pctText(a.conversionRate), 'Of the clicks, how many bought'],
    ].filter(([, key]) => a.format === 'video' || !['hookRate', 'avgWatch', 'endHold'].includes(key));
    return (<Drawer title={a.name} onClose={onClose}>
      <div className="row-wrap mb-12" style={{ gap: 8 }}>
        {a.postUrl ? <a className="btn sm primary" href={a.postUrl} target="_blank" rel="noreferrer">View the ad <Icon name="external" size="sm"/></a> : <span className="small muted">Meta gave no link for this ad.</span>}
        {a.band ? <Pill tone={BAND[a.band][0]}>{BAND[a.band][1]} hook</Pill> : null}
      </div>
      {a.advice.length ? <div className="callout info mb-12"><Icon name="info"/><div>{a.advice.map((t) => <p key={t} style={{ margin: 0 }}>{t}</p>)}</div></div> : null}
      <dl className="kv mb-12">
        <dt>Made by</dt><dd>{a.madeBy?.name ?? 'Not set yet (the Creative team sets it on Ad tags)'}</dd>
        <dt>Made in Meta</dt><dd>{a.createdAt ? fmtDay(a.createdAt) : '—'}</dd>
        <dt>First shown</dt><dd>{life.error ? 'Could not be read' : !life.data ? <Skeleton w={90}/> : life.data.firstShown ? fmtDay(life.data.firstShown) : '—'}</dd>
        <dt>Last shown</dt><dd>{life.error ? 'Could not be read' : !life.data ? <Skeleton w={90}/> : life.data.lastShown ? `${fmtDay(life.data.lastShown)}${a.running ? ' (still running)' : ''}` : '—'}</dd>
        <dt>Times shown</dt><dd>{fmtInt(a.impressions)} in these dates · {fmtInt(a.linkClicks)} clicks · {fmtInt(a.purchases)} orders</dd>
        {a.tags.hook_type ? <><dt>Hook</dt><dd>{tagLabel(a.tags.hook_type)}{a.tags.hook_text ? ` · “${a.tags.hook_text}”` : ''}</dd></> : null}
        {a.tags.visual_style ? <><dt>Visual</dt><dd>{tagLabel(a.tags.visual_style)}</dd></> : null}
      </dl>
      {a.format === 'video' ? <HoldGraph a={a} team={usual?.hold ?? []}/> : null}
      <table className="t compact mt-12">
        <thead><tr><th>Figure</th><th className="r">This ad</th><th className="r">Team usual</th><th/></tr></thead>
        <tbody>{rows.map(([label, key, text, help]) => {
            const where = a.judged ? compared(a[key], usual?.[key]) : null;
            const mid = usual?.[key]?.mid;
            return (<tr key={key}><td title={help}>{label}</td><td className="r"><b>{text}</b></td>
              <td className="r muted">{mid === undefined || mid === null ? '—' : key === 'avgWatch' ? `${mid} s` : pctText(mid, key === 'ctr' ? 2 : 1)}</td>
              <td>{where ? <Pill tone={TONE[where]}>{COMPARED_TEXT[where]}</Pill> : null}</td></tr>);
        })}</tbody>
      </table>
      <p className="small muted mt-8">The team usual is the middle of the team&rsquo;s {a.format === 'video' ? 'videos' : 'pictures'} shown at least {fmtInt(minImpressions)} times in these dates{usual?.ads ? ` (${usual.ads})` : ''}.</p>
    </Drawer>);
}

/** Of the people who started the video, the share still watching along it: this ad against the team's middle. */
function HoldGraph({ a, team }) {
    if (!a.hold.length) return <p className="small muted">No plays in these dates, so no watch graph.</p>;
    const W = 340, H = 170;
    const g = holdLines(a.hold, team, { width: W, height: H, pad: 28 });
    return (<figure style={{ margin: 0 }}>
      <figcaption className="small"><b>Still watching</b> along the video{a.videoSeconds ? ` (${clockText(a.videoSeconds)} long)` : ''}</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`Still watching: ${a.hold.map((p) => `${p.share}% at ${p.at * 100}%`).join(', ')}`}>
        {g.grid.map((l) => (<g key={l.label}><line x1={28} x2={W - 28} y1={l.y} y2={l.y} stroke="var(--line-2)"/><text x={2} y={l.y + 4} fontSize="10" fill="var(--muted)">{l.label}</text></g>))}
        {g.ticks.map((t) => <text key={t.label} x={t.x} y={H - 8} fontSize="10" fill="var(--muted)" textAnchor="middle">{t.label}</text>)}
        {g.team ? <path d={g.team} fill="none" stroke="var(--muted)" strokeWidth="1.5" strokeDasharray="4 3"/> : null}
        <path d={g.own} fill="none" stroke="var(--accent)" strokeWidth="2.5"/>
      </svg>
      <div className="small muted row-wrap" style={{ gap: 12 }}>
        <span><span aria-hidden style={{ color: 'var(--accent)' }}>━</span> This ad</span>
        {g.team ? <span><span aria-hidden>┅</span> Team&rsquo;s middle</span> : <span>Team line shows once 8 videos have plays</span>}
      </div>
    </figure>);
}
