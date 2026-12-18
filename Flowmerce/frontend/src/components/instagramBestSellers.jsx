'use client';
/*
 * Instagram: a brand's best-sellers on a post (owner, 18 Dec 2026: "Build both"; docs/plans/instagram-calendar.md,
 * section 9.3 item 6; first for Ridhi's 30 Dec "best-sellers of 2026" story).
 *
 * "Best-sellers" beside "Add product" opens the brand's products by units sold (this year, the last 90 or 30 days,
 * on the store's own days; no test, cancelled, fully refunded or re-shipped orders). "Add" puts one in the post's
 * products, like the product picker; the post is saved with its own Save changes. One request, only when opened
 * (GET /api/instagram/best-sellers). No money is shown. Before the SQL file is run the list says which file to run.
 */
import { useState } from 'react';
import { useApi } from '../lib/api';
import { fmtInt } from '../lib/format';
import { BEST_SELLER_PERIODS, bestSellersPath } from '../lib/instagram';
import { Dialog } from './overlays';
import { Button, ErrorState, LoadingBlock } from './ui';

export function BestSellers({ brand, chosen, onAdd }) {
    const [open, setOpen] = useState(false);
    return (<>
      <Button size="sm" variant="ghost" icon="trend" onClick={() => setOpen(true)}>Best-sellers</Button>
      {open ? <BestSellerList brand={brand} chosen={chosen} onAdd={onAdd} onClose={() => setOpen(false)}/> : null}
    </>);
}

function BestSellerList({ brand, chosen, onAdd, onClose }) {
    const [period, setPeriod] = useState('year');
    const q = useApi(bestSellersPath(brand, period));
    const full = chosen.length >= 10;
    return (<Dialog title="Best-sellers" sub="By units sold. Test, cancelled, fully refunded and re-shipped orders do not count." onClose={onClose}>
      <select className="input" aria-label="Period" value={period} onChange={(e) => setPeriod(e.target.value)} data-autofocus>
        {BEST_SELLER_PERIODS.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !q.data ? <LoadingBlock rows={5}/>
        : !q.data.available ? <p className="muted small">Best-sellers are not set up yet: {q.data.why}</p>
        : !q.data.products.length ? <p className="muted small">No sales in this period.</p> : (
        <ol className="col" style={{ padding: 0, margin: '8px 0 0', listStyle: 'none', gap: 4 }}>{q.data.products.map((x, i) => {
          const added = chosen.some((c) => c.id === x.id);
          return (<li key={`${x.id}-${x.title}`} className="row" style={{ gap: 8 }}>
            <span className="muted small" style={{ width: 20 }}>{i + 1}</span>
            <span style={{ flex: 1 }}>{x.title}<span className="muted small"> · {fmtInt(x.units)} sold in {fmtInt(x.orders)} orders</span></span>
            {added ? <span className="muted small">Added</span>
              : <Button size="sm" variant="ghost" icon="plus" disabled={!x.id || full} title={!x.id ? 'No longer in the store' : full ? 'A post holds 10 products' : undefined}
                  aria-label={`Add ${x.title}`} onClick={() => onAdd({ id: x.id, title: x.title })}>Add</Button>}
          </li>);
        })}</ol>)}
    </Dialog>);
}
