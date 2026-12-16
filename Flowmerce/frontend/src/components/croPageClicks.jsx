'use client';
/* CRO > Page clicks (owner, 14 Dec 2026: "each page tracking click rate product page landing page"; docs/plans/cro-page-clicks.md,
 * phase 1; phase 2 "Did the fix work?" in croPageChanges.jsx): which product pages turn views into add-to-carts and which collections lead visitors on to a product, each against
 * pages of its own kind, with a 95% range, phone against computer and what a weak product page costs. One request when the
 * page opens: /api/cro/page-clicks (modules/cro/page_clicks.py; GA4 read about once a day per store, then kept in memory).
 * The words come from lib/cro.js (ofHundred, rangeText, aboutMoney, othersText, phoneText, fmtSpan; tested in tests/cro-page-clicks.test.mjs). Large, plain type (owner: 15 px
 * or more); on a phone the lists stack and the table scrolls sideways inside its card. */
import { qs, useApi } from '../lib/api';
import { aboutMoney, fmtSpan, ofHundred, othersText, phoneText, rangeText } from '../lib/cro';
import { fmtInt } from '../lib/format';
import { CroGate } from './cro';
import { ChangesMade, PageActions } from './croPageChanges';
import { Notice } from './notices';
import { Card } from './ui';

const NOTE_TITLE = { ga4: 'GA4 not read.', shopify: 'Shopify not read.', catalog: 'Product list not read.', changes: 'Changes not read.' };
const BIG = { h2: { fontSize: 21, fontWeight: 650, margin: 0 }, lead: { fontSize: 16, lineHeight: 1.5, margin: '6px 0 0', color: 'var(--ink-2)' },
    body: { fontSize: 15, lineHeight: 1.55 }, note: { fontSize: 15, lineHeight: 1.5, color: 'var(--muted)' } };
const LIST = { listStyle: 'none', margin: '14px 0 0', padding: 0, display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(max(min(100%, 300px), calc(33.3% - 7px)), 1fr))', gap: 10 };
const ITEM = { border: '1px solid var(--line)', borderRadius: 12, padding: '12px 14px' };
const TODO = { ...BIG.body, margin: '14px 0 0', padding: '10px 14px', background: 'var(--surface-2, var(--warn-soft))', borderRadius: 8 };
const TH = { fontSize: 15, textAlign: 'right', padding: '8px 10px', whiteSpace: 'nowrap', color: 'var(--ink-2)' };
const TD = { fontSize: 15, textAlign: 'right', padding: '8px 10px', whiteSpace: 'nowrap' };

/** CRO > Page clicks: one request, when opened. */
export function PageClicks({ brand }) {
    const q = useApi(`/cro/page-clicks${qs({ brand })}`);
    return (<CroGate query={q}>
      {(d) => (<>
        {Object.entries(d.notes ?? {}).map(([k, msg]) => <Notice key={k} tone="info" title={NOTE_TITLE[k] ?? 'Not shown.'}>{msg}</Notice>)}
        <Summary d={d}/>
        <ChangesMade changes={d.changes} brand={brand} minViews={d.min_views}/>
        {d.products ? <ProductFixes p={d.products} brand={brand} onSaved={q.reload}/> : null}
        {d.products ? <ProductBest p={d.products}/> : null}
        {d.listings ? <Collections l={d.listings} brand={brand} onSaved={q.reload}/> : null}
        {d.products || d.listings ? <Kinds p={d.products} l={d.listings}/> : null}
        <p style={BIG.note}>
          A page gets a verdict only with {fmtInt(d.min_views)} views or more in the {d.days} days, and only when its whole 95% range
          is below (or above) the pages it is compared with, so chance alone does not mark a page. Phone and computer are compared
          with {fmtInt(d.min_device_views)} views or more on each. US visitors only, from GA4; orders and prices from Shopify.
        </p>
      </>)}
    </CroGate>);
}

/** The days, and the store's own figures every page is measured against. */
function Summary({ d }) {
    const p = d.products, l = d.listings;
    const tiles = [
        p ? { key: 'cart', label: 'Product pages', value: ofHundred(p.rate), meaning: `product page views end in an Add to cart click (${fmtInt(p.views)} views). Each product is compared with its own kind, a quilt with quilts.` } : null,
        l ? { key: 'open', label: 'Collection pages', value: `${l.collection_per_100?.toFixed(1) ?? '—'} per 100`, meaning: `product pages are opened per 100 collection views (${fmtInt(l.collection_views)} views). It can pass 100: one visitor opens several.` } : null,
        p && p.lost_cents ? { key: 'money', label: 'Missed on weak product pages', value: aboutMoney(p.lost_cents), meaning: `in sales on ${fmtInt(p.below_count)} product pages that add to cart clearly less than their kind (${p.orders_per_cart?.toFixed(0)} of 100 add-to-carts become orders, Shopify).` } : null,
    ].filter(Boolean);
    return (<Card>
      <h2 style={BIG.h2}>Which pages lead visitors on</h2>
      <p style={BIG.lead}>{d.from && d.to ? fmtSpan(d.from, d.to) : ''}: the last {d.days} days GA4 has finished. Read once a day.</p>
      {tiles.length ? (<div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12, marginTop: 16 }}>
        {tiles.map((x) => (<div key={x.key} style={ITEM}>
          <div style={{ fontSize: 15, color: 'var(--ink-2)' }}>{x.label}</div>
          <div style={{ fontSize: 26, fontWeight: 650, margin: '4px 0' }}>{x.value}</div>
          <div style={BIG.note}>{x.meaning}</div>
        </div>))}
      </div>) : null}
      {p ? <p style={{ ...BIG.note, margin: '12px 0 0' }}>{fmtInt(p.judged)} product pages have enough views to judge ({p.judged_views_share?.toFixed(0)}% of all product views); {fmtInt(p.too_few)} smaller ones count only in their kind&rsquo;s figures.</p> : null}
    </Card>);
}

/** Product pages that add to cart clearly less than their kind, most money first. */
function ProductFixes({ p, brand, onSaved }) {
    return (<Card>
      <h2 style={BIG.h2}>Fix these product pages first</h2>
      <p style={BIG.lead}>Visitors look, but add to cart clearly less than on other products of the same kind. {fmtInt(p.below_count)} pages in all; the most money first.</p>
      {p.fix.length ? (<ol style={LIST}>{p.fix.map((x) => (<li key={x.product_id} style={ITEM}>
        <b style={{ fontSize: 17 }}>{x.title}</b>
        <p style={{ ...BIG.body, margin: '4px 0 0' }}>{ofHundred(x.rate)} views add to cart ({rangeText(x.lo, x.hi)}); {othersText(x.compared_with)}: {ofHundred(x.yardstick)}.</p>
        <p style={{ ...BIG.body, margin: '4px 0 0', color: 'var(--ink-2)' }}>
          {fmtInt(x.views)} views, {fmtInt(x.missed_carts)} add-to-carts fewer than usual{aboutMoney(x.lost_cents) ? `, ${aboutMoney(x.lost_cents)} in sales` : ''}.
          {phoneText(x.devices, 'of 100') ? ` ${phoneText(x.devices, 'of 100')}` : ''}
        </p>
        {x.handle ? <PageActions brand={brand} page={`/products/${String(x.handle).toLowerCase()}`} onSaved={onSaved}/> : null}
      </li>))}</ol>) : <p style={{ ...BIG.body, margin: '14px 0 0' }}>No product page is clearly below its kind.</p>}
      {p.fix.length ? <p style={TODO}><b>What to do:</b> open each page on a phone and look at what a shopper sees first: the photos, the price against similar products, the size and delivery details, and the reviews. Where the phone is clearly lower, start with the phone.</p> : null}
    </Card>);
}

/** Product pages that add to cart clearly more than their kind: show them more. */
function ProductBest({ p }) {
    if (!p.best.length) return null;
    return (<Card>
      <h2 style={BIG.h2}>Show these product pages more</h2>
      <p style={BIG.lead}>Visitors who see them add to cart clearly more than on other products of the same kind. {fmtInt(p.above_count)} pages in all.</p>
      <ol style={LIST}>{p.best.map((x) => (<li key={x.product_id} style={ITEM}>
        <b style={{ fontSize: 17 }}>{x.title}</b>
        <p style={{ ...BIG.body, margin: '4px 0 0' }}>{ofHundred(x.rate)} views add to cart; {othersText(x.compared_with)}: {ofHundred(x.yardstick)}.</p>
        <p style={{ ...BIG.body, margin: '4px 0 0', color: 'var(--ink-2)' }}>{fmtInt(x.views)} views, {fmtInt(x.gain_carts)} add-to-carts more than usual.</p>
      </li>))}</ol>
      <p style={TODO}><b>What to do:</b> give these more visitors: ads, the homepage, the first row of their collection and emails.</p>
    </Card>);
}

/** Collections that lead visitors on to a product clearly less (and more) than collections usually do. */
function Collections({ l, brand, onSaved }) {
    const line = (x) => `${x.per_100.toFixed(1)} product pages opened per 100 views (${rangeText(x.lo, x.hi)}), ${fmtInt(x.views)} views.`;
    return (<Card>
      <h2 style={BIG.h2}>Collections that do not lead on</h2>
      <p style={BIG.lead}>Collections usually lead to {l.collection_per_100?.toFixed(1)} product pages per 100 views. These lead to clearly fewer; {fmtInt(l.below_count)} in all, the most missed first.</p>
      {l.fix.length ? (<ol style={LIST}>{l.fix.map((x) => (<li key={x.page} style={ITEM}>
        <b style={{ fontSize: 17, overflowWrap: 'anywhere' }}>{x.page}</b>
        <p style={{ ...BIG.body, margin: '4px 0 0' }}>{line(x)}</p>
        <p style={{ ...BIG.body, margin: '4px 0 0', color: 'var(--ink-2)' }}>{fmtInt(x.missed_opens)} product pages fewer than a usual collection.</p>
        <PageActions brand={brand} page={x.page} onSaved={onSaved}/>
      </li>))}</ol>) : <p style={{ ...BIG.body, margin: '14px 0 0' }}>No collection is clearly below the others.</p>}
      {l.fix.length ? <p style={TODO}><b>What to do:</b> look at the first screen of each on a phone: the first row of products, the sort order, the filters and any banner pushing the products down. &ldquo;All products&rdquo; pages often show too much at once: link to a smaller collection instead.</p> : null}
      {l.best.length ? (<p style={{ ...BIG.body, margin: '14px 0 0' }}><b>Leading on best:</b> {l.best.slice(0, 5).map((x) => `${x.page} (${x.per_100.toFixed(1)})`).join(', ')}. Copy what they do.</p>) : null}
      {[l.home, l.search].filter(Boolean).map((x) => (<p key={x.kind} style={{ ...BIG.body, margin: '10px 0 0' }}>
        <b>{x.kind === 'home' ? 'Homepage' : 'Search results'}:</b> {line(x)}
      </p>))}
    </Card>);
}

/** Each kind of product, and the collections, on a phone and on a computer. */
function Kinds({ p, l }) {
    const tone = (s) => (s === 'lower' ? 'var(--bad, #b42318)' : s === 'higher' ? 'var(--good, #067647)' : 'var(--ink)');
    const verdict = (s) => ({ lower: 'Phone lower', higher: 'Phone higher', same: 'About the same', too_few: 'Too few views' }[s]);
    const rows = [
        ...(p?.kinds ?? []).filter((k) => k.views >= 100).map((k) => ({ key: k.category, name: k.category, views: k.views, rate: k.rate, devices: k.devices })),
        ...(l ? [{ key: 'collections', name: 'Collections', views: l.collection_views, rate: l.collection_per_100, devices: l.collection_devices }] : []),
    ];
    return (<Card>
      <h2 style={BIG.h2}>Phone and computer</h2>
      <p style={BIG.lead}>Each kind of product: of 100 views, how many add to cart. Collections: product pages opened per 100 views.</p>
      <div style={{ overflowX: 'auto', marginTop: 12 }}>
        <table style={{ borderCollapse: 'collapse', width: '100%', minWidth: 640 }}>
          <thead><tr style={{ borderBottom: '1px solid var(--line)' }}>
            <th style={{ ...TH, textAlign: 'left' }}>Kind</th><th style={TH}>Views</th><th style={TH}>All</th><th style={TH}>Computer</th><th style={TH}>Phone</th><th style={{ ...TH, textAlign: 'left' }}>Phone against computer</th>
          </tr></thead>
          <tbody>{rows.map((r) => (<tr key={r.key} style={{ borderBottom: '1px solid var(--line)' }}>
            <td style={{ ...TD, textAlign: 'left' }}>{r.name}</td>
            <td style={TD}>{fmtInt(r.views)}</td>
            <td style={TD}>{r.rate?.toFixed(1) ?? '—'}</td>
            <td style={TD}>{r.devices.desktop.rate?.toFixed(1) ?? '—'}</td>
            <td style={TD}>{r.devices.mobile.rate?.toFixed(1) ?? '—'}</td>
            <td style={{ ...TD, textAlign: 'left', color: tone(r.devices.phone), fontWeight: r.devices.phone === 'lower' ? 600 : 400 }}>{verdict(r.devices.phone)}</td>
          </tr>))}</tbody>
        </table>
      </div>
      <p style={{ ...BIG.note, margin: '12px 0 0' }}>Phone lower or higher only when the difference is too big to be chance. A kind marked &ldquo;Phone lower&rdquo; is the first place to check the phone layout.</p>
    </Card>);
}
