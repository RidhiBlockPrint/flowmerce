'use client';
import { useState } from 'react';
import { More } from '../components/More';
import Link from 'next/link';
import { useNavigate, useSearchParams } from '../lib/nav';
import { api, useApi, qs, download } from '../lib/api';
import { useApp, useBrandParam } from '../lib/app';
import { fmtCompact, fmtDate, fmtInt, fmtPct, fmtPos, fmtSeconds, pctChange } from '../lib/format';
import { Button, Card, Delta, ErrorState, LoadingBlock, PageHead, SourceBadge, BrandTag, Paged } from '../components/ui';
import { useToast } from '../components/overlays';
import { Icon } from '../components/Icon';
import { LineChart, BarList } from '../components/charts';
import { GscKpis, Ga4Kpis, seriesFrom } from '../components/metrics';
import { tabLabel } from '../lib/routes.mjs';
import { PICTURE_HELP, pictureSummary, salesNote, salesText } from '../lib/scorecard';
import { ArticleScorecard } from '../components/articleScorecard';
export default function Analytics() {
    const [sp] = useSearchParams();
    // Any other value (such as the retired ?tab=compare) falls back to Search Console.
    const tab = ['ga4', 'articles'].includes(sp.get('tab')) ? sp.get('tab') : 'gsc';
    const brand = useBrandParam();
    const { range, can, me } = useApp();
    const toast = useToast();
    const [syncing, setSyncing] = useState(null);
    const [rk, setRk] = useState(0);
    const sync = async (source) => {
        setSyncing(source);
        try {
            for (const b of brand ? [brand] : me.brands.map((x) => x.id))
                await api.post('/analytics/sync', { brand: b, source });
            toast.ok('Refreshed.');
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setSyncing(null);
            setRk((k) => k + 1);
        }
    };
    return (<>
      <PageHead title={tabLabel('/analytics', tab)} crumbs="SEO & traffic" sub={<>Blog pages · {fmtDate(range.from)} – {fmtDate(range.to)} vs the previous period</>} actions={can('analytics:sync') ? <>
          <Button size="sm" icon="refresh" loading={syncing === 'gsc'} onClick={() => sync('gsc')}>Sync Search Console</Button>
          <Button size="sm" icon="refresh" loading={syncing === 'ga4'} onClick={() => sync('ga4')}>Sync GA4</Button>
        </> : null}/>
      {tab === 'ga4' ? <Ga4Tab key={rk}/> : tab === 'articles' ? <ArticlesTab key={rk}/> : <GscTab key={rk}/>}
      <div className="muted xs mt-24">Export analytics workbooks from <Link href="/settings/data">Data import/export</Link>. <button className="btn ghost xs" onClick={() => download(`/data/export/gsc_pages${qs({ brand, from: range.from, to: range.to })}`).catch(toast.error)}>Export Search Console pages</button></div>
    </>);
}
function useReport(kind) {
    const brand = useBrandParam();
    const { range } = useApp();
    return useApi(`/analytics/${kind}${qs({ brand, from: range.from, to: range.to })}`);
}
function GscTab() {
    const r = useReport('gsc');
    const { brandOf } = useApp();
    const nav = useNavigate();
    const short = (b) => brandOf(b).short;
    if (r.error)
        return <ErrorState error={r.error} onRetry={r.reload}/>;
    if (!r.data)
        return <LoadingBlock rows={6}/>;
    const brands = r.data.brands;
    const any = brands.some((b) => b.totals);
    return (<div className="col" style={{ gap: 16 }}>
      <GscKpis parts={brands} short={short}/>
      {any ? (<>
          <Card title="Clicks per day" actions={<Sources brands={brands}/>}><LineChart ariaLabel="Clicks per day" series={seriesFrom(brands, 'clicks', short)}/></Card>
            <Card title="Declining pages" sub="Clicks down 25%+ against the previous period (min. 5 clicks before)" flush>
              <PageTable rows={brands.flatMap((b) => b.declining.map((p) => ({ ...p, brand: b.brand })))} empty="No page lost a quarter of its clicks." cols="decline"/>
            </Card>
          <More id="seo-gsc" label="Show impressions, position, top pages, queries and opportunities">
            <Card title="Impressions per day" actions={<Sources brands={brands}/>}><LineChart ariaLabel="Impressions per day" series={seriesFrom(brands, 'impressions', short)}/></Card>
            <Card title="Average position per day" sub="Lower is better; weighted by impressions"><LineChart ariaLabel="Average position per day" series={seriesFrom(brands, 'position', short)} yFormat={(n) => n.toFixed(0)} invertY height={180}/></Card>
          <div className="grid cols-2">
            <Card title="Top blog pages" sub="Clicks" flush>
              <div style={{ padding: 8 }}>
                <BarList rows={brands.flatMap((b) => b.pages.map((p) => ({ ...p, brand: b.brand }))).sort((a, b) => b.clicks - a.clicks).slice(0, 12).map((p) => ({
                key: p.brand + p.page, value: p.clicks,
                label: <span className="row"><span className={`brand-dot ${p.brand}`}/><span className="ellipsis">{p.article?.title ?? p.page}</span></span>,
                extra: <span className="faint">{fmtCompact(p.impressions)} impr.</span>,
                onClick: p.article ? () => nav(`/articles/${p.article.id}?tab=performance`) : undefined,
            }))} format={fmtInt}/>
              </div>
            </Card>
            <Card title="Top queries" sub={brands.find((b) => b.queries)?.queries ? `${fmtDate(brands.find((b) => b.queries).queries.period.from)} – ${fmtDate(brands.find((b) => b.queries).queries.period.to)} (fixed period from the latest sync)` : 'No query data'} flush>
              <div className="table-wrap">
                <table className="t compact">
                  <thead><tr><th>Query</th><th className="r">Clicks</th><th className="r">Impr.</th><th className="r hide-sm">CTR</th><th className="r">Pos.</th></tr></thead>
                  <tbody>
                    {brands.flatMap((b) => (b.queries?.rows ?? []).map((q) => ({ ...q, brand: b.brand }))).sort((a, b) => b.clicks - a.clicks || b.impressions - a.impressions).slice(0, 12).map((q) => (<tr key={q.brand + q.query}><td><span className={`brand-dot ${q.brand}`}/> {q.query}</td><td className="r">{fmtInt(q.clicks)}</td><td className="r">{fmtInt(q.impressions)}</td><td className="r hide-sm">{fmtPct(q.ctr)}</td><td className="r">{fmtPos(q.position)}</td></tr>))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>
            <Card title="Optimization opportunities" sub="Queries ranking 4–20 with 20+ impressions: improve title, headings or internal links" flush>
              <div className="table-wrap">
                <table className="t compact">
                  <thead><tr><th>Query → page</th><th className="r">Impr.</th><th className="r">Pos.</th></tr></thead>
                  <tbody>
                    {brands.flatMap((b) => b.opportunities.map((o) => ({ ...o, brand: b.brand }))).sort((a, b) => b.impressions - a.impressions).slice(0, 12).map((o, i) => (<tr key={i} className={o.article ? 'clickable' : ''} onClick={() => o.article && nav(`/articles/${o.article.id}`)}>
                        <td className="title-cell"><span className="ttl"><span className={`brand-dot ${o.brand}`}/> {o.query}</span><span className="sub">{o.article?.title ?? o.page}</span></td>
                        <td className="r">{fmtInt(o.impressions)}</td><td className="r">{fmtPos(o.position)}</td>
                      </tr>))}
                    {!brands.some((b) => b.opportunities.length) ? <tr><td colSpan={3} className="muted small" style={{ padding: 14 }}>None found in the latest query data.</td></tr> : null}
                  </tbody>
                </table>
              </div>
            </Card>
          </More>
        </>) : null}
    </div>);
}
function PageTable({ rows, empty }) {
    const nav = useNavigate();
    if (!rows.length)
        return <div className="card-body muted small">{empty}</div>;
    return (<Paged rows={rows} resetKey={rows.length}>{(pageRows) => (<>
<div className="table-wrap">
      <table className="t compact">
        <thead><tr><th>Page</th><th className="r">Clicks</th><th className="r">Before</th><th className="r">Change</th></tr></thead>
        <tbody>
          {pageRows.map((p) => (<tr key={p.brand + p.page} className={p.article ? 'clickable' : ''} onClick={() => p.article && nav(`/articles/${p.article.id}?tab=performance`)}>
              <td className="title-cell"><span className="ttl"><span className={`brand-dot ${p.brand}`}/> {p.article?.title ?? p.page}</span></td>
              <td className="r">{fmtInt(p.clicks)}</td><td className="r">{fmtInt(p.prevClicks)}</td><td className="r"><Delta value={pctChange(p.clicks, p.prevClicks)}/></td>
            </tr>))}
        </tbody>
      </table>
    </div>
</>)}</Paged>);
}
function Sources({ brands }) {
    const kinds = [...new Set(brands.filter((b) => b.source.kind).map((b) => b.source.kind))];
    return <span className="row">{kinds.map((k) => <SourceBadge key={k} source={brands.find((b) => b.source.kind === k).source}/>)}</span>;
}
function Ga4Tab() {
    const r = useReport('ga4');
    const { brandOf } = useApp();
    const nav = useNavigate();
    const short = (b) => brandOf(b).short;
    if (r.error)
        return <ErrorState error={r.error} onRetry={r.reload}/>;
    if (!r.data)
        return <LoadingBlock rows={6}/>;
    const brands = r.data.brands;
    const any = brands.some((b) => b.totals);
    return (<div className="col" style={{ gap: 16 }}>
      <div className="muted small">Sessions that start on a blog page, from any channel.</div>
      <Ga4Kpis parts={brands} short={short}/>
      {any ? (<>
          <Card title="Sessions per day" actions={<Sources brands={brands}/>}><LineChart ariaLabel="Sessions per day" series={seriesFrom(brands, 'sessions', short)}/></Card>
          <More id="seo-ga4" label="Show landing pages">
          <Card title="Blog landing pages" flush>
            <div className="table-wrap">
              <table className="t compact">
                <thead><tr><th>Landing page</th><th className="r">Sessions</th><th className="r hide-sm">Engagement</th><th className="r hide-sm">Avg. time</th><th className="r">Key events</th></tr></thead>
                <tbody>
                  {brands.flatMap((b) => b.pages.map((p) => ({ ...p, brand: b.brand }))).sort((a, b) => b.sessions - a.sessions).slice(0, 40).map((p) => (<tr key={p.brand + p.page_path} className={p.article ? 'clickable' : ''} onClick={() => p.article && nav(`/articles/${p.article.id}?tab=performance`)}>
                      <td className="title-cell"><span className="ttl"><span className={`brand-dot ${p.brand}`}/> {p.article?.title ?? p.page_path}</span><span className="sub">{p.page_path}</span></td>
                      <td className="r">{fmtInt(p.sessions)}</td><td className="r hide-sm">{fmtPct(p.engagementRate)}</td><td className="r hide-sm">{fmtSeconds(p.avg_seconds)}</td><td className="r">{fmtInt(p.key_events)}</td>
                    </tr>))}
                </tbody>
              </table>
            </div>
          </Card>
          </More>
        </>) : null}
    </div>);
}
/** The article scorecard list (owner, 10 Dec 2026): each published article's make-up beside its traffic and sales; a row
 * opens that article's scorecard drawer, which loads only when opened. */
function ArticlesTab() {
    const brand = useBrandParam();
    const { me, range } = useApp();
    const r = useApi(`/analytics/scorecards${qs({ brand, from: range.from, to: range.to })}`);
    const [sort, setSort] = useState({ k: 'clicks', d: -1 });
    const [open, setOpen] = useState(null);
    if (r.error)
        return <ErrorState error={r.error} onRetry={r.reload}/>;
    if (!r.data)
        return <LoadingBlock rows={6}/>;
    const brands = r.data.brands;
    const salesOn = brands.some((b) => b.salesOn);
    const note = salesNote(salesOn, brands.some((b) => b.ordersMeasured));
    const rows = brands.flatMap((b) => b.rows.map((x) => ({ ...x, ...x.madeOf, brand: b.brand }))).sort((a, b) => ((a[sort.k] ?? -1) > (b[sort.k] ?? -1) ? 1 : -1) * sort.d);
    const Th = ({ k, children, cls = '', title }) => <th className={`r sortable ${cls}`} title={title} onClick={() => setSort({ k, d: sort.k === k ? -sort.d : -1 })}>{children}{sort.k === k ? <Icon name={sort.d === 1 ? 'arrowUp' : 'arrowDown'} size="sm"/> : null}</th>;
    return (<Card flush title="Published articles" sub={<>What each article is made of and what it earns. — means no data from that source (not zero). {PICTURE_HELP}{note ? ` ${note}` : ''}</>} actions={<span className="row-wrap">{brands.map((b) => <span key={b.brand} className="row xs"><span className={`brand-dot ${b.brand}`}/>GSC <SourceBadge source={b.sources.gsc}/> GA4 <SourceBadge source={b.sources.ga4}/></span>)}</span>}>
      <Paged rows={rows} resetKey={`${sort.k}|${sort.d}`}>{(pageRows) => (<>
<div className="table-wrap">
        <table className="t compact sticky-first sc-table">
          <thead>
            <tr className="group-head"><th /><th colSpan={5} className="hide-sm">Made of</th><th colSpan={4}>Earns</th></tr>
            <tr><th>Article</th><th className="hide-sm">Picture</th><Th k="products" cls="hide-sm">Products</Th><Th k="linksOut" cls="hide-sm" title="Links to other articles and to products">Links out</Th><Th k="linksIn" cls="hide-sm" title="Other live articles of the brand that link here">Links in</Th><Th k="words" cls="hide-sm">Words</Th>
              <Th k="sessions" cls="hide-sm">GA4 visits</Th><Th k="clicks">Search clicks</Th><Th k="position" cls="hide-sm">Position</Th>
              <Th k="revenueCents" title="Orders from shoppers who read this article before buying (Shopify); refunded orders do not count">Sales</Th></tr>
          </thead>
          <tbody>
            {pageRows.map((a) => (<tr key={a.id} className="clickable" tabIndex={0} onClick={() => setOpen(a)} onKeyDown={(e) => { if (e.key === 'Enter')
            setOpen(a); }}>
                <td className="title-cell"><span className="ttl">{a.title}</span><span className="sub row"><BrandTag id={a.brand} brands={me.brands}/> {fmtDate(a.published_at)}</span></td>
                <td className="hide-sm small nowrap">{pictureSummary(a.madeOf)}</td><td className="r hide-sm">{fmtInt(a.products)}</td><td className="r hide-sm">{fmtInt(a.linksOut)}</td><td className="r hide-sm">{fmtInt(a.linksIn)}</td><td className="r hide-sm">{fmtInt(a.words)}</td>
                <td className="r hide-sm">{fmtInt(a.sessions)}</td><td className="r">{fmtInt(a.clicks)}</td><td className="r hide-sm">{fmtPos(a.position)}</td>
                <td className="r nowrap">{salesText(a, salesOn)}</td>
              </tr>))}
            {!rows.length ? <tr><td colSpan={10} className="muted small" style={{ padding: 16 }}>No published articles with a URL have been synced yet, so there is nothing to measure.</td></tr> : null}
          </tbody>
        </table>
      </div>
</>)}</Paged>
      {open ? <ArticleScorecard key={open.id} id={open.id} title={open.title} onClose={() => setOpen(null)}/> : null}
    </Card>);
}
