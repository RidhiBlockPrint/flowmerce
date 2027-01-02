'use client';
/* Creative Strategist: what the ads show (by format and hook), saved concept ideas with a ready brief, and the
 * creative pack Claude writes from those findings. One store at a time, like CRO: when the top bar says "All",
 * the page shows its own Ridhi / CPC switch. No tab bar: the sidebar's menu opens Winners / Insights / This week / Concepts / Video hooks / AI pack /
 * Ad tags / Google / Product context / Video briefs / Static briefs / My creatives
 * (?tab=), and the title names the open one. Someone given only My creatives opens on it (firstOpenTab). */
import { useEffect, useRef, useState } from 'react';
import { api, qs, useApi, useBatch } from '../lib/api';
import { useApp, useBrandParam } from '../lib/app';
import { firstOpenTab } from '../lib/routes.mjs';
import { useSearchParams } from '../lib/nav';
import { Button, Card, Empty, ErrorState, LoadingBlock, OneBrandOnly, PageHead, Pill } from '../components/ui';
import { Icon } from '../components/Icon';
import { useToast } from '../components/overlays';
import { fmtDateTime, fmtDay, fmtInt } from '../lib/format';
import { fmtMoney } from '../lib/shipping';
import { DateRangePicker } from '../components/croDates';
import { fmtSpan, isRangeKey, presetRange, rangeDays } from '../lib/cro';
import { FoundOn, WeekTab } from '../components/creativeAgent';
import { AdTagsTab, ProductsTab, WhatWinsSection } from '../components/creativeTags';
import { CompetitorAdsTab } from '../components/creativeCompetitorAds';
import { LinkAds, Result, STAGE_FILTERS, Steps, trackingLine } from '../components/creativeTracking';
import { VideoTab } from '../components/creativeVideo';
import { VersionBriefsTab } from '../components/creativeVersions';
import { CreatorsTab } from '../components/creativeCreators';
import { ReviewsTab } from '../components/creativeReviews';
import { GoogleTab } from '../components/creativeGoogle';
import { WinnersTab } from '../components/creativeWinners';
import { AddToBoard, BoardTab } from '../components/creativeBoard';
import '../app/creative/creative.css';

const DEFAULT_RANGE = 'last-30-days';
/** Today in the browser's own date, YYYY-MM-DD: ad figures carry no store timezone of their own,
 * unlike Shopify orders, so there is no "store's today" to ask for here. */
const browserToday = () => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};
const TABS = [
    // Picture cards of what sold and why (owner, 22 Dec 2026); hidden while CREATIVE_WINNERS is off.
    { key: 'winners', label: 'Winners' },
    // The board of work, idea to live ad (owner, 22 Dec 2026); hidden while CREATIVE_TO_MAKE is off.
    { key: 'board', label: 'To make' },
    { key: 'overview', label: 'Insights' },
    { key: 'week', label: 'This week' },
    { key: 'concepts', label: 'Concepts' },
    { key: 'video', label: 'Video hooks' },
    { key: 'pack', label: 'AI pack' },
    { key: 'tags', label: 'Ad tags' },
    // Competitors' ads logged by hand (owner, 10 Dec 2026); the sidebar hides it while CREATIVE_COMPETITOR_ADS is off.
    { key: 'competitor-ads', label: 'Competitor ads' },
    // Why people buy, from the stores' reviews (owner, 22 Dec 2026); the sidebar hides it while CREATIVE_REVIEWS is off.
    { key: 'reviews', label: 'Customer words' },
    // The Google ads' own lines (owner, 31 Dec 2026); the sidebar hides it while CREATIVE_GOOGLE is off.
    { key: 'google', label: 'Google' },
    { key: 'products', label: 'Product context' },
    { key: 'vbriefs', label: 'Video briefs' },
    { key: 'sbriefs', label: 'Static briefs' },
    // Editors' and designers' own figures, no money (owner, 14 Dec 2026); hidden while CREATIVE_CREATORS is off.
    { key: 'creators', label: 'My creatives' },
];
/** The open tab: the address's ?tab=, else the first tab this person may open. */
function useTab(sp) {
    const { me } = useApp();
    return TABS.some((t) => t.key === sp.get('tab')) ? sp.get('tab') : firstOpenTab('/creative', me.access?.sections, me.pagesOff);
}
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
    const [sp] = useSearchParams();
    const brand = useBrandParam();
    const tab = useTab(sp);
    if (brand) return <CreativePage brand={brand}/>;
    return <OneBrandOnly title={tab === 'overview' ? 'Creative Strategist' : `Creative Strategist · ${TABS.find((t) => t.key === tab).label}`} what="Creative Strategist"/>;
}

function CreativePage({ brand }) {
    const [sp, setSp] = useSearchParams();
    const tab = useTab(sp);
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
    // A card is a page of its own, so Back returns to where it was opened from.
    const openCard = (id) => setSp(new URLSearchParams({ ...(sp.get('brand') ? { brand: sp.get('brand') } : {}), tab: 'board', card: id }));
    const title = tab === 'overview' ? 'Creative Strategist' : `Creative Strategist · ${TABS.find((t) => t.key === tab).label}`;
    return (<>
      <PageHead title={title}/>
      <div className="mt-16 creative-page">
        {tab === 'winners' ? <WinnersTab key={brand} brand={brand} range={range} today={today} kind={sp.get('kind') ?? ''} result={sp.get('result') ?? ''} setFilter={update} openCard={openCard}
                dates={<DateRangePicker value={range} today={today} onChange={setRange}/>}/>
            : tab === 'board' ? <BoardTab key={brand} brand={brand} today={today} card={sp.get('card')} stage={sp.get('stage') ?? ''} owner={sp.get('owner') ?? ''}
                setFilter={update} openCard={openCard} closeCard={() => update({ card: null })} notes={(p) => <Formats formats={p.formats} test={p.test}/>}/>
            : tab === 'week' ? <WeekTab key={brand} brand={brand} briefs={(id) => <DesignerBriefs brand={brand} conceptId={id}/>}/>
            : tab === 'concepts' ? <ConceptsTab key={brand} brand={brand}/>
            : tab === 'video' ? (<>
                <div className="row-wrap mb-12" style={{ alignItems: 'center', gap: 8 }}><DateRangePicker value={range} today={today} onChange={setRange}/></div>
                <VideoTab key={brand} brand={brand} range={range} save={(c) => <SaveConceptButton brand={brand} concept={c} variant="ghost"/>}/>
              </>)
            : tab === 'reviews' ? <ReviewsTab key={brand} brand={brand}/>
            : tab === 'pack' ? <PackTab brand={brand} openCard={openCard}/>
                : tab === 'tags' ? (<>
                    <div className="row-wrap mb-12" style={{ alignItems: 'center', gap: 8 }}><DateRangePicker value={range} today={today} onChange={setRange}/></div>
                    <AdTagsTab brand={brand} range={range} verdict={sp.get('verdict') ?? ''} show={sp.get('review') === '1' ? 'review' : ['new', 'untagged', 'review'].includes(sp.get('show')) ? sp.get('show') : ''} setFilter={update}/>
                  </>)
                    : tab === 'competitor-ads' ? <CompetitorAdsTab key={brand} brand={brand} today={today}/>
                    : tab === 'google' ? <GoogleTab key={brand} brand={brand}/>
                    : tab === 'products' ? <ProductsTab brand={brand}/>
                    : tab === 'vbriefs' ? <VersionBriefsTab key={`${brand}-video`} brand={brand} kind="video"/>
                    : tab === 'sbriefs' ? <VersionBriefsTab key={`${brand}-static`} brand={brand} kind="static"/>
                    : tab === 'creators' ? (<>
                        <div className="row-wrap mb-12" style={{ alignItems: 'center', gap: 8 }}><DateRangePicker value={range} today={today} onChange={setRange}/></div>
                        <CreatorsTab key={brand} brand={brand} range={range}/>
                      </>)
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

/** The best group, and the worst when there is one to compare it with (only videos have a hook rate). */
function bestAndWorst({ best, worst }) {
    const name = (g) => cap(g.label || g.key);
    return best.key === worst.key ? name(best) : `${name(best)} · worst ${name(worst)} ${pct1(worst.hookRate)}`;
}

function KpiRow({ d, money }) {
    const tot = totals(d.formats);
    const cmp = d.comparisons.formatHookRate;
    // Order: the two answers first (large), then what explains them (small). Sizes come from the shared layout grid.
    const tiles = [
        { label: 'Revenue', value: money(tot.value), foot: `${fmtInt(Math.round(tot.purchases))} purchases`, tone: 'ok', size: 'large' },
        { label: 'ROAS', value: tot.roas === null ? '—' : `${tot.roas}x`, foot: 'revenue ÷ spend', tone: tot.roas !== null && tot.roas < 1 ? 'crit' : 'ok', size: 'large' },
        { label: 'Spend', value: money(tot.spend), foot: `${fmtInt(d.adsSeen)} ads`, tone: 'ink' },
        { label: 'CTR', value: pct1(tot.ctr), foot: `${fmtInt(tot.clicks)} clicks`, tone: 'blue' },
        { label: 'Cost per purchase', value: tot.cpa === null ? '—' : money(Math.round(tot.cpa)), foot: `${fmtInt(tot.impressions)} impressions`, tone: 'warn' },
        cmp?.usable
            ? { label: 'Best format · hook rate', value: pct1(cmp.best.hookRate), foot: bestAndWorst(cmp), tone: 'violet' }
            : { label: 'Best format · hook rate', value: '—', foot: 'not enough video data yet', tone: 'violet' },
    ];
    return (<div className="layout-grid mb-16">
      {tiles.map((k) => (<div key={k.label} className={`cc-tile t-${k.tone} ${k.size === 'large' ? 'is-large span-6' : 'span-3'}`}>
          <div className="cc-tile-label">{k.label}</div>
          <div className="cc-tile-value">{k.value}</div>
          <div className="cc-tile-foot" title={k.foot}>{k.foot}</div>
        </div>))}
    </div>);
}

const GROUP_VIEWS = [
    { key: 'formats', label: 'Format', note: 'Image, video, carousel and search, compared on spend and results. Hook rate: watched 25% of the video ÷ times shown.', metricKey: 'hookRate', metricLabel: 'Hook rate' },
    { key: 'hooks', label: 'Caption opening', note: "Grouped by the first words of the ad's caption, not the video's first seconds. Hold rate: ThruPlays ÷ times shown.", metricKey: 'holdRate', metricLabel: 'Hold rate' },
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
        {d.budget ? <span className="small muted">Claude budget left this week: {usd(d.budget.remainingTodayUsd)} of {usd(d.budget.dailyLimitUsd)}</span> : null}
      </div>
      {d.error ? <div className="small mt-8" style={{ color: 'var(--crit)' }}>{d.error}</div> : null}
      {running && !d.recs ? <div className="mt-12"><LoadingBlock rows={3}/></div>
          : !d.recs ? <div className="mt-12"><Empty icon="sparkle" title="No recommendations yet">Ask Claude to read the trend and say what to do next.</Empty></div>
              : (<div className="mt-12">
            <div className="row-wrap mb-12" style={{ alignItems: 'center', gap: 8 }}>
              <SourceTag source={d.source}/>
              <span className="muted small">{d.generated_at ? `Written ${fmtDateTime(d.generated_at)}, ${ageText(daysSince(d.generated_at))}` : ''}{d.by ? ` by ${d.by}` : ''}{d.currency ? ` · ${d.currency}` : ''}</span>
              {d.outdated ? <Pill tone="warn">Out of date</Pill> : null}
            </div>
            {d.outdated ? <div className="cc-callout warn small mb-12">The figures have changed since this advice was written. Ask Claude again before acting on it.</div> : null}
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
    // One request for the insights, what wins and the rules (GET /api/batch, the "Light pages" rule). The ideas
    // below keep their own request: it is asked again every few seconds while Claude writes them.
    const { q, wins, rules } = useBatch({
        q: `/creative/insights${qs({ brand, from: range.from, to: range.to })}`,
        wins: `/creative/patterns${qs({ brand, from: range.from, to: range.to })}`,
        rules: `/creative/rules${qs({ brand })}`,
    });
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
      <div className="mt-16"><RecommendationsSection brand={brand}/></div>
      <h2 className="section-title mt-24">Winners, losers and what they have in common</h2>
      <WhatWinsSection brand={brand} range={range} q={wins} rules={rules}/>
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

function ConceptCard({ brand, concept, page, busy, onChange, onLinked, onBriefs }) {
    const [open, setOpen] = useState(null);   // null | 'brief' | 'variations' | 'designer'
    const [linking, setLinking] = useState(false);
    const live = page.source !== 'demo';
    const dropped = concept.stage === 'dropped';
    const evidence = Array.isArray(concept.evidence) ? concept.evidence : concept.evidence ? [concept.evidence] : [];
    return (<Card title={concept.title} className={`cc-prose${dropped ? ' cc-closed' : ''}`}
      actions={<Pill tone={FUNNEL_TONE[concept.funnel_stage] ?? 'neutral'}>{FUNNEL_LABEL[concept.funnel_stage] ?? concept.funnel_stage}</Pill>}>
      {live ? <Steps concept={concept}/> : null}
      <Result concept={concept} currency={page.currency} minSpend={page.minSpend} busy={busy} onUnlink={(a) => onChange(concept, { unlink: a.adId }, 'Removed from this idea.')}/>
      {concept.hook ? <div className="small"><b>Hook:</b> &ldquo;{concept.hook}&rdquo;</div> : null}
      <div className="small mt-4"><b>Angle:</b> {concept.angle}</div>
      <div className="small mt-4">{concept.message}</div>
      {concept.offer ? <div className="small mt-4"><b>Offer:</b> {concept.offer}</div> : null}
      {evidence.length ? <ul className="small faint" style={{ margin: '8px 0 0', paddingLeft: 18 }}>{evidence.map((e, i) => <li key={i}>{e}</li>)}</ul> : null}
      <div className="row-wrap mt-12" style={{ gap: 8 }}>
        {live && !dropped ? <Button size="sm" variant={concept.stage === 'to_make' ? 'primary' : undefined} icon="link" disabled={Boolean(busy)} onClick={() => setLinking(true)}>{concept.ads.length ? 'Link another ad' : 'Link ad'}</Button> : null}
        <Button size="sm" variant="ghost" onClick={() => setOpen(open === 'brief' ? null : 'brief')}>{open === 'brief' ? 'Hide brief' : 'View brief'}</Button>
        <Button size="sm" variant="ghost" onClick={() => setOpen(open === 'variations' ? null : 'variations')}>{open === 'variations' ? 'Hide variations' : 'Variations'}</Button>
        <Button size="sm" variant="ghost" icon="edit" onClick={() => setOpen(open === 'designer' ? null : 'designer')}>{open === 'designer' ? 'Hide designer brief' : 'Designer brief'}</Button>
        {live && dropped ? <Button size="sm" icon="undo" loading={busy === concept.id} disabled={Boolean(busy)} onClick={() => onChange(concept, { dropped: false }, 'Brought back.')}>Bring back</Button> : null}
        {live && !dropped && !concept.ads.length ? <Button size="sm" variant="ghost" loading={busy === concept.id} disabled={Boolean(busy)} title="You will not make this idea. It stays under Dropped." onClick={() => onChange(concept, { dropped: true }, 'Moved to Dropped.')}>Drop</Button> : null}
      </div>
      {open === 'brief' ? <div className="mt-12"><Brief brand={brand} conceptId={concept.id}/></div> : null}
      {open === 'variations' ? <div className="mt-12"><Variations brand={brand} concept={concept}/></div> : null}
      {open === 'designer' ? <div className="mt-12"><DesignerBriefs brand={brand} conceptId={concept.id} onWritten={onBriefs}/></div> : null}
      {linking ? <LinkAds brand={brand} concept={concept} onClose={() => setLinking(false)} onLink={(d, n) => { setLinking(false); onLinked(d, n); }}/> : null}
    </Card>);
}

/** Claude's designer briefs for one saved concept: write a new one, copy it, approve a draft. */
function DesignerBriefs({ brand, conceptId, onWritten }) {
    const q = useApi(`/creative/concepts/${conceptId}/designer-briefs${qs({ brand })}`);
    const toast = useToast();
    const [busy, setBusy] = useState(null);
    const act = async (key, fn, ok) => {
        setBusy(key);
        try {
            await fn();
            if (ok) toast.ok(ok);
            q.reload();
            if (key === 'write') onWritten?.();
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
    const { setData } = q;
    const [show, setShow] = useState('');
    const [busy, setBusy] = useState(null);   // the concept being changed
    const toast = useToast();
    const change = async (concept, body, ok) => {
        setBusy(concept.id);
        try {
            setData(await api.patch(`/creative/concepts/${concept.id}/tracking${qs({ brand })}`, body));
            toast.ok(ok);
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(null);
        }
    };
    if (q.error)
        return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data)
        return <LoadingBlock rows={6}/>;
    const d = q.data;
    const demo = d.source === 'demo';
    const rows = d.concepts.filter(STAGE_FILTERS.find(([k]) => k === show)[2]);
    return (<>
      {demo ? <div className="row-wrap mb-12" style={{ alignItems: 'center', gap: 8 }}><SourceTag source={d.source}/><span className="muted small">{d.note}</span></div>
            : d.concepts.length ? (<div className="row-wrap mb-12" style={{ alignItems: 'center', gap: 12 }}>
                <div className="seg sm" role="group" aria-label="Which ideas" style={{ flexWrap: 'wrap', maxWidth: '100%' }}>
                  {STAGE_FILTERS.map(([k, l, test]) => <button key={k} type="button" aria-pressed={show === k} onClick={() => setShow(k)}>{l} · {fmtInt(d.concepts.filter(test).length)}</button>)}
                </div>
                <span className="small muted">{trackingLine(d.concepts)}</span>
              </div>) : null}
      {!d.concepts.length ? <Empty icon="star" title="No concepts yet">Approve an idea in This week, or save one from an AI pack.</Empty>
            : !rows.length ? <Empty icon="star" title="No ideas here">Choose another group above.</Empty>
            : (<div className="col" style={{ gap: 16 }}>{rows.map((c) => (<ConceptCard key={c.id} brand={brand} concept={c} page={d} busy={busy} onChange={change} onBriefs={q.reload}
                onLinked={(data, n) => { setData(data); toast.ok(n === 1 ? 'Ad linked.' : `${fmtInt(n)} ads linked.`); }}/>))}</div>)}
    </>);
}

/* ------------------------------------------------------------------ AI pack */
/** The production notes of one concept, one format at a time: a tab per format Claude wrote. */
function Formats({ formats, test }) {
    const f = formats ?? {};
    const tabs = [
        f.static?.headline || f.static?.primary_text ? ['static', 'Static'] : null,
        f.carousel?.length ? ['carousel', `Carousel · ${f.carousel.length}`] : null,
        f.reel?.shots?.length ? ['reel', `Reel · ${f.reel.length_seconds ?? ''}s`] : null,
        f.story?.frames?.length ? ['story', 'Story'] : null,
        f.ugc?.creator_brief ? ['ugc', 'UGC brief'] : null,
        test ? ['test', 'A/B test'] : null,
    ].filter(Boolean);
    const [tab, setTab] = useState(tabs[0]?.[0]);
    if (!tabs.length) return <div className="small muted">No production notes in this pack.</div>;
    const cur = tabs.some(([k]) => k === tab) ? tab : tabs[0][0];
    return (<div className="cc-notes">
      <div className="seg sm cc-notes-tabs" role="tablist" aria-label="Format">
        {tabs.map(([k, l]) => <button key={k} type="button" role="tab" aria-pressed={cur === k} onClick={() => setTab(k)}>{l}</button>)}
      </div>
      <div className="cc-notes-body">
        {cur === 'static' ? (<div className="cc-static">
            <div className="cc-static-head">{f.static.headline}</div>
            <div className="small">{f.static.primary_text}</div>
            {f.static.visual_note ? <div className="cc-note-visual"><span className="cc-field-label">Visual</span>{f.static.visual_note}</div> : null}
          </div>) : null}
        {cur === 'carousel' ? (<ol className="cc-steps">{f.carousel.map((c) => (<li key={c.frame}>
            <span className="cc-step-n">{c.frame}</span><div><b>{c.visual}</b><div className="small muted">{c.caption}</div></div></li>))}</ol>) : null}
        {cur === 'reel' ? (<ol className="cc-steps">{f.reel.shots.map((s, i) => (<li key={i}>
            <span className="cc-step-n time">{s.at_second}s</span><div><b>{s.visual}</b>{s.on_screen_text ? <div className="small muted">On screen: &ldquo;{s.on_screen_text}&rdquo;</div> : null}</div></li>))}</ol>) : null}
        {cur === 'story' ? (<ol className="cc-steps">{f.story.frames.map((s) => (<li key={s.frame}>
            <span className="cc-step-n">{s.frame}</span><div><b>{s.visual}</b>{s.on_screen_text ? <div className="small muted">&ldquo;{s.on_screen_text}&rdquo;</div> : null}{s.sticker ? <div className="xs faint">Sticker: {s.sticker}</div> : null}</div></li>))}</ol>) : null}
        {cur === 'ugc' ? (<div className="col" style={{ gap: 10 }}>
            <div className="small">{f.ugc.creator_brief}</div>
            {f.ugc.talking_points?.length ? <div><span className="cc-field-label">Talking points</span><ul className="cc-list ok">{f.ugc.talking_points.map((x, i) => <li key={i}>{x}</li>)}</ul></div> : null}
            {f.ugc.do_not_say?.length ? <div><span className="cc-field-label">Do not say</span><ul className="cc-list no">{f.ugc.do_not_say.map((x, i) => <li key={i}>{x}</li>)}</ul></div> : null}
          </div>) : null}
        {cur === 'test' ? (<div className="col" style={{ gap: 8 }}>
            <div className="small"><b>{test.hypothesis}</b></div>
            <div className="row-wrap" style={{ gap: 6 }}>
              <span className="cc-chip">Changing: {test.variable}</span><span className="cc-chip">Success: {test.success_metric}</span>
            </div>
            {test.variants?.length ? <ol className="cc-steps">{test.variants.map((v, i) => <li key={i}><span className="cc-step-n">{String.fromCharCode(65 + i)}</span><div className="small">{v}</div></li>)}</ol> : null}
          </div>) : null}
      </div>
    </div>);
}

function SaveConceptButton({ brand, concept, variant = 'primary' }) {
    const [state, setState] = useState('idle');   // idle | saving | saved
    const toast = useToast();
    const save = async () => {
        setState('saving');
        try {
            await api.post(`/creative/concepts${qs({ brand })}`, {
                title: concept.title, hook: concept.hook, angle: concept.angle, message: concept.message,
                offer: concept.offer, funnel_stage: concept.funnel_stage, persona: concept.persona,
                evidence: concept.evidence, origin: concept.origin ?? 'ai',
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
    return <Button size="sm" variant={variant} icon="star" loading={state === 'saving'} onClick={save}>Save to Concepts</Button>;
}

/** The sources of fresh ideas a pack was written from, and what could not be read (CREATIVE_FRESH_IDEAS). */
function PackGiven({ given, from, to }) {
    return (<details className="card cc-summary mt-16"><summary className="small"><b>What Claude was given</b></summary>
      <p className="small mt-12">This store&rsquo;s ad figures from {fmtDay(from)} to {fmtDay(to)}, and {given.products} of its {fmtInt(given.catalogue)} tagged products to choose from.</p>
      <div className="cc-field-label">Sources for fresh ideas</div>
      {given.sources.length ? <ul className="cc-list ok">{given.sources.map((s) => <li key={s.id}>{s.text}<FoundOn link={s.link}/></li>)}</ul> : <p className="small">{given.leftOut.length ? 'None.' : 'None today: no occasion to brief now, no best-seller and no season.'}</p>}
      {given.leftOut.length ? <p className="small"><b>Left out:</b> {given.leftOut.join(' ')}</p> : null}
    </details>);
}

function PackConcept({ brand, concept, n, openCard }) {
    const [open, setOpen] = useState(false);
    return (<section className="card cc-concept">
      <div className="cc-concept-head">
        <span className="cc-concept-n">{n}</span>
        <h3 className="cc-concept-title">{concept.title}</h3>
        {concept.fresh ? <Pill tone="info">Fresh: not tested yet</Pill> : null}
        <Pill tone={FUNNEL_TONE[concept.funnel_stage] ?? 'neutral'}>{FUNNEL_LABEL[concept.funnel_stage] ?? concept.funnel_stage}</Pill>
      </div>
      <div className="cc-concept-body">
        <blockquote className="cc-hook"><span className="cc-field-label">Hook</span>&ldquo;{concept.hook}&rdquo;</blockquote>
        {concept.alternative_hooks?.length ? (<div className="row-wrap cc-alts"><span className="xs muted">Also try</span>{concept.alternative_hooks.map((h, i) => <span key={i} className="cc-chip">{h}</span>)}</div>) : null}
        <div className="cc-fields">
          <div><span className="cc-field-label">Angle</span><div className="small">{concept.angle}</div></div>
          <div><span className="cc-field-label">Message</span><div className="small">{concept.message}</div></div>
          {concept.persona ? <div><span className="cc-field-label">Who it&rsquo;s for</span><div className="small">{concept.persona}</div></div> : null}
          {concept.offer ? <div><span className="cc-field-label">Offer</span><div className="small">{concept.offer}</div></div> : null}
        </div>
        {concept.fresh ? <div className="cc-why"><span className="cc-field-label">Why now · not from your ad figures</span><div className="small">{concept.fresh}</div><FoundOn link={concept.freshLink}/></div> : null}
        {concept.evidence?.length && !concept.fresh ? (<div className="cc-why"><span className="cc-field-label">Why this idea · from your ad figures</span>
            <ul className="cc-list ok">{concept.evidence.map((e, i) => <li key={i}>{e}</li>)}</ul></div>) : null}
        {open ? <div className="mt-12"><Formats formats={concept.formats} test={concept.test}/></div> : null}
      </div>
      <div className="card-foot row-wrap" style={{ gap: 8 }}>
        <AddToBoard brand={brand} concept={concept} openCard={openCard}/>
        <SaveConceptButton brand={brand} concept={concept}/>
        <Button size="sm" variant="ghost" icon={open ? 'arrowUp' : 'arrowDown'} onClick={() => setOpen((o) => !o)}>{open ? 'Hide production notes' : 'Production notes: copy, carousel, Reel, Story, UGC'}</Button>
      </div>
    </section>);
}

const daysSince = (iso) => (iso ? Math.floor((Date.now() - new Date(iso).getTime()) / 86400000) : null);
const ageText = (days) => (days < 1 ? 'today' : days === 1 ? '1 day ago' : `${days} days ago`);

function PackTab({ brand, openCard }) {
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
    const left = budget ? Math.max(0, budget.remainingTodayUsd) : null;
    const share = budget && budget.dailyLimitUsd ? Math.min(100, (left / budget.dailyLimitUsd) * 100) : 0;
    const short = budget && d.estimate_usd > left;
    const age = daysSince(d.generated_at);
    const stages = (d.pack?.concepts ?? []).reduce((a, c) => ({ ...a, [c.funnel_stage]: (a[c.funnel_stage] ?? 0) + 1 }), {});
    return (<>
      <section className="card cc-pack-hero">
        <div className="cc-pack-hero-main">
          <div className="cc-pack-icon"><Icon name="sparkle"/></div>
          <div style={{ minWidth: 0 }}>
            <h2 className="cc-pack-title">Ask Claude for a creative pack</h2>
            <div className="small muted">Claude reads this store&rsquo;s ad figures and writes 3&ndash;5 ready ideas: hooks, ad copy, carousel, Reel shots, Story, a UGC brief and an A/B test.</div>
          </div>
          <Button variant="primary" icon="sparkle" loading={asking || running} disabled={!d.configured || short} onClick={ask}>{running ? 'Writing…' : d.pack ? 'Write a new pack' : 'Ask Claude'}</Button>
        </div>
        <div className="cc-pack-meta">
          <div className="cc-meter-wrap">
            <div className="xs muted">Claude budget left this week</div>
            <div className="cc-meter"><span className={short ? 'low' : ''} style={{ width: `${share}%` }}/></div>
            <div className="xs"><b>{budget ? usd(left) : '—'}</b> of {budget ? usd(budget.dailyLimitUsd) : '—'} · this pack costs about {usd(d.estimate_usd)}</div>
          </div>
          {short ? <div className="cc-callout warn small">This week&rsquo;s Claude budget is used up. It resets on Monday; the pack below stays as it is.</div> : null}
          {!d.configured ? <div className="cc-callout warn small">ANTHROPIC_API_KEY is not set, so Claude cannot write a pack yet.</div> : null}
          {d.error ? <div className="cc-callout crit small">{d.error}</div> : null}
        </div>
      </section>
      <div className="mt-16">
        {running && !d.pack ? <LoadingBlock rows={6}/>
            : !d.pack ? <Empty icon="sparkle" title="No pack yet">Ask Claude for the first creative pack for this store.</Empty>
                : (<>
            <div className="cc-toolbar mb-12">
              <SourceTag source={d.source}/>
              <span className="small muted">Written {d.generated_at ? fmtDateTime(d.generated_at) : '—'}{d.by ? ` by ${d.by}` : ''}{d.model ? ` · ${d.model}` : ''}</span>
              <span className="small muted" style={{ marginLeft: 'auto' }}>{d.pack.concepts.length} ideas{Object.entries(stages).map(([k, v]) => ` · ${v} ${(FUNNEL_LABEL[k] ?? k).toLowerCase()}`).join('')}</span>
            </div>
            {age !== null && age >= 2 ? <div className="cc-callout warn small mb-12">This pack is {age} days old. Ads and products have changed since; write a new pack once tagging is done.</div> : null}
            {d.pack.summary ? (<section className="card cc-summary">
                <div className="cc-field-label">What Claude saw in your figures</div>
                <div className="cc-summary-text">{d.pack.summary}</div>
                {d.pack.data_caveat ? <div className="cc-caveat small"><b>Careful:</b> {d.pack.data_caveat}</div> : null}
              </section>) : null}
            {d.given ? <PackGiven given={d.given} from={d.from} to={d.to}/> : null}
            <div className="col mt-16" style={{ gap: 16 }}>{d.pack.concepts.map((c, i) => <PackConcept key={i} n={i + 1} brand={brand} concept={c} openCard={openCard}/>)}</div>
          </>)}
      </div>
    </>);
}
