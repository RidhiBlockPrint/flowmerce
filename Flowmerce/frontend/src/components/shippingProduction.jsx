'use client';
import { useState } from 'react';
import { qs, useApi } from '../lib/api';
import { useApp } from '../lib/app';
import { fmtDateTime } from '../lib/format';
import { PRODUCTION_GROUP_TONE, PRODUCTION_STAGE_TONE, PRODUCTION_STEP_TONE, dayText, fmtMoney, ordersInGroup } from '../lib/shipping';
import { Button, Card, Empty, Paged, Pill } from './ui';
import { Drawer } from './overlays';
import { Notice } from './notices';
import { ShopifyOrderLink, SourceGate, Tile } from './shipping';

/* Shipping > In production (owner, 7 Dec 2026): orders placed but not dispatched yet, in four groups by calendar days
 * waiting (0-4, 5-8, 9-12, 13+), each with its journey. One request when the page opens (GET /api/shipping/production);
 * the journey comes with each row, so opening an order asks the server for nothing. The server decides every group,
 * stage and ERP production step (planned, cutting, QC, press...); this page only shows them. While SHIPPING_PRODUCTION_PAGE is off the server says so and nothing is read. */

const ROWS = 15;    // rows per page in every list (owner, 2 Dec 2026)

export function ProductionTab({ brand }) {
    const q = useApi(`/shipping/production${qs({ brand })}`);
    const [group, setGroup] = useState('');
    const [open, setOpen] = useState(null);
    if (q.data?.enabled === false)
        return (<Empty icon="clock" title="In production is switched off">
          This page is being tried out first. It appears once the setting SHIPPING_PRODUCTION_PAGE=on is added.</Empty>);
    return (<SourceGate query={q}>
      {(d) => (<>
          <div className="kpis">
            {d.groups.map((g) => (<Tile key={g.key} label={g.label} value={g.count} tone={g.count ? PRODUCTION_GROUP_TONE[g.key] : undefined}
                foot={group === g.key ? 'Shown below · click again for all' : 'since the order was placed'}
                onClick={() => setGroup(group === g.key ? '' : g.key)}/>))}
          </div>
          {d.stepsShown === false ? <Notice tone="warn">The production steps could not be read from the ERP just now, so the orders are shown without them. Reload the page in a few minutes.</Notice> : null}
          {d.undated ? <Notice tone="info">{d.undated} waiting order{d.undated === 1 ? ' has' : 's have'} no placed date, so {d.undated === 1 ? 'it is' : 'they are'} not in any group.</Notice> : null}
          <OrderList d={d} group={group} brand={brand} onOpen={setOpen} onAll={() => setGroup('')}/>
          {open ? <JourneyDrawer order={open} shown={d.stepsShown} onClose={() => setOpen(null)}/> : null}
        </>)}
    </SourceGate>);
}

function OrderList({ d, group, brand, onOpen, onAll }) {
    const { brandOf } = useApp();
    const rows = ordersInGroup(d.orders, group);
    const waiting = `${d.total} order${d.total === 1 ? '' : 's'} waiting to be dispatched`;
    const title = group ? `${rows.length} waiting ${d.groups.find((g) => g.key === group)?.label}` : waiting;
    return (<Card title={title} flush actions={group ? <Button size="sm" onClick={onAll}>Show all {d.total}</Button> : null}
      sub={`Orders with nothing dispatched (placed in the last ${d.windowDays} days) and partly shipped orders, longest waiting first. Days are calendar days in India time. A partly shipped order is also in the shipping lists for the parcel already sent. Click an order to see its journey.`}>
      {!rows.length ? <Empty icon="checkCircle" title="No orders waiting">Nothing in this group.</Empty> : (
        <Paged rows={rows} size={ROWS} resetKey={`${group}|${brand}`}>{(page) => (<div className="table-wrap"><table className="t compact">
          <thead><tr><th>Order</th><th>Waiting</th><th>Production</th><th>Stage</th><th className="hide-sm">Placed</th><th className="hide-sm">Value</th></tr></thead>
          <tbody>{page.map((r) => (<tr key={`${r.brand}|${r.order}`}>
            <td className="nowrap">
              <Button size="xs" variant="ghost" onClick={() => onOpen(r)} title="See this order's journey">{r.order}</Button>
              <ShopifyOrderLink url={r.shopifyUrl}/>
              {brand === 'all' ? <span className="muted xs"> {brandOf(r.brand)?.short ?? r.brand}</span> : null}
            </td>
            <td><Pill tone={PRODUCTION_GROUP_TONE[r.group]}>{dayText(r.days)}</Pill></td>
            <td><StepPills r={r} shown={d.stepsShown}/></td>
            <td><div className="row" style={{ gap: 4, flexWrap: 'wrap' }}>
              <Pill tone={PRODUCTION_STAGE_TONE[r.stage]} title={r.amazonStatus ? `Amazon: ${r.amazonStatus}` : undefined}>{r.stageLabel}</Pill>
              {r.partial ? <Pill tone="info">Partially shipped</Pill> : null}
              {r.noteDone ? <Pill tone="neutral" title="The Shopify order note says DONE">Note says done</Pill> : null}
            </div></td>
            <td className="hide-sm small">{fmtDateTime(r.placedAt)}</td>
            <td className="hide-sm small">{fmtMoney(r.total, r.currency)}</td>
          </tr>))}</tbody>
        </table></div>)}</Paged>)}
    </Card>);
}

/** Where the order is in making (the ERP step of its slowest item) and what holds it up. */
function StepPills({ r, shown = true }) {
    if (!shown) return <span className="muted small" title="The ERP could not be read just now">Step not read</span>;
    return (<div className="row" style={{ gap: 4, flexWrap: 'wrap' }}>
      {r.step ? <Pill tone={PRODUCTION_STEP_TONE[r.step]} title={r.stepAt ? `Since ${fmtDateTime(r.stepAt)}` : undefined}>{r.stepLabel}</Pill>
        : <span className="muted small" title="The ERP has no items for this order">Not in the ERP</span>}
      {r.printer ? <Pill tone="warn">Waiting for printer</Pill> : null}
      {r.outOfStock ? <Pill tone="crit">Out of stock</Pill> : null}
    </div>);
}

/** One order's steps so far, oldest first, ending with what it is waiting for. */
function JourneyDrawer({ order, shown, onClose }) {
    const late = order.group === '13_plus';
    return (<Drawer title={`${order.order} journey`} onClose={onClose}>
      <div className="row-wrap">
        <Pill tone={PRODUCTION_GROUP_TONE[order.group]}>Waiting {dayText(order.days)}</Pill>
        <Pill tone={PRODUCTION_STAGE_TONE[order.stage]}>{order.stageLabel}</Pill>
        <StepPills r={order} shown={shown}/>
        {order.partial ? <Pill tone="info">Partially shipped</Pill> : null}
        <ShopifyOrderLink url={order.shopifyUrl} label="Open in Shopify"/>
      </div>
      <ol className="ptl mt-12">{order.journey.map((s, i) => (
        <li key={`${s.key}|${i}`} className={`ptl-ev${s.at ? ' done' : late ? ' crit' : ' now'}`}>
          <b>{s.label}</b><span>{s.at ? fmtDateTime(s.at) : 'Now'}{s.detail ? ` · ${s.detail}` : ''}</span>
        </li>))}</ol>
    </Drawer>);
}
