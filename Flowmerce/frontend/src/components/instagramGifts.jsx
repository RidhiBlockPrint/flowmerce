'use client';
/*
 * Instagram > Gift orders, TEST ONLY (owner, 21 Dec 2026; docs/plans/instagram-gift-orders.md, approved "as
 * recommended"): the social media team makes a gift order for a creator's gift round as Amazon MCF will take it, but
 * nothing is sent to Amazon, and the round's Gift sent stays empty (decision M1).
 *
 *   GiftOrdersPage  the brand's gift orders (both on All), 15 a page: one request on open. Full access sees
 *                   "New gift order" and Cancel on a test order.
 *   GiftForm        opens over the page, from New gift order or from a round's Send a gift (?gift_round=<id>):
 *                   the round (found by part of the handle, asked once typing stops), each size of its prints with
 *                   Amazon's stock, the quantity, the speed, the packing-slip note and a US address. Two reads at most.
 * The address and the note stay in the open form only and go to the server in the save, which checks and drops them.
 * Saves fail loudly (a toast naming the round or the order number); the button is disabled while saving.
 */
import { useEffect, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useChangeable } from '../lib/app';
import { fmtDateTime } from '../lib/format';
import { newId } from '../lib/instagram';
import { handleText } from '../lib/instagramCreators';
import {
    ADDRESS_FIELDS, GIFT_SQL, SEARCH_WAIT_MS, STATE_LABEL, choiceKey, emptyAddress, giftBody, handleSearch, itemsText, mostOf, pickedLines, stockText,
} from '../lib/instagramGifts';
import { IgError, pageFoot, useReloadAfterPost } from './instagramWork';
import { Drawer, useToast } from './overlays';
import { BrandTag, Button, Card, Empty, ErrorState, Field, LoadingBlock, Pill } from './ui';

export function GiftOrdersPage({ brand, startRound, clearStart }) {
    const [page, setPage] = useState(0);
    const [form, setForm] = useState(startRound ? { round: startRound } : null);
    const canChange = useChangeable('instagram');
    const q = useApi(`/instagram/gift-orders${qs({ brand, page: page || undefined })}`);
    useReloadAfterPost(q);
    useEffect(() => { if (startRound) setForm({ round: startRound }); }, [startRound]);
    const close = () => { setForm(null); clearStart(); };
    if (q.error) return <IgError error={q.error} onRetry={q.reload} file={GIFT_SQL}/>;
    if (!q.data) return <LoadingBlock rows={6}/>;
    const d = q.data;
    return (<div className="layout-grid">
      <Card className="span-12" title="Gift orders" sub={`${d.total} test order${d.total === 1 ? '' : 's'} · nothing is sent to Amazon`}
        actions={canChange ? <Button variant="primary" size="sm" icon="plus" onClick={() => setForm({ round: '' })}>New gift order</Button> : null}
        foot={pageFoot({ page, total: d.total, size: d.page_size, onPage: setPage })}>
        {d.orders.length ? <OrdersTable orders={d.orders} canChange={canChange} onCancelled={q.reload}/>
          : <Empty icon="truck" title="No gift orders yet">Make a test order with New gift order, or with Send a gift on a round.</Empty>}
      </Card>
      {form && canChange ? <GiftForm key={form.round || 'new'} brand={brand} startRound={form.round} limits={d} onClose={close} onMade={() => { close(); setPage(0); q.reload(); }}/> : null}
    </div>);
}

function OrdersTable({ orders, canChange, onCancelled }) {
    const toast = useToast();
    const [busy, setBusy] = useState('');
    const cancel = async (o) => {
        setBusy(o.id);
        try { await api.post(`/instagram/gift-orders/${o.id}/cancel`, { version: o.version }); toast.ok(`${o.order_ref}: cancelled.`); onCancelled(); }
        catch (e) { toast.error(new Error(`${o.order_ref}: ${e.message}`)); }
        finally { setBusy(''); }
    };
    return (<div className="table-wrap"><table className="t compact ig-gift-t">
      <thead><tr><th>Order</th><th>For</th><th>Creator</th><th>Items</th><th>Speed</th><th>State</th><th>Made</th>{canChange ? <th aria-label="Actions"/> : null}</tr></thead>
      <tbody>{orders.map((o) => (<tr key={o.id}>
        <td className="mono small">{o.order_ref}</td>
        <td><BrandTag id={o.brand}/></td>
        <td className="ig-gift-wide" data-label="Creator">{o.handle ? `${handleText(o.handle)} · round ${o.round}` : <span className="muted">Removed creator</span>}</td>
        <td className="small ig-gift-wide" data-label="Items">{itemsText(o.items)}</td>
        <td className="small" data-label="Speed">{o.speed}</td>
        <td data-label="State"><Pill tone={o.state === 'cancelled' ? 'neutral' : 'info'}>{STATE_LABEL[o.state] ?? o.state}</Pill></td>
        <td className="small" data-label="Made">{fmtDateTime(o.created_at)}<br/><span className="muted">{o.created_by}</span></td>
        {canChange ? <td>{o.state === 'test' ? <Button size="xs" loading={busy === o.id} onClick={() => cancel(o)}>Cancel</Button> : null}</td> : null}
      </tr>))}</tbody>
    </table></div>);
}

/** The form for one gift order. Its id is made once when it opens, so a double click saves one order. */
function GiftForm({ brand, startRound, limits, onClose, onMade }) {
    const [id] = useState(newId);
    const [round, setRound] = useState(startRound);
    return (<Drawer title="New gift order (test)" onClose={onClose}>
      <div className="col" style={{ gap: 16, padding: '16px 18px 24px' }}>
        <p className="small" style={{ margin: 0 }}>Test mode: the order is checked as Amazon will check it and saved as a test. Nothing is sent to Amazon, the
          address and note are not kept, and the round&rsquo;s Gift sent date is not set.</p>
        {round ? <RoundGift key={round} id={id} roundId={round} limits={limits} onOtherRound={startRound ? null : () => setRound('')} onMade={onMade}/>
          : <RoundPicker brand={brand} onPick={setRound}/>}
      </div>
    </Drawer>);
}

/** Find the round by part of the creator's handle: one read once typing stops, open rounds only. */
function RoundPicker({ brand, onPick }) {
    const [typed, setTyped] = useState('');
    const [asked, setAsked] = useState('');
    useEffect(() => { const t = setTimeout(() => setAsked(handleSearch(typed)), SEARCH_WAIT_MS); return () => clearTimeout(t); }, [typed]);
    const q = useApi(asked ? `/instagram/gift-orders/rounds${qs({ brand, q: asked })}` : null, { remember: false });
    const rounds = asked ? q.data?.rounds ?? [] : [];
    return (<section className="col" style={{ gap: 8 }} aria-label="Gift round">
      <Field label="Gift round" hint="Type at least 2 letters of the creator's handle. Only open rounds are shown.">
        <input className="input" aria-label="Creator handle" placeholder="@handle" value={typed} onChange={(e) => setTyped(e.target.value)}/>
      </Field>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : null}
      {asked && q.data && !rounds.length ? <p className="small muted" style={{ margin: 0 }}>No open round for that handle.</p> : null}
      {rounds.length ? (<ul className="col" style={{ listStyle: 'none', padding: 0, margin: 0, gap: 4 }}>{rounds.map((r) => (<li key={r.id}>
        <button type="button" className="btn ghost" style={{ width: '100%', justifyContent: 'flex-start', gap: 8 }} onClick={() => onPick(r.id)}>
          <BrandTag id={r.brand}/> {handleText(r.handle)} · round {r.round} · {r.stage} · {r.prints} print{r.prints === 1 ? '' : 's'}
        </button></li>))}</ul>) : null}
    </section>);
}

function RoundGift({ id, roundId, limits, onOtherRound, onMade }) {
    const q = useApi(`/instagram/gift-orders/choices${qs({ round: roundId })}`, { remember: false });
    if (q.error) return (<><ErrorState error={q.error} onRetry={q.reload}/>{onOtherRound ? <Button onClick={onOtherRound}>Choose another round</Button> : null}</>);
    if (!q.data) return <LoadingBlock rows={5}/>;
    return <GiftFields id={id} data={q.data} limits={limits} onOtherRound={onOtherRound} onMade={onMade}/>;
}

function GiftFields({ id, data, limits, onOtherRound, onMade }) {
    const toast = useToast();
    const r = data.round;
    const [picked, setPicked] = useState({});
    const [speed, setSpeed] = useState(limits.default_speed);
    const [note, setNote] = useState('');
    const [address, setAddress] = useState(emptyAddress);
    const [saving, setSaving] = useState(false);
    const lines = pickedLines(data.choices, picked);
    const who = `${handleText(r.handle)} · round ${r.round}`;
    const make = async () => {
        setSaving(true);
        try {
            const out = await api.post('/instagram/gift-orders', giftBody({ id, roundId: r.id, lines, speed, note, address }));
            toast.ok(`${out.order.order_ref}: test order made. Nothing was sent to Amazon.`);
            if (out.history_written === false) toast.info(`${out.order.order_ref} is saved, but the round's history line was not written.`);
            onMade();
        } catch (e) { toast.error(new Error(`${who}: ${e.message}`)); }
        finally { setSaving(false); }
    };
    return (<div className="col" style={{ gap: 16 }}>
      <div className="row-wrap" style={{ gap: 8 }}>
        <BrandTag id={r.brand}/><b>{who}</b><Pill>{r.stage}</Pill>
        {onOtherRound ? <button type="button" className="link-btn" onClick={onOtherRound}>Choose another round</button> : null}
      </div>
      <Sizes choices={data.choices} picked={picked} setPicked={setPicked} limits={limits} lines={lines.length}/>
      <div className="form-grid">
        <Field label="Shipping speed"><select className="input" aria-label="Shipping speed" value={speed} onChange={(e) => setSpeed(e.target.value)}>
          {limits.speeds.map((s) => <option key={s} value={s}>{s}</option>)}</select></Field>
        <Field label="Note on the packing slip" full counter={{ n: note.length, max: limits.note_limit }} hint="Amazon prints it on the slip. It is checked, then not kept.">
          <textarea className="input" rows={3} aria-label="Note on the packing slip" autoComplete="off" value={note} onChange={(e) => setNote(e.target.value)}/></Field>
      </div>
      <fieldset className="form-grid" style={{ border: 0, padding: 0, margin: 0 }}>
        <legend className="label" style={{ marginBottom: 8 }}>Delivery address, United States only (checked, then not kept)</legend>
        {ADDRESS_FIELDS.map(([k, label]) => (<Field key={k} label={label} full={k === 'line1' || k === 'line2'}>
          <input className="input" aria-label={label} autoComplete="off" maxLength={limits.line_limit} value={address[k]}
            onChange={(e) => setAddress((a) => ({ ...a, [k]: e.target.value }))}/></Field>))}
      </fieldset>
      <div className="row-wrap" style={{ gap: 8 }}>
        <Button variant="primary" loading={saving} disabled={!lines.length || lines.length > limits.max_lines} onClick={make}>Make test order</Button>
        <span className="small muted">{lines.length ? `${lines.length} size${lines.length === 1 ? '' : 's'} chosen` : 'Choose at least one size.'}</span>
      </div>
    </div>);
}

/** Each size of the round's prints, one row per Amazon seller SKU, with a quantity only where Amazon holds it. */
function Sizes({ choices, picked, setPicked, limits, lines }) {
    if (!choices.length) return <Empty icon="truck" title="No prints on this round">Add the prints in the round&rsquo;s Prints sent first.</Empty>;
    const full = lines >= limits.max_lines;
    return (<section aria-label="Sizes" className="table-wrap"><table className="t compact ig-gift-t">
      <thead><tr><th>Print</th><th>Size</th><th>Seller SKU</th><th>Amazon stock</th><th className="num">Quantity</th></tr></thead>
      <tbody>{choices.map((c) => {
        const key = choiceKey(c);
        const most = mostOf(c, limits.max_each);
        const n = picked[key] ?? 0;
        return (<tr key={key}>
          <td className="ig-gift-wide">{c.product_title}</td><td data-label="Size">{c.size ?? '—'}</td>
          <td className="mono small" data-label="Seller SKU">{c.seller_sku ?? '—'}</td>
          <td className="small" data-label="Amazon stock">{most ? stockText(c) : <span className="muted">{stockText(c)}</span>}</td>
          <td className="num" data-label="Quantity"><select className="input" aria-label={`Quantity of ${c.product_title} ${c.size ?? ''}`} disabled={!most || (full && !n)} value={n}
            onChange={(e) => setPicked((p) => ({ ...p, [key]: Number(e.target.value) }))}>
            {Array.from({ length: most + 1 }, (_, i) => <option key={i} value={i}>{i || '—'}</option>)}</select></td>
        </tr>);
      })}</tbody>
    </table>{full ? <p className="small muted">At most {limits.max_lines} sizes in one gift order.</p> : null}</section>);
}
