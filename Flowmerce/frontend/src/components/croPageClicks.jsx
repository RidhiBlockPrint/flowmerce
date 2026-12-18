'use client';
/* CRO > Page clicks (owner, 14 Dec 2026: "each page tracking click rate product page landing page"; docs/plans/cro-page-clicks.md,
 * phase 1; phase 2 "Did the fix work?" in croPageChanges.jsx): which product pages turn views into add-to-carts and which collections lead visitors on to a product, each against
 * pages of its own kind, with a 95% range, phone against computer and what a weak product page costs. One request when the
 * page opens: /api/cro/page-clicks (modules/cro/page_clicks.py; GA4 read about once a day per store, then kept in memory).
 * The words come from lib/cro.js (pct, rangeText, aboutMoney, othersText, phoneText, fmtSpan; tested in tests/cro-page-clicks.test.mjs). Large, plain type (owner: 15 px
 * or more); on a phone the lists stack and the table scrolls sideways inside its card. Rates as Meta Ads shows them, in %,
 * with the 95% ranges and the longer explanations behind info marks (owner, 17 Dec 2026). */
import { qs, useApi } from '../lib/api';
import { aboutMoney, fmtSpan, othersText, pct, phoneText, rangeText } from '../lib/cro';
import { fmtInt } from '../lib/format';
import { CroGate } from './cro';
import { InfoMark } from './croOverview';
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
          A verdict needs {fmtInt(d.min_views)}+ views and a clear difference, not chance <InfoMark text={`A page gets a verdict only with ${fmtInt(d.min_views)} views or more in the ${d.days} days, and only when its whole 95% range is below (or above) the pages it is compared with. Phone and computer are compared with ${fmtInt(d.min_device_views)} views or more on each. US visitors only, from GA4; orders and prices from Shopify.`}/>
        </p>
      </>)}
    </CroGate>);
}

/** The days, and the store's own figures every page is measured against. */
function Summary({ d }) {
    const p = d.products, l = d.listings;
    const tiles = [
        p ? { key: 'cart', label: 'Add to cart rate', value: pct(p.rate, 1), meaning: `${fmtInt(p.views)} product views`,
            info: `Product page views that end in an Add to cart click. Each product is compared with its own kind, a quilt with quilts. ${fmtInt(p.judged)} product pages have enough views to judge (${p.judged_views_share?.toFixed(0)}% of all product views); ${fmtInt(p.too_few)} smaller ones count only in their kind's figures.` } : null,
        l ? { key: 'open', label: 'Collection click rate', value: pct(l.collection_per_100, 1), meaning: `${fmtInt(l.collection_views)} collection views`,
            info: 'Product pages opened per 100 collection views. It can pass 100%: one visitor opens several.' } : null,
        p && p.lost_cents ? { key: 'money', label: 'Lost sales', value: aboutMoney(p.lost_cents).replace('about ', '~'), meaning: `${fmtInt(p.below_count)} weak product pages`,
            info: `Sales missed on product pages that add to cart clearly less than their kind (${p.orders_per_cart?.toFixed(0)} of 100 add-to-carts become orders, from Shopify).` } : null,
    ].filter(Boolean);
    return (<Card>
      <h2 style={BIG.h2}>Page clicks <InfoMark text={`The last ${d.days} days GA4 has finished, read once a day.`}/></h2>
      <p style={BIG.lead}>{d.from && d.to ? fmtSpan(d.from, d.to) : ''} · last {d.days} days</p>
      {tiles.length ? (<div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12, marginTop: 16 }}>
        {tiles.map((x) => (<div key={x.key} style={ITEM}>
          <div style={{ fontSize: 15, color: 'var(--ink-2)' }}>{x.label} <InfoMark text={x.info}/></div>
          <div style={{ fontSize: 26, fontWeight: 650, margin: '4px 0' }}>{x.value}</div>
          <div style={BIG.note}>{x.meaning}</div>
        </div>))}
      </div>) : null}
    </Card>);
}

/** Product pages that add to cart clearly less than their kind, most money first. */
function ProductFixes({ p, brand, onSaved }) {
    return (<Card>
      <h2 style={BIG.h2}>Fix these product pages first</h2>
      <p style={BIG.lead}>Add to cart rate clearly below their kind · {fmtInt(p.below_count)} pages · most money first</p>
      {p.fix.length ? (<ol style={LIST}>{p.fix.map((x) => (<li key={x.product_id} style={ITEM}>
        <b style={{ fontSize: 17 }}>{x.title}</b>
        <p style={{ ...BIG.body, margin: '4px 0 0' }}>Add to cart rate <b>{pct(x.rate, 1)}</b> · {othersText(x.compared_with)} {pct(x.yardstick, 1)} <InfoMark text={rangeText(x.lo, x.hi)}/></p>
        <p style={{ ...BIG.body, margin: '4px 0 0', color: 'var(--ink-2)' }}>
          {fmtInt(x.views)} views · {fmtInt(x.missed_carts)} fewer carts{aboutMoney(x.lost_cents) ? ` · ~${aboutMoney(x.lost_cents).replace('about ', '')} lost` : ''}
        </p>
        {phoneText(x.devices) ? <p style={{ ...BIG.body, margin: '4px 0 0', color: 'var(--ink-2)' }}>{phoneText(x.devices)}</p> : null}
        {x.handle ? <PageActions brand={brand} page={`/products/${String(x.handle).toLowerCase()}`} onSaved={onSaved}/> : null}
      </li>))}</ol>) : <p style={{ ...BIG.body, margin: '14px 0 0' }}>No product page is clearly below its kind.</p>}
      {p.fix.length ? <p style={TODO}><b>What to do:</b> on a phone, check the photos, price, size, delivery details and reviews. Phone lower? Start there.</p> : null}
    </Card>);
}

/** Product pages that add to cart clearly more than their kind: show them more. */
function ProductBest({ p }) {
    if (!p.best.length) return null;
    return (<Card>
      <h2 style={BIG.h2}>Show these product pages more</h2>
      <p style={BIG.lead}>Add to cart rate clearly above their kind · {fmtInt(p.above_count)} pages</p>
      <ol style={LIST}>{p.best.map((x) => (<li key={x.product_id} style={ITEM}>
        <b style={{ fontSize: 17 }}>{x.title}</b>
        <p style={{ ...BIG.body, margin: '4px 0 0' }}>Add to cart rate <b>{pct(x.rate, 1)}</b> · {othersText(x.compared_with)} {pct(x.yardstick, 1)}</p>
        <p style={{ ...BIG.body, margin: '4px 0 0', color: 'var(--ink-2)' }}>{fmtInt(x.views)} views · {fmtInt(x.gain_carts)} more carts</p>
      </li>))}</ol>
      <p style={TODO}><b>What to do:</b> show them more: ads, homepage, first row of the collection, emails.</p>
    </Card>);
}

/** Collections that lead visitors on to a product clearly less (and more) than collections usually do. */
function Collections({ l, brand, onSaved }) {
    const line = (x) => (<>Click rate <b>{pct(x.per_100, 1)}</b> · {fmtInt(x.views)} views <InfoMark text={`Product pages opened per 100 views; it can pass 100%, as one visitor opens several. ${rangeText(x.lo, x.hi)}.`}/></>);
    return (<Card>
      <h2 style={BIG.h2}>Collections that do not lead on</h2>
      <p style={BIG.lead}>Click rate clearly below the usual {pct(l.collection_per_100, 1)} · {fmtInt(l.below_count)} collections · most missed first</p>
      {l.fix.length ? (<ol style={LIST}>{l.fix.map((x) => (<li key={x.page} style={ITEM}>
        <b style={{ fontSize: 17, overflowWrap: 'anywhere' }}>{x.page}</b>
        <p style={{ ...BIG.body, margin: '4px 0 0' }}>{line(x)}</p>
        <p style={{ ...BIG.body, margin: '4px 0 0', color: 'var(--ink-2)' }}>{fmtInt(x.missed_opens)} fewer product clicks</p>
        <PageActions brand={brand} page={x.page} onSaved={onSaved}/>
      </li>))}</ol>) : <p style={{ ...BIG.body, margin: '14px 0 0' }}>No collection is clearly below the others.</p>}
      {l.fix.length ? <p style={TODO}><b>What to do:</b> on a phone, check the first row, sort order, filters and banners. &ldquo;All products&rdquo; page? Link a smaller collection.</p> : null}
      {l.best.length ? (<p style={{ ...BIG.body, margin: '14px 0 0' }}><b>Best click rate:</b> {l.best.slice(0, 5).map((x) => `${x.page} (${pct(x.per_100, 1)})`).join(', ')}. Copy what they do.</p>) : null}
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
      <p style={BIG.lead}>Products: add to cart rate · Collections: click rate (can pass 100%)</p>
      <div style={{ overflowX: 'auto', marginTop: 12 }}>
        <table style={{ borderCollapse: 'collapse', width: '100%', minWidth: 640 }}>
          <thead><tr style={{ borderBottom: '1px solid var(--line)' }}>
            <th style={{ ...TH, textAlign: 'left' }}>Kind</th><th style={TH}>Views</th><th style={TH}>All</th><th style={TH}>Computer</th><th style={TH}>Phone</th><th style={{ ...TH, textAlign: 'left' }}>Phone against computer</th>
          </tr></thead>
          <tbody>{rows.map((r) => (<tr key={r.key} style={{ borderBottom: '1px solid var(--line)' }}>
            <td style={{ ...TD, textAlign: 'left' }}>{r.name}</td>
            <td style={TD}>{fmtInt(r.views)}</td>
            <td style={TD}>{pct(r.rate, 1)}</td>
            <td style={TD}>{pct(r.devices.desktop.rate, 1)}</td>
            <td style={TD}>{pct(r.devices.mobile.rate, 1)}</td>
            <td style={{ ...TD, textAlign: 'left', color: tone(r.devices.phone), fontWeight: r.devices.phone === 'lower' ? 600 : 400 }}>{verdict(r.devices.phone)}</td>
          </tr>))}</tbody>
        </table>
      </div>
      <p style={{ ...BIG.note, margin: '12px 0 0' }}>&ldquo;Phone lower&rdquo;: check the phone layout first <InfoMark text="Phone lower or higher only when the difference is too big to be chance."/></p>
    </Card>);
}
