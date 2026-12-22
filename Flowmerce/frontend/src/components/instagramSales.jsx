'use client';
/*
 * Instagram > Sales (owner, 18 Dec 2026; docs/plans/instagram-sales-and-creator-finder.md, phase A): the orders and
 * net sales Instagram brought, by how the buyer's first visit came (Instagram ads or our own Instagram), against the
 * days before. Creator codes and the Facebook & Instagram shop are shown beside the total, never added into it.
 *
 *   SalesPage        one request when it opens (/instagram/sales); "Where they landed" asks for its own data only when
 *                    opened. On All the brands are added (money only in one currency) with each brand's own figure under it.
 *                    With INSTAGRAM_NEW_LOOK on, "Sales from our own links" (by post format and the top links) also asks
 *                    for its own data only when opened (/instagram/sales/links; owner, 21 Dec 2026).
 *   TrackedLinksCard on Lists: the bio and story links per brand, tagged as our own Instagram, ready to copy.
 *   PostLinkButton   on a post: a link to the shop tagged with the post's short name and format.
 * Nothing here saves. A missing database view or a failed read shows as a Notice (Updates) and an empty page; money is
 * emptied by the server for anyone without Full access to Instagram or Home, and shows as "—".
 */
import { useState } from 'react';
import { qs, useApi } from '../lib/api';
import { fmtDay, fmtInt } from '../lib/format';
import { BRAND_SHORT, LINE_LABEL, brandSplit, centsText, formatName, linkName, shareText, shortName, trackedLink, weekSeries } from '../lib/instagramSales';
import { LineChart } from './charts';
import { FormatIcon, useNewLook } from './instagramLook';
import { IgError } from './instagramWork';
import { Notice } from './notices';
import { useToast } from './overlays';
import { Button, Card, Delta, Empty, Field, LoadingBlock } from './ui';

const PERIOD_LABEL = { 7: '7 days', 30: '30 days', 90: '90 days' };
const NOTES = [
    'Counted from the buyer\u2019s first visit, as Shopify records it. Instagram often hides where people came from, so both lines are a minimum.',
    'Our Meta ad links say utm_source=facebook even when the ad ran on Instagram, so an Instagram ad click whose referrer was hidden is not counted as Instagram. Meta\u2019s own count of ad sales is in Ads > Audiences and is usually higher (it also counts people who saw an ad and bought later).',
    'Test, cancelled and fully refunded orders are left out. Net sales are the order total minus refunds.',
    'Creator codes come from Shopify\u2019s discount report, which may count orders that were later refunded.',
];

export function SalesPage({ brand }) {
    const [period, setPeriod] = useState(30);
    const look = useNewLook();
    const q = useApi(`/instagram/sales${qs({ brand, period })}`);
    if (q.error) return <IgError error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={6}/>;
    const d = q.data;
    const periods = (<span className="seg sm" role="group" aria-label="Period">{(d.periods ?? [7, 30, 90]).map((p) => (
      <button key={p} type="button" aria-pressed={period === p} onClick={() => setPeriod(p)}>{PERIOD_LABEL[p] ?? `${p} days`}</button>))}</span>);
    if (!d.available) {
        return (<>
          <Notice tone="warn" title="Instagram sales cannot be shown">{d.why}</Notice>
          <Empty icon="trend" title="No figures yet">{d.why}</Empty>
        </>);
    }
    const one = Object.keys(d.brands).length === 1;
    const top = one ? Object.values(d.brands)[0] : d.total;
    const days = PERIOD_LABEL[d.period] ?? `${d.period} days`;
    return (<div className="layout-grid">
      <div className="span-12 row-wrap" style={{ justifyContent: 'space-between', gap: 8 }}>
        <span className="muted small">{periodText(d.brands)}, against the {days} before.</span>{periods}
      </div>
      <Figure label="Orders from Instagram" value={fmtInt(top.now.orders)} foot={brandSplit(d.brands, (f) => fmtInt(f.now.orders))}
        delta={top.change === null ? null : top.change / 100}/>
      <Figure label="Net sales from Instagram" value={centsText(top.now.net_cents, top.currency)}
        foot={brandSplit(d.brands, (f) => centsText(f.now.net_cents, f.currency))}/>
      <Figure label="Share of all orders" value={shareText(top.now.share)} foot={brandSplit(d.brands, (f) => shareText(f.now.share))}/>
      <Figure label={`The ${days} before`} value={fmtInt(top.before.orders)} foot={`${centsText(top.before.net_cents, top.currency)} net sales`}/>
      <Split d={d} top={top}/>
      <Card className="span-6" title="Week by week" sub="Instagram orders in each of the last 13 weeks.">
        <LineChart series={weekSeries(d.weeks)} height={150} ariaLabel="Instagram orders per week"/>
      </Card>
      <Landed brand={brand} period={d.period}/>
      {look ? <FromOurLinks brand={brand} period={d.period}/> : null}
      <Card className="span-12" title="How these are counted">
        <ul className="small muted" style={{ margin: 0, paddingLeft: 18 }}>{NOTES.map((n) => <li key={n}>{n}</li>)}</ul>
      </Card>
    </div>);
}

function periodText(brands) {
    const ranges = [...new Set(Object.values(brands).map((f) => `${fmtDay(f.first)} to ${fmtDay(f.last)}`))];
    return ranges.join(' and ');
}

function Figure({ label, value, foot, delta }) {
    return (<Card className="span-3" title={label}>
      <div className="kpi-value">{value}</div>
      <div className="kpi-foot">{delta !== undefined ? <Delta value={delta}/> : null}{foot ? <span>{foot}</span> : null}</div>
    </Card>);
}

/** The split by how Instagram brought the first visit, the period before, and the lines shown beside the total. */
function Split({ d, top }) {
    const lines = ['ads', 'own', ...(d.shop_named ? ['shop'] : [])];
    const codes = top.creator_codes;
    return (<Card className="span-6" title="How Instagram brought them" sub="Each order is counted once, by the buyer's first visit.">
      <div className="table-wrap"><table className="t compact">
        <thead><tr><th>Line</th><th className="num">Orders</th><th className="num">Net sales</th><th className="num">Before</th></tr></thead>
        <tbody>
          {lines.map((l) => (<tr key={l}>
            <td>{LINE_LABEL[l]}{l === 'shop' ? <span className="muted small"> · beside the total, not in it</span> : null}</td>
            <td className="num">{fmtInt(top.now.lines[l].orders)}</td>
            <td className="num">{centsText(top.now.lines[l].net_cents, top.currency)}</td>
            <td className="num">{fmtInt(top.before.lines[l].orders)}</td>
          </tr>))}
          <tr><td><b>Instagram total</b></td><td className="num"><b>{fmtInt(top.now.orders)}</b></td>
            <td className="num"><b>{centsText(top.now.net_cents, top.currency)}</b></td><td className="num">{fmtInt(top.before.orders)}</td></tr>
          {d.creator_codes === 'off' ? null : (<tr>
            <td>Creator codes <span className="muted small">· beside the total, not in it</span></td>
            {d.creator_codes === 'ok' && codes ? (<>
              <td className="num">{fmtInt(codes.orders)}</td><td className="num">{centsText(codes.net_cents, top.currency)}</td><td className="num">—</td>
            </>) : <td colSpan={3} className="muted small">Could not be read just now.</td>}
          </tr>)}
        </tbody>
      </table></div>
    </Card>);
}

/** Where they landed: the top store pages, read only when opened (light pages rule). */
function Landed({ brand, period }) {
    const [open, setOpen] = useState(false);
    const q = useApi(open ? `/instagram/sales/pages${qs({ brand, period })}` : null);
    const d = q.data;
    return (<Card className="span-12" title="Where they landed" sub="The store pages Instagram visitors first opened (the address only, nothing after ?)."
      actions={open ? null : <Button size="sm" icon="chevronDown" onClick={() => setOpen(true)}>Show the top pages</Button>}>
      {!open ? null : q.error ? <IgError error={q.error} onRetry={q.reload}/> : !d ? <LoadingBlock rows={4}/>
        : !d.available ? <p className="small muted" style={{ margin: 0 }}>{d.why}</p>
          : d.pages.length ? (<div className="table-wrap"><table className="t compact">
            <thead><tr><th>Page</th><th className="num">Orders</th><th className="num">Net sales</th></tr></thead>
            <tbody>{d.pages.map((p) => (<tr key={p.path}><td className="mono small">{p.path}</td><td className="num">{fmtInt(p.orders)}</td>
              <td className="num">{centsText(p.net_cents, d.currency)}</td></tr>))}</tbody>
          </table></div>) : <p className="small muted" style={{ margin: 0 }}>No Instagram orders in these days.</p>}
    </Card>);
}

/** Sales from our own links: by post format and the top 5 links, read only when opened (light pages rule). Only links
 * made in Flowmerce count, and a caption's link cannot be tapped on Instagram, so the card says so. */
function FromOurLinks({ brand, period }) {
    const [open, setOpen] = useState(false);
    const q = useApi(open ? `/instagram/sales/links${qs({ brand, period })}` : null);
    const d = q.data;
    return (<Card className="span-12" title="Sales from our own links"
      sub="Orders whose first visit came through a tracked link from Flowmerce: a post's link, the bio or a Story sticker. Links in Reel and post captions cannot be tapped on Instagram, so most come from Stories and the bio."
      actions={open ? null : <Button size="sm" icon="chevronDown" onClick={() => setOpen(true)}>Show sales from our links</Button>}>
      {!open ? null : q.error ? <IgError error={q.error} onRetry={q.reload}/> : !d ? <LoadingBlock rows={4}/>
        : !d.available ? <p className="small muted" style={{ margin: 0 }}>{d.why}</p>
          : d.orders ? <LinkTables d={d}/>
            : <p className="small muted" style={{ margin: 0 }}>No orders came through our tracked links in these days. Copy a post&apos;s tracked link (on the post) or the bio and Story links (Lists) into Instagram to start counting.</p>}
    </Card>);
}

function LinkTables({ d }) {
    return (<div className="ig-link-sales">
      <div className="table-wrap"><table className="t compact">
        <caption className="sr-only">By post format</caption>
        <thead><tr><th>Format</th><th className="num">Orders</th><th className="num">Net sales</th></tr></thead>
        <tbody>{d.formats.map((f) => (<tr key={f.format || 'none'}>
          <td><span className="row" style={{ gap: 6 }}>{f.format ? <FormatIcon format={f.format}/> : null}{formatName(f.format)}</span></td>
          <td className="num">{fmtInt(f.orders)}</td><td className="num">{centsText(f.net_cents, d.currency)}</td>
        </tr>))}</tbody>
      </table></div>
      <div className="table-wrap"><table className="t compact">
        <caption className="sr-only">Top links</caption>
        <thead><tr><th>Link</th><th>Format</th><th className="num">Orders</th><th className="num">Net sales</th></tr></thead>
        <tbody>{d.links.map((l) => (<tr key={`${l.campaign}|${l.format}`}>
          <td className="mono small">{linkName(l.campaign)}</td><td className="small">{l.format ? formatName(l.format) : '—'}</td>
          <td className="num">{fmtInt(l.orders)}</td><td className="num">{centsText(l.net_cents, d.currency)}</td>
        </tr>))}</tbody>
      </table></div>
    </div>);
}

/** Lists: the bio and story links per brand, tagged as our own Instagram, plus one with the team's own word. */
export function TrackedLinksCard({ brands }) {
    const [word, setWord] = useState('');
    const shops = Object.entries(brands ?? {}).filter(([, b]) => b.storefront);
    return (<Card className="span-12" title="Tracked links" sub="Use these in the bio and on story link stickers, so Instagram > Sales can count the orders they bring. Changing the bio is done on Instagram.">
      <Field label="Your own campaign word" hint="For example a giveaway or a story series; small letters and dashes are used.">
        <input className="input" aria-label="Your own campaign word" maxLength={40} value={word} onChange={(e) => setWord(e.target.value)} placeholder="spring-sale"/>
      </Field>
      <div className="col" style={{ gap: 8, marginTop: 8 }}>{shops.map(([b, s]) => (<section key={b} className="col" style={{ gap: 4 }} aria-label={`${BRAND_SHORT[b] ?? b} links`}>
        <b className="small">{BRAND_SHORT[b] ?? b}</b>
        {['bio', 'story', ...(shortName(word) ? [word] : [])].map((c) => <LinkRow key={c} label={c === 'bio' ? 'Bio link' : c === 'story' ? 'Story link' : shortName(c)} link={trackedLink(s.storefront, { campaign: c })}/>)}
      </section>))}</div>
    </Card>);
}

/** A post's tracked link: the shop page (home unless one is typed) tagged with the post's short name and format. */
export function PostLinkButton({ post, brands }) {
    const [page, setPage] = useState('');
    const shop = brands?.[post.brand]?.storefront;
    if (!shop) return null;
    const link = trackedLink(shop, { campaign: post.title || post.id, content: post.format, page });
    return (<Field label="Tracked link to the shop" hint="Paste a product or collection address to link to it; the post's short name and format are added so Sales can count it.">
      <input className="input" aria-label="Shop page for the tracked link" maxLength={500} value={page} onChange={(e) => setPage(e.target.value)} placeholder={`https://${shop}/products/…`}/>
      <LinkRow label="Copy tracked link" link={link}/>
    </Field>);
}

function LinkRow({ label, link }) {
    const toast = useToast();
    const copy = async () => {
        try { await navigator.clipboard.writeText(link); toast.ok('Link copied.'); }
        catch { toast.error(new Error('This browser did not allow copying: select the link and copy it.')); }
    };
    return (<div className="row" style={{ gap: 8, alignItems: 'center', minWidth: 0 }}>
      <Button size="sm" variant="ghost" icon="copy" onClick={copy} disabled={!link}>{label}</Button>
      <span className="mono small muted" style={{ overflowWrap: 'anywhere' }}>{link}</span>
    </div>);
}
