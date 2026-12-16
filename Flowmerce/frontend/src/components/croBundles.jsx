'use client';
/* CRO > Products: what people buy together, and bundle ideas (managers' request, 10 Dec 2026; behind CRO_BUNDLES).
 * Every figure comes from the Products tab's own answer (`baskets`, modules/cro/baskets.py); this file only lays it
 * out. No stock wording: every print is made to order.
 * With CRO_BASKET_RULES on (owner, 14 Dec 2026; docs/plans/cro-basket-analysis.md phase 1) the answer also has `trust`:
 * each pair then shows its trust label and extra orders beyond chance, and ideas need a real link; and `designs`
 * (phase 2, owner 16 Dec 2026; modules/cro/designs.py): the orders with two products of one design, read from titles;
 * and `sets` (phase 3, same day): sets of three, each as "the first two, then also the third". */
import { useState } from 'react';
import { fmtInt } from '../lib/format';
import { money, pct } from '../lib/cro';
import { Seg } from './cro';
import { Card } from './ui';

const IDEA_ORDER = [{ key: 'lift', label: 'Strongest link' }, { key: 'revenue', label: 'Most revenue' }];
const PAIR_LEVEL = [{ key: 'pairs', label: 'Products' }, { key: 'families', label: 'Product types' }];
const TRUST = {
  real: { label: 'Real link', many: 'real links', lane: 'lane-live' },
  maybe: { label: 'Looks linked, could be luck', many: 'look linked but could be luck', lane: 'lane-event' },
  chance: { label: 'Could be chance', many: 'could be chance', lane: 'lane-publish' },
  few: { label: 'Too few orders', many: 'too few orders' },
};

/** The Bundles card: bundle ideas on top, then every pair of products (or product types) bought together. */
export function BundlesCard({ b }) {
    const [order, setOrder] = useState('lift');
    const [level, setLevel] = useState('pairs');
    const ideas = order === 'lift' ? b.ideas_by_lift : b.ideas_by_revenue;
    const rows = b[level];
    const t = b.trust;
    return (<Card title="Bundles" sub="What people buy in the same order · cancelled orders left out" flush
      actions={<div style={{ textAlign: 'right' }}><div className="num" style={{ fontSize: 22, fontWeight: 700 }}>{pct(b.orders ? (b.multi_product_orders / b.orders) * 100 : null, 1)}</div>
        <div className="muted xs">of orders had 2+ products ({fmtInt(b.multi_product_orders)} of {fmtInt(b.orders)})</div></div>}>
      <div className="pad-x">
        <div className="row" style={{ justifyContent: 'space-between', gap: 8, flexWrap: 'wrap', margin: '4px 0 6px' }}>
          <div><b>Bundle ideas</b> <span className="muted small">· pairs bought together in {fmtInt(b.min_bundle_orders)}+ orders, {t ? 'a real link (unlikely to be luck)' : 'more often than chance'}</span></div>
          {b.idea_count ? <Seg label="Rank bundle ideas" options={IDEA_ORDER} value={order} onChange={setOrder}/> : null}
        </div>
        {b.idea_count ? null : <div className="muted small" style={{ paddingBottom: 10 }}>No pair was bought together in {fmtInt(b.min_bundle_orders)} or more orders, {t ? 'with a real link' : 'more often than chance'}, in these days. A longer range gives more orders to go on.</div>}
      </div>
      {b.idea_count ? (<div className="table-wrap"><table className="t compact sticky-first">
        <thead><tr><th>Bundle</th><th className="r">Orders together</th><th className="r">Orders with the first that also had the second</th><th className="r">vs chance</th>{t ? <th className="r hide-sm">Extra orders</th> : null}<th className="r">Revenue</th></tr></thead>
        <tbody>{ideas.map((x) => (<tr key={x.key}>
          <td style={{ maxWidth: 300 }}><PairName x={x}/></td><td className="r num">{fmtInt(x.orders_together)}</td>
          <td className="r num">{pct(x.confidence_a_b, 1)}</td><td className="r"><span className="lane-chip lane-research">×{x.lift}</span></td>
          {t ? <td className="r num hide-sm">{signed(x.extra_orders)}</td> : null}
          <td className="r num">{money(x.revenue, 'USD', 0)}</td>
        </tr>))}</tbody>
      </table></div>) : null}
      {b.idea_count > ideas.length ? <div className="pad-x muted xs">Showing the top {fmtInt(ideas.length)} of {fmtInt(b.idea_count)} ideas.</div> : null}
      {b.designs ? <MatchingDesigns d={b.designs}/> : null}
      <div className="pad-x">
        <div className="row" style={{ justifyContent: 'space-between', gap: 8, flexWrap: 'wrap', margin: '14px 0 6px' }}>
          <div><b>Bought together</b> <span className="muted small">· pairs in {fmtInt(b.min_pair_orders)}+ orders, most orders first</span></div>
          <Seg label="Pairs of" options={PAIR_LEVEL} value={level} onChange={setLevel}/>
        </div>
        {t && level === 'pairs' ? <TrustLine c={b.trust_counts}/> : null}
      </div>
      {rows.length ? (<div className="table-wrap"><table className="t compact sticky-first">
        <thead><tr><th>Pair</th><th className="r">Orders together</th><th className="r">Share of all orders</th><th className="r">If the first, the second</th>
          <th className="r hide-sm">If the second, the first</th><th className="r">vs chance</th>{t ? <><th>Trust</th><th className="r hide-sm">Extra orders</th></> : null}<th className="r hide-sm">Revenue · share</th></tr></thead>
        <tbody>{rows.map((x) => (<tr key={x.key}>
          <td style={{ maxWidth: 300 }}><PairName x={x}/></td><td className="r num">{fmtInt(x.orders_together)}</td>
          <td className="r num">{pct(x.support, 2)}</td><td className="r num">{pct(x.confidence_a_b, 1)}</td>
          <td className="r num hide-sm">{pct(x.confidence_b_a, 1)}</td><td className="r num">×{x.lift}</td>
          {t ? <><td><TrustChip trust={x.trust}/></td><td className="r num hide-sm">{signed(x.extra_orders)}</td></> : null}
          <td className="r num hide-sm">{money(x.revenue, 'USD', 0)} <span className="muted xs">· {pct(x.revenue_share, 1)}</span></td>
        </tr>))}</tbody>
      </table></div>) : <div className="pad-x muted small">No two {level === 'pairs' ? 'products' : 'product types'} were bought together in {fmtInt(b.min_pair_orders)} or more orders in these days.</div>}
      {level === 'pairs' && b.pair_count > rows.length ? <div className="pad-x muted xs">Showing {fmtInt(rows.length)} of {fmtInt(b.pair_count)} pairs.</div> : null}
      <div className="pad-x muted xs" style={{ padding: '10px 16px 12px' }}>
        &ldquo;Share of all orders&rdquo;: orders with both, out of every order. &ldquo;If the first, the second&rdquo;: of the orders with the first, how many also had the second.
        &ldquo;vs chance&rdquo;: how many times more often the two are bought together than if buyers picked them independently (×1 = chance).
        Revenue: what the two brought in those orders, price × units before discounts; its share is of all product revenue in these days.
        {t ? <> &ldquo;Trust&rdquo;: how likely it is that the two are together this often by luck, allowing for how many pairs are checked at once.
          A real link needs {fmtInt(t.min_orders)}+ orders together and a check so strict that we are {pct(100 - t.chance_limit * 100, 0)} sure not even one real link on this list is luck;
          &ldquo;looks linked&rdquo;: under {pct(t.chance_limit * 100, 0)} chance of luck on its own, but not after that strict allowance. &ldquo;Extra orders&rdquo;: orders together beyond what chance would give.</> : null}
      </div>
      {b.sets && t ? <SetsOfThree s={b.sets} minOrders={t.min_orders}/> : null}
    </Card>);
}

/** Orders with two or more products of one design (one print or colour), and the designs bought that way most. */
function MatchingDesigns({ d }) {
    return (<>
      <div className="pad-x">
        <div style={{ margin: '14px 0 6px' }}><b>Matching designs</b> <span className="muted small">· two or more products of one print or colour in the same order</span></div>
        <div style={{ paddingBottom: 8 }}>
          {d.multi_product_orders ? <><b>{pct(d.matching_share, 1)}</b> of orders with 2+ products had two of one design ({fmtInt(d.matching_orders)} of {fmtInt(d.multi_product_orders)}).</>
            : 'No order had 2+ products in these days.'}
        </div>
      </div>
      {d.rows.length ? (<div className="table-wrap"><table className="t compact sticky-first">
        <thead><tr><th>Design</th><th className="r">Orders</th><th>Usual combination</th><th className="r">Revenue</th></tr></thead>
        <tbody>{d.rows.map((x) => (<tr key={x.design}>
          <td className="strong">{x.design}</td><td className="r num">{fmtInt(x.orders)}</td>
          <td>{x.combo}{x.combo_orders < x.orders ? <span className="muted xs"> · {fmtInt(x.combo_orders)} of {fmtInt(x.orders)}</span> : null}</td>
          <td className="r num">{money(x.revenue, 'USD', 0)}</td>
        </tr>))}</tbody>
      </table></div>) : (d.multi_product_orders ? <div className="pad-x muted small">No order had two products of one design in these days.</div> : null)}
      <div className="pad-x muted xs" style={{ paddingTop: 6 }}>
        {d.design_count > d.rows.length ? <>Showing the top {fmtInt(d.rows.length)} of {fmtInt(d.design_count)} designs. </> : null}
        The design is read from product titles ({pct(d.named_share, 1)} of the items sold in these days have one; mixed sets have none), so it is a name:
        check a surprising row in the store. Revenue: what the matching products brought in those orders, price × units before discounts.
      </div>
    </>);
}

/** Sets of three products bought together, each as its strongest rule: orders with the first two that also had the third. */
function SetsOfThree({ s, minOrders }) {
    return (<>
      <div className="pad-x">
        <div style={{ margin: '14px 0 6px' }}><b>Sets of three</b> <span className="muted small">· three products in {fmtInt(minOrders)}+ orders together, most orders first</span></div>
        {!s.enough ? <div className="muted small" style={{ paddingBottom: 8 }}>Sets of three need at least {fmtInt(s.min_orders_with_three)} orders with 3+ products in the chosen days; these days have {fmtInt(s.orders_with_three)}. A longer range gives more orders to go on.</div>
          : (s.rows.length ? null : <div className="muted small" style={{ paddingBottom: 8 }}>No three products were bought together in {fmtInt(minOrders)} or more orders in these days.</div>)}
      </div>
      {s.rows.length ? (<div className="table-wrap"><table className="t compact sticky-first">
        <thead><tr><th>Set</th><th className="r">Orders together</th><th className="r">Orders with the first two that also had the third</th><th className="r">vs chance</th><th>Trust</th></tr></thead>
        <tbody>{s.rows.map((x) => (<tr key={x.key}>
          <td style={{ maxWidth: 300 }}><div className="ellipsis strong" title={x.a}>{x.a}</div><div className="ellipsis muted small" title={x.b}>+ {x.b}</div>
            <div className="ellipsis small" title={x.then}>→ also {x.then}</div></td>
          <td className="r num">{fmtInt(x.orders_together)}</td><td className="r num">{pct(x.confidence, 1)}</td>
          <td className="r"><span className="lane-chip lane-research">×{x.lift}</span></td><td><TrustChip trust={x.trust}/></td>
        </tr>))}</tbody>
      </table></div>) : null}
      {s.enough ? <div className="pad-x muted xs" style={{ paddingTop: 6 }}>
        {s.set_count > s.rows.length ? <>Showing the top {fmtInt(s.rows.length)} of {fmtInt(s.set_count)} sets. </> : null}
        Each set shows the one of its three that is most often added to the other two. Trust as for pairs above, allowing for every set checked.
        {s.left_out ? <> {fmtInt(s.left_out)} {s.left_out === 1 ? 'order' : 'orders'} with more than {fmtInt(s.max_products)} products {s.left_out === 1 ? 'is' : 'are'} left out of this table.</> : null}
      </div> : null}
    </>);
}

/** How many listed pairs carry each trust label. */
function TrustLine({ c }) {
    return (<div className="muted xs" style={{ paddingBottom: 6 }}>
      Pairs in 2+ orders: {Object.keys(TRUST).map((k) => `${fmtInt(c[k])} ${TRUST[k].many}`).join(' · ')}
    </div>);
}

/** A pair's trust label; too few orders is plain muted text. */
function TrustChip({ trust }) {
    const x = TRUST[trust];
    if (!x) return null;
    return x.lane ? <span className={`lane-chip ${x.lane}`}>{x.label}</span> : <span className="muted xs">{x.label}</span>;
}

/** Extra orders with their sign (+3.2, −0.5). */
function signed(n) {
    return n > 0 ? `+${n}` : n < 0 ? `−${Math.abs(n)}` : '0';
}

/** A pair as two lines: the more often bought first. */
function PairName({ x }) {
    return (<><div className="ellipsis strong" title={x.a}>{x.a}</div><div className="ellipsis muted small" title={x.b}>+ {x.b}</div></>);
}
