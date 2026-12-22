'use client';
/*
 * Instagram > Gift orders (owner, 21 and 22 Dec 2026; docs/plans/instagram-gift-orders.md, instagram-gift-go-live.md):
 * the social media team sends a creator's gift through Amazon MCF. The server says which of two modes is on:
 *   test_mode     a test order is checked and saved, nothing goes to Amazon, the round's Gift sent stays empty (M1);
 *   otherwise     Send gift to Amazon places a real order, after a last check that shows what it costs.
 * ask_amazon adds Amazon's stock now and Compare speeds in either mode (instagramGiftSend.jsx).
 *
 *   GiftOrdersPage  the brand's gift orders (both on All), 15 a page: one request on open. Full access sees
 *                   "New gift order" and what can still be done with an order.
 *                   With INSTAGRAM_GIFT_RESULTS on, the period's totals stand on top (instagramGiftResults.jsx).
 *   GiftForm        opens over the page, from New gift order, from a round's Send a gift (?gift_round=<id>), or from
 *                   Correct and send: the round (found by part of the handle, asked once typing stops), each size of
 *                   its prints with Amazon's stock, the quantity, the packing-slip note, a US address and the speed.
 * The address and the note stay in the open form only. An address the creator sent through their private link
 * (instagramGiftAddress.jsx) fills the boxes. Saves fail loudly (a toast naming the round or the order
 * number); the button is disabled while saving. Stock that cannot be read now falls back to the stored figure.
 */
import { useEffect, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useChangeable } from '../lib/app';
import { fmtDateTime } from '../lib/format';
import { newId } from '../lib/instagram';
import { handleText } from '../lib/instagramCreators';
import { DEFAULT_PERIOD } from '../lib/instagramGiftResults';
import {
    ADDRESS_FIELDS, GIFT_SQL, SEARCH_WAIT_MS, STATES, canCorrect, choiceKey, giftBody, handleSearch, itemsText, linkText, moneyText, mostOf, pickedLines,
    quoteKey, startAddress, stateOf, stockText, withStockNow,
} from '../lib/instagramGifts';
import { GiftTotals, NoLink } from './instagramGiftResults';
import { GiftActions, SendGift, Speeds, Tracking } from './instagramGiftSend';
import { IgError, pageFoot, useReloadAfterPost } from './instagramWork';
import { Drawer, useToast } from './overlays';
import { BrandTag, Button, Card, Empty, ErrorState, Field, LoadingBlock, Pill } from './ui';

export function GiftOrdersPage({ brand, startRound, clearStart }) {
    const [page, setPage] = useState(0);
    const [form, setForm] = useState(startRound ? { round: startRound } : null);
    const canChange = useChangeable('instagram');
    const [period, setPeriod] = useState(DEFAULT_PERIOD);
    const q = useApi(`/instagram/gift-orders${qs({ brand, page: page || undefined, days: period === DEFAULT_PERIOD ? undefined : period })}`);
    useReloadAfterPost(q);
    useEffect(() => { if (startRound) setForm({ round: startRound }); }, [startRound]);
    const close = () => { setForm(null); clearStart(); };
    if (q.error) return <IgError error={q.error} onRetry={q.reload} file={GIFT_SQL}/>;
    if (!q.data) return <LoadingBlock rows={6}/>;
    const d = q.data;
    return (<div className="layout-grid">
      {d.totals ? <GiftTotals totals={d.totals} period={period} setPeriod={setPeriod} brand={brand} onChanged={q.reload}/> : null}
      <Card className="span-12" title="Gift orders" sub={`${d.total} ${d.test_mode ? 'test ' : ''}order${d.total === 1 ? '' : 's'} · ${d.test_mode ? 'nothing is sent to Amazon' : 'sent by Amazon from our stock there'}`}
        actions={canChange ? <Button variant="primary" size="sm" icon="plus" onClick={() => setForm({ round: '' })}>New gift order</Button> : null}
        foot={pageFoot({ page, total: d.total, size: d.page_size, onPage: setPage })}>
        {d.orders.length ? <OrdersTable orders={d.orders} canChange={canChange} onChanged={q.reload} onCorrect={(o) => setForm({ round: o.collab_id, correct: o })}/>
          : <Empty icon="truck" title="No gift orders yet">{d.test_mode ? 'Make a test order' : 'Send a gift'} with New gift order, or with Send a gift on a round.</Empty>}
      </Card>
      {form && canChange ? <GiftForm key={form.correct?.id || form.round || 'new'} brand={brand} startRound={form.round} correct={form.correct} limits={d} onClose={close} onMade={() => { close(); setPage(0); q.reload(); }}/> : null}
    </div>);
}

function OrdersTable({ orders, canChange, onChanged, onCorrect }) {
    return (<div className="table-wrap"><table className="t compact ig-gift-t">
      <thead><tr><th>Order</th><th>For</th><th>Creator</th><th>Items</th><th>Speed</th><th>State</th><th className="num">Worth</th><th>Made</th>{canChange ? <th aria-label="Actions"/> : null}</tr></thead>
      <tbody>{orders.map((o) => (<tr key={o.id}>
        <td className="mono small">{o.order_ref}</td>
        <td><BrandTag id={o.brand}/></td>
        <td className="ig-gift-wide" data-label="Creator">{o.handle ? `${handleText(o.handle)} · round ${o.round}` : <span className="muted">Removed creator</span>}</td>
        <td className="small ig-gift-wide ig-gift-items" data-label="Items">{itemsText(o.items)}</td>
        <td className="small" data-label="Speed">{o.speed}</td>
        <td className="small" data-label="State"><StatePill order={o}/>{o.reason ? <div className="muted">{o.reason}</div> : null}<Tracking order={o}/>{o.link_missing ? <NoLink order={o}/> : null}</td>
        <td className="num small" data-label="Worth" title="Products at Amazon's price, plus Amazon's fee">{moneyText(o.worth_cents, o.currency)}</td>
        <td className="small" data-label="Made">{fmtDateTime(o.created_at)}<br/><span className="muted">{o.created_by}</span></td>
        {canChange ? <td className="ig-gift-wide"><GiftActions order={o} onChanged={onChanged} onCorrect={onCorrect}/></td> : null}
      </tr>))}</tbody>
    </table></div>);
}

function StatePill({ order }) {
    const [label, tone] = STATES[stateOf(order)] ?? [stateOf(order), 'neutral'];
    return <Pill tone={tone}>{label}</Pill>;
}

/** The form for one gift order. Its id is made once when it opens, so a double click makes one order; correcting a gift
 *  that was not sent keeps its id, and so its number. */
function GiftForm({ brand, startRound, correct, limits, onClose, onMade }) {
    const [newOne] = useState(newId);
    const [round, setRound] = useState(startRound);
    const title = correct ? `Correct ${correct.order_ref}` : `New gift order${limits.test_mode ? ' (test)' : ''}`;
    return (<Drawer title={title} onClose={onClose}>
      <div className="col" style={{ gap: 16, padding: '16px 18px 24px' }}>
        <p className="small" style={{ margin: 0 }}>{limits.test_mode ? TEST_TEXT : REAL_TEXT}</p>
        {round ? <RoundGift key={round} id={correct?.id ?? newOne} correct={correct} roundId={round} limits={limits} onOtherRound={startRound ? null : () => setRound('')} onMade={onMade}/>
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

const TEST_TEXT = 'Test mode: the order is checked as Amazon will check it and saved as a test. Nothing is sent to Amazon, the address and note are not kept, and the round’s Gift sent date is not set.';
const REAL_TEXT = 'This sends a real gift: Amazon packs it, ships it and charges its fee. The address and note are deleted here once Amazon has the order.';

function RoundGift({ id, correct, roundId, limits, onOtherRound, onMade }) {
    const q = useApi(`/instagram/gift-orders/choices${qs({ round: roundId })}`, { remember: false });
    if (q.error) return (<><ErrorState error={q.error} onRetry={q.reload}/>{onOtherRound ? <Button onClick={onOtherRound}>Choose another round</Button> : null}</>);
    if (!q.data) return <LoadingBlock rows={5}/>;
    return <GiftFields id={id} correct={correct} data={q.data} limits={limits} onOtherRound={onOtherRound} onMade={onMade}/>;
}

function GiftFields({ id, correct, data, limits, onOtherRound, onMade }) {
    const toast = useToast();
    const r = data.round;
    const [picked, setPicked] = useState(() => Object.fromEntries((correct?.items ?? []).map((x) => [choiceKey(x), x.quantity])));
    const [speed, setSpeed] = useState(correct?.speed ?? limits.default_speed);
    const [quote, setQuote] = useState(null);
    const stock = useApi(limits.ask_amazon ? `/instagram/gift-orders/stock${qs({ round: r.id })}` : null, { remember: false });
    const choices = withStockNow(data.choices, stock.data?.stock);
    const [note, setNote] = useState('');
    const [address, setAddress] = useState(() => startAddress(data.address_link));
    const [saving, setSaving] = useState(false);
    const lines = pickedLines(choices, picked).map((x) => ({ ...x, quantity: Math.min(x.quantity, mostOf(choices.find((c) => choiceKey(c) === choiceKey(x)), limits.max_each)) }))
        .filter((x) => x.quantity > 0);
    const shownQuote = quote?.key === quoteKey(lines, address) ? quote : null;
    const body = giftBody({ id, roundId: r.id, lines, speed, note, address });
    const who = `${handleText(r.handle)} · round ${r.round}`;
    const make = async () => {
        setSaving(true);
        try {
            const out = await api.post('/instagram/gift-orders', body);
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
      {stock.data?.why || stock.error ? <p className="small muted" style={{ margin: 0 }}>Amazon&rsquo;s stock now could not be read ({stock.data?.why ?? stock.error.message}). The last stored figures are shown.</p> : null}
      <Sizes choices={choices} picked={picked} setPicked={setPicked} limits={limits} lines={lines.length}/>
      <div className="form-grid">
        {limits.ask_amazon ? null : <Field label="Shipping speed"><select className="input" aria-label="Shipping speed" value={speed} onChange={(e) => setSpeed(e.target.value)}>
          {limits.speeds.map((s) => <option key={s} value={s}>{s}</option>)}</select></Field>}
        <Field label="Note on the packing slip" full counter={{ n: note.length, max: limits.note_limit }} hint={`Amazon prints it on the slip.${limits.test_mode ? ' It is checked, then not kept.' : ''}`}>
          <textarea className="input" rows={3} aria-label="Note on the packing slip" autoComplete="off" value={note} onChange={(e) => setNote(e.target.value)}/></Field>
      </div>
      <fieldset className="form-grid" style={{ border: 0, padding: 0, margin: 0 }}>
        <legend className="label" style={{ marginBottom: 8 }}>Delivery address, United States only{limits.test_mode ? ' (checked, then not kept)' : ''}</legend>
        {linkText(data.address_link) ? <p className="small muted" style={{ margin: 0, gridColumn: '1 / -1' }}>{linkText(data.address_link)}</p> : null}
        {ADDRESS_FIELDS.map(([k, label]) => (<Field key={k} label={label} full={k === 'line1' || k === 'line2'}>
          <input className="input" aria-label={label} autoComplete="off" maxLength={limits.field_limits[k]} value={address[k]}
            onChange={(e) => setAddress((a) => ({ ...a, [k]: e.target.value }))}/></Field>))}
      </fieldset>
      {limits.ask_amazon ? <Speeds body={body} who={who} quote={shownQuote} speed={speed} setSpeed={setSpeed}
        onQuote={(q) => setQuote({ ...q, key: quoteKey(lines, address) })}/> : null}
      {limits.test_mode ? (<div className="row-wrap" style={{ gap: 8 }}>
        <Button variant="primary" loading={saving} disabled={!lines.length || lines.length > limits.max_lines} onClick={make}>Make test order</Button>
        <span className="small muted">{lines.length ? `${lines.length} size${lines.length === 1 ? '' : 's'} chosen` : 'Choose at least one size.'}</span>
      </div>) : <SendGift body={body} who={who} choices={choices} quote={shownQuote} earlier={data.earlier} typedCost={data.ask_same_gift ? { cents: data.typed_cents } : null}
        onAnswer={(order) => { if (canCorrect(order)) setQuote(null); else onMade(); }}/>}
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
