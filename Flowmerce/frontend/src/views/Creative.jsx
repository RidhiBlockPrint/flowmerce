'use client';
/* Creative Strategist: what the ads show (by format and hook), saved concept ideas with a ready brief, and the
 * creative pack Claude writes from those findings. One store at a time, like CRO: when the top bar says "All",
 * the page shows its own Ridhi / CPC switch. No tab bar: the sidebar's menu opens Insights / Concepts / AI pack /
 * Ad tags / Product context
 * (?tab=), and the title names the open one. */
import { useEffect, useRef, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useBrandParam } from '../lib/app';
import { useSearchParams } from '../lib/nav';
import { Button, Card, Empty, ErrorState, LoadingBlock, PageHead, Pill } from '../components/ui';
import { Icon } from '../components/Icon';
import { useToast } from '../components/overlays';
import { fmtInt } from '../lib/format';
import { fmtMoney } from '../lib/shipping';
import { DateRangePicker } from '../components/croDates';
import { fmtSpan, isRangeKey, presetRange, rangeDays } from '../lib/cro';
import { AdTagsTab, ProductsTab, WhatWinsSection } from '../components/creativeTags';

const STORES = [{ key: 'ridhi', label: 'Ridhi' }, { key: 'cpc', label: 'CPC' }];
const DEFAULT_RANGE = 'last-30-days';
/** Today in the browser's own date, YYYY-MM-DD: ad figures carry no store timezone of their own,
 * unlike Shopify orders, so there is no "store's today" to ask for here. */
const browserToday = () => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};
const TABS = [
    { key: 'overview', label: 'Insights' },
    { key: 'concepts', label: 'Concepts' },
    { key: 'pack', label: 'AI pack' },
    { key: 'tags', label: 'Ad tags' },
    { key: 'products', label: 'Product context' },
];
const FUNNEL_LABEL = { tof: 'Top of funnel', mof: 'Middle of funnel', bof: 'Bottom of funnel' };
const FUNNEL_TONE = { tof: 'info', mof: 'neutral', bof: 'ok' };

const pct1 = (v) => (v === null || v === undefined ? '—' : `${v}%`);
// Ridhi's Meta account reports spend in INR, CPC's in USD: never a hardcoded currency for ad figures.
const moneyIn = (currency) => (v) => (v === null || v === undefined ? '—' : fmtMoney(v, currency || 'USD'));
// Claude's own cost is always billed in USD, regardless of the store's ad spend currency.
const usd = moneyIn('USD');

function Seg({ options, value, onChange, label }) {
    return (<div className="seg sm" role="group" aria-label={label} style={{ flexWrap: 'wrap', maxWidth: '100%' }}>
      {options.map((o) => (<button key={o.key} type="button" aria-pressed={o.key === value} onClick={() => onChange(o.key)}>{o.label}</button>))}
    </div>);
}

function SourceTag({ source }) {
    return <Pill tone={source === 'demo' ? 'info' : 'ok'}>{source === 'demo' ? 'Demo data' : 'Live data'}</Pill>;
}

export default function Creative() {
    const [sp, setSp] = useSearchParams();
    const globalBrand = useBrandParam();
    const brand = globalBrand ?? (STORES.some((s) => s.key === sp.get('store')) ? sp.get('store') : 'ridhi');
    const tab = TABS.some((t) => t.key === sp.get('tab')) ? sp.get('tab') : 'overview';
    const update = (patch) => {
        const next = new URLSearchParams(sp);
        for (const [k, v] of Object.entries(patch)) {
            if (v === null || v === '' || v === undefined) next.delete(k);
            else next.set(k, v);
        }
        setSp(next, { replace: true });
    };
    const today = browserToday();
    const isDay = (v) => /^\d{4}-\d{2}-\d{2}$/.test(v ?? '');
    const r = isRangeKey(sp.get('r')) ? sp.get('r') : DEFAULT_RANGE;
    const fixed = r === 'custom' && isDay(sp.get('from')) && isDay(sp.get('to'))
        ? { from: sp.get('from'), to: sp.get('to') } : presetRange(r, today);
    const range = { r: r === 'custom' && !sp.get('from') ? DEFAULT_RANGE : r, ...fixed };
    const setRange = (patch) => {
        if (patch.r && patch.r !== 'custom') update({ r: patch.r === DEFAULT_RANGE ? null : patch.r, from: null, to: null });
        else update({ r: 'custom', from: patch.from, to: patch.to });
    };
    const title = tab === 'overview' ? 'Creative Strategist' : `Creative Strategist · ${TABS.find((t) => t.key === tab).label}`;
    return (<>
      <PageHead title={title} sub={globalBrand ? undefined
            : <Seg options={STORES} value={brand} onChange={(store) => update({ store })} label="Store"/>}/>
      <div className="mt-16 creative-page">
        {tab === 'concepts' ? <ConceptsTab brand={brand}/>
            : tab === 'pack' ? <PackTab brand={brand}/>
                : tab === 'tags' ? (<>
                    <div className="row-wrap mb-12" style={{ alignItems: 'center', gap: 8 }}><DateRangePicker value={range} today={today} onChange={setRange}/></div>
                    <AdTagsTab brand={brand} range={range} verdict={sp.get('verdict') ?? ''} review={sp.get('review') === '1'} setFilter={update}/>
                  </>)
                    : tab === 'products' ? <ProductsTab brand={brand}/>
                        : <InsightsTab brand={brand} range={range} setRange={setRange} today={today}/>}
      </div>
    </>);
}

/* ------------------------------------------------------------------ Insights */
const GROUP_ROWS = 8;   // rows shown before "Show all": the hook table alone can run to hundreds

const cap = (s) => (s ? String(s).charAt(0).toUpperCase() + String(s).slice(1) : s);
/** Green when a group returns more than the account as a whole, red when it loses money. */
const roasTone = (v, overall) => (v === null || v === undefined ? '' : v < 1 ? 'neg' : overall && v >= overall ? 'pos' : '');

function GroupTable({ rows, metricKey, metricLabel, metricFmt = pct1, money, overallRoas, bar = true }) {
    const [all, setAll] = useState(false);
    useEffect(() => { setAll(false); }, [rows]);
    const shown = all ? rows : rows.slice(0, GROUP_ROWS);
    const more = rows.length - GROUP_ROWS;
    const top = Math.max(0, ...rows.map((g) => Number(g[metricKey]) || 0));
    if (!rows.length) return <Empty icon="analytics" title="No data yet">Nothing to compare for this period.</Empty>;
    return (<>
      <div className="table-wrap"><table className="t compact cc-table">
        <thead><tr><th>Group</th><th className="r">Ads</th><th className="r">Spend</th><th className="r">Impressions</th><th className="r">CTR</th><th className="r">ROAS</th><th className="r cc-metric-h">{metricLabel}</th><th>Data</th></tr></thead>
        <tbody>
          {shown.map((g) => (<tr key={g.key}>
              <td className="title-cell"><span className="ttl" title={g.label || g.key}>{cap(g.label || g.key)}</span>{g.examples?.length ? <span className="sub" title={g.examples.join(' · ')}>{g.examples.join(' · ')}</span> : null}</td>
              <td className="r">{fmtInt(g.ads)}</td>
              <td className="r">{money(g.spend)}</td>
              <td className="r">{fmtInt(g.impressions)}</td>
              <td className="r">{pct1(g.ctr)}</td>
              <td className={`r cc-roas ${roasTone(g.roas, overallRoas)}`}>{g.roas === null || g.roas === undefined ? '—' : `${g.roas}x`}</td>
              <td className="r cc-metric">{bar && top && g[metricKey] ? <span className="cc-bar" aria-hidden="true"><span style={{ width: `${Math.max(3, (Number(g[metricKey]) / top) * 100)}%` }}/></span> : null}<span>{metricFmt(g[metricKey])}</span></td>
              <td><span className={`cc-data ${g.sampleOk ? 'ok' : 'warn'}`}>{g.sampleOk ? 'Enough' : 'Not yet'}</span></td>
            </tr>))}
        </tbody>
      </table></div>
      {more > 0 ? <div className="card-foot"><Button size="sm" variant="ghost" icon={all ? 'arrowUp' : 'arrowDown'} onClick={() => setAll(!all)}>{all ? `Show top ${GROUP_ROWS}` : `Show all ${fmtInt(rows.length)} (${fmtInt(more)} more)`}</Button></div> : null}
    </>);
}

/** Account totals for the period, added up from the format groups (every ad sits in exactly one format). */
function totals(formats) {
    const s = (k) => formats.reduce((a, g) => a + (Number(g[k]) || 0), 0);
    const spend = s('spend'), impressions = s('impressions'), clicks = s('clicks'), purchases = s('purchases'), value = s('purchaseValue');
    return {
        spend, impressions, clicks, purchases, value,
        ctr: impressions ? Math.round((clicks / impressions) * 10000) / 100 : null,
        roas: spend ? Math.round((value / spend) * 100) / 100 : null,
        cpa: purchases ? spend / purchases : null,
    };
}

function KpiRow({ d, money }) {
    const tot = totals(d.formats);
    const cmp = d.comparisons.formatHookRate;
    const tiles = [
        { label: 'Spend', value: money(tot.spend), foot: `${fmtInt(d.adsSeen)} ads`, tone: 'ink' },
        { label: 'Revenue', value: money(tot.value), foot: `${fmtInt(Math.round(tot.purchases))} purchases`, tone: 'ok' },
        { label: 'ROAS', value: tot.roas === null ? '—' : `${tot.roas}x`, foot: 'revenue ÷ spend', tone: tot.roas !== null && tot.roas < 1 ? 'crit' : 'ok' },
        { label: 'CTR', value: pct1(tot.ctr), foot: `${fmtInt(tot.clicks)} clicks`, tone: 'blue' },
        { label: 'Cost per purchase', value: tot.cpa === null ? '—' : money(Math.round(tot.cpa)), foot: `${fmtInt(tot.impressions)} impressions`, tone: 'warn' },
        cmp?.usable
            ? { label: 'Best format · hook rate', value: pct1(cmp.best.hookRate), foot: `${cap(cmp.best.label || cmp.best.key)} · worst ${cap(cmp.worst.label || cmp.worst.key)} ${pct1(cmp.worst.hookRate)}`, tone: 'violet' }
            : { label: 'Best format · hook rate', value: '—', foot: 'not enough video data yet', tone: 'violet' },
    ];
    return (<div className="cc-kpis mb-16">
      {tiles.map((k) => (<div key={k.label} className={`cc-tile t-${k.tone}`}>
          <div className="cc-tile-label">{k.label}</div>
          <div className="cc-tile-value">{k.value}</div>
          <div className="cc-tile-foot" title={k.foot}>{k.foot}</div>
        </div>))}
    </div>);
}

const GROUP_VIEWS = [
    { key: 'formats', label: 'Format', note: 'Image, video, carousel and search, compared on spend and results.', metricKey: 'hookRate', metricLabel: 'Hook rate' },
    { key: 'hooks', label: 'Hook', note: "Grouped by the first words of the ad's own copy.", metricKey: 'holdRate', metricLabel: 'Hold rate' },
    { key: 'platforms', label: 'Platform', note: 'Meta and Google, side by side.', metricKey: 'cpa', metricLabel: 'Cost per purchase', money: true },
];

/** One card for the three group tables: a switch picks format, hook or platform. */
function GroupsCard({ d, money }) {
    const [view, setView] = useState('formats');
    const v = GROUP_VIEWS.find((g) => g.key === view);
    const tot = totals(d.formats);
    return (<Card flush title="Performance by group" sub={v.note}
      actions={<Seg options={GROUP_VIEWS.map((g) => ({ key: g.key, label: `${g.label} · ${fmtInt(d[g.key]?.length ?? 0)}` }))} value={view} onChange={setView} label="Group by"/>}>
      <GroupTable rows={d[view] ?? []} metricKey={v.metricKey} metricLabel={v.metricLabel} metricFmt={v.money ? money : pct1}
        money={money} overallRoas={tot.roas} bar={!v.money}/>
    </Card>);
}

const PRIORITY_TONE = { high: 'crit', medium: 'warn', low: 'neutral' };

/** What changed in the trend and what to do about it: Claude reads the figures above, not ad copy. */
function RecommendationsSection({ brand }) {
    const q = useApi(`/creative/recommendations${qs({ brand })}`);
    const toast = useToast();
    const [asking, setAsking] = useState(false);
    const poll = useRef(null);
    useEffect(() => {
        if (q.data?.status === 'running' && !poll.current)
            poll.current = setInterval(() => q.reload(), 4000);
        else if (q.data?.status !== 'running' && poll.current) {
            clearInterval(poll.current);
            poll.current = null;
        }
        return () => { if (poll.current) { clearInterval(poll.current); poll.current = null; } };
    }, [q.data?.status]); // eslint-disable-line react-hooks/exhaustive-deps
    const ask = async () => {
        setAsking(true);
        try {
            await api.post(`/creative/recommendations${qs({ brand })}`);
            q.reload();
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setAsking(false);
        }
    };
    if (q.error)
        return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data)
        return <LoadingBlock rows={3}/>;
    const d = q.data;
    const running = d.status === 'running';
    return (<Card title="Recommendations" sub="What changed in the ad figures and what to do about it, read from this store's own ad figures only."
      actions={<Button icon="sparkle" loading={asking || running} disabled={!d.configured} onClick={ask}>{running ? 'Thinking…' : 'Ask Claude'}</Button>}>
      {!d.configured ? <div className="small" style={{ color: 'var(--warn)' }}>ANTHROPIC_API_KEY is not set, so Claude cannot write recommendations yet.</div> : null}
      <div className="row-wrap" style={{ gap: 16 }}>
        <span className="small muted">Estimated cost: {usd(d.estimate_usd)}</span>
        {d.budget ? <span className="small muted">Remaining today: {usd(d.budget.remainingTodayUsd)} of {usd(d.budget.dailyLimitUsd)}</span> : null}
      </div>
      {d.error ? <div className="small mt-8" style={{ color: 'var(--crit)' }}>{d.error}</div> : null}
      {running && !d.recs ? <div className="mt-12"><LoadingBlock rows={3}/></div>
          : !d.recs ? <div className="mt-12"><Empty icon="sparkle" title="No recommendations yet">Ask Claude to read the trend and say what to do next.</Empty></div>
              : (<div className="mt-12">
            <div className="row-wrap mb-12" style={{ alignItems: 'center', gap: 8 }}>
              <SourceTag source={d.source}/>
              <span className="muted small">{d.generated_at ? `Written ${d.generated_at}` : ''}{d.by ? ` by ${d.by}` : ''}</span>
            </div>
            {d.recs.summary ? <div className="small mb-12">{d.recs.summary}</div> : null}
            <div className="col" style={{ gap: 12 }}>
              {d.recs.recommendations.map((r, i) => (<Card key={i} title={r.title} flush className="pad-sm cc-prose"
                  actions={<Pill tone={PRIORITY_TONE[r.priority] ?? 'neutral'}>{r.priority}</Pill>}>
                  <div className="small">{r.diagnosis}</div>
                  <div className="small mt-4"><b>Do this:</b> {r.action}</div>
                  {r.evidence?.length ? <ul className="small faint" style={{ margin: '8px 0 0', paddingLeft: 18 }}>{r.evidence.map((e, j) => <li key={j}>{e}</li>)}</ul> : null}
                </Card>))}
            </div>
          </div>)}
    </Card>);
}

function InsightsTab({ brand, range, setRange, today }) {
    const q = useApi(`/creative/insights${qs({ brand, from: range.from, to: range.to })}`);
    if (q.error)
        return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data)
        return <LoadingBlock rows={6}/>;
    const d = q.data;
    const money = moneyIn(d.currency);
    const n = rangeDays(d.from, d.to);
    return (<>
      <div className="cc-toolbar mb-16">
        <DateRangePicker value={range} today={today} onChange={setRange}/>
        <SourceTag source={d.source}/>
        <span className="muted small">{n === 1 ? fmtSpan(d.from, d.from) : `${fmtSpan(d.from, d.to)} · ${n} days`}{d.currency ? ` · ${d.currency}` : ''}{d.partial ? ' · today is still running' : ''}</span>
      </div>
      <KpiRow d={d} money={money}/>
      <GroupsCard d={d} money={money}/>
      <div className="muted xs mt-8">{d.note} &ldquo;Enough&rdquo; data: at least {fmtInt(d.thresholds.minImpressions)} impressions and {money(d.thresholds.minSpend)} spend.</div>
      <h2 className="section-title mt-24">Winners, losers and what they have in common</h2>
      <WhatWinsSection brand={brand} range={range}/>
      <div className="mt-16"><RecommendationsSection brand={brand}/></div>
    </>);
}

/* ------------------------------------------------------------------ Concepts */
function Brief({ brand, conceptId }) {
    const [markdown, setMarkdown] = useState(null);
    const [loading, setLoading] = useState(false);
    const toast = useToast();
    useEffect(() => {
        let gone = false;
        setLoading(true);
        api.get(`/creative/concepts/${conceptId}/brief${qs({ brand })}`)
            .then((r) => { if (!gone) setMarkdown(r.markdown); })
            .catch((e) => { if (!gone) toast.error(e); })
            .finally(() => { if (!gone) setLoading(false); });
        return () => { gone = true; };
    }, [brand, conceptId]); // eslint-disable-line react-hooks/exhaustive-deps
    if (loading)
        return <LoadingBlock rows={3}/>;
    return <pre className="brief-markdown" style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', margin: 0 }}>{markdown}</pre>;
}

function Variations({ brand, concept }) {
    const [state, setState] = useState({ loading: false, data: null });
    const toast = useToast();
    const ask = async () => {
        setState({ loading: true, data: null });
        try {
            const r = await api.post(`/creative/variations${qs({ brand })}`, { concept });
            setState({ loading: false, data: r });
        }
        catch (e) {
            toast.error(e);
            setState({ loading: false, data: null });
        }
    };
    if (state.loading)
        return <LoadingBlock rows={3}/>;
    if (!state.data)
        return <Button size="sm" variant="ghost" icon="sparkle" onClick={ask}>Get variations from Claude</Button>;
    return (<div className="col" style={{ gap: 8 }}>
      <div className="small"><b>Keeping:</b> {state.data.kept} <span className="faint">(changing: {state.data.variable})</span></div>
      {state.data.variations.map((v, i) => (<Card key={i} title={v.label} flush className="pad-sm cc-prose">
          <div className="small"><b>Hook:</b> {v.hook}</div>
          <div className="small"><b>What changed:</b> {v.what_changed}</div>
          <div className="small faint">{v.why}</div>
        </Card>))}
    </div>);
}

function ConceptCard({ brand, concept }) {
    const [open, setOpen] = useState(null);   // null | 'brief' | 'variations' | 'designer'
    const evidence = Array.isArray(concept.evidence) ? concept.evidence : concept.evidence ? [concept.evidence] : [];
    return (<Card title={concept.title} className="cc-prose"
      actions={<Pill tone={FUNNEL_TONE[concept.funnel_stage] ?? 'neutral'}>{FUNNEL_LABEL[concept.funnel_stage] ?? concept.funnel_stage}</Pill>}>
      <div className="small"><b>Hook:</b> &ldquo;{concept.hook}&rdquo;</div>
      <div className="small mt-4"><b>Angle:</b> {concept.angle}</div>
      <div className="small mt-4">{concept.message}</div>
      {concept.offer ? <div className="small mt-4"><b>Offer:</b> {concept.offer}</div> : null}
      {evidence.length ? <ul className="small faint" style={{ margin: '8px 0 0', paddingLeft: 18 }}>{evidence.map((e, i) => <li key={i}>{e}</li>)}</ul> : null}
      <div className="row-wrap mt-12" style={{ gap: 8 }}>
        <Button size="sm" variant="ghost" onClick={() => setOpen(open === 'brief' ? null : 'brief')}>{open === 'brief' ? 'Hide brief' : 'View brief'}</Button>
        <Button size="sm" variant="ghost" onClick={() => setOpen(open === 'variations' ? null : 'variations')}>{open === 'variations' ? 'Hide variations' : 'Variations'}</Button>
        <Button size="sm" variant="ghost" icon="edit" onClick={() => setOpen(open === 'designer' ? null : 'designer')}>{open === 'designer' ? 'Hide designer brief' : 'Designer brief'}</Button>
      </div>
      {open === 'brief' ? <div className="mt-12"><Brief brand={brand} conceptId={concept.id}/></div> : null}
      {open === 'variations' ? <div className="mt-12"><Variations brand={brand} concept={concept}/></div> : null}
      {open === 'designer' ? <div className="mt-12"><DesignerBriefs brand={brand} conceptId={concept.id}/></div> : null}
    </Card>);
}

/** Claude's designer briefs for one saved concept: write a new one, copy it, approve a draft. */
function DesignerBriefs({ brand, conceptId }) {
    const q = useApi(`/creative/concepts/${conceptId}/designer-briefs${qs({ brand })}`);
    const toast = useToast();
    const [busy, setBusy] = useState(null);
    const act = async (key, fn, ok) => {
        setBusy(key);
        try {
            await fn();
            if (ok) toast.ok(ok);
            q.reload();
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(null);
        }
    };
    const copy = async (text) => {
        try {
            await navigator.clipboard.writeText(text);
            toast.ok('Brief copied.');
        }
        catch {
            toast.error('Could not copy; select the text instead.');
        }
    };
    if (q.error) return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={3}/>;
    const demo = q.data.source === 'demo';
    return (<div className="col" style={{ gap: 12 }}>
      <div className="row-wrap" style={{ gap: 8, alignItems: 'center' }}>
        <Button size="sm" icon="sparkle" disabled={demo} loading={busy === 'write'}
          onClick={() => act('write', () => api.post(`/creative/concepts/${conceptId}/designer-brief${qs({ brand })}`), 'Designer brief written.')}>Write with Claude</Button>
        <span className="small muted">{demo ? 'Available for saved concepts once an ad account is connected.' : 'Sizes, product, visual direction, words on screen, do and do not say.'}</span>
      </div>
      {q.data.briefs.map((b) => (<Card key={b.id} flush className="pad-sm"
          title={`Brief #${b.id}`} sub={`${b.created_by ?? ''}${b.approved_by ? ` · approved by ${b.approved_by}` : ''}`}
          actions={<>
            <Pill tone={b.status === 'approved' ? 'ok' : 'warn'}>{b.status}</Pill>
            <Button size="sm" variant="ghost" icon="link" onClick={() => copy(b.body_md)}>Copy</Button>
            {b.status === 'draft' ? <Button size="sm" variant="ghost" icon="check" loading={busy === b.id}
                onClick={() => act(b.id, () => api.post(`/creative/briefs/${b.id}/approve${qs({ brand })}`), 'Brief approved.')}>Approve</Button> : null}
          </>}>
          <pre className="brief-markdown" style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', margin: 0 }}>{b.body_md}</pre>
        </Card>))}
    </div>);
}

function ConceptsTab({ brand }) {
    const q = useApi(`/creative/concepts${qs({ brand })}`);
    if (q.error)
        return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data)
        return <LoadingBlock rows={6}/>;
    const d = q.data;
    return (<>
      <div className="row-wrap mb-12" style={{ alignItems: 'center', gap: 8 }}><SourceTag source={d.source}/><span className="muted small">{d.note}</span></div>
      {!d.concepts.length ? <Empty icon="star" title="No concepts yet">Ask Claude for an AI pack to get a first set of ideas.</Empty>
            : (<div className="col" style={{ gap: 16 }}>{d.concepts.map((c) => <ConceptCard key={c.id} brand={brand} concept={c}/>)}</div>)}
    </>);
}

/* ------------------------------------------------------------------ AI pack */
function Formats({ formats }) {
    if (!formats)
        return null;
    return (<div className="col" style={{ gap: 12 }}>
      {formats.static?.headline || formats.static?.primary_text ? (<div>
          <div className="muted xs cc-label">Static image</div>
          <div className="small"><b>{formats.static.headline}</b></div>
          <div className="small">{formats.static.primary_text}</div>
          {formats.static.visual_note ? <div className="small faint">{formats.static.visual_note}</div> : null}
        </div>) : null}
      {formats.carousel?.length ? (<div>
          <div className="muted xs cc-label">Carousel</div>
          <ol className="small" style={{ margin: 0, paddingLeft: 18 }}>{formats.carousel.map((f) => <li key={f.frame}><b>{f.visual}</b> — {f.caption}</li>)}</ol>
        </div>) : null}
      {formats.reel?.shots?.length ? (<div>
          <div className="muted xs cc-label">Reel ({formats.reel.length_seconds}s)</div>
          <ol className="small" style={{ margin: 0, paddingLeft: 18 }}>{formats.reel.shots.map((s, i) => <li key={i}>{s.at_second}s — {s.visual}{s.on_screen_text ? ` ("${s.on_screen_text}")` : ''}</li>)}</ol>
        </div>) : null}
      {formats.story?.frames?.length ? (<div>
          <div className="muted xs cc-label">Story (9:16)</div>
          <ol className="small" style={{ margin: 0, paddingLeft: 18 }}>{formats.story.frames.map((f) => <li key={f.frame}><b>{f.visual}</b>{f.on_screen_text ? ` — "${f.on_screen_text}"` : ''}{f.sticker ? <span className="faint"> · {f.sticker}</span> : null}</li>)}</ol>
        </div>) : null}
      {formats.ugc?.creator_brief ? (<div>
          <div className="muted xs cc-label">UGC brief</div>
          <div className="small">{formats.ugc.creator_brief}</div>
          {formats.ugc.talking_points?.length ? (<div className="small mt-4"><b>Talking points:</b> {formats.ugc.talking_points.join('; ')}</div>) : null}
          {formats.ugc.do_not_say?.length ? (<div className="small faint mt-4"><b>Do not say:</b> {formats.ugc.do_not_say.join('; ')}</div>) : null}
        </div>) : null}
    </div>);
}

function SaveConceptButton({ brand, concept }) {
    const [state, setState] = useState('idle');   // idle | saving | saved
    const toast = useToast();
    const save = async () => {
        setState('saving');
        try {
            await api.post(`/creative/concepts${qs({ brand })}`, {
                title: concept.title, hook: concept.hook, angle: concept.angle, message: concept.message,
                offer: concept.offer, funnel_stage: concept.funnel_stage, persona: concept.persona,
                evidence: concept.evidence, origin: 'ai',
            });
            setState('saved');
        }
        catch (e) {
            toast.error(e);
            setState('idle');
        }
    };
    if (state === 'saved')
        return <Pill tone="ok">Saved to Concepts</Pill>;
    return <Button size="sm" variant="ghost" icon="star" loading={state === 'saving'} onClick={save}>Save to Concepts</Button>;
}

function PackConcept({ brand, concept }) {
    const [open, setOpen] = useState(false);
    return (<Card title={concept.title} className="cc-prose"
      actions={<Pill tone={FUNNEL_TONE[concept.funnel_stage] ?? 'neutral'}>{FUNNEL_LABEL[concept.funnel_stage] ?? concept.funnel_stage}</Pill>}>
      <div className="small"><b>Hook:</b> &ldquo;{concept.hook}&rdquo;</div>
      {concept.alternative_hooks?.length ? <div className="small faint mt-4">Also: {concept.alternative_hooks.join(' · ')}</div> : null}
      <div className="small mt-4"><b>Angle:</b> {concept.angle}</div>
      <div className="small mt-4">{concept.message}</div>
      {concept.offer ? <div className="small mt-4"><b>Offer:</b> {concept.offer}</div> : null}
      {concept.persona ? <div className="small faint mt-4"><b>Who it's for:</b> {concept.persona}</div> : null}
      {concept.evidence?.length ? <ul className="small faint" style={{ margin: '8px 0 0', paddingLeft: 18 }}>{concept.evidence.map((e, i) => <li key={i}>{e}</li>)}</ul> : null}
      <div className="row-wrap mt-12" style={{ gap: 8 }}>
        <SaveConceptButton brand={brand} concept={concept}/>
        <Button size="sm" variant="ghost" onClick={() => setOpen((o) => !o)}>{open ? 'Hide production notes' : 'Show production notes'}</Button>
      </div>
      {open ? (<div className="mt-12 col" style={{ gap: 12 }}>
          <Formats formats={concept.formats}/>
          {concept.test ? (<div>
              <div className="muted xs cc-label">One-variable test</div>
              <div className="small">{concept.test.hypothesis}</div>
              <div className="small faint">Changing: {concept.test.variable} · success metric: {concept.test.success_metric}</div>
              {concept.test.variants?.length ? <ul className="small" style={{ margin: '4px 0 0', paddingLeft: 18 }}>{concept.test.variants.map((v, i) => <li key={i}>{v}</li>)}</ul> : null}
            </div>) : null}
        </div>) : null}
    </Card>);
}

function PackTab({ brand }) {
    const q = useApi(`/creative/pack${qs({ brand })}`);
    const toast = useToast();
    const [asking, setAsking] = useState(false);
    const poll = useRef(null);
    useEffect(() => {
        if (q.data?.status === 'running' && !poll.current)
            poll.current = setInterval(() => q.reload(), 4000);
        else if (q.data?.status !== 'running' && poll.current) {
            clearInterval(poll.current);
            poll.current = null;
        }
        return () => { if (poll.current) { clearInterval(poll.current); poll.current = null; } };
    }, [q.data?.status]); // eslint-disable-line react-hooks/exhaustive-deps
    const ask = async () => {
        setAsking(true);
        try {
            await api.post(`/creative/pack${qs({ brand })}`);
            q.reload();
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setAsking(false);
        }
    };
    if (q.error)
        return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data)
        return <LoadingBlock rows={6}/>;
    const d = q.data;
    const running = d.status === 'running';
    const budget = d.budget;
    return (<>
      <Card title="Ask Claude for a creative pack" sub="Reads the insights above and writes concepts with hooks, ad copy, carousel, Reel shots, a UGC brief and a one-variable test, for this store."
        actions={<Button icon="sparkle" loading={asking || running} disabled={!d.configured} onClick={ask}>{running ? 'Writing…' : 'Ask Claude'}</Button>}>
        {!d.configured ? <div className="small" style={{ color: 'var(--warn)' }}>ANTHROPIC_API_KEY is not set, so Claude cannot write a pack yet.</div> : null}
        <div className="row-wrap" style={{ gap: 16 }}>
          <span className="small muted">Estimated cost: {usd(d.estimate_usd)}</span>
          {budget ? <span className="small muted">Remaining today: {usd(budget.remainingTodayUsd)} of {usd(budget.dailyLimitUsd)}</span> : null}
        </div>
        {d.error ? <div className="small mt-8" style={{ color: 'var(--crit)' }}>{d.error}</div> : null}
      </Card>
      <div className="mt-16">
        {running && !d.pack ? <LoadingBlock rows={6}/>
            : !d.pack ? <Empty icon="sparkle" title="No pack yet">Ask Claude for the first creative pack for this store.</Empty>
                : (<>
            <div className="row-wrap mb-12" style={{ alignItems: 'center', gap: 8 }}>
              <SourceTag source={d.source}/>
              <span className="muted small">{d.generated_at ? `Written ${d.generated_at}` : ''}{d.by ? ` by ${d.by}` : ''}{d.model ? ` · ${d.model}` : ''}{d.cost_usd ? ` · ${usd(d.cost_usd)}` : ''}</span>
            </div>
            {d.pack.summary ? <Card flush className="pad-sm mb-16 cc-prose"><div className="small">{d.pack.summary}</div>{d.pack.data_caveat ? <div className="small faint mt-4">{d.pack.data_caveat}</div> : null}</Card> : null}
            <div className="col" style={{ gap: 16 }}>{d.pack.concepts.map((c, i) => <PackConcept key={i} brand={brand} concept={c}/>)}</div>
          </>)}
      </div>
    </>);
}
