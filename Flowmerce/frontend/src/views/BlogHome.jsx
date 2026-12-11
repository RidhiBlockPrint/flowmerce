'use client';
/**
 * SEO & Blog overview: the blogs Flowmerce plans, writes and schedules by itself (services/auto_blog.py), on a calendar,
 * with how far each one is and projected figures beside it. Built to be read in 5-10 minutes: what goes out next, what
 * waits for a reviewer, whether quality holds, and what it is expected to bring. Every figure comes from
 * GET /api/blog/overview; projections say what they are based on, and show "—" when there is not enough history.
 */
import Link from 'next/link';
import { useRef, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useApp, useBrandParam } from '../lib/app';
import { fmtDate, fmtInt } from '../lib/format';
import { Button, Card, ErrorState, LoadingBlock, PageHead, Pill } from '../components/ui';
import { Icon } from '../components/Icon';
import { SectionHead } from '../components/dash';
import { CountUp, ProgressRing } from '../components/motion';
import { useToast } from '../components/overlays';
import { ImagePromptBackfill } from '../components/ImagePrompt';
import { AutoBlogSwitch } from '../components/claude';
import { MonthNav, PlanAgainButton, ScheduleDialog, WEEKDAYS, addDays, addMonths, monthDays, monthTitle, useWheelMonths } from '../components/calendar';
import { Notice } from '../components/notices';
import { money } from '../lib/cro';
import { Chip, Columns, ListCard, ListRow } from '../components/home';

/** How each slot state reads and is coloured. */
export const SLOT = {
    ready: { label: 'Ready', long: 'Written and approved, in Flowmerce; waiting for a reviewer to authorize it', tone: 'ok', color: 'var(--theme-good)' },
    writing: { label: 'Writing', long: 'Claude is writing it', tone: 'info', color: 'var(--theme-primary)' },
    planned: { label: 'Planned', long: 'Topic chosen 5 days before', tone: 'neutral', color: 'var(--theme-neutral)' },
    failed: { label: 'Stopped', long: 'The automatic run stopped', tone: 'crit', color: 'var(--theme-low-strong)' },
    missed: { label: 'Missed', long: 'Not written in time', tone: 'warn', color: 'var(--theme-usual-strong)' },
    skipped: { label: 'Skipped', long: 'Skipped by a person', tone: 'neutral', color: 'var(--line-2)' },
};
/** A meter's fill in the dashboard theme for a score's tone (the figure itself keeps the tone's ink). */
const METER = { ok: 'var(--theme-good-strong)', warn: 'var(--theme-usual-strong)', crit: 'var(--theme-low-strong)' };
const GROUPS = [['seo', 'SEO'], ['aeo', 'AEO'], ['geo', 'GEO'], ['llmo', 'LLMO']];
const DAY_MS = 864e5;
const isoOf = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
/** A slot's title: the article or topic once chosen, else "<Brand> blog". */
const slotTitle = (s, brands) => s.article_title || s.topic_title || `${brands?.find((b) => b.id === s.brand_id)?.short ?? s.brand_id} blog`;
/** When Claude picks the topic for a planned slot (lead days before its day). */
const pickDay = (s, lead) => fmtDate(isoOf(new Date(new Date(`${s.publish_on}T00:00:00`).getTime() - lead * DAY_MS)), { day: 'numeric', month: 'short' });
const scoreTone = (s) => (s === null || s === undefined ? 'neutral' : s >= 85 ? 'ok' : s >= 65 ? 'warn' : 'crit');

export default function BlogHome() {
    const brand = useBrandParam();
    const { can, me } = useApp();
    const q = useApi(`/blog/overview${qs({ brand })}`);
    const d = q.data;
    return (<>
      <PageHead title="SEO & Blog" sub="Blogs Flowmerce plans, writes and schedules by itself."
        actions={<>
          <AutoBlogSwitch enabled={d?.settings.enabled} onChanged={q.reload}/>
          <Link className="btn secondary" href="/pipeline"><Icon name="edit"/>Blog pipeline</Link>
        </>}/>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !d ? <LoadingBlock rows={6}/> : <Overview d={d} onChanged={q.reload} canRun={can('workflow:run')} brands={me.brands} brand={brand}/>}
    </>);
}

function Overview({ d, onChanged, canRun, brands, brand }) {
    const [images, setImages] = useState(false);
    return (<>
      {!d.settings.enabled ? <Notice tone="warn" icon="pause" title="Automatic blogs are off.">The calendar shows what Flowmerce would write; nothing is written until an admin starts them.
        Start them in one copy of Flowmerce only (this computer or the online workspace): each copy has its own records, so running both would write every blog twice.</Notice> : null}
      <Results d={d} brands={brands} split={!brand && brands.length > 1}/>
      <div className="bo-row">
        <TopArticles d={d} brands={brands} showBrand={!brand}/>
        <DatesAhead events={d.events} today={d.today}/>
      </div>
      <ContentEngine d={d}/>
      <SectionHead title="Blog calendar" note="Scroll or pick any month; click a day to see its blogs, cancel one or put a blog on it."/>
      <OverviewCalendar brand={brand} brands={brands} canRun={canRun} today={d.today} onChanged={onChanged}/>
      <SectionHead title="Coming up" note="What each blog is, and how its quality check came out."/>
      <ComingUp d={d} onChanged={onChanged} canRun={canRun} brands={brands}/>
      <SectionHead title="Featured images" note="One AI image prompt per article, sized for the store's blog."
        action={<Button size="sm" variant="ghost" icon={images ? undefined : 'chevronDown'} onClick={() => setImages(!images)}>{images ? 'Hide' : 'Show'}</Button>}/>
      {images ? <ImagePromptBackfill brand={brand} canRun={canRun}/> : null}
    </>);
}

/* ------------------------------------------------------------------ results (owner, 7 Dec 2026)
 * What the blogs bring, for the CRO and heads of department: money first, then visitors and Google clicks, each for the
 * last 30 days against the 30 before. On All each figure is both brands added, with each brand's share under it
 * (owner's choice "Combined with split", this page only). "—" means not measured, never 0. */

const known = (v) => v !== null && v !== undefined;
const dollars = (cents) => money(cents / 100, 'USD', 0);
/** Percent change against the period before; nothing when there is no earlier figure to compare with. */
const changePct = (now, before) => (known(now) && known(before) && before > 0 ? ((now - before) / before) * 100 : null);
const shortName = (id, brands) => brands?.find((b) => b.id === id)?.short ?? id;
const dayMonth = (iso) => fmtDate(iso, { day: 'numeric', month: 'short' });
/** A rate such as 0.0021 as "0.21%". */
const percent = (rate) => `${(rate * 100).toFixed(2)}%`;

function Results({ d, brands, split }) {
    const r = d.blogRevenue;
    const { totals: t, brands: per, window: w } = d.results;
    const shares = (pick, format) => (split ? Object.keys(per).map((id) => ({ id, label: shortName(id, brands), value: pick(id), format })) : null);
    const days = r ? r.daily.map((cents, i) => ({ date: addDays(r.from, i), dollars: cents / 100 })) : [];
    return (<div className="bo-results">
      <ResultTile href="/analytics?tab=articles" label={`Revenue from blogs · ${r?.days ?? 30} days`}
        help="Shopify orders from shoppers who read a blog article before buying. Open revenue by article"
        value={r ? dollars(r.cents) : '—'} change={r ? changePct(r.cents, r.previous.cents) : null}
        foot={!r ? 'Not measured yet: Shopify orders have not been read'
            : `${fmtInt(r.orders)} ${r.orders === 1 ? 'order' : 'orders'} · was ${dollars(r.previous.cents)} the 30 days before`}
        shares={r ? shares((id) => r.byBrand[id]?.cents ?? null, dollars) : null}>
        {r ? <Columns days={days} value={(x) => x.dollars} height={48} letters={false} format={(v) => money(v, 'USD', 0)}/> : null}
        {r ? <span className="bo-axis"><span>{dayMonth(r.from)}</span><span>{dayMonth(r.to)}</span></span> : null}
      </ResultTile>
      <ResultTile href="/analytics?tab=articles" label="Blog conversion rate"
        help="Orders from shoppers who read a blog article, divided by the visits that began on a blog page, over the same days"
        value={known(t.conversion) ? percent(t.conversion) : '—'} change={changePct(t.conversion, t.conversionBefore)}
        foot={!known(t.conversion) ? 'Needs blog orders and Google Analytics visits for the same days'
            : `${fmtInt(t.orders)} ${t.orders === 1 ? 'order' : 'orders'} from blog readers · ${dayMonth(w.from)} – ${dayMonth(w.to)}`}
        shares={shares((id) => per[id].conversion, percent)}>
        <Compare now={t.conversion} before={t.conversionBefore} format={percent}/>
      </ResultTile>
      <ResultTile href="/analytics?tab=ga4" label="Blog visitors" help="Visits that began on a blog page (Google Analytics)"
        value={known(t.sessions) ? fmtInt(t.sessions) : '—'} change={changePct(t.sessions, t.sessionsBefore)}
        foot={`Visits that began on a blog page · ${dayMonth(w.from)} – ${dayMonth(w.to)}`}
        shares={shares((id) => per[id].sessions, fmtInt)}>
        <Compare now={t.sessions} before={t.sessionsBefore}/>
      </ResultTile>
      <ResultTile href="/analytics" label="Google clicks" help="Clicks from Google search to blog pages (Search Console)"
        value={known(t.clicks) ? fmtInt(t.clicks) : '—'} change={changePct(t.clicks, t.clicksBefore)}
        foot={known(t.impressions) ? `Shown ${fmtInt(t.impressions)} times in Google search` : 'Search Console has no data for these days'}
        shares={shares((id) => per[id].clicks, fmtInt)}>
        <Compare now={t.clicks} before={t.clicksBefore}/>
      </ResultTile>
    </div>);
}

/** One results card: the figure, its change, a line of context, each brand's share on All, and a small chart. */
function ResultTile({ href, label, help, value, change, foot, shares, children }) {
    return (<Link href={href} className="card hb-tile bo-tile" title={help}>
      <span className="hb-label">{label}</span>
      <span className="hb-fig"><span className="hb-num"><CountUp value={value}/></span><Chip v={change}/></span>
      <span className="hb-sub">{foot}</span>
      {shares ? <span className="bo-shares">{shares.map((s) => (<span key={s.id}><i className={`brand-dot ${s.id}`}/>{s.label} <b>{known(s.value) ? s.format(s.value) : '—'}</b></span>))}</span> : null}
      <span className="hb-tile-viz">{children}</span>
    </Link>);
}

/** The last 30 days against the 30 before, as two bars on one scale. */
function Compare({ now, before, format = fmtInt }) {
    if (!known(now) && !known(before)) return null;
    const max = Math.max(now ?? 0, before ?? 0) || 1;
    const bar = (label, v, cls) => (<span className={`bo-cmp ${cls}`}><span className="bo-cmp-l">{label}</span>
      <span className="bo-cmp-bar"><i style={{ width: `${((v ?? 0) / max) * 100}%` }}/></span><b>{known(v) ? format(v) : '—'}</b></span>);
    return <>{bar('Last 30 days', now, 'now')}{bar('30 days before', before, 'before')}</>;
}

/** The articles that bring the most: money first, then Google clicks, then visitors. Click one to open it. */
function TopArticles({ d, brands, showBrand }) {
    const measured = !!d.blogRevenue;
    return (<ListCard title="Top articles" sub={`Revenue over ${d.blogRevenue?.days ?? 30} days; clicks and visitors ${dayMonth(d.results.window.from)} – ${dayMonth(d.results.window.to)}`}
      to="/analytics?tab=articles" linkLabel="Every article" icon="blogs" emptyTitle="No live articles yet" emptyText="Articles show here once they are live on Shopify.">
      {d.results.top.map((a, i) => (<ListRow key={`${a.brand}-${a.id}`} icon="trend" tone={i === 0 && a.revenueCents ? 'ok' : undefined} to={`/articles/${a.id}`}
        title={a.title} brand={a.brand} brands={brands} showBrand={showBrand}
        meta={`${known(a.clicks) ? fmtInt(a.clicks) : '—'} Google clicks · ${known(a.sessions) ? fmtInt(a.sessions) : '—'} visitors${measured ? ` · ${fmtInt(a.orders ?? 0)} ${a.orders === 1 ? 'order' : 'orders'}` : ''}`}
        trailing={measured ? <span className="bo-money">{dollars(a.revenueCents ?? 0)}</span> : null}/>))}
    </ListCard>);
}

/** The next seasonal dates (the same events as the calendar), so a blog for each can be planned in time (owner, 7 Dec 2026). */
function DatesAhead({ events, today }) {
    const daysTo = (iso) => Math.round((new Date(`${iso}T12:00:00`) - new Date(`${today}T12:00:00`)) / DAY_MS);
    return (<ListCard title="Dates ahead" sub="Seasonal dates on the blog calendar" to="/calendar" linkLabel="Content calendar" icon="calendar"
      emptyTitle="No dates ahead" emptyText="Add a date on the content calendar.">
      {events.filter((e) => e.date >= today).slice(0, 3).map((e) => (<ListRow key={`${e.key}-${e.date}`} icon="star" title={e.name}
        meta={`${fmtDate(e.date, { weekday: 'short', day: 'numeric', month: 'short' })} · in ${daysTo(e.date)} ${daysTo(e.date) === 1 ? 'day' : 'days'}`}/>))}
    </ListCard>);
}

/** The automatic blogs at a glance: the next 4 weeks by state, then what they are expected to bring and cost. */
function ContentEngine({ d }) {
    const c = d.counts;
    const p = d.projection;
    const parts = ['ready', 'writing', 'planned', 'missed', 'failed'].map((k) => ({ k, n: c[k] ?? 0 })).filter((x) => x.n);
    const budgetShare = d.budget?.monthlyBudgetUsd ? Math.round((p.claudeUsdNext4Weeks / d.budget.monthlyBudgetUsd) * 100) : null;
    return (<section className="card bo-engine" aria-label="Automatic blogs">
      <div className="bo-engine-plan">
        <div className="hb-head"><span className="hb-label">Blogs in the next 4 weeks</span><Pill tone="info">{d.settings.weekdayNames.join(' & ')} · 10:00</Pill></div>
        <div className="hb-fig"><span className="hb-mid">{fmtInt(c.upcoming)}</span><span className="hb-sub">{fmtInt(c.liveLast30)} went live in the last 30 days · {fmtInt(d.results.totals.live ?? 0)} live in all</span></div>
        <div className="hb-split">{parts.map((x) => <span key={x.k} title={`${SLOT[x.k].label}: ${x.n}`} style={{ width: `${(x.n / Math.max(1, c.upcoming)) * 100}%`, background: SLOT[x.k].color }}/>)}</div>
        <div className="bo-legend">{parts.map((x) => <span key={x.k}><i style={{ background: SLOT[x.k].color }}/>{SLOT[x.k].label} <b>{x.n}</b></span>)}</div>
      </div>
      <EngineFigure label="Average quality" value={p.averageQuality === null ? '—' : `${p.averageQuality}/100`} tone={p.averageQuality === null ? null : scoreTone(p.averageQuality)}
        foot="Fields, SEO, AEO, GEO, LLMO" fill={p.averageQuality} color={METER[scoreTone(p.averageQuality)]}/>
      <EngineFigure label="Projected clicks a month" value={p.monthlyClicksFromNext4Weeks === null ? '—' : `+${fmtInt(p.monthlyClicksFromNext4Weeks)}`}
        foot={p.clicksPerArticleMonth === null ? 'Needs 28 days of Search Console data and 3 live articles' : `From the next ${c.next4Weeks} blogs at ${p.clicksPerArticleMonth} a month each`}/>
      <EngineFigure label="Claude cost, next 4 weeks" value={`$${p.claudeUsdNext4Weeks.toFixed(2)}`}
        foot={`About $${p.blogEstimateUsd.toFixed(2)} a blog · this week $${Number(d.budget?.todayUsd ?? 0).toFixed(2)} of $${Number(d.budget?.dailyLimitUsd ?? 0).toFixed(2)}`}
        fill={budgetShare === null ? null : Math.min(100, budgetShare)} color="var(--theme-primary)"/>
    </section>);
}

function EngineFigure({ label, value, tone, foot, fill, color }) {
    return (<div className="bo-engine-fig">
      <span className="hb-label">{label}</span>
      <span className={`hb-mid${tone ? ` t-${tone}` : ''}`}>{value}</span>
      <span className="hb-sub">{foot}</span>
      {known(fill) ? <span className="viz-meter"><span className="fill" style={{ width: `${fill}%`, background: color ?? 'var(--theme-primary)' }}/></span> : null}
    </div>);
}

/**
 * The overview's blog calendar, interactive (owner request 2026-11-24: "a full-fledged calendar, not a static one"):
 * move to any month and year (arrows, the month picker, Today, or scrolling over the month), click a day to see its
 * blogs and events beside the month, cancel or stop a blog, open its article, or put a blog on that day.
 * Reads GET /calendar for the six weeks shown, so any month shows its blogs and events.
 */
function OverviewCalendar({ brand, brands, canRun, today, onChanged }) {
    const toast = useToast();
    const [month, setMonthState] = useState(today.slice(0, 7));
    const [sel, setSel] = useState(today);
    const [adding, setAdding] = useState(null);
    const gridRef = useRef(null);
    const days = monthDays(month);
    const cal = useApi(`/calendar${qs({ brand, from: days[0], to: days[41] })}`);
    const setMonth = (m) => { setMonthState(m); setSel(m === today.slice(0, 7) ? today : `${m}-01`); };
    useWheelMonths(gridRef, (n) => setMonth(addMonths(month, n)), !!cal.data);
    const bySlot = new Map();
    for (const s of cal.data?.slots ?? [])
        if (s.status !== 'skipped')
            bySlot.set(s.publish_on, [...(bySlot.get(s.publish_on) ?? []), s]);
    const byEvent = new Map();
    for (const e of cal.data?.events ?? [])
        byEvent.set(e.date, [...(byEvent.get(e.date) ?? []), e]);
    const reload = () => { cal.reload(); onChanged(); };
    const cancel = async (s) => {
        try {
            await api.post(`/blog/slots/${s.id}/cancel`);
            toast.ok(s.status === 'writing' ? 'Stopped. Claude will not write a blog for this day.' : 'Cancelled. Claude will not write a blog for this day.');
            reload();
        }
        catch (e) {
            toast.error(e);
        }
    };
    const selSlots = (cal.data?.slots ?? []).filter((s) => s.publish_on === sel);   // cancelled ones too, for Plan again
    const selEvents = byEvent.get(sel) ?? [];
    return (<>
      <div className="ovcal-head">
        <MonthNav month={month} today={today} onChange={setMonth} onToday={() => { setMonthState(today.slice(0, 7)); setSel(today); }}/>
        <span className="spacer"/>
        {canRun ? <Button size="sm" variant="primary" icon="plus" onClick={() => setAdding({ action: 'blog', run_on: sel > today ? sel : addDays(today, 7) })}>Blog on a day</Button> : null}
        <Link className="btn ghost sm" href="/calendar">Content calendar</Link>
      </div>
      <div className="ovcal">
        <div className="blogcal" role="grid" aria-label={`Blog calendar, ${monthTitle(month)}`} ref={gridRef} title="Scroll over the calendar to move to the next or previous month">
          {WEEKDAYS.map((w) => <div key={w} className="blogcal-head" role="columnheader">{w}</div>)}
          {days.map((day, i) => {
              const slots = bySlot.get(day) ?? [];
              const evs = byEvent.get(day) ?? [];
              return (<button type="button" key={day} role="gridcell" onClick={() => setSel(day)} aria-pressed={day === sel}
                className={`blogcal-day${day === today ? ' today' : ''}${day < today ? ' past' : ''}${day.slice(0, 7) !== month ? ' other' : ''}${day === sel ? ' sel' : ''}`}
                style={{ animationDelay: `${Math.min(i, 20) * 12}ms` }}>
                <span className="blogcal-date">{day.slice(8) === '01' ? fmtDate(day, { day: 'numeric', month: 'short' }) : Number(day.slice(8))}</span>
                {evs.slice(0, 1).map((e) => <span key={e.key} className="blogcal-event" title={e.name}><Icon name="star" size="sm"/>{e.name}</span>)}
                {slots.map((s) => (<span key={s.id} className={`blogcal-slot st-${s.status}`} title={`${(SLOT[s.status] ?? SLOT.planned).label}: ${slotTitle(s, brands)}`}>
                  <span className={`brand-dot ${s.brand_id}`}/>
                  <span className="blogcal-title">{slotTitle(s, brands)}</span>
                  {s.checks?.score !== null && s.checks?.score !== undefined ? <span className={`blogcal-score tone-${scoreTone(s.checks.score)}`}>{s.checks.score}</span> : null}
                </span>))}
              </button>);
          })}
        </div>
        <aside className="ovcal-side" aria-label="The selected day"><div className="ovcal-side-in">
          <h3 className="dayside-title">{new Date(`${sel}T12:00:00`).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}</h3>
          {canRun && sel > today ? <Button size="sm" variant="primary" icon="plus" className="mt-8" onClick={() => setAdding({ action: 'blog', run_on: sel })}>Blog on this day</Button> : null}
          {!selSlots.length && !selEvents.length ? <div className="daypanel-empty mt-8">{sel > today ? 'Nothing planned. Put a blog on this day.' : 'Nothing on this day.'}</div> : null}
          <div className="mt-8">
            {selEvents.map((e) => (<div key={e.key} className="ovcal-item">
              <div className="row-wrap" style={{ gap: 6 }}><Icon name="star" size="sm"/><span className="strong">{e.name}</span>{e.builtin ? null : <Pill tone="info">Your event</Pill>}</div>
              <div className="small muted">Publish an article for it by {fmtDate(e.publish_by)}.{e.note ? ` ${e.note}` : ''}</div>
            </div>))}
            {selSlots.map((s) => {
                const info = SLOT[s.status] ?? SLOT.planned;
                return (<div key={s.id} className="ovcal-item">
                  <div className="row-wrap" style={{ gap: 6 }}><span className={`brand-dot ${s.brand_id}`}/><Pill tone={info.tone} dot={s.status === 'writing'}>{info.label}</Pill>
                    {s.scheduled_topic ? <Pill tone="outline">Your topic</Pill> : null}</div>
                  <div className="strong mt-4">{slotTitle(s, brands)}</div>
                  <div className="small muted">{s.message || (s.status === 'planned' ? `Claude writes it on ${pickDay(s, 5)}; it goes live at 10:00 once you authorize it.` : info.long)}</div>
                  {s.checks?.score !== null && s.checks?.score !== undefined ? <div className="small">Quality check: {s.checks.score}/100</div> : null}
                  <div className="row-wrap mt-4" style={{ gap: 6 }}>
                    {s.article_id ? <Link className="btn ghost xs" href={`/articles/${s.article_id}`}>Open article</Link> : null}
                    {canRun && ['planned', 'writing'].includes(s.status) ? <Button size="xs" variant="secondary" icon="x" onClick={() => cancel(s)}>{s.status === 'writing' ? 'Stop writing' : 'Cancel this blog'}</Button> : null}
                    {canRun ? <PlanAgainButton slot={s} today={today} estimateUsd={cal.data?.blogEstimateUsd} onDone={reload}/> : null}
                  </div>
                </div>);
            })}
          </div>
        </div></aside>
      </div>
      {adding ? <ScheduleDialog initial={adding} upcoming={cal.data?.upcoming ?? []} onClose={() => setAdding(null)} onSaved={() => { setAdding(null); reload(); }}/> : null}
    </>);
}

/** The next blogs, nearest first: status, quality by group, and Cancel for one that is planned or being written. */
function ComingUp({ d, onChanged, canRun, brands }) {
    const toast = useToast();
    const rows = d.slots.filter((s) => s.publish_on >= d.today && s.status !== 'skipped').slice(0, 8);
    const skip = async (s) => {
        try {
            await api.post(`/blog/slots/${s.id}/cancel`);
            toast.ok(`The ${fmtDate(s.publish_on, { day: 'numeric', month: 'short' })} blog is cancelled.${s.status === 'writing' ? ' Claude has stopped writing it.' : ''}`);
            onChanged();
        }
        catch (e) { toast.error(e); }
    };
    if (!rows.length)
        return <Card><div className="muted small">No automatic blogs are planned. They are planned within 15 minutes of starting Flowmerce.</div></Card>;
    return (<div className="col gap-12 stagger">
      {rows.map((s) => {
          const info = SLOT[s.status] ?? SLOT.planned;
          const ck = s.checks ?? {};
          return (<div key={s.id} className="card blog-row">
            <div className="blog-row-when">
              <span className="blog-row-day">{fmtDate(s.publish_on, { weekday: 'short' })}</span>
              <span className="blog-row-date">{fmtDate(s.publish_on, { day: 'numeric', month: 'short' })}</span>
            </div>
            <div className="blog-row-main">
              <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
                <span className={`brand-dot ${s.brand_id}`}/>
                {s.article_id ? <Link href={`/articles/${s.article_id}`} className="strong">{s.article_title || s.topic_title}</Link>
                    : <span className="strong">{slotTitle(s, brands)}</span>}
                <Pill tone={info.tone} dot={s.status === 'writing'}>{info.label}</Pill>
              </div>
              <div className="muted small">{s.message || (s.status === 'planned' ? `Claude picks the topic on ${pickDay(s, d.settings.leadDays ?? 5)}` : info.long)}{s.primary_keyword ? ` · keyword “${s.primary_keyword}”` : ''}{ck.words ? ` · ${fmtInt(ck.words)} words, ${ck.images} images` : ''}</div>
              {ck.open?.length ? <div className="xs muted">Still open: {ck.open.join(', ')}</div> : null}
            </div>
            <div className="blog-row-checks">
              {ck.score !== null && ck.score !== undefined ? (<>
                <ProgressRing value={ck.score} max={100} label={String(ck.score)} color={`var(--${scoreTone(ck.score)})`} size={52} title={`Quality ${ck.score} of 100`}/>
                <div className="blog-groups">{GROUPS.map(([k, l]) => (<span key={k} className="blog-group" title={`${l}: ${ck.groups?.[k] ?? '—'}/100`}>
                  <span className="blog-group-label">{l}</span>
                  <span className="blog-group-bar"><span className="grow-x" style={{ width: `${ck.groups?.[k] ?? 0}%`, background: `var(--${scoreTone(ck.groups?.[k])})` }}/></span>
                </span>))}</div>
              </>) : <span className="muted xs">Checked after writing</span>}
            </div>
            <div className="blog-row-act">
              {['planned', 'writing'].includes(s.status) && canRun ? <Button size="sm" variant="ghost" icon="x" onClick={() => skip(s)}
                title={s.status === 'writing' ? 'Stop Claude writing this blog; no blog for this day' : 'Do not write a blog for this day'}>{s.status === 'writing' ? 'Stop' : 'Cancel'}</Button> : null}
            </div>
          </div>);
      })}
    </div>);
}
