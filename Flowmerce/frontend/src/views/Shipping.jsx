'use client';
import { useEffect, useState } from 'react';
import { More } from '../components/More';
import { api } from '../lib/api';
import { offeredChoice } from '../lib/address.mjs';
import { closeStep, useQueryChoice, useSearchParams } from '../lib/nav';
import { tabLabel } from '../lib/routes.mjs';
import { useApi, partOf, qs, download } from '../lib/api';
import { useApp, useBrandParam, useChangeable } from '../lib/app';
import { fmtDateTime, fmtInt, timeAgo } from '../lib/format';
import { AGE_FILTERS, CAT, CHIPS, SORTS, activeFilterCount, ageSegments, chipsShown, dayText, fmtMoney, giftItemsOn, journeyOn } from '../lib/shipping';
import { Button, Card, Empty, ErrorState, LoadingBlock, PAGE_SIZE, PageHead, Paged, Pill } from '../components/ui';
import { useToast } from '../components/overlays';
import { Icon } from '../components/Icon';
import { Notice } from '../components/notices';
import { LineChart } from '../components/charts';
import { Journey, MiniGrid, MiniStat, RingCard, SectionHead } from '../components/dash';
import { ImportPreview, OrderDrawer, OrderSearch, ShipmentsTable, ShopifyOrderLink, SourceGate } from '../components/shipping';
import { ProductionTab } from '../components/shippingProduction';
import { GiftItems, GiftItemsOff } from '../components/shippingGifts';
import { McfTab } from '../components/shippingMcf';

/* The sections of the page. No tab bar: the sidebar's Shipping menu opens them (?tab=); the title names the open one. */
const TABS = [
    { key: 'overview', label: 'Overview' },
    // Orders placed but not dispatched yet, by days waiting (owner, 7 Dec 2026)
    { key: 'production', label: 'In production' },
    { key: 'shipments', label: 'Shipments' },
    // Shopify orders Amazon's stock can ship, sent to Amazon (MCF) and tracked (Dec 2026, SHIPPING_MCF_PAGE)
    { key: 'mcf', label: 'Send to Amazon' },
    { key: 'checks', label: 'Hand checks' },
    // Read now and then, not every day: in the sidebar's Advanced group.
    { key: 'analytics', label: 'Analytics', advanced: true },
];

export default function Shipping() {
    const [sp, setSp] = useSearchParams();
    const tab = TABS.some((t) => t.key === sp.get('tab')) ? sp.get('tab') : 'overview';
    const brand = useBrandParam();
    // an order is opened with its own brand: Ridhi and CPC both have orders with the same number (#5798, 5 Dec 2026).
    // The open order is in the address (?order=, ?order_brand=): a shared link opens it, Back closes it (18 Dec 2026).
    // The order's brand comes from a link, so only a brand this sign-in has is used; otherwise the panel finds it.
    const { brandOf } = useApp();
    const orderBrand = brandOf(sp.get('order_brand')) ? sp.get('order_brand') : undefined;
    const open = sp.get('order') ? { order: sp.get('order'), brand: orderBrand } : null;
    const openOrder = (order, b) => {
        const next = new URLSearchParams(window.location.search);
        next.set('order', order);
        if (b) next.set('order_brand', b);
        else next.delete('order_brand');
        setSp(next);
    };
    const closeOrder = () => {
        const next = new URLSearchParams(window.location.search);
        next.delete('order');
        next.delete('order_brand');
        closeStep(next);
    };
    const [rev, setRev] = useState(0);
    const [refreshing, setRefreshing] = useState(false);
    const toast = useToast();
    // A person with Shipping at "view" looks only: buttons that change something are left out (owner, 11 Dec 2026).
    const canChange = useChangeable('shipping');
    const refresh = async () => {
        setRefreshing(true);
        try {
            const r = await api.post('/shipping/refresh');
            const x = r.result || {};
            const failed = (r.shopify || []).filter((s) => s.state === 'failed').map((s) => s.store);
            if (x.mode === 'sync_jobs') toast.ok('Asked the Shopify sync for an update. It runs every 15 minutes, so new orders and tracking can take up to 15 minutes to show here.');
            else toast.ok(`Refreshed: ${fmtInt(x.tracking_changed ?? 0)} tracking changes, ${fmtInt(x.new_scans ?? 0)} new scans.${failed.length ? ` Shopify could not be read for ${failed.join(', ')}.` : ''}`);
            setRev((n) => n + 1);
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setRefreshing(false);
        }
    };
    const update = (patch) => {
        const next = new URLSearchParams(sp);
        for (const [k, v] of Object.entries(patch)) {
            if (v === null || v === '')
                next.delete(k);
            else
                next.set(k, v);
        }
        setSp(next, { replace: true });
    };
    return (<>
      <PageHead title={tab === 'overview' ? 'Shipping' : tabLabel('/shipping', tab)} crumbs={tab === 'overview' ? null : 'Shipping'}
        actions={canChange ? <Button icon="refresh" loading={refreshing} onClick={refresh} title="Read the latest changes from Shopify into Flowmerce now">Refresh now</Button> : null}/>
      <div className="mt-12 ship-page" key={rev}>
        {tab === 'production' ? <ProductionTab brand={brand} onOpen={openOrder}/>
            : tab === 'shipments' ? <ShipmentsTab brand={brand} sp={sp} update={update} onOpen={openOrder}/>
            : tab === 'mcf' ? <McfTab brand={brand}/>
            : tab === 'analytics' ? <AnalyticsTab brand={brand} update={update}/>
                : tab === 'checks' ? <ChecksTab brand={brand} onOpen={openOrder}/>
                    : <OverviewTab brand={brand} update={update} onOpen={openOrder} onChanged={() => setRev((n) => n + 1)}/>}
      </div>
      {open ? <OrderDrawer key={`${open.brand ?? brand}|${open.order}`} order={open.order} brand={open.brand ?? brand} onClose={closeOrder} onChanged={() => setRev((n) => n + 1)}/> : null}
    </>);
}

/* ------------------------------------------------------------------ Overview */
function OverviewTab({ brand, update, onOpen, onChanged }) {
    // One request for the summary, the checks and the 30-day analytics (GET /api/shipping/overview); each part is also
    // remembered under its own address, which the Checks and Analytics tabs and Home read.
    const ov = useApi(`/shipping/overview${qs({ brand })}`, { parts: {
        summary: `/shipping/summary${qs({ brand })}`, checks: `/shipping/checks${qs({ brand })}`,
        analytics: `/shipping/analytics${qs({ brand, period: '30' })}` } });
    const q = partOf(ov, 'summary');
    const ck = partOf(ov, 'checks');
    const an = partOf(ov, 'analytics');
    const toast = useToast();
    const { me } = useApp();
    return (<SourceGate query={q}>
      {(d) => (<>
          <div className="ov-hero layout-grid ship-hero">
            <AgeCard kpis={d.kpis} go={(cat) => update({ tab: 'shipments', cat: cat || null, page: null })}/>
            <HeadlineNumbers d={d} an={an.data} update={update}/>
          </div>
          <JourneyStrip steps={d.journey ?? []} update={update}/>
          <HealthNotice health={ck.data?.health} brand={brand}/>
          {/* owner, 12 Dec 2026: the search sits just above Today's triage, not at the top of the page */}
          {journeyOn(me) ? <OrderSearch brand={brand} onOpen={onOpen} onOpenGift={(number) => update({ tab: 'shipments', cat: 'gifts', q: number, page: null })}/> : null}
          <Triage query={ck} onOpen={onOpen} update={update}
            extra={d.critical ? <Button size="sm" icon="download" onClick={() => download(`/shipping/export/escalation${qs({ brand })}`).catch(toast.error)}
              title="Download the critical orders to send to the carriers">Escalation list (CSV)</Button> : null}/>
          <More id="ship-overview" label="Show hand checks and data source">
            <div className="grid cols-2">
              <Card title="Hand checks" sub="Orders a person has to look at">
                <div className="row-wrap">
                  <Pill tone="crit">{fmtInt(d.checks.tracking_missing ?? 0)} tracking missing</Pill>
                  <Pill tone="info">{fmtInt(d.checks.invalid ?? 0)} invalid tracking</Pill>
                  <Pill tone="warn">{fmtInt(d.checks.checks ?? 0)} needs checks</Pill>
                  <Pill tone="crit">{fmtInt((ck.data?.exceptions?.rows ?? []).filter((r) => r.section === 'red').length)} critical with a known problem</Pill>
                </div>
                <div className="mt-8"><Button size="sm" onClick={() => update({ tab: 'checks' })}>Open hand checks</Button></div>
              </Card>
              <SyncCard source={d.source} onChanged={onChanged}/>
            </div>
          </More>
        </>)}
    </SourceGate>);
}

/** Active parcels by days in their current stage: the total in a ring of the bands, and a legend with each band's share. */
function AgeCard({ kpis, go }) {
    const { total, onTrack, segments } = ageSegments(kpis, go);
    return (<RingCard label="Active shipments" total={total} onTotal={() => go('')} pill={total ? { tone: 'ok', label: `${onTrack}% on track` } : null}
      segments={segments} centerLabel="active"/>);
}

const ON_TIME_GOAL = 90;
/* Chart colours are the dashboard theme (owner rule 2026-11-27, `--theme-*` in globals.css): green good, amber
   usual, salmon below; navy for the figure in focus, light blue for the rest. Text keeps the --ok / --warn / --crit inks. */
const TONE_FILL = { ok: 'var(--theme-good)', warn: 'var(--theme-usual)', crit: 'var(--theme-low)' };
const shortWeek = (iso) => new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });

/** Mini bar chart: rows [{ key, label, value }], tallest = full height; `lastColor` marks the latest row. */
function VizBars({ rows, color, lastColor, format = fmtInt }) {
    const max = Math.max(1, ...rows.map((r) => r.value || 0));
    return (<>
      <span className="viz-bars" role="img" aria-label={rows.map((r) => `${r.label}: ${format(r.value)}`).join(', ')}>
        {rows.map((r, i) => <span key={r.key} title={`${r.label}: ${format(r.value)}`}><i style={{ height: `${Math.max(((r.value || 0) / max) * 100, 4)}%`, background: lastColor && i === rows.length - 1 ? lastColor : color }}/></span>)}
      </span>
      <span className="viz-labels">{rows.map((r) => <span key={r.key}>{r.short ?? r.label}</span>)}</span>
    </>);
}

/** Four headline numbers beside the age card, each with a small picture from the 30-day analytics (`an`, may still
 *  be loading). Delivery figures cover parcels delivered in the last 30 days. */
function HeadlineNumbers({ d, an, update }) {
    const dl = d.delivery30 ?? {};
    const v = d.valueAtRisk;
    const risk = !v.available ? { value: '—', foot: 'Unavailable' } : v.orders === 0 ? { value: fmtMoney(0, v.currency), foot: 'No critical orders' }
        : v.total === null ? { value: '—', foot: v.note } : { value: fmtMoney(v.total, v.currency), foot: `${v.orders} critical order${v.orders === 1 ? '' : 's'}` };
    const has = (x) => x !== null && x !== undefined;
    const tone = !has(dl.onTimePct) ? undefined : dl.onTimePct >= 90 ? 'ok' : dl.onTimePct >= 75 ? 'warn' : 'crit';
    const toAnalytics = () => update({ tab: 'analytics' });
    const dist = an?.delivery?.distribution ?? [];
    const weeks = (an?.delivery?.trend ?? []).slice(-6);
    const critCarriers = (an?.carriers ?? []).filter((c) => c.critical).sort((a, b) => b.critical - a.critical);
    return (<MiniGrid>
      <MiniStat label="On-time delivery" value={has(dl.onTimePct) ? `${dl.onTimePct}%` : '—'} tone={tone}
        foot={dl.withPromisedDate ? `${fmtInt(dl.withPromisedDate)} of ${fmtInt(dl.delivered)} had a promised date` : 'No promised dates in 30 days'} onClick={toAnalytics}>
        {has(dl.onTimePct) ? (<>
            <span className="viz-meter" role="img" aria-label={`${dl.onTimePct}% on time; goal ${ON_TIME_GOAL}%`}>
              <span className="fill" style={{ width: `${dl.onTimePct}%`, background: TONE_FILL[tone ?? 'ok'] }}/>
              <span className="mark" style={{ left: `calc(${ON_TIME_GOAL}% - 1px)` }} title={`Goal ${ON_TIME_GOAL}%`}/>
            </span>
            <span className="viz-scale"><span>0%</span><span>Goal {ON_TIME_GOAL}%</span></span>
          </>) : null}
      </MiniStat>
      <MiniStat label="Average delivery time" value={has(dl.avgDays) ? `${dl.avgDays} d` : '—'} foot="Dispatch to delivery, 30 days" onClick={toAnalytics}>
        {dist.length ? <VizBars rows={dist.map((r) => ({ ...r, short: r.label.replace(/\s*days?$/, '').replace('-', '–') }))} color="var(--theme-primary-soft)"/> : null}
      </MiniStat>
      <MiniStat label="Value at risk" value={risk.value} tone={v.orders ? 'crit' : undefined} foot={risk.foot} onClick={() => update({ tab: 'shipments', cat: 'red', page: null })}>
        {an ? (<span className="viz-chips">
            {critCarriers.length ? critCarriers.slice(0, 4).map((c) => <span key={c.carrier} className="viz-chip crit">{c.carrier} {fmtInt(c.critical)}</span>)
                : <span className="viz-chip">No critical parcels</span>}
          </span>) : null}
      </MiniStat>
      <MiniStat label="Delivered" value={fmtInt(dl.delivered ?? 0)} foot="Last 30 days, by week" onClick={toAnalytics}>
        {weeks.length ? <VizBars rows={weeks.map((w) => ({ key: w.week, label: `Week of ${shortWeek(w.week)}`, short: shortWeek(w.week), value: w.delivered }))} color="var(--theme-primary-soft)" lastColor="var(--theme-primary)"/> : null}
      </MiniStat>
    </MiniGrid>);
}

/* Where each journey step leads. Steps without an exact list (no scan yet, delivered) are not links. */
const STEP_LINK = { in_transit: { tab: 'shipments', status: 'in_transit' }, out_for_delivery: { tab: 'shipments', status: 'out_for_delivery' } };

/** Sent → in transit → out for delivery → delivered, with the sections sitting in each step. */
function JourneyStrip({ steps, update }) {
    const go = (patch) => update({ cat: null, status: null, page: null, ...patch });
    return (<Journey label="Where orders are now" steps={steps.map((s) => ({
        key: s.key, label: s.label, value: s.value, done: s.key === 'delivered',
        calm: s.key === 'delivered' ? 'Left the active list' : 'Nothing stuck',
        onClick: STEP_LINK[s.key] ? () => go(STEP_LINK[s.key]) : undefined,
        flags: s.flags.map((f) => {
            const fl = f.cat ? { tab: 'shipments', cat: f.cat } : null;
            return { ...f, onClick: fl ? () => go(fl) : undefined };
        }),
    }))}/>);
}

/* The one-click next step for each kind of problem. Shopify fixes open the order in Shopify admin; the rest open the drawer. */
const NEXT_STEP = {
    missing_tracking: { label: 'Add tracking', shopify: true },
    invalid_tracking: { label: 'Check number' },
    fedex_not_found: { label: 'Fix tracking', shopify: true },
    fedex_not_received: { label: 'Check with FedEx' },
    dhl_not_found: { label: 'Fix tracking', shopify: true },
    dhl_not_received: { label: 'Check with DHL' },
    dhl_problem: { label: 'Check with DHL' },
    fedex_problem: { label: 'Check with FedEx' },
    ups_problem: { label: 'Check with UPS' },
    usps_problem: { label: 'Check with USPS' },
    amazon_problem: { label: 'Check with Amazon' },
    carrier_problem: { label: 'Check with carrier' },
    fulfilment_cancelled: { label: 'Fulfil again', shopify: true },
    amazon_not_shipped: { label: 'Check with Amazon' },
    amazon_not_in_shopify: { label: 'Mark fulfilled', shopify: true },
    amazon_tracking_missing: { label: 'Add tracking', shopify: true },
    duplicate_tracking: { label: 'Fix tracking', shopify: true },
    customs_hold: { label: 'Send paperwork' },
    carrier_hold: { label: 'Get address' },
    carrier_pickup: { label: 'Tell customer' },
};

/** The shipping health check, listed under Updates (no box on the page): open problems by kind, worked out from the
 *  current board at every refresh, with the list of problem orders to download. Nothing when all is clear. */
function HealthNotice({ health, brand }) {
    const toast = useToast();
    const items = (health?.items ?? []).filter((x) => x.orders > 0);
    if (!items.length)
        return null;
    const tone = items.some((x) => x.tone === 'crit') ? 'crit' : items.some((x) => x.tone === 'warn') ? 'warn' : 'info';
    return (<Notice tone={tone} title={`Shipping health: ${fmtInt(health.needAction)} order${health.needAction === 1 ? '' : 's'} need action.`}>
      <ul className="small" style={{ margin: '4px 0 6px', paddingLeft: 18 }}>
        {items.map((x) => <li key={x.key}><b>{fmtInt(x.orders)}</b> · {x.label}. <span className="muted">{x.hint}</span></li>)}
      </ul>
      <Button size="sm" icon="download" onClick={() => download(`/shipping/export/health${qs({ brand })}`).catch(toast.error)}>Problem orders (CSV)</Button>
    </Notice>);
}

/** Today's hand checks, most urgent first, each with its next step. The full list lives on the Hand checks tab. `extra`
 *  is a further action for the heading (the escalation list download). */
function Triage({ query, onOpen, update, extra }) {
    const [chosenKind, setKind] = useQueryChoice('check');   // in the address, so a shared link opens the same checks
    const head = <SectionHead title="Today’s triage" note="Most urgent first. Each row has its next step; open an order for its full tracking."
      action={<span className="row-wrap">{extra}<Button size="sm" onClick={() => update({ tab: 'checks' })}>All hand checks</Button></span>}/>;
    if (query.error)
        return <>{head}<Card><ErrorState error={query.error} onRetry={query.reload}/></Card></>;
    if (!query.data)
        return <>{head}<Card><LoadingBlock rows={4}/></Card></>;
    const ex = query.data.exceptions;
    const types = ex.types.filter((t) => ex.counts[t.key]);
    const kind = offeredChoice(ex.types.map((t) => t.key), chosenKind);
    const shown = ex.rows.filter((r) => !kind || (r.types || [r.type]).includes(kind));
    return (<>
      {head}
      <div className="chips" role="group" aria-label="Filter by problem">
        <button className="chip" aria-pressed={kind === ''} onClick={() => setKind('')}>All <span className="chip-n">{ex.total}</span></button>
        {types.map((t) => <button key={t.key} className="chip" aria-pressed={kind === t.key} onClick={() => setKind(t.key)}>{t.label} <span className="chip-n">{ex.counts[t.key]}</span></button>)}
      </div>
      <Card flush className="triage">
        {!shown.length ? <Empty icon="checkCircle" title="Nothing to review">No open problems of this kind.</Empty> : (
            <Paged rows={shown} size={8} resetKey={kind}>{(page) => (<div className="triage-list">
              {page.map((r) => <TriageRow key={`${r.brand}|${r.order}`} r={r} onOpen={onOpen}/>)}
            </div>)}</Paged>)}
      </Card>
    </>);
}

function TriageRow({ r, onOpen }) {
    const issues = r.issues || [r];
    const tags = [...new Map(issues.map((i) => [i.type, i])).values()];
    const step = NEXT_STEP[r.type] ?? { label: 'Review' };
    const days = r.days ?? null;
    const tone = r.severity === 'high' ? 'crit' : 'warn';
    return (<div className="triage-row">
      <span className={`triage-age tone-${tone}`} title={days === null ? 'No day count' : `${days} days since the last update`}>{days === null ? '—' : `${days}d`}</span>
      <div className="triage-order">
        <button type="button" className="triage-num" onClick={() => onOpen(r.order, r.brand)} title="Open this order">{r.order}</button>
        <span className="triage-meta">{r.carrier}{r.brand ? ` · ${r.brand === 'ridhi' ? 'Ridhi' : r.brand === 'cpc' ? 'CPC' : r.brand}` : ''}</span>
      </div>
      <div className="triage-why">
        <span className="triage-detail">{issues[0].detail}</span>
        {issues.length > 1 ? <span className="triage-more">{issues.slice(1).map((i) => i.detail).join(' ')}</span> : null}
      </div>
      <div className="triage-tags">{tags.slice(0, 2).map((i) => <Pill key={i.type} tone={i.severity === 'high' ? 'crit' : 'warn'}>{i.label}</Pill>)}
        {r.archived ? <Pill tone="neutral" title="Archived in Shopify: it is no longer in Shopify's open orders, so follow it here">Archived in Shopify</Pill> : null}
        {r.waitingAmazon ? <Pill tone="info" title="Sent with Amazon shipping (AFTN number). No carrier page tracks it: the real tracking appears once Amazon's record for the order arrives (14 days at most, then it is a hand check)">Waiting for Amazon tracking</Pill> : null}
        {r.partial ? <Pill tone="warn" title="Another parcel of this order was delivered; this one is still on its way, so the order is not counted as delivered yet">Partly delivered ({r.partial.delivered} of {r.partial.of} parcels)</Pill> : null}</div>
      <div className="triage-acts">
        {step.shopify && r.shopifyUrl ? (<>
            <Button size="sm" variant="ghost" onClick={() => onOpen(r.order, r.brand)}>Open</Button>
            <a className="btn sm dark" href={r.shopifyUrl} target="_blank" rel="noreferrer" title="Opens the order in Shopify admin">{step.label} <Icon name="external" size="sm"/></a>
          </>) : <button type="button" className="btn sm dark" onClick={() => onOpen(r.order, r.brand)}>{step.label}</button>}
      </div>
    </div>);
}

const STORE_NAME = { RBP: 'Ridhi', CPC: 'CPC' };

function SyncCard({ source, onChanged }) {
    const f = source.freshness ?? {};
    const canChange = useChangeable('shipping');   // the text mentions the refresh button only to people who have it
    // new database: the database team fills every source; Flowmerce only reads (owner's decision, 30 Nov 2026)
    const byTeam = Boolean(source.amazonMcf?.sync?.byDatabaseTeam || source.fedex?.byDatabaseTeam);
    return (<Card title="Data source" sub={byTeam ? 'Filled by the database team; Flowmerce only reads it' : 'Shopify, read by Flowmerce and merged in Supabase'}>
      <div className="small">{byTeam ? 'Last Shopify update' : 'Last merge'}: {f.lastChecked ? `${timeAgo(f.lastChecked)} (${fmtDateTime(f.lastChecked)})` : 'not recorded'}.{byTeam ? ' The shared Shopify sync keeps it current.' : ` Refreshes every 15 minutes${canChange ? '; Refresh now does it at once' : ''}.`}</div>
      {f.stores?.length ? (<ul className="small" style={{ margin: '8px 0 0', paddingLeft: 18 }}>
          {f.stores.map((s) => (<li key={s.store}>{STORE_NAME[s.store] ?? s.store}: {s.status === 'failed' ? <span style={{ color: 'var(--crit)' }}>last read failed{s.error ? ` (${s.error})` : ''}</span> : s.lastOkAt ? `read ${timeAgo(s.lastOkAt)}` : 'not read yet'}</li>))}
        </ul>) : null}
      <AmazonSource a={source.amazonMcf} onChanged={onChanged}/>
      <FedExSource f={source.fedex} onChanged={onChanged}/>
      <DhlSource d={source.dhl} onChanged={onChanged}/>
      <div className="muted xs mt-8">{byTeam
            ? 'Delivery dates come from Shopify, the carriers or Amazon, as the database team loads them, or from a tick on the parcel.'
            : "Delivery dates come from Shopify's copy of the carrier tracking, from FedEx and DHL themselves for their parcels, or from Amazon for MCF parcels."}</div>
    </Card>);
}

function AmazonSource({ a, onChanged }) {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const canChange = useChangeable('shipping');
    const s = a?.sync ?? {};
    const syncNow = async () => {
        setBusy(true);
        try {
            const r = await api.post('/shipping/amazon-mcf/sync');
            if (r.state === 'ok') {
                toast.ok(`Copied ${fmtInt(r.rows)} rows from the MCF sheet into Supabase.`);
                onChanged?.();
            }
            else
                toast.error(r.error || 'The MCF sheet could not be copied.');
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(false);
        }
    };
    const from = a?.source === 'sheet' ? 'MCF tracking sheet' : a?.source === 'amazon_api' ? 'Amazon API data' : 'sheet and Amazon API data';
    const summary = a?.loaded
        ? <>Amazon MCF ({from}, in Supabase): {fmtInt(a.orders)} orders, {fmtInt(a.delivered)} packages delivered{a.lastLoaded ? `, Amazon last checked ${timeAgo(a.lastLoaded)}` : ''}.</>
        : <>Amazon MCF: <span style={{ color: 'var(--warn)' }}>no data in Supabase yet.</span> Amazon parcels show Shopify's information only.</>;
    if (s.byDatabaseTeam) // new database: the database team fills Amazon MCF data; Flowmerce copies nothing
        return (<div className="small mt-8">{summary}
        <div className="mt-4">Filled by the database team. Flowmerce does not copy the MCF sheet.</div>
      </div>);
    return (<div className="small mt-8">
      {summary}
      <div className="mt-4">Sheet copy: {s.schedule ?? 'daily'}{s.lastOkAt ? `; last copied ${timeAgo(s.lastOkAt)} (${fmtDateTime(s.lastOkAt)})` : '; not copied yet'}{s.nextAt ? `; next ${fmtDateTime(s.nextAt)}` : ''}.</div>
      {a?.problem ? (<div className="mt-4" style={{ color: 'var(--crit)' }}>Last copy failed: {a.problem}
          {a.serviceAccount ? <> Share the sheet (Viewer) with <code className="xs">{a.serviceAccount}</code>.</> : null}</div>) : null}
      {canChange ? <div className="mt-8"><Button size="sm" icon="refresh" loading={busy} onClick={syncNow} title="Copy the MCF tracking sheet into Supabase now">Sync MCF sheet now</Button></div> : null}
    </div>);
}

/** FedEx's own tracking: set up or not, the last check, how the open FedEx parcels stand with FedEx, Check now. */
function FedExSource({ f, onChanged }) {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const canChange = useChangeable('shipping');
    if (!f)
        return null;
    const checkNow = async () => {
        setBusy(true);
        try {
            const r = await api.post('/shipping/fedex/check');
            if (r.state === 'ok') {
                toast.ok(`Asked FedEx about ${fmtInt(r.asked)} parcels: ${fmtInt(r.received)} received by FedEx, ${fmtInt(r.labelOnly)} label only, ${fmtInt(r.notFound)} unknown to FedEx.`);
                onChanged?.();
            }
            else
                toast.error(r.error || 'FedEx could not be checked.');
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(false);
        }
    };
    if (f.byDatabaseTeam) // new database: the database team fills carrier tracking; Flowmerce asks FedEx nothing
        return (<div className="small mt-8">Carrier tracking (FedEx included) is filled by the database team. Flowmerce does not ask FedEx.</div>);
    if (!f.configured)
        return (<div className="small mt-8">FedEx tracking: <span style={{ color: 'var(--warn)' }}>not set up.</span> FedEx parcels show Shopify's information only. Add FEDEX_API_KEY and FEDEX_SECRET_KEY to the server's .env.</div>);
    return (<div className="small mt-8">
      {f.loaded
            ? <>FedEx tracking (FedEx Track API{f.sandbox ? ', test data' : ''}): {fmtInt(f.checked)} of {fmtInt(f.open)} open FedEx parcels checked. {fmtInt(f.received)} received by FedEx, {fmtInt(f.labelOnly)} label only, {fmtInt(f.notFound)} unknown to FedEx.</>
            : <>FedEx tracking: <span style={{ color: 'var(--warn)' }}>no FedEx answers in Supabase yet</span> (run 118_fedex_tracking.sql{canChange ? ', then Check FedEx now' : ''}).</>}
      <div className="mt-4">Checked every {f.everyMinutes ? `${f.everyMinutes} minutes` : '(off)'}{f.lastOkAt ? `; last checked ${timeAgo(f.lastOkAt)} (${fmtDateTime(f.lastOkAt)})` : '; not checked yet'}{f.nextAt ? `; next ${fmtDateTime(f.nextAt)}` : ''}.</div>
      {f.problem ? <div className="mt-4" style={{ color: 'var(--crit)' }}>Last FedEx check failed: {f.problem}</div> : null}
      {canChange ? <div className="mt-8"><Button size="sm" icon="refresh" loading={busy} onClick={checkNow} title="Ask FedEx now about every open FedEx parcel">Check FedEx now</Button></div> : null}
    </div>);
}

/** DHL's own tracking (Flowmerce fills it, owner 4 Dec 2026): the last check, how the open DHL parcels stand with DHL,
 * Check now. DHL's free key allows 250 calls a day, so the server caps how many numbers it asks. */
function DhlSource({ d, onChanged }) {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const canChange = useChangeable('shipping');
    if (!d)
        return null;
    const checkNow = async () => {
        setBusy(true);
        try {
            const r = await api.post('/shipping/dhl/check');
            if (r.state === 'ok') {
                toast.ok(`Asked DHL about ${fmtInt(r.asked)} parcels: ${fmtInt(r.received)} received by DHL, ${fmtInt(r.labelOnly)} label only, ${fmtInt(r.notFound)} unknown to DHL.${r.error ? ` ${r.error}` : ''}`);
                onChanged?.();
            }
            else
                toast.error(r.error || 'DHL could not be checked.');
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(false);
        }
    };
    if (!d.configured)
        return (<div className="small mt-8">DHL tracking: <span style={{ color: 'var(--warn)' }}>not set up.</span> Add DHL_API_KEY to the server's .env.</div>);
    if (d.off)
        return (<div className="small mt-8">DHL tracking: <span style={{ color: 'var(--warn)' }}>off.</span> {d.offReason}</div>);
    return (<div className="small mt-8">
      {d.loaded
            ? <>DHL tracking (DHL Shipment Tracking API): {fmtInt(d.checked)} of {fmtInt(d.open)} open DHL parcels checked. {fmtInt(d.received)} received by DHL, {fmtInt(d.labelOnly)} label only, {fmtInt(d.notFound)} unknown to DHL.</>
            : <>DHL tracking: <span style={{ color: 'var(--warn)' }}>no DHL answers in Supabase yet</span> (run dhl_tracking.sql{canChange ? ', then Check DHL now' : ''}).</>}
      <div className="mt-4">Checked every {d.everyMinutes ? `${d.everyMinutes} minutes` : '(off)'}, at most {fmtInt(d.dailyCalls)} numbers a day{d.lastOkAt ? `; last checked ${timeAgo(d.lastOkAt)} (${fmtDateTime(d.lastOkAt)})` : '; not checked yet'}{d.nextAt ? `; next ${fmtDateTime(d.nextAt)}` : ''}.</div>
      {d.problem ? <div className="mt-4" style={{ color: 'var(--crit)' }}>Last DHL check failed: {d.problem}</div> : null}
      {canChange ? <div className="mt-8"><Button size="sm" icon="refresh" loading={busy} onClick={checkNow} title="Ask DHL now about the open DHL parcels (uses DHL's daily allowance)">Check DHL now</Button></div> : null}
    </div>);
}

/* ------------------------------------------------------------------ Shipments */
const PAGE = PAGE_SIZE;

/** The quick filters. Gift items is one of them, but opens a list of its own: gifts never mix with customers' orders. */
function StatusChips({ cat, update }) {
    const { me } = useApp();
    return (<div className="chips" role="group" aria-label="Quick filters">
      {chipsShown(me).map((c) => <button key={c.key || 'all'} className="chip" aria-pressed={cat === c.key} onClick={() => update({ cat: c.key || null, page: null })}>{c.label}</button>)}
      {cat && !CHIPS.some((c) => c.key === cat) ? <button className="chip" aria-pressed onClick={() => update({ cat: null, page: null })}>{CAT[cat]?.label ?? cat} ✕</button> : null}
    </div>);
}

function ShipmentsTab(props) {
    const { me } = useApp();
    const { sp, brand, update } = props;
    if (sp.get('cat') !== 'gifts') return <OrderShipments {...props}/>;
    return (<div className="col" style={{ gap: 16 }}>
      <StatusChips cat="gifts" update={update}/>
      {giftItemsOn(me) ? <GiftItems brand={brand} sp={sp} update={update}/> : <GiftItemsOff/>}
    </div>);
}

function OrderShipments({ brand, sp, update, onOpen }) {
    const cat = sp.get('cat') ?? '';
    const carrier = sp.get('carrier') ?? '';
    const channel = sp.get('channel') ?? '';
    const status = sp.get('status') ?? '';
    const sort = sp.get('sort') ?? 'priority';
    const days = sp.get('days') ?? '';
    const page = Number(sp.get('page') ?? '0');
    const [text, setText] = useState(sp.get('q') ?? '');
    const [filtersOpen, setFiltersOpen] = useState(false);
    const setCount = activeFilterCount({ carrier, channel, status, days });
    const toast = useToast();
    const { me } = useApp();
    useEffect(() => {
        const t = setTimeout(() => update({ q: text || null, page: null }), 250);
        return () => clearTimeout(t);
    }, [text]); // eslint-disable-line react-hooks/exhaustive-deps
    const filters = { brand, cat, carrier, channel, status, sort, days, q: sp.get('q') };
    const q = useApi(`/shipping/shipments${qs({ ...filters, page, size: PAGE })}`);
    return (<SourceGate query={q}>
      {(d) => (<>
          <StatusChips cat={cat} update={update}/>
          <div className="toolbar ship-toolbar" style={{ marginBottom: 0 }}>
            <div className="input-icon" style={{ width: 240, maxWidth: '100%' }}><Icon name="search"/>
              <input className="input sm" placeholder="Order or tracking number" value={text} onChange={(e) => setText(e.target.value)} aria-label="Search orders and tracking numbers"/></div>
            {/* Phone only (globals.css): the drop-downs and Export fold behind this button, which counts the filters set. */}
            <Button size="sm" icon="filter" className="ship-filters-btn" aria-expanded={filtersOpen} aria-controls="ship-more"
              onClick={() => setFiltersOpen((o) => !o)}>{setCount ? `Filters (${setCount})` : 'Filters'}</Button>
            <div id="ship-more" className={`ship-more${filtersOpen ? ' open' : ''}`}>
            <select className="select sm" style={{ width: 'auto' }} value={carrier} onChange={(e) => update({ carrier: e.target.value || null, page: null })} aria-label="Carrier">
              <option value="">All carriers</option>{d.facets.carriers.map((c) => <option key={c}>{c}</option>)}</select>
            <select className="select sm" style={{ width: 'auto' }} value={channel} onChange={(e) => update({ channel: e.target.value || null, page: null })} aria-label="Sales channel">
              <option value="">All sales channels</option><option value="tiktok">TikTok Shop ({fmtInt(d.facets.tiktok ?? 0)})</option></select>
            <select className="select sm" style={{ width: 'auto' }} value={status} onChange={(e) => update({ status: e.target.value || null, page: null })} aria-label="Tracking status">
              <option value="">All tracking statuses</option>{d.facets.statuses.map((c) => <option key={c} value={c}>{c.replace(/_/g, ' ')}</option>)}</select>
            <select className="select sm" style={{ width: 'auto' }} value={days} onChange={(e) => update({ days: e.target.value || null, page: null })} aria-label="Order date">
              {AGE_FILTERS.map((a) => <option key={a.key} value={a.key}>{a.label}</option>)}</select>
            <select className="select sm" style={{ width: 'auto' }} value={sort} onChange={(e) => update({ sort: e.target.value === 'priority' ? null : e.target.value, page: null })} aria-label="Sort">
              {SORTS.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}</select>
            <span style={{ marginLeft: 'auto' }}/>
            <Button size="sm" icon="download" onClick={() => download(`/shipping/export/shipments${qs(filters)}`).catch(toast.error)}>Export CSV</Button>
            </div>
          </div>
          <Card flush foot={(<div className="pager" style={{ display: 'contents' }}>
              <span className="muted small">{d.total === 0 ? 'No matches' : `${page * PAGE + 1}–${Math.min((page + 1) * PAGE, d.total)} of ${fmtInt(d.total)}`}</span><span className="spacer"/>
              <Button size="sm" icon="chevronLeft" disabled={d.page === 0} onClick={() => update({ page: String(d.page - 1) })}>Previous</Button>
              <span className="small muted">Page {d.page + 1} of {d.pages}</span>
              <Button size="sm" disabled={d.page >= d.pages - 1} onClick={() => update({ page: String(d.page + 1) })}>Next <Icon name="chevronRight" size="sm"/></Button>
            </div>)}>
            <ShipmentsTable rows={d.rows} onOpen={onOpen} delivered={cat === 'delivered'}
              empty={text && giftItemsOn(me) ? <>No customer order matches. <button type="button" className="link-btn" onClick={() => update({ cat: 'gifts', page: null })}>Look in Gift items</button></> : undefined}/>
          </Card>
          {cat === 'delivered' ? <div className="muted xs">Parcels delivered in the last {d.deliveredDays} days (India calendar days, today included), newest first. They are shown only here and in the order search, never in the active lists or figures.</div> : <div className="muted xs">Only dispatched parcels are listed. Delivered orders (by any source), orders not sent yet, and cancelled or refunded orders are not shown. Days count from the last carrier scan (from dispatch while there is none). Every order is in one section only.</div>}
        </>)}
    </SourceGate>);
}

/* ------------------------------------------------------------------ Analytics */
/* Colours for the age bands and stages (the dashboard theme): green on track, amber, orange, salmon critical. */
const AGE_FILL = { on_track: 'var(--theme-good)', yellow: 'var(--theme-usual)', orange: 'var(--theme-usual-strong)', red: 'var(--theme-low)',
    tracking_missing: 'var(--crit)', invalid: 'var(--theme-primary-soft)', checks: 'var(--info)' };
const STAGE_FILL = ['var(--theme-primary)', 'var(--theme-primary-soft)', 'var(--theme-usual)', 'var(--theme-good)', 'var(--theme-low)', 'var(--line)'];
const onTimeTone = (v) => (v === null || v === undefined ? undefined : v >= ON_TIME_GOAL ? 'ok' : v >= 75 ? 'warn' : 'crit');

/** A thin bar for a share (0-100), coloured by tone, with an optional goal mark. */
function Meter({ pct, tone = 'ok', goal }) {
    return (<span className="ship-meter" role="img" aria-label={`${pct}%`}>
      <i style={{ width: `${Math.max(0, Math.min(100, pct ?? 0))}%`, background: TONE_FILL[tone] ?? 'var(--theme-primary)' }}/>
      {goal ? <b style={{ left: `${goal}%` }} title={`Goal ${goal}%`}/> : null}
    </span>);
}

/** One bar split into segments [{ key, label, value, color, onClick }], with a legend showing each share. */
function SegBar({ rows, format = fmtInt }) {
    const total = rows.reduce((n, r) => n + (r.value || 0), 0);
    if (!total) return <div className="muted small">Nothing to show.</div>;
    return (<div className="segbar-wrap">
      <div className="segbar" role="img" aria-label={rows.map((r) => `${r.label}: ${format(r.value)}`).join(', ')}>
        {rows.filter((r) => r.value).map((r) => (<button key={r.key} type="button" style={{ flexGrow: r.value, background: r.color }} title={`${r.label}: ${format(r.value)}`}
          onClick={r.onClick} disabled={!r.onClick}/>))}
      </div>
      <div className="segbar-legend">{rows.map((r) => (<button key={r.key} type="button" className="segbar-key" onClick={r.onClick} disabled={!r.onClick}>
        <i style={{ background: r.color }}/>{r.label} <b>{format(r.value)}</b> <span className="faint">{Math.round(((r.value || 0) / total) * 100)}%</span></button>))}</div>
    </div>);
}

/**
 * Analytics, compact and visual (owner, 2 Dec 2026): one band of figures, what to do today, delivery performance
 * (spread of delivery days, on-time by week, by state), the active parcels by age, stage and dispatch day, and one
 * carrier table that joins the scorecard, the aging heat map and on-time delivery. One request (GET /api/shipping/analytics).
 */
function AnalyticsTab({ brand, update }) {
    const [period, setPeriod] = useQueryChoice('period', { allowed: ['30', '90'], fallback: '30' });
    const q = useApi(`/shipping/analytics${qs({ brand, period })}`);
    return (<SourceGate query={q}>
      {(d) => {
            const k = d.kpis;
            const go = (patch) => update({ tab: 'shipments', page: null, ...patch });
            const v = k.valueAtRisk;
            return (<div className="col ship-page" style={{ gap: 12 }}>
          {/* Shared layout grid (owner, 9 Dec 2026): the two answers are the large boxes, the four supporting figures the small ones. */}
          <div className="layout-grid ship-grid">
            <BandCell large label="Active shipments" value={fmtInt(k.active)} onClick={() => go({ cat: null })}><Meter pct={k.onTrackPct} tone="ok"/><small>{k.onTrackPct}% on track</small></BandCell>
            <BandCell large label="Critical (9+ days)" value={fmtInt(k.critical)} tone="crit" onClick={() => go({ cat: 'red' })}><Meter pct={k.criticalPct} tone="crit"/><small>{k.criticalPct}% of active</small></BandCell>
            <BandCell label="Days since last scan" value={k.avgDays === null ? '—' : `${k.avgDays} d`}><small>average, active parcels</small></BandCell>
            <BandCell label="Hand checks" value={fmtInt(k.handChecks)} tone={k.handChecks ? 'warn' : undefined} onClick={() => update({ tab: 'checks' })}><small>need a person</small></BandCell>
            <BandCell label="Value at risk" value={!v.available || v.total === null ? '—' : fmtMoney(v.total, v.currency)} tone={v.total ? 'crit' : undefined}><small>{v.available ? 'critical orders, once each' : v.reason}</small></BandCell>
            <BandCell label="Carriers in use" value={fmtInt(k.carriersInUse)}><small>with active parcels</small></BandCell>
          </div>
          {d.insights.length ? (<div className="card ship-todo"><b className="small">What to do today</b>
            <ul>{d.insights.map((t) => <li key={t} className="small">{t}</li>)}</ul></div>) : null}
          <DeliveryPerformance dp={d.delivery} period={period} setPeriod={setPeriod}/>
          <Card title="Active parcels" sub="Click a part of a bar to open those shipments.">
            <div className="ship-split">
              <div><div className="ship-cap">By days since the last scan</div>
                <SegBar rows={d.aging.map((a) => ({ key: a.key, label: a.label, value: a.value, color: AGE_FILL[a.key] ?? 'var(--line)', onClick: () => go({ cat: a.key }) }))}/>
                <div className="ship-cap mt-12">Where they are</div>
                <SegBar rows={d.stage.map((x, i) => ({ key: x.label, label: x.label, value: x.value, color: STAGE_FILL[i % STAGE_FILL.length] }))}/></div>
              <div><div className="ship-cap">Dispatched on (India time) · critical in salmon</div>
                <DispatchDays rows={d.dispatchDay}/></div>
              <div><div className="ship-cap">Still active, by week created</div>
                <LineChart ariaLabel="Active shipments by week created" height={130} yFormat={fmtInt}
                  series={[{ key: 'active', label: 'Active', color: 'var(--theme-primary)', points: d.weeks.map((w) => ({ x: w.week, y: w.value })) }]}/></div>
            </div>
          </Card>
          <CarrierTable rep={d.carriersReport} delivery={d.delivery.byCarrier} go={go}/>
        </div>);
        }}
    </SourceGate>);
}

function BandCell({ label, value, tone, onClick, large = false, children }) {
    const props = onClick ? { role: 'button', tabIndex: 0, onClick, onKeyDown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onClick(); } } } : {};
    return (<div className={`card ship-box ${large ? 'is-large span-6' : 'span-3'}${onClick ? ' click' : ''}`} {...props}>
      <span className="ship-cell-label">{label}</span>
      <span className="ship-cell-value" style={tone ? { color: `var(--${tone})` } : undefined}>{value}</span>
      <span className="ship-cell-foot">{children}</span>
    </div>);
}

/** Parcels dispatched on each weekday: one stacked column each, critical on top. */
function DispatchDays({ rows }) {
    const max = Math.max(1, ...rows.map((r) => r.critical + r.other));
    if (!rows.length) return <div className="muted small">No dispatch dates.</div>;
    return (<div className="ship-cols" role="img" aria-label={rows.map((r) => `${r.day}: ${r.critical + r.other}, ${r.critical} critical`).join('; ')}>
      {rows.map((r) => (<div key={r.day} title={`${r.day}: ${fmtInt(r.critical + r.other)} active, ${fmtInt(r.critical)} critical`}>
        <span className="ship-col"><i style={{ height: `${(r.other / max) * 100}%`, background: 'var(--theme-primary-soft)' }}/><i style={{ height: `${(r.critical / max) * 100}%`, background: 'var(--theme-low)' }}/></span>
        <b>{fmtInt(r.critical + r.other)}</b><small>{r.day.slice(0, 3)}</small>
      </div>))}
    </div>);
}

/** The carrier scorecard and the aging heat map in one table, with each carrier's on-time delivery. */
function CarrierTable({ rep, delivery, go }) {
    const heat = new Map(rep.heatmap.map((h) => [h.carrier, h.cats]));
    const onTime = new Map((delivery ?? []).map((r) => [r.carrier, r]));
    const top = Math.max(1, ...rep.heatmap.flatMap((h) => Object.values(h.cats)));
    if (!rep.scorecard.length) return <Card title="Carriers"><Empty icon="truck" title="No active shipments">Nothing to score yet.</Empty></Card>;
    return (<Card title="Carriers" sub="Active parcels in each list (darker = more; click a number to open them), on-time delivery in the period, and health." flush>
      <div className="table-wrap"><table className="t compact ship-table">
        <thead><tr><th>Carrier</th><th className="r">Active</th>{rep.categories.map((c) => <th key={c.key} className="c hide-sm">{c.label}</th>)}<th>On time</th><th className="r hide-sm">Avg days</th><th>Health</th></tr></thead>
        <tbody>{rep.scorecard.map((c) => {
            const cats = heat.get(c.carrier) ?? {};
            const dl = onTime.get(c.carrier);
            return (<tr key={c.carrier}>
              <td className="carrier"><b>{c.carrier}</b></td>
              <td className="r">{fmtInt(c.active)}</td>
              {rep.categories.map((cat) => {
                  const n = cats[cat.key] ?? 0;
                  return (<td key={cat.key} className="c hide-sm" style={n ? { background: `color-mix(in srgb, ${AGE_FILL[cat.key] ?? 'var(--theme-primary-soft)'} ${Math.round(25 + (n / top) * 75)}%, transparent)` } : undefined}>
                    {n ? <button type="button" className="ship-heat" onClick={() => go({ carrier: c.carrier === 'Unknown' ? null : c.carrier, cat: cat.key })}>{fmtInt(n)}</button> : <span className="faint">·</span>}</td>);
              })}
              <td>{dl?.onTimePct === null || dl?.onTimePct === undefined ? <span className="faint xs">—</span> : <span className="ship-inline"><Meter pct={dl.onTimePct} tone={onTimeTone(dl.onTimePct)}/>{dl.onTimePct}%</span>}</td>
              <td className="r hide-sm">{c.avgDays === null ? '—' : `${c.avgDays} d`}</td>
              <td><Pill tone={c.health === 'bad' ? 'crit' : c.health === 'warn' ? 'warn' : 'ok'}>{c.healthLabel}</Pill></td>
            </tr>);
        })}</tbody>
      </table></div>
    </Card>);
}

function DeliveryPerformance({ dp, period, setPeriod }) {
    const tone = onTimeTone(dp.onTimePct);
    const dist = dp.distribution ?? [];
    const peak = Math.max(1, ...dist.map((r) => r.value));
    return (<>
      <Card title="Delivery performance" sub="Parcels delivered in the period, dispatch to delivery. On time = delivered by the end of the promised day."
        actions={<div className="seg" role="group" aria-label="Period">{['30', '90'].map((p) => <button key={p} aria-pressed={period === p} onClick={() => setPeriod(p)}>Last {p} days</button>)}</div>}>
        <div className="ship-split">
          <div className="ship-stack">
            <div><span className="ship-cell-label">Delivered</span><span className="ship-cell-value">{fmtInt(dp.delivered)}</span></div>
            <div><span className="ship-cell-label">On time</span><span className="ship-cell-value" style={tone ? { color: `var(--${tone})` } : undefined}>{dp.onTimePct === null ? '—' : `${dp.onTimePct}%`}</span>
              {dp.onTimePct !== null ? <Meter pct={dp.onTimePct} tone={tone} goal={ON_TIME_GOAL}/> : null}
              <small className="faint">{fmtInt(dp.withPromisedDate)} of {fmtInt(dp.delivered)} had a promised date · goal {ON_TIME_GOAL}%</small></div>
            <div><span className="ship-cell-label">Average delivery time</span><span className="ship-cell-value">{dp.avgDays === null ? '—' : `${dp.avgDays} d`}</span></div>
          </div>
          <div><div className="ship-cap">Days from dispatch to delivery</div>
            {dist.length ? (<div className="ship-cols tall">{dist.map((r) => (<div key={r.key ?? r.label} title={`${r.label}: ${fmtInt(r.value)}`}>
              <span className="ship-col"><i style={{ height: `${(r.value / peak) * 100}%`, background: 'var(--theme-primary)' }}/></span>
              <b>{fmtInt(r.value)}</b><small>{r.label.replace(/\s*days?$/, '')}</small></div>))}</div>) : <div className="muted small">No deliveries in this period.</div>}</div>
          <div><div className="ship-cap">On time by week</div>
            <LineChart ariaLabel="On-time delivery percentage by week" height={150} yFormat={(x) => `${Math.round(x)}%`}
              series={[{ key: 'ontime', label: 'On time %', color: 'var(--theme-primary)', points: dp.trend.map((w) => ({ x: w.week, y: w.onTimePct })) }]}/></div>
        </div>
      </Card>
      <Card title="Delivery by destination state" sub="States by parcels delivered." flush>
        {dp.byRegion.length ? (<Paged rows={dp.byRegion} size={10}>{(page) => (<div className="table-wrap"><table className="t compact ship-table">
          <thead><tr><th>State</th><th className="r">Delivered</th><th>On time</th><th className="r">Avg days</th></tr></thead>
          <tbody>{page.map((r) => (<tr key={r.region}><td><b>{r.region}</b></td><td className="r">{fmtInt(r.delivered)}</td>
            <td>{r.onTimePct === null ? <span className="faint xs">No promised date</span> : <span className="ship-inline"><Meter pct={r.onTimePct} tone={onTimeTone(r.onTimePct)}/>{r.onTimePct}%</span>}</td>
            <td className="r">{r.avgDays} d</td></tr>))}</tbody>
        </table></div>)}</Paged>) : <Empty icon="truck" title="No deliveries">Nothing was delivered in this period.</Empty>}
      </Card>
    </>);
}

/* ------------------------------------------------------------------ Reshipped */
function ReshippedCard({ rs, onOpen }) {
    if (!rs)
        return null;
    return (<Card title="Reshipped: old parcel still open" sub={`${rs.rule} ${fmtInt(rs.total)} found.`} flush>
      {!rs.rows.length ? <Empty icon="checkCircle" title="No reshipped parcels found">No old parcel is waiting to be closed.</Empty> : (<Paged rows={rs.rows}>{(page) => (<div className="table-wrap"><table className="t compact">
          <thead><tr><th>Order</th><th>Old parcel</th><th>How we know</th><th>Sent again as</th><th className="hide-sm">Next step</th></tr></thead>
          <tbody>{page.map((r) => (<tr key={r.key}>
              <td className="nowrap"><Button size="xs" variant="ghost" onClick={() => onOpen(r.order, r.brand)} title="Open this order">{r.order}</Button><ShopifyOrderLink url={r.shopifyUrl}/></td>
              <td className="small">{r.carrier}{r.tracking ? <span className="mono faint"> {r.tracking}</span> : null}<div className="faint xs">{r.oldStatus.replace(/_/g, ' ') || '—'}{r.days !== null ? ` · ${dayText(r.days)} since update` : ''}</div></td>
              <td className="small"><Pill tone="info">{r.howLabel}</Pill><div className="faint xs">{r.detail}</div></td>
              <td className="small">{r.newOrder && r.newOrder !== r.order ? <Button size="xs" variant="ghost" onClick={() => onOpen(r.newOrder, r.brand)}>{r.newOrder}</Button> : null}{r.newCarrier ? <div className="faint xs">{r.newCarrier}{r.newTracking ? ` ${r.newTracking}` : ''}{r.newStatus ? ` · ${CAT[r.newStatus]?.label ?? r.newStatus}` : ''}</div> : <div className="faint xs">not dispatched yet</div>}</td>
              <td className="small hide-sm">{r.action}</td>
            </tr>))}</tbody>
        </table></div>)}</Paged>)}
    </Card>);
}

/* ------------------------------------------------------------------ Checks */
function ChecksTab({ brand, onOpen }) {
    const q = useApi(`/shipping/checks${qs({ brand })}`);
    const [chosenKind, setKind] = useQueryChoice('check');
    const canChange = useChangeable('shipping');   // the sheet check is sent as a change, so "view" cannot use it
    return (<SourceGate query={q}>
      {(d) => {
            const ex = d.exceptions;
            const kind = offeredChoice(ex.types.map((t) => t.key), chosenKind);
            const shown = ex.rows.filter((r) => !kind || (r.types || [r.type]).includes(kind));
            return (<>
          <Card title="Hand checks" sub={`${fmtInt(ex.total)} orders: tracking missing, invalid tracking, a carrier problem or delay, an Amazon request not shipped, or a fix needed in Shopify. Each order is listed once. Carrier, Amazon and Shopify problems at 9+ days are also in the Critical list. Click an order to see its tracking.`}
            actions={<select className="select sm" style={{ width: 'auto' }} value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Type of check">
              <option value="">All types ({ex.total})</option>{ex.types.map((t) => <option key={t.key} value={t.key}>{t.label} ({ex.counts[t.key]})</option>)}</select>} flush>
            {!shown.length ? <Empty icon="checkCircle" title="Nothing to check">No orders of this type.</Empty> : (<Paged rows={shown} resetKey={kind}>{(page) => (<div className="table-wrap"><table className="t compact check-list">
                <thead><tr><th>Order</th><th>Type</th><th className="hide-sm">Carrier</th><th>What is wrong</th></tr></thead>
                <tbody>{page.map((r) => {
                    const issues = r.issues || [r];
                    return (<tr key={`${r.brand}|${r.order}`}>
                    <td className="nowrap"><Button size="xs" variant="ghost" onClick={() => onOpen(r.order, r.brand)} title="Open this order">{r.order}</Button><ShopifyOrderLink url={r.shopifyUrl}/></td>
                    <td><div className="row" style={{ gap: 4, flexWrap: 'wrap' }}>{[...new Map(issues.map((i) => [i.type, i])).values()].map((i) => (
                        <Pill key={i.type} tone={i.severity === 'high' ? 'crit' : 'warn'}>{i.label}</Pill>))}</div></td>
                    <td className="hide-sm small">{r.carrier}</td>
                    <td className="small">{issues.length === 1 ? issues[0].detail : issues.map((i) => <div key={`${i.type}|${i.key}`}>{i.detail}</div>)}</td></tr>);
                })}</tbody>
              </table></div>)}</Paged>)}
          </Card>
          <ReshippedCard rs={d.reshipped} onOpen={onOpen}/>
          {canChange ? <ImportPreview brand={brand}/> : null}
        </>);
        }}
    </SourceGate>);
}
