'use client';
/* Ads: Meta Ads and Google Ads next to the store's own sales, for one brand at a time (docs/plans/ads-module.md).
 * Every figure comes from /api/ads/...; this page only lays it out. Phase 1: the screens exist and run on sample
 * numbers in the preview copy; on live data the page says Ads is not connected yet.
 * The brand, platform (All / Meta / Google), tab, date range and comparison are kept in the address, so a link opens
 * the same view. Read-only: nothing here changes an ad account. */
import { Fragment, useEffect, useState } from 'react';
import { api, qs, useApi, useBatch } from '../lib/api';
import { useApp, useBrandParam, useChangeable } from '../lib/app';
import { useSearchParams } from '../lib/nav';
import { tabLabel } from '../lib/routes.mjs';
import { addDays, fmtDate, fmtDay, fmtInt } from '../lib/format';
import {
    AD_STATUS, BRANDS, CAMPAIGN_COLUMNS, columnName, CAMPAIGN_COLUMN_SETS, CAMPAIGN_TYPES, DEFAULT_RANGE, PLATFORMS, PLATFORM_LABEL, RULE_GROUPS, TABS, VERDICTS, VERDICT_ORDER,
    ZERO_ALLOWED, campaignStrip, changeOf, filterAds, filterCampaigns, pct1, platformFor, ratioTone, readProblem, ruleChanges, ruleError, usd, x2,
} from '../lib/ads';
import { effectiveCompare, fmtSpan, isRangeKey, presetRange, stripFrom, stripUnit, todayIn } from '../lib/cro';
import { LineChart } from '../components/charts';
import { Seg } from '../components/cro';
import {
    AdStatus, AdsError, AdsGate, AdsRangeBar, DropOff, GapPill, Pick, PlatformTag, Ratio, SearchBox,
    VerdictPill, useSort,
} from '../components/ads';
import { AdsTodayTab } from '../components/adsToday';
import { AdsChecksTab } from '../components/adsChecks';
import { AdsAudiencesTab } from '../components/adsAudiences';
import { AdRulesCard } from '../components/adsAdRules';
import { ClaimsCard } from '../components/adsClaims';
import { AdsDayStrip, AdsPeriodStrip, BrandCard, ChangeChip, GoalTile, KpiTile, PlatformTable, TodayPlan } from '../components/adsOverview';
import { BRAND_COLOR } from '../components/metrics';
import { Icon } from '../components/Icon';
import { useToast } from '../components/overlays';
import { Button, Card, OneBrandOnly, PageHead, Paged, Pill } from '../components/ui';
import { Notice } from '../components/notices';

const isDay = (v) => /^\d{4}-\d{2}-\d{2}$/.test(v ?? '');
const SERIES = { sales: 'var(--theme-primary)', spend: 'var(--theme-usual-strong)', mer: 'var(--theme-good-strong)' };
const STATUS_OPTIONS = [{ key: 'active', label: 'Active' }, { key: 'off', label: 'Paused' }];
const GROUP_KIND = { ad_set: 'ad set', ad_group: 'ad group', asset_group: 'asset group' };
const Note = ({ children }) => <div className="muted small" style={{ padding: '10px 16px' }}>{children}</div>;
/** A name column no wider than `max` px: real ad and campaign names are long, so they end in "…" and show in
 *  full on hover instead of pushing the table wider than its card. */
const nameCell = (max) => ({ maxWidth: max, minWidth: Math.min(180, max) });
/** "Video, 24 s, watched 6 s on average", leaving out what Meta did not give (length needs more than ads_read). */
function videoLine(v) {
    const parts = ['Video'];
    if (v.length_s !== null && v.length_s !== undefined) parts.push(`${Math.round(v.length_s)} s`);
    if (v.avg_watch_s !== null && v.avg_watch_s !== undefined) parts.push(`watched ${v.avg_watch_s} s on average`);
    return parts.join(', ');
}

export default function Ads() {
    const [sp] = useSearchParams();
    const globalBrand = useBrandParam();
    const tab = TABS.some((t) => t.key === sp.get('tab')) ? sp.get('tab') : 'overview';
    // The brand comes from the top bar only. On All, the Overview shows both brands together (the company view); the
    // other tabs are one brand at a time and ask for one.
    if (globalBrand || tab === 'overview') return <AdsPage globalBrand={globalBrand} tab={tab}/>;
    return <OneBrandOnly title={tabLabel('/ads', tab)} crumbs="Ads" what={`Ads · ${tabLabel('/ads', tab)}`}/>;
}

function AdsPage({ globalBrand, tab }) {
    const [sp, setSp] = useSearchParams();
    const { setBrand } = useApp();
    const brand = globalBrand ?? 'ridhi';   // only the company Overview runs without a brand; its settings read is Ridhi's
    const company = !globalBrand;
    const tabDef = TABS.find((t) => t.key === tab);
    const platform = platformFor(tab, sp.get('platform'));
    const settings = useApi(`/ads/settings${qs({ brand })}`);
    // The ad account's own "today" decides what "Yesterday" means. The account's known zone is used until settings answers.
    const today = settings.data?.today ?? todayIn(BRANDS.find((b) => b.key === brand)?.tz);
    const update = (patch) => {
        const next = new URLSearchParams(sp);
        for (const [k, v] of Object.entries({ platform: platform === 'all' ? null : platform, ...patch })) {
            if (v === null || v === '' || v === undefined) next.delete(k);
            else next.set(k, v);
        }
        setSp(next, { replace: true });
    };
    const rKey = sp.get('r') === 'custom' ? (isDay(sp.get('from')) && isDay(sp.get('to')) ? 'custom' : DEFAULT_RANGE) : isRangeKey(sp.get('r')) ? sp.get('r') : DEFAULT_RANGE;
    const fixed = rKey === 'custom' ? { from: sp.get('from'), to: sp.get('to') } : presetRange(rKey, today);
    const cfrom = isDay(sp.get('cfrom')) ? sp.get('cfrom') : null;
    const range = { r: rKey, ...fixed, cmp: effectiveCompare(sp.get('cmp') || 'previous', fixed.from, fixed.to, cfrom), cfrom };
    // From the date picker ({ r, from, to }; a moving pick keeps only its key) or the comparison menu ({ cmp, cfrom }).
    // The chosen comparison stays when the dates change, as in Shopify.
    const setRange = (patch) => {
        if ('cmp' in patch) update({ cmp: patch.cmp === 'previous' ? null : patch.cmp, cfrom: patch.cmp === 'custom' ? patch.cfrom : null });
        else if (patch.r && patch.r !== 'custom') update({ r: patch.r === DEFAULT_RANGE ? null : patch.r, from: null, to: null, g: null });
        // ?g= is the day strip's own Day / Week / Month switch (or the unit of the tile a range was picked from), as on
        // the CRO page; dates from the picker clear it, so the strip follows the picker again.
        else update({ r: 'custom', from: patch.from, to: patch.to, g: patch.g ?? null });
    };
    const rq = { brand, platform: tabDef.only ?? platform, from: range.from, to: range.to, compare: range.cmp, cfrom: range.cmp === 'custom' ? range.cfrom : undefined };
    const lines = settings.data?.product_lines ?? [];
    const goTab = (t, extra = {}) => update({ tab: t === 'overview' ? null : t, campaign: null, part: null, ...extra });
    const setPlatform = (p) => update({ platform: p === 'all' ? null : p });
    return (<>
      <PageHead title={tab === 'overview' ? 'Ads' : tabLabel('/ads', tab)} crumbs={tab === 'overview' ? null : 'Ads'}
        actions={company || tabDef.platforms === false ? null : tabDef.only ? <OnePlatform platform={tabDef.only}/>
            : <Seg label="Platform" size="" options={PLATFORMS} value={platform} onChange={setPlatform}/>}/>
      {settings.error ? <AdsError error={settings.error} onRetry={settings.reload}/> : (<>
        <div className="mt-16 col" style={{ gap: 16 }} key={company ? 'company' : brand}>
          {company ? null : <AccountsLine settings={settings.data} platform={rq.platform}/>}
          {tabDef.range ? <AdsRangeBar key={`${range.from}-${range.to}`} value={range} today={today} onChange={setRange} /> : null}
          {tab === 'today' ? <AdsTodayTab brand={brand} onTab={goTab}/>
              : tab === 'checks' ? <AdsChecksTab brand={brand} part={sp.get('part')}/>
              : tab === 'campaigns' ? <CampaignsTab rq={rq} lines={lines} onAds={(id) => goTab('creatives', { campaign: id })}/>
              : tab === 'creatives' ? <CreativesTab rq={rq} lines={lines} campaign={sp.get('campaign')} onCampaign={(id) => update({ campaign: id })}/>
              : tab === 'diagnosis' ? <DiagnosisTab brand={brand} days={['14', '28'].includes(sp.get('dw')) ? sp.get('dw') : '7'} onDays={(v) => update({ dw: v === '7' ? null : v })}/>
              : tab === 'gap' ? <GapTab brand={brand}/>
              : tab === 'audiences' ? <AdsAudiencesTab brand={brand}/>
              : tab === 'rules' ? <RulesTab brand={brand} onSaved={settings.reload}/>
              : company ? <CompanyOverview rq={rq} onOpen={(b) => { setBrand(b); update({ campaign: null }); }} today={today} unit={stripUnit(rKey, sp.get('g'))}
                  onUnit={(g) => update({ g })} onPickDay={(day, last = day, g = null) => setRange({ r: 'custom', from: day, to: last, g })}/>
              : <OverviewTab rq={rq} onTab={goTab} today={today} unit={stripUnit(rKey, sp.get('g'))} onUnit={(g) => update({ g })}
                  onPickDay={(day, last = day, g = null) => setRange({ r: 'custom', from: day, to: last, g })}/>}
        </div>
      </>)}
    </>);
}

/**
 * The days the Overview's charts draw: exactly the chosen days, so picking a day, week or month on the strip changes
 * the charts too (owner, 7 Dec 2026). One chosen day cannot make a line, so it keeps the 14 days ending on it. `span`
 * names the days drawn, for the charts' titles.
 */
function chartDays(trend, from, to) {
    const inRange = trend.filter((r) => r.date >= from && r.date <= to);
    const shown = inRange.length >= 2 ? inRange : trend.slice(-14);
    return { shown, span: shown.length ? fmtSpan(shown[0].date, shown[shown.length - 1].date) : '' };
}

/* ------------------------------------------------------------------ Both brands (top bar on All) */
/**
 * The company view for directors: both brands' ad spend (Meta and Google) against both stores' sales, company MER and
 * cost per order with their change and 14-day trend; one card per brand with its own spend call (open it to act); and
 * the days, with each brand's MER. Platform-claimed sales are never added across brands or platforms.
 */
function CompanyOverview({ rq, onOpen, today, unit, onUnit, onPickDay }) {
    // One request (GET /api/batch): the company answer and, by week or month, the strip's days (both brands added).
    const { q, strip } = useBatch({ q: `/ads/company${qs({ from: rq.from, to: rq.to, compare: rq.compare, cfrom: rq.cfrom })}`,
        strip: unit === 'day' ? null : `/ads/company-days${qs({ from: stripFrom(unit, today), to: today })}` });
    return (<AdsGate query={q} rows={8}>
      {(d) => {
          const m = d.metrics;
          const last14 = d.trend.slice(-14);
          const spark = (field) => last14.map((r) => r[field]);
          const { shown, span } = chartDays(d.trend, d.from ?? rq.from, d.to ?? rq.to);
          const ready = d.brands.filter((b) => b.ready);
          return (<>
            {/* The Day / Week / Month strip leads the page, as on Home and CRO (owner, 7 Dec 2026); the charts below follow it. */}
            <section className="card ov-card ads-strip" aria-label="Both brands by day, week or month">
              {unit === 'day' ? <AdsDayStrip days={last14.map((r) => ({ ...r, in_range: r.date >= rq.from && r.date <= rq.to }))} onPick={onPickDay} onUnit={onUnit} relative/>
                  : <AdsPeriodStrip q={strip} unit={unit} today={today} from={rq.from} to={rq.to} onPick={onPickDay} onUnit={onUnit}/>}
            </section>
            <div className="ads-kpi-row">
              <KpiTile label="Company amount spent" block={m.spend} format={usd} good="none" spark={spark('spend')} sparkColor="var(--ink-2)"
                help="Meta and Google ad spend of both brands in these days, in dollars."/>
              <KpiTile label="Store sales" block={m.sales_ex_bulk} format={usd} spark={spark('sales_ex_bulk')}
                help="Both stores' orders as placed, bulk orders left out (as in blended ROAS)."/>
              <KpiTile label="Company blended ROAS" block={m.mer_ex_bulk} format={x2} spark={spark('mer_ex_bulk')} sparkColor={SERIES.mer}
                help="Both stores' sales for every $1 of both brands' ad spend, bulk orders left out; also called MER."/>
              <KpiTile label="Ad cost per order" block={m.cost_per_order} format={(v) => usd(v, 2)} good="down"
                help="All ad spend divided by all store orders of both brands."/>
            </div>
            <div className="grid cols-2">
              {d.brands.map((b) => <BrandCard key={b.brand} b={b} onOpen={() => onOpen(b.brand)}/>)}
            </div>
            <section className="card ov-card" aria-label="Both brands by day">
              <div className="grid cols-2">
                <div><div className="muted small mb-8">Store sales and ad spend a day, both brands · {span}</div>
                  <LineChart ariaLabel="Both brands' store sales and ad spend by day" height={200} yFormat={usd} area
                    series={[{ key: 'sales', label: 'Store sales', color: SERIES.sales, points: shown.map((r) => ({ x: r.date, y: r.sales_ex_bulk })) },
                        { key: 'spend', label: 'Amount spent', color: SERIES.spend, dashed: true, points: shown.map((r) => ({ x: r.date, y: r.spend })) }]}/></div>
                <div><div className="muted small mb-8">ROAS a day (store sales ÷ all ad spend), by brand · {span}</div>
                  <LineChart ariaLabel="Each brand's ROAS by day" height={200} yFormat={x2}
                    series={ready.map((b) => ({ key: b.brand, label: b.label, color: BRAND_COLOR[b.brand] ?? 'var(--accent)',
                        points: shown.map((r) => ({ x: r.date, y: r[`${b.brand}_mer_ex_bulk`] ?? null })) }))}/></div>
              </div>
              <div className="muted xs mt-8">{d.notes.join(' ')}</div>
            </section>
          </>);
      }}
    </AdsGate>);
}

/** A one-platform tab (Audiences, Checks, Creatives, ABO → CBO, Diagnosis) says where its figures come from instead of
 * an All / Meta / Google switch that changed nothing there and sent Google back to the Overview (owner, 18 Dec 2026). */
function OnePlatform({ platform }) {
    return (<span className={`lane-chip ${platform === 'meta' ? 'lane-research' : 'lane-event'}`}
      title={`This page has ${PLATFORM_LABEL[platform]} figures only.`}>{PLATFORM_LABEL[platform]} only</span>);
}

/** Only when something is wrong with an ad account: its sign-in is about to expire, or its last read failed or is old
 * (the account names and read times are not shown when all is well). The read warning was added after the tester
 * review of 18 Dec 2026: a failed read used to leave every page showing old figures with no sign. */
function AccountsLine({ settings, platform }) {
    const shown = (settings?.accounts ?? []).filter((a) => platform === 'all' || a.platform === platform);
    const expiring = shown.filter((a) => a.token_days_left !== null && a.token_days_left <= 14);
    const now = Date.now();
    return (<>
      {expiring.map((a) => <Notice key={`k${a.platform}`} tone="warn" icon="key" title={`${PLATFORM_LABEL[a.platform]} sign-in for ${a.name}`}>{a.token_expired ? 'has expired: the figures stop at the last read.' : a.token_days_left ? `expires in ${a.token_days_left} days.` : 'expires within a day: renew it now.'}</Notice>)}
      {shown.map((a) => ({ a, p: readProblem(a, now) })).filter((x) => x.p).map(({ a, p }) => (
        <Notice key={`r${a.platform}`} tone={p.tone} title={p.title}>{p.text}{p.at ? ` Last read: ${p.at.toLocaleString()}.` : ''}</Notice>))}
    </>);
}

/* ------------------------------------------------------------------ Overview */
/**
 * The Overview for managers, team leads, directors and the CEO (owner request 2026-11-24, reworked 17 Dec 2026): the
 * strip, today's plan in one band, four headline figures (store sales, ad spend, blended ROAS, the editable daily goal),
 * Meta against Google in one table with what it means, then spend and ROAS a day by platform. Definitions are in
 * tooltips.
 */
function OverviewTab({ rq, onPickDay, onTab, today, unit, onUnit }) {
    // One request (GET /api/batch, the "Light pages" rule); saving the goal reads both again. By week or month the strip
    // reads its own days (up to a year, ending today) in the same request.
    const { q, todo, strip } = useBatch({ q: `/ads/overview${qs(rq)}`, todo: `/ads/today${qs({ brand: rq.brand })}`,
        strip: unit === 'day' ? null : `/ads/days${qs({ brand: rq.brand, platform: rq.platform, from: stripFrom(unit, today), to: today })}` });
    const toast = useToast();
    const canChange = useChangeable('ads');   // View-only people (team sign-in) see no change buttons; the server refuses them anyway
    const saveGoal = async (n) => {
        try {
            await api.patch(`/ads/rules${qs({ brand: rq.brand })}`, { goal_daily_sales: n });
            toast.ok(`Daily sales goal set to ${usd(n)}.`);
            q.reload();
        } catch (e) {
            toast.error(e);
            throw e;
        }
    };
    return (<AdsGate query={q} rows={8}>
      {(d) => {
          const m = d.metrics;
          const one = d.platform !== 'all';
          const last14 = d.trend.slice(-14);
          const { shown, span } = chartDays(d.trend, d.from ?? rq.from, d.to ?? rq.to);
          const incomplete = d.meta_saved_to && d.meta_saved_to < d.to
              ? `Meta figures are saved up to ${fmtDate(d.meta_saved_to)} only: the days after show store sales without their ad spend, so MER and this plan are not reliable until the next read.`
              : null;
          const vs = d.compare ? `vs ${d.compare.label}` : null;
          const hasGoogle = d.platforms.some((p) => p.platform === 'google' && p.spend !== null);
          const byPlatform = (field, label, color) => ({ key: field, label, color, points: shown.map((r) => ({ x: r.date, y: r[field] })) });
          // Shared layout grid (owner, 9 Dec 2026), reworked 17 Dec 2026: the strip and the plan lead, then four headline
          // figures, then Meta against Google in one table, then the charts full width.
          return (<div className="layout-grid ads-grid">
            {/* The Day / Week / Month strip leads the page, as on Home and CRO (owner, 7 Dec 2026); the charts below follow it. */}
            <div className="span-12"><section className="card ov-card ads-strip" aria-label="Store sales by day, week or month">
              {unit === 'day' ? <AdsDayStrip days={last14} onPick={onPickDay} onUnit={onUnit}/>
                  : <AdsPeriodStrip q={strip} unit={unit} today={today} from={rq.from} to={rq.to} onPick={onPickDay} onUnit={onUnit}/>}
            </section></div>
            {/* Past days give the call as it stood then, not today's (tester review, 18 Dec 2026); the comparison's own
                warning (no ad figures before the first loaded day) is said here too, as nowhere else showed it. */}
            <div className="span-12"><TodayPlan gate={d.gate} lines={d.gate_lines} targets={d.targets} today={todo.data} onToday={() => onTab('today')}
              pastTo={d.to < addDays(today, -1) ? d.to : null} warning={[incomplete, d.compare?.note].filter(Boolean).join(' ') || null}/></div>
            <div className="span-3">
              <KpiTile label="Store sales" block={m.sales_ex_bulk} format={usd}
                help={`Orders as placed in the store, all channels, bulk orders left out (as in Blended ROAS)${d.bulk.orders ? `; ${d.bulk.orders} bulk order${d.bulk.orders === 1 ? '' : 's'} (${usd(d.bulk.amount)}) not counted` : ''}.`}/>
            </div>
            <div className="span-3">
              <KpiTile label={one ? `${PLATFORM_LABEL[d.platform]} amount spent` : 'Amount spent'} block={m.spend} format={usd} good="none"
                help={`Total ad spend in these days${one ? '' : ' (Meta + Google)'}, ${vs ?? ''}.`}/>
            </div>
            <div className="span-3">
              <KpiTile label="Blended ROAS" block={m.mer_ex_bulk} format={x2} tone={ratioTone(m.mer_ex_bulk.value, d.targets.mer_floor)}
                help={`Store sales for every $1 of all ad spend (Meta + Google), bulk orders left out; also called MER. Each platform's own ROAS is in the table below. Target ${x2(d.targets.mer)}.`}/>
            </div>
            <div className="span-3"><GoalTile goal={d.goal} days={d.trend.filter((r) => r.date <= d.to).slice(-7)} onSave={canChange ? saveGoal : null}/></div>
            <div className="span-12"><PlatformTable d={d} vs={vs}/></div>
            <div className="span-12">
              <section className="card ov-card" aria-label="Ad spend and ROAS by day, Meta and Google">
                <div className="grid cols-2">
                  <div><div className="muted small mb-8">Amount spent a day, by platform · {span}</div>
                    <LineChart ariaLabel="Ad spend by day, Meta and Google" height={200} yFormat={usd} area
                      series={[byPlatform('meta_spend', 'Meta', SERIES.sales), ...(hasGoogle ? [byPlatform('google_spend', 'Google', SERIES.spend)] : [])]}/></div>
                  <div><div className="muted small mb-8">ROAS a day: each platform&rsquo;s own count, and the blended ROAS against the target · {span}</div>
                    <LineChart ariaLabel="ROAS by day" height={200} yFormat={x2} refLine={{ y: d.targets.mer, label: `Target ${x2(d.targets.mer)}` }}
                      series={[byPlatform('meta_roas', 'Meta', SERIES.sales), ...(hasGoogle ? [byPlatform('google_roas', 'Google', SERIES.spend)] : []),
                          { ...byPlatform('mer_ex_bulk', 'Blended', SERIES.mer), dashed: true }]}/></div>
                </div>
              </section>
            </div>
          </div>);
      }}
    </AdsGate>);
}

/* ------------------------------------------------------------------ Campaigns */
function CampaignsTab({ rq, lines, onAds }) {
    const q = useApi(`/ads/campaigns${qs(rq)}`);
    const [f, setF] = useState({ q: '', type: null, line: null, status: null });
    const [cols, setCols] = useState('money');
    const set = (patch) => setF((old) => ({ ...old, ...patch }));
    return (<AdsGate query={q}>
      {(d) => {
          const cbos = d.campaigns.filter((c) => c.health);
          const types = CAMPAIGN_TYPES.filter((t) => d.campaigns.some((c) => c.type === t.key));
          // A type left over from another platform or range filters to nothing while its box says All: drop it.
          const fv = types.some((t) => t.key === f.type) ? f : { ...f, type: null };
          const shown = filterCampaigns(d.campaigns, fv);
          // The figures follow the filters, and each platform's claims stay apart: the ROAS target is Meta's, and Meta
          // and Google can claim the same order (tester review, 18 Dec 2026).
          const strip = campaignStrip(shown, d.targets.roas);
          const fixCbo = cbos.filter((c) => c.health.delivering_ads < c.health.min_ads || c.health.delivering_ads > c.health.max_ads).length;
          return (<>
            <div className="dx-figs">
              <DxFig value={shown.filter((c) => c.status === 'ACTIVE').length} label={`active of ${shown.length}`}/>
              <DxFig value={usd(strip.spend)} label="amount spent"/>
              {strip.platforms.map((p) => (<Fragment key={p.platform}>
                {strip.platforms.length === 1 ? <DxFig value={fmtInt(p.purchases)} label="purchases"/> : null}
                <DxFig value={x2(p.roas)} label={p.platform === 'meta' ? `${strip.platforms.length > 1 ? 'Meta purchase' : 'Purchase'} ROAS · target ${x2(d.targets.roas)}` : 'Google ROAS'}
                  tone={p.platform !== 'meta' || p.roas === null ? undefined : p.roas < d.targets.roas ? 'crit' : 'ok'}/>
              </Fragment>))}
              {strip.hasMeta ? <DxFig value={strip.below} label="Meta below target" tone={strip.below ? 'crit' : 'ok'}/> : null}
              {cbos.length ? <DxFig value={`${fixCbo}/${cbos.length}`} label="CBOs need ads fixed" tone={fixCbo ? 'warn' : 'ok'}/> : null}
            </div>
            {cbos.length ? (<Card title="CBO health" flush>
              <div className="table-wrap"><table className="t sticky-first">
                <thead><tr><th>Campaign</th><th className="r">Budget a day</th><th className="r">Delivering ads</th><th className="r">Top ad&rsquo;s share</th><th className="r">7-day ROAS</th><th className="r">3-day ROAS</th><th>Budget call</th></tr></thead>
                <tbody>{cbos.map((c) => {
                    const h = c.health;
                    const few = h.delivering_ads < h.min_ads, many = h.delivering_ads > h.max_ads;
                    return (<tr key={c.id}>
                      <td className="title-cell" style={nameCell(380)}><span className="ttl" title={c.name}>{c.name}</span></td>
                      <td className="r">{usd(c.daily_budget)}</td>
                      <td className="r" title={`The rule keeps ${h.min_ads} to ${h.max_ads} delivering ads in a CBO`}><b style={{ color: few || many ? 'var(--warn)' : undefined }}>{h.delivering_ads}</b>
                        <span className="muted xs"> {few ? 'add ads' : many ? 'too many' : `of ${h.min_ads}–${h.max_ads}`}</span></td>
                      <td className="r" title={`${h.top_ad ?? ''}: share of the last 7 days' spend`}><b style={{ color: h.top_ad_share >= 60 ? 'var(--warn)' : undefined }}>{h.top_ad_share === null ? '—' : `${h.top_ad_share}%`}</b></td>
                      <td className="r"><Ratio value={c.roas_7d} target={d.targets.roas} strong/></td>
                      <td className="r"><Ratio value={c.roas_3d} target={d.targets.roas}/></td>
                      <td className="nowrap"><Pill tone={h.call.key === 'increase' ? 'ok' : h.call.key === 'decrease' ? 'crit' : 'neutral'} title={h.call.why}>{h.call.label}{h.call.new_budget ? ` → ${usd(h.call.new_budget)}` : ''}</Pill></td>
                    </tr>);
                })}</tbody>
              </table></div>
            </Card>) : null}
            <Card title="All campaigns" flush>
              <div className="toolbar" style={{ padding: '12px 16px 0' }}>
                <SearchBox value={f.q} onChange={(v) => set({ q: v })} placeholder="Search campaigns"/>
                <Pick label="Type" value={fv.type} onChange={(v) => set({ type: v })} options={types}/>
                <Pick label="Product" value={f.line} onChange={(v) => set({ line: v })} options={lines}/>
                <Pick label="Status" value={f.status} onChange={(v) => set({ status: v })} options={STATUS_OPTIONS}/>
                <Seg label="Columns" options={CAMPAIGN_COLUMN_SETS} value={cols} onChange={setCols}/>
                <span className="spacer"/><span className="muted small num">{shown.length} of {d.campaigns.length}</span>
              </div>
              {shown.length ? <CampaignTable campaigns={shown} cols={CAMPAIGN_COLUMNS[cols]} target={d.targets.roas} lines={lines} onAds={onAds} resetKey={JSON.stringify(fv)}/> : <Note>No campaign matches these filters.</Note>}
            </Card>
          </>);
      }}
    </AdsGate>);
}

function CampaignTable({ campaigns, cols, target, lines, onAds, resetKey }) {
    const { rows, th } = useSort(campaigns, 'spend');
    const [open, setOpen] = useState(null);
    const line = (key) => lines.find((l) => l.key === key)?.label ?? key;
    const multi = new Set(campaigns.map((c) => c.platform)).size > 1;
    const anyGoogle = campaigns.some((c) => c.platform === 'google');
    const width = 6 + cols.length;
    return (<Paged rows={rows} size={15} resetKey={resetKey}>
      {(page) => (<div className="table-wrap"><table className="t compact sticky-first ads-names">
        <thead><tr>{th('name', 'Campaign', { right: false })}<th className="hide-sm">Kind</th><th className="hide-sm">Status</th>{th('daily_budget', 'Budget/day', { className: 'hide-sm' })}{th('spend', 'Amount spent')}{th('roas', anyGoogle ? 'ROAS' : 'Purchase ROAS')}
          {cols.map((col) => th(col.key, columnName(col, anyGoogle), { className: col.hide ? 'hide-sm' : '', title: col.title }))}</tr></thead>
        <tbody>{page.map((c) => (<Fragment key={c.id}>
          <tr className="clickable" onClick={() => setOpen(open === c.id ? null : c.id)} aria-expanded={open === c.id}>
            <td className="title-cell" style={nameCell(280)} title="Click for its ad sets or groups"><span className="ttl" title={c.name}><Icon name={open === c.id ? 'chevronDown' : 'chevronRight'} size="sm"/> {c.name}</span></td>
            {/* A table cell ignores max-width, so the long kind ran under the Status pill (8 Dec 2026): the clip sits on a block inside it. */}
            <td className="small muted hide-sm"><div className="ellipsis" style={{ maxWidth: 160 }} title={`${c.type_label} · ${line(c.product_line)}${c.is_brand ? ' · brand search' : ''}`}>{multi ? <><PlatformTag platform={c.platform}/> </> : null}{c.type_label} · {line(c.product_line)}
              {c.is_brand ? <> · <span title="People searching for the brand by name. Its ROAS is not comparable with other campaigns.">brand search</span></> : null}</div></td>
            <td className="hide-sm"><AdStatus status={c.status}/></td>
            <td className="r hide-sm">{c.daily_budget === null ? <span className="muted xs">per ad set</span> : usd(c.daily_budget)}</td>
            {/* The ROAS target is Meta's: Google rows are not coloured against it. */}
            <FigureCells row={c} cols={cols} target={c.is_brand || c.platform !== 'meta' ? null : target}/>
          </tr>
          {open === c.id ? (c.groups.length ? (<>
            {c.groups.map((g) => (<tr key={g.id ?? g.name} style={{ background: 'var(--surface-2)' }}>
              <td style={{ paddingLeft: 36 }}><span className="small">{g.name}</span> <span className="muted xs">· {GROUP_KIND[g.kind] ?? 'group'}{g.ads === null ? '' : ` · ${g.active_ads} of ${g.ads} ads active`}</span></td>
              <td className="hide-sm"/><td className="hide-sm"/><td className="hide-sm"/>
              <FigureCells row={g} cols={cols} target={c.platform === 'meta' ? target : null}/>
            </tr>))}
            {c.platform === 'meta' ? (<tr style={{ background: 'var(--surface-2)' }}><td colSpan={width} style={{ paddingLeft: 36 }}>
              <Button size="sm" variant="ghost" onClick={(e) => { e.stopPropagation(); onAds(c.id); }}>See this campaign&rsquo;s {c.ads} ads <Icon name="arrowRight" size="sm"/></Button></td></tr>) : null}
          </>) : (<tr style={{ background: 'var(--surface-2)' }}><td colSpan={width} style={{ paddingLeft: 36 }} className="muted small">
            {c.platform === 'google' ? 'No ad groups or asset groups with spend in these days.' : 'No ad sets with spend in these days.'}</td></tr>)) : null}
        </Fragment>))}</tbody>
      </table></div>)}
    </Paged>);
}

const FIGURE_FORMAT = { usd: (v) => usd(v), usd2: (v) => usd(v, 2), int: (v) => (v === null || v === undefined ? '—' : fmtInt(v)), x2, pct: pct1 };

/** Spend, ROAS and the chosen set's figures of one campaign or ad set, each with its change against the comparison days. */
function FigureCells({ row, cols, target }) {
    const change = (key, good) => (row.prev ? <div><ChangeChip value={changeOf(row[key], row.prev[key])} good={good}/></div> : null);
    return (<>
      <td className="r">{usd(row.spend)}{change('spend', 'none')}</td>
      <td className="r"><Ratio value={row.roas} target={target} strong/>{change('roas', 'up')}</td>
      {cols.map((col) => (<td key={col.key} className={`r${col.hide ? ' hide-sm' : ''}`}>
        {col.format === 'x2' ? <Ratio value={row[col.key]} target={target}/> : FIGURE_FORMAT[col.format](row[col.key])}
        {col.noChange ? null : change(col.key, col.good ?? 'up')}
      </td>))}
    </>);
}

/* ------------------------------------------------------------------ Creatives (Meta) */
const VIEWS = [{ key: 'all', label: 'All ads' }, { key: 'new', label: 'New, under 7 days' }, { key: 'tests', label: 'In test' }, { key: 'winners', label: 'Winners bench' }];
const FORMATS = [{ key: 'video', label: 'Video' }, { key: 'image', label: 'Image' }];

function CreativesTab({ rq, lines, campaign, onCampaign }) {
    const q = useApi(`/ads/creatives${qs({ brand: rq.brand, from: rq.from, to: rq.to, compare: rq.compare, cfrom: rq.cfrom })}`);
    const [f, setF] = useState({ q: '', view: 'all', verdict: null, line: null, format: null, status: null, minSpend: '' });
    const set = (patch) => setF((old) => ({ ...old, ...patch }));
    return (<AdsGate query={q}>
      {(d) => {
          const filters = { ...f, campaign };
          const campaigns = [...new Map(d.ads.map((a) => [a.campaign_id, { key: a.campaign_id, label: a.campaign }])).values()];
          const shown = filterAds(d.ads, filters, d.winners);
          // The chips count the ads every other filter leaves, so a number always matches what clicking it shows.
          const base = filterAds(d.ads, { ...filters, verdict: null }, d.winners);
          return (<>
            <div className="dx-figs" title="The account in these days">
              <DxFig value={x2(d.account.roas)} label={`Purchase ROAS · target ${x2(d.targets.roas)}`} tone={d.account.roas !== null && d.account.roas < d.targets.roas ? 'crit' : 'ok'}/>
              <DxFig value={pct1(d.account.ctr)} label="outbound CTR"/>
              <DxFig value={pct1(d.account.atc_rate)} label="cart rate" title="Adds to cart as a share of landing page views"/>
              <DxFig value={pct1(d.account.hook_rate)} label="hook" title="Share of impressions where the video was watched for 3 seconds (3-second views ÷ impressions)"/>
              <DxFig value={usd(d.account.cpa, 2)} label="cost per purchase"/>
            </div>
            <Card title="Ads" flush>
              <div className="row-wrap" style={{ padding: '12px 16px 0' }}
                title={`Verdicts from the rules: test spend ${usd(d.targets.test_spend)}, proven from ${usd(d.targets.proven_spend)} lifetime, ROAS target ${x2(d.targets.roas)}.`}>
                <button type="button" className="chip" aria-pressed={!f.verdict} onClick={() => set({ verdict: null })}>All <span className="n">{base.length}</span></button>
                {VERDICT_ORDER.map((v) => (<button key={v} type="button" className="chip" aria-pressed={f.verdict === v} title={VERDICTS[v].help} onClick={() => set({ verdict: f.verdict === v ? null : v })}>
                  {VERDICTS[v].label} <span className="n">{base.filter((a) => a.verdict === v).length}</span></button>))}
              </div>
              <div className="toolbar" style={{ padding: '10px 16px 0' }}>
                <Seg label="Which ads" options={VIEWS} value={f.view} onChange={(v) => set({ view: v })}/>
                <SearchBox value={f.q} onChange={(v) => set({ q: v })} placeholder="Search by name, code or ad ID"/>
              </div>
              <div className="toolbar" style={{ padding: '0 16px' }}>
                <Pick label="Campaign" value={campaign} onChange={onCampaign} options={campaigns}/>
                <Pick label="Product" value={f.line} onChange={(v) => set({ line: v })} options={lines}/>
                <Pick label="Format" value={f.format} onChange={(v) => set({ format: v })} options={FORMATS}/>
                <Pick label="Status" value={f.status} onChange={(v) => set({ status: v })} options={STATUS_OPTIONS}/>
                <label className="row small" style={{ gap: 6 }}><span className="muted nowrap">Amount spent at least $</span>
                  <input className="input sm" type="number" min="0" step="10" value={f.minSpend} onChange={(e) => set({ minSpend: e.target.value })} style={{ width: 84 }} aria-label="Minimum amount spent"/></label>
                <span className="spacer"/><span className="muted small num">{shown.length} of {d.ads.length} ads</span>
              </div>
              {shown.length ? <AdsTable ads={shown} d={d} resetKey={JSON.stringify(filters)}/> : <Note>No ad matches these filters.</Note>}
            </Card>
          </>);
      }}
    </AdsGate>);
}

function AdsTable({ ads, d, resetKey }) {
    const { rows, th } = useSort(ads, 'spend');
    const [open, setOpen] = useState(null);
    const target = d.targets.roas;
    // One figure of an opened ad: its value, the account's beside it when there is one to compare.
    const fig = (label, value, account) => (<div className="ad-fig"><span>{label}</span><b>{value}</b>{account !== undefined ? <em>acct {account}</em> : null}</div>);
    return (<Paged rows={rows} size={15} resetKey={resetKey}>
      {(page) => (<div className="table-wrap"><table className="t compact sticky-first ads-names">
        <thead><tr>{th('name', 'Ad', { right: false })}<th>Verdict</th>{th('spend', 'Amount spent')}{th('purchases', 'Purchases')}{th('roas', 'Purchase ROAS')}{th('roas_3d', '3-day ROAS')}
          {th('ctr', 'Outbound CTR')}{th('atc_rate', 'Cart rate', { title: 'Adds to cart as a share of landing page views' })}
          <th title="Hook rate (watched 3 seconds), then the share of viewers who stay from 25% to 50%, 50% to 75% and 75% to 95% of the video">Hook and drop-off</th>
          {th('weakest.label', 'Weakest', { right: false })}</tr></thead>
        <tbody>{page.map((a) => (<Fragment key={a.id}>
          <tr className={`clickable${a.status === 'ACTIVE' ? '' : ' fade'}`} title={a.status === 'ACTIVE' ? undefined : `${String(a.status || 'Not active').toLowerCase().replace(/_/g, ' ')}: greyed out because the ad is not running now; listed because it spent in these days`} onClick={() => setOpen(open === a.id ? null : a.id)} aria-expanded={open === a.id}>
            <td className="title-cell" style={nameCell(240)}><span className="ttl" title={`${a.name}\n${a.campaign}`}><Icon name={open === a.id ? 'chevronDown' : 'chevronRight'} size="sm"/> {a.name}</span></td>
            <td><VerdictPill verdict={a.verdict} reason={a.reason}/></td>
            <td className="r">{usd(a.spend)}</td><td className="r">{fmtInt(a.purchases)}</td>
            <td className="r"><Ratio value={a.roas} target={target} strong/></td><td className="r"><Ratio value={a.roas_3d} target={target}/></td>
            <td className="r">{pct1(a.ctr)}</td><td className="r">{pct1(a.atc_rate)}</td>
            <td><DropOff video={a.video}/></td>
            <td className="nowrap">{a.weakest.key === 'none' ? <span className="faint small">—</span> : a.weakest.key === 'early' ? <span className="faint small">Too early</span> : <Pill tone="warn">{a.weakest.label}</Pill>}</td>
          </tr>
          {open === a.id ? (<tr style={{ background: 'var(--surface-2)' }}><td colSpan={10}>
            <div className="ad-open">
              <div className="ad-why"><VerdictPill verdict={a.verdict}/> {a.reason}</div>
              <div className="ad-figs">
                {fig('Purchase ROAS', x2(a.roas), x2(d.account.roas))}
                {fig('14-day ROAS', x2(a.roas_14d))}
                {fig('Lifetime ROAS', x2(a.lifetime.roas))}
                {fig('Cost per purchase', usd(a.cpa, 2), usd(d.account.cpa, 2))}
                {fig('Outbound CTR', pct1(a.ctr), pct1(d.account.ctr))}
                {fig('Cart rate', pct1(a.atc_rate), pct1(d.account.atc_rate))}
                {a.video ? fig('Hook', pct1(a.video.hook_rate), pct1(d.account.hook_rate)) : null}
                {fig('CPM', usd(a.cpm, 2))}
                {fig('Lifetime spent', usd(a.lifetime.spend))}
                {fig('Last 7 days', `${usd(a.spend_7d)} · ${fmtInt(a.purchases_7d)}`)}
              </div>
              <div className="muted xs">{a.campaign} › {a.ad_set} · {a.format === 'video' ? videoLine(a.video) : 'Image'} · started {fmtDate(a.launched)}
                {a.status === 'ACTIVE' ? ` · ${a.days_live} days live` : a.status === 'PAUSED' ? ' · paused' : ` · ${(AD_STATUS[a.status]?.label ?? 'not running').toLowerCase()}`} · <span className="mono">{a.id}</span></div>
            </div>
          </td></tr>) : null}
        </Fragment>))}</tbody>
      </table></div>)}
    </Paged>);
}

/* ------------------------------------------------------------------ ABO to CBO gap (Meta) */
function GapTab({ brand }) {
    const q = useApi(`/ads/gap${qs({ brand })}`);
    return (<AdsGate query={q}>
      {(d) => (<>
        <div className={`callout ${d.missing ? 'warn' : 'ok'}`}><Icon name={d.missing ? 'alert' : 'checkCircle'}/><div>
          <b>{d.missing ? `${d.missing} winning test ad${d.missing === 1 ? ' is' : 's are'} ready to move to a scaling campaign.` : 'No live test ad is waiting to move to its scaling campaign.'}</b>{' '}
          Ready means still running in testing with at least {d.rule.purchases} purchases and a ROAS above {x2(d.rule.roas)} since the ad started, up to {fmtDate(d.as_of)}. {d.note}</div></div>
        {d.moves.length ? <Card flush title="Changes to make" sub="In Ads Manager, in this order. Flowmerce changes nothing itself.">
          {d.moves.map((m) => <CboMove key={m.campaign} move={m}/>)}
        </Card> : null}
        {d.pairs.map((p) => (<Card key={p.test_campaign} flush title={p.scale_campaign ? `${p.test_campaign}  →  ${p.scale_campaign}` : p.test_campaign}
          sub={p.note ?? (p.missing ? `${p.missing} to add to the scaling campaign.` : 'Nothing to add.')}>
          <GapTable rows={p.rows} target={d.rule.roas}/>
        </Card>))}
      </>)}
    </AdsGate>);
}

// One scaling campaign's changes (team feedback, 12 Dec 2026): pause its weakest first when the winners would take it past
// its most delivering ads, add each winner from its existing post, keep the test ad running, then one budget step.
function CboMove({ move: m }) {
    return (<div style={{ padding: '12px 16px', borderTop: '1px solid var(--line)' }}>
      <div className="ttl" style={{ overflowWrap: 'anywhere' }}><b>{m.campaign}</b> <span className="muted small">· {m.delivering} of {m.max_ads} ads delivering</span></div>
      <ol className="small" style={{ margin: '6px 0 0', paddingLeft: 20 }}>
        {m.pause.length ? <li>Pause {m.pause.map((a) => `${a.name} (7-day ROAS ${a.roas_7d == null ? '—' : x2(a.roas_7d)})`).join(', ')}: the campaign may deliver {m.max_ads} ads at most.</li> : null}
        {m.add.map((a) => <li key={a.id} style={{ overflowWrap: 'anywhere' }}>Add {a.name} as a new ad from post <span className="mono">{a.post_id ?? '(no post id saved)'}</span>, so its likes and comments come with it. Keep it running in {a.test_campaign}.</li>)}
        {m.budget ? <li>Raise the daily budget by at most {m.budget.pct}%: {usd(m.budget.now)} to {usd(m.budget.to)}.</li>
            : m.budget_held ? <li>Leave its budget for now: it changed in the last 72 hours.</li> : null}
      </ol>
    </div>);
}

function GapTable({ rows, target }) {
    return (<Paged rows={rows} size={8}>
      {(page) => (<div className="table-wrap"><table className="t compact">
        <thead><tr><th>Verdict</th><th>Ad</th><th className="r">Lifetime amount spent</th><th className="r">Purchases</th><th className="r">Purchase ROAS</th><th className="r">7-day ROAS</th><th>Why</th></tr></thead>
        <tbody>{page.map((r) => (<tr key={r.id} className={r.verdict === 'early' ? 'fade' : ''}>
          <td><GapPill verdict={r.verdict}/></td>
          <td className="title-cell" style={nameCell(340)}><span className="ttl" title={r.name}>{r.name}</span><span className="sub">{AD_STATUS[r.status]?.label ?? r.status} · <span className="mono">{r.id}</span></span></td>
          <td className="r">{usd(r.spend)}</td><td className="r">{fmtInt(r.purchases)}</td><td className="r"><Ratio value={r.roas} target={target} strong/></td>
          <td className="r"><Ratio value={r.roas_7d} target={target}/></td><td className="small muted" style={{ minWidth: 240 }}>{r.why}</td>
        </tr>))}</tbody>
      </table></div>)}
    </Paged>);
}

/* ------------------------------------------------------------------ Diagnosis (Meta) */
/**
 * Why the Meta ads lose money (docs/plans/ads-root-cause.md): each step of the buying journey against its own 28 days
 * before, what moved ROAS, and every leak with its cause, what to do, who does it and the money at stake. Two requests
 * at the same time: /ads/diagnosis (the leaks) and /ads/diagnosis/store (the same days' store figures that fit each
 * leak's advice to this store: payments, order values, codes, products, speed, ad landing pages; ads/store_fit.py).
 * Marking a leak done or skipped is kept in the history Today shows. Its window is 7, 14 or 28 days ending
 * three days ago (Meta still attributes the newest days), so it has its own switch instead of the range bar.
 */
const DX_WINDOWS = [{ key: '7', label: '7 days' }, { key: '14', label: '14 days' }, { key: '28', label: '28 days' }];
const DX_STATE = { red: { tone: 'crit', label: 'Leaking' }, amber: { tone: 'warn', label: 'Watch' }, green: { tone: 'ok', label: 'Normal' }, unknown: { tone: 'neutral', label: 'Too little data' } };
const DX_LEVEL = { account: 'Whole account', line: 'Product line', campaign: 'Campaign', ad: 'Ad' };
const DX_SHOW = [{ key: 'act', label: 'Act' }, { key: 'watch', label: 'Watch' }, { key: 'done', label: 'Done' }, { key: 'skipped', label: 'Skipped' }, { key: 'all', label: 'All' }];
const dxRate = (key, v) => (v === null || v === undefined ? '—'
    : key === 'cpm' ? usd(v, 2) : key === 'aov' ? usd(v) : `${(v * 100).toFixed(key === 'ctr' ? 2 : 1)}%`);
const DX_STORE_MISSING = { checkout: 'payments and order values', codes: 'discount codes', products: 'products', health: 'page speed', landing: 'landing pages' };
// The store's facts and fitted actions for a leak; product-line facts for page leaks on an ad or line.
const dxFit = (s, f) => {
    const fit = s?.fits?.[f.code];
    const line = ['C5', 'E1', 'E2'].includes(f.code) && f.entity.level !== 'account' ? s?.lines?.[f.where?.product_line] ?? [] : [];
    const facts = [...new Set([...line, ...(fit?.facts ?? [])])];
    return { facts, actions: fit?.actions ?? f.actions, fitted: !!fit };
};
// One figure of the summary strip: the number large, what it is small beside it.
function DxFig({ value, label, tone, extra, title }) {
    return (<span className={`dx-fig${tone ? ` ${tone}` : ''}`} title={title}>
      <b>{value}</b><span>{label}</span>{extra ? <em>{extra}</em> : null}</span>);
}
const dxShown = (f, show) => (show === 'all' ? true : show === 'act' || show === 'watch' ? f.status === 'open' && f.severity === show : f.status === show);

function DiagnosisTab({ brand, days, onDays }) {
    const q = useApi(`/ads/diagnosis${qs({ brand, days: days === '7' ? undefined : days })}`);
    const sq = useApi(`/ads/diagnosis/store${qs({ brand, days: days === '7' ? undefined : days })}`);
    const s = sq.data;
    const [show, setShow] = useState('act');
    const [open, setOpen] = useState(() => new Set());
    const toggle = (id) => setOpen((o) => { const n = new Set(o); if (n.has(id)) n.delete(id); else n.add(id); return n; });
    const [busy, setBusy] = useState(null);
    const canChange = useChangeable('ads');
    const toast = useToast();
    const mark = async (f, status) => {
        setBusy(f.id);
        try {
            await api.patch(`/ads/diagnosis/${encodeURIComponent(f.id)}${qs({ brand, days: days === '7' ? undefined : days })}`, { status });
            q.reload();
        } catch (e) {
            toast.error(e);
        } finally {
            setBusy(null);
        }
    };
    return (<AdsGate query={q}>
      {(d) => {
          const a = d.account;
          const count = (k) => d.findings.filter((f) => dxShown(f, k)).length;
          const shown = d.findings.filter((f) => dxShown(f, show));
          const why = d.why;
          // Bar length: the driver's effect on ROAS on a log scale, so +50% and -33% (the same push) are as long.
          const pushOf = (x) => Math.abs(Math.log(1 + x.effect_pct / 100));
          const maxPush = why ? Math.max(...why.drivers.map(pushOf), 1e-6) : 1;
          return (<>
            <Card title="Where the buying journey leaks"
              sub={`${fmtDate(d.from)} – ${fmtDate(d.to)} vs the ${d.baseline.days} days before`}
              actions={<Seg label="Window" options={DX_WINDOWS} value={days} onChange={onDays}/>}>
              <div className="col" style={{ gap: 12 }}>
                <div className="dx-figs">
                  <DxFig value={d.counts.act} label="to act on" tone={d.counts.act ? 'crit' : 'ok'}/>
                  <DxFig value={d.counts.watch} label="to watch"/>
                  {d.top_money ? <DxFig value={usd(d.top_money)} label="biggest leak" tone="crit"/> : null}
                  <DxFig value={x2(a.roas)} label={`Purchase ROAS · target ${x2(a.target_roas)}`} tone={a.roas < a.target_roas ? 'crit' : 'ok'}
                    extra={why ? `${why.change_pct > 0 ? '▲' : '▼'} ${Math.abs(why.change_pct)}%` : null}/>
                  <DxFig value={usd(a.spend)} label="amount spent"/>
                  {d.delivery?.frequency ? <DxFig value={d.delivery.frequency.toFixed(1)} label="frequency"
                    extra={d.delivery.frequency_base ? `was ${d.delivery.frequency_base.toFixed(1)}` : null}
                    title="How many times each person reached saw the ads in the last 7 days, against the week before."/> : null}
                  {d.delivery?.ad_sets ? <DxFig value={`${d.delivery.learning_limited}/${d.delivery.ad_sets}`} label="ad sets learning limited"
                    tone={d.delivery.learning_limited ? 'warn' : undefined}/> : null}
                  {s?.sale ? <DxFig value={`${s.sale.code_share}%`} label={`orders on a code${s.sale.top_code ? ` · ${s.sale.top_code}` : ''}`} tone="warn"
                    extra={s.sale.code_share_before !== null ? `was ${s.sale.code_share_before}%` : null}
                    title="Sale in these days: a lower average order or a higher CPM can be the sale, not the ads."/> : null}
                </div>
                <div className="dx-funnel">
                  {d.health.map((h) => {
                      const st = DX_STATE[h.state] ?? DX_STATE.unknown;
                      return (<div className={`dx-step ${st.tone}`} key={h.key}
                        title={`${st.label}${h.source === 'reference' ? ': judged against the reference line, not enough own history' : ''}`}>
                        <span className="dx-step-label">{h.label}</span>
                        <span className="dx-step-value">{dxRate(h.key, h.value)}</span>
                        {h.baseline !== null ? <span className="dx-step-base">was {dxRate(h.key, h.baseline)}</span> : null}
                      </div>);
                  })}
                </div>
              </div>
            </Card>
            {why ? (<Card title="What moved ROAS" sub={`${x2(why.baseline_roas)} → ${x2(why.roas)} (${why.change_pct > 0 ? '+' : ''}${why.change_pct}%)`}>
              <div className="dx-why" title={`Each bar is what that driver alone did to ROAS${why.split ? '; together they make the move.' : ': they cancelled each other out.'}`}>
                {why.drivers.map((x) => (<Fragment key={x.key}>
                  <span className="dx-why-label">{x.label}</span>
                  <span className="num small muted">{dxRate(x.key, x.baseline)} → <b style={{ color: 'var(--ink)' }}>{dxRate(x.key, x.value)}</b></span>
                  <span className="dx-why-bar"><span style={{ width: `${pushOf(x) / maxPush * 100}%`, background: x.pushes === 'down' ? 'var(--crit)' : x.pushes === 'up' ? 'var(--ok)' : 'var(--line)' }}/></span>
                  <span className="num small" style={{ textAlign: 'right', fontWeight: 650, color: x.pushes === 'down' ? 'var(--crit)' : x.pushes === 'up' ? 'var(--ok)' : undefined }}>
                    {x.pushes === 'none' ? '—' : `${x.effect_pct > 0 ? '+' : ''}${x.effect_pct}%`}</span>
                </Fragment>))}
              </div>
            </Card>) : null}
            <Card flush title="Leaks, most expensive first"
              actions={<Seg label="Show" options={DX_SHOW.map((o) => ({ key: o.key, label: `${o.label} ${o.key === 'all' ? d.findings.length : count(o.key)}` }))} value={show} onChange={setShow}/>}
              foot={<details className="dx-notes"><summary>How these are worked out</summary>
                <ul>{d.notes.map((n) => <li key={n}>{n}</li>)}
                  <li>{sq.error ? 'Store figures could not be read, so the advice is the general one.'
                      : !s ? 'Reading the store figures for the same days…'
                      : `"From your store" uses the store's own figures for ${fmtDate(s.from)} – ${fmtDate(s.to)}; ${s.setup.advantage} of ${s.setup.ad_sets} active ad sets use Advantage+ audience.${s.missing.length ? ` Not read: ${s.missing.map((m) => DX_STORE_MISSING[m] ?? m).join(', ')}.` : ''}`}</li></ul></details>}>
              {shown.length ? (<Paged rows={shown} size={15} resetKey={`${show}-${days}`}>{(rows) => (<div>
                {rows.map((f) => {
                    const fit = dxFit(s, f);
                    const isOpen = open.has(f.id);
                    const where = f.entity.level === 'account' ? DX_LEVEL.account : `${DX_LEVEL[f.entity.level] ?? f.entity.level}: ${f.entity.name}`;
                    return (<div key={f.id} className={`dx-leak${f.status === 'open' ? '' : ' fade'}${isOpen ? ' open' : ''}`}>
                      <button type="button" className="dx-leak-head" aria-expanded={isOpen} onClick={() => toggle(f.id)}>
                        <Pill tone={f.severity === 'act' ? 'crit' : 'warn'}>{f.code}</Pill>
                        {f.early ? <span title="Rests on purchases from days Meta is still filling in (it adds purchases up to 7 days after the click): it may ease."><Pill tone="info">Early</Pill></span> : null}
                        <span className="dx-leak-main">
                          <span className="dx-leak-title" title={f.cause}>{f.title}</span>
                          <span className="dx-leak-do" title={fit.actions[0]}>{fit.actions[0] ? `→ ${fit.actions[0]}` : where}</span>
                        </span>
                        <span className="dx-leak-where" title={[f.entity.name, f.where?.campaign].filter(Boolean).join(' · ')}>{where}</span>
                        <span className="dx-leak-money">{f.money_at_stake ? usd(f.money_at_stake) : '—'}</span>
                        <span className="dx-leak-owner">{f.owner}</span>
                        <Icon name="chevronDown" className="dx-leak-chev"/>
                      </button>
                      <span className="dx-leak-act">{f.status === 'open' ? (!canChange ? null : <>
                        <Button size="sm" icon="check" loading={busy === f.id} onClick={() => mark(f, 'done')}>Done</Button>
                        <Button size="sm" variant="ghost" disabled={busy === f.id} onClick={() => mark(f, 'skipped')}>Skip</Button></>)
                        : (<><Pill tone={f.status === 'done' ? 'ok' : 'neutral'}>{f.status === 'done' ? 'Done' : 'Skipped'}</Pill>
                          {canChange ? <Button size="sm" variant="ghost" disabled={busy === f.id} onClick={() => mark(f, 'open')}>Reopen</Button> : null}</>)}</span>
                      {isOpen ? (<div className="dx-leak-body">
                        <div><div className="dx-h">Why</div><ul>{f.evidence.map((e) => <li key={e}>{e}</li>)}</ul></div>
                        {fit.facts.length ? <div><div className="dx-h">From your store</div><ul>{fit.facts.map((x) => <li key={x}>{x}</li>)}</ul></div> : null}
                        <div><div className="dx-h">What to do</div><ol>{fit.actions.map((x) => <li key={x}>{x}</li>)}</ol></div>
                      </div>) : null}
                    </div>);
                })}
              </div>)}</Paged>) : <Note>{show === 'act' ? 'No proven leak to act on in these days.' : 'Nothing here.'}</Note>}
            </Card>
          </>);
      }}
    </AdsGate>);
}

/* ------------------------------------------------------------------ Rules */
// Unsaved Rules changes per brand, kept while the person moves to another tab or page and back, so a half-typed change
// is not lost without a word; closing or reloading the tab asks first (tester review, 18 Dec 2026).
const RULE_DRAFTS = new Map();

function RulesTab({ brand, onSaved }) {
    const q = useApi(`/ads/rules${qs({ brand })}`, { remember: false });
    const [draft, setDraftState] = useState(() => RULE_DRAFTS.get(brand) ?? null);
    const setDraft = (v) => { if (v) RULE_DRAFTS.set(brand, v); else RULE_DRAFTS.delete(brand); setDraftState(v); };
    const [saving, setSaving] = useState(false);
    const canChange = useChangeable('ads');
    const toast = useToast();
    useEffect(() => { setDraftState(RULE_DRAFTS.get(brand) ?? null); }, [brand]);
    useEffect(() => {
        if (!draft) return undefined;
        const ask = (e) => { e.preventDefault(); };
        window.addEventListener('beforeunload', ask);
        return () => window.removeEventListener('beforeunload', ask);
    }, [draft]);
    return (<AdsGate query={q}>
      {(d) => {
          // The draft holds only the fields the person typed in, over the rules just read: a rule someone else saved
          // meanwhile is never put back (review, 18 Dec 2026).
          const values = { ...d.rules, ...(draft ?? {}) };
          const changed = ruleChanges(d.rules, draft, d.defaults);
          // 0 is allowed only where it switches a check off (the highest live discount); the server has the full limits.
          const bad = Object.entries(changed).some(([k, v]) => !Number.isFinite(v) || v < 0 || (v === 0 && !ZERO_ALLOWED.has(k)));
          const save = async () => {
              setSaving(true);
              try {
                  await api.patch(`/ads/rules${qs({ brand })}`, changed);
                  toast.ok('Rules saved. Every tab now uses them.');
                  setDraft(null);
                  q.reload();
                  onSaved?.();   // the account line shows the rupee rate
              } catch (e) {
                  toast.error(ruleError(e));
              } finally {
                  setSaving(false);
              }
          };
          return (<div className="grid main-side">
            <div className="col" style={{ gap: 16 }}>
              <Card title="Rules" sub="Every threshold the page uses for this brand. Changing one changes the verdicts, the scaling gate and the suggestions."
                actions={!canChange ? null : <><Button size="sm" variant="ghost" disabled={!draft || saving} onClick={() => setDraft(null)}>Undo changes</Button>
                  <Button size="sm" variant="primary" icon="check" loading={saving} disabled={!Object.keys(changed).length || bad} onClick={save}>Save {Object.keys(changed).length || ''}</Button></>}>
                <div className="col" style={{ gap: 18 }}>
                  {RULE_GROUPS.map((g) => {
                      const fields = g.fields.filter((fl) => !fl.only || fl.only === d.meta_currency);
                      return (<div key={g.title}><div style={{ fontWeight: 650 }} className="mb-8">{g.title}</div>
                        <div className="grid cols-3" style={{ gap: 12 }}>
                          {fields.map((fl) => (<div key={fl.key} className="field"><label htmlFor={`rule-${fl.key}`}>{fl.label}{fl.unit ? <span className="muted"> ({fl.unit})</span> : null}</label>
                            <input id={`rule-${fl.key}`} className="input" type="number" step="any" min="0" value={values[fl.key] ?? ''} disabled={!canChange} onChange={(e) => setDraft({ ...(draft ?? {}), [fl.key]: e.target.value })}
                              style={Number(values[fl.key]) !== d.rules[fl.key] ? { borderColor: 'var(--accent)' } : undefined}/>
                            <div className="hint">{fl.hint ?? ''}{Number(d.rules[fl.key]) !== d.defaults[fl.key] ? `${fl.hint ? ' ' : ''}Started as ${d.defaults[fl.key]}.` : ''}</div></div>))}
                        </div></div>);
                  })}
                  {d.meta_currency === 'INR' && d.rules.fx_from ? <div className="muted small">The current rupee rate has applied since {fmtDay(d.rules.fx_from)}.</div> : null}
                </div>
              </Card>
              <LiveOfferCard brand={brand} offer={d.offer} onSaved={q.reload}/>
              {d.claims ? <ClaimsCard brand={brand} claims={d.claims} onSaved={q.reload}/> : null}
              {d.ad_rules ? <AdRulesCard brand={brand} card={d.ad_rules} onSaved={q.reload}/> : null}
            </div>
            <div className="col" style={{ gap: 16 }}>
              <Card title="Words used on this page">
                <dl className="col" style={{ gap: 10, margin: 0 }}>{d.glossary.map((gl) => (<div key={gl.term}><dt style={{ fontWeight: 650 }}>{gl.term}</dt><dd className="muted small" style={{ margin: 0 }}>{gl.meaning}</dd></div>))}</dl>
              </Card>
            </div>
          </div>);
      }}
    </AdsGate>);
}

/**
 * The live offer (owner, 10 Dec 2026; on Rules since 11 Dec 2026, when the Start here page it lived on was deleted):
 * Creative's version briefs write it into every new version, so no new ad repeats a sale that is over. It saves on its
 * own, apart from the thresholds. Errors: a save that fails says why and keeps the typed words; an offer that could not
 * be read says so, and nothing can be saved over it.
 */
function LiveOfferCard({ brand, offer, onSaved }) {
    const [text, setText] = useState(null);   // null: not edited
    const [saving, setSaving] = useState(false);
    const canChange = useChangeable('ads');
    const toast = useToast();
    useEffect(() => { setText(null); }, [brand]);
    if (!offer) return <Card title="Live offer"><Note>The live offer could not be read just now: reload the page in a minute.</Note></Card>;
    const value = text ?? offer.live_offer ?? '';
    const changed = value.trim() !== (offer.live_offer ?? '');
    const save = async () => {
        setSaving(true);
        try {
            await api.patch(`/ads/rules/offer${qs({ brand })}`, { live_offer: value });
            toast.ok(value.trim() ? 'Live offer saved. New version briefs use it.' : 'Live offer cleared. New version briefs name no offer.');
            setText(null);
            onSaved();
        } catch (e) {
            toast.error(e);
        } finally {
            setSaving(false);
        }
    };
    return (<Card title="Live offer" sub="Creative's version briefs write it into every new version. While it is empty, no offer is written."
      actions={canChange ? <Button size="sm" variant="primary" icon="check" loading={saving} disabled={!changed} onClick={save}>Save offer</Button> : null}
      foot={offer.updated_at ? <span className="muted small">Last changed {fmtDate(offer.updated_at)} by {offer.updated_by ?? 'the team'}.</span> : null}>
      <div className="field">
        <label htmlFor={`live-offer-${brand}`}>The live offer, in the words to use</label>
        <input id={`live-offer-${brand}`} className="input" maxLength={200} placeholder="30% off sitewide" value={value}
          disabled={saving || !canChange} onChange={(e) => setText(e.target.value)}/>
      </div>
    </Card>);
}

