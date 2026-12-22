'use client';
/*
 * Instagram > Gift orders, the parts that ask Amazon (owner, 22 Dec 2026; docs/plans/instagram-gift-go-live.md, part 1):
 *   Speeds       Compare speeds: Amazon's fee and arrival per speed for these sizes to this address; one is chosen.
 *   SendGift     a price typed where Amazon gives none, the last check, and Send gift to Amazon.
 *   GiftActions  what can still be done with a listed gift: Correct and send, Send again (unchanged), Cancel.
 *   Tracking     each parcel's number, linked where the carrier has a page for it.
 * No quote, no send (L4). The server claims the order before Amazon is asked, so a double click, a second person or a
 * page that lost its answer never sends a gift twice; the form's id stays the same for that. Everything here fails
 * loudly, in a toast that names the round or the order number.
 */
import { useState } from 'react';
import { api } from '../lib/api';
import { arrivalText, canCancel, canCorrect, choiceKey, itemsText, moneyText, typedCents, unpriced, valueCents } from '../lib/instagramGifts';
import { SameGift } from './instagramGiftResults';
import { ConfirmDialog, useToast } from './overlays';
import { Button, Field } from './ui';

export function Speeds({ body, who, quote, speed, setSpeed, onQuote }) {
    const toast = useToast();
    const [asking, setAsking] = useState(false);
    const compare = async () => {
        setAsking(true);
        try { onQuote(await api.post('/instagram/gift-orders/speeds', body)); }
        catch (e) { toast.error(new Error(`${who}: ${e.message}`)); }
        finally { setAsking(false); }
    };
    return (<section className="col" style={{ gap: 8 }} aria-label="Shipping speed">
      <div className="row-wrap" style={{ gap: 8 }}>
        <Button loading={asking} disabled={!body.items.length} onClick={compare}>Compare speeds</Button>
        <span className="small muted">{quote ? 'Choose a speed.' : 'Amazon’s fee and arrival for these sizes to this address. Changing either needs a new comparison.'}</span>
      </div>
      {quote ? (<div className="table-wrap"><table className="t compact ig-gift-t">
        <thead><tr><th>Speed</th><th className="num">Amazon&rsquo;s fee</th><th>Arrives</th></tr></thead>
        <tbody>{quote.speeds.map((s) => (<tr key={s.speed}>
          <td className="ig-gift-wide"><label className="row-wrap" style={{ gap: 8 }}><input type="radio" name="gift-speed" checked={speed === s.speed} disabled={!s.ok}
            onChange={() => setSpeed(s.speed)}/>{s.speed}</label></td>
          <td className="num" data-label="Amazon’s fee">{s.ok ? moneyText(s.fee_cents, s.currency) : '—'}</td>
          <td className="small" data-label="Arrives">{s.ok ? arrivalText(s) : <span className="muted">{s.why}</span>}</td>
        </tr>))}</tbody>
      </table></div>) : null}
    </section>);
}

export function SendGift({ body, who, choices, quote, earlier, typedCost, onAnswer }) {
    const toast = useToast();
    const [same, setSame] = useState(null); // whether the round's typed gift cost is this gift; asked once, before sending
    const [typed, setTyped] = useState({});
    const [checking, setChecking] = useState(false);
    const [sending, setSending] = useState(false);
    const [others, setOthers] = useState([]);
    const seen = [...new Set([...(earlier ?? []), ...others])]; // named in the last check, so the server lets this one go
    const offer = quote?.speeds.find((s) => s.speed === body.speed && s.ok);
    const missing = quote ? unpriced(body.items, quote.prices) : [];
    const value = valueCents(body.items, quote?.prices, typed);
    const items = body.items.map((x) => { const c = choices.find((y) => choiceKey(y) === choiceKey(x)); return { product: c.product_title, size: c.size, quantity: x.quantity }; });
    const send = async () => {
        setSending(true);
        try {
            const prices = Object.fromEntries(missing.map((sku) => [sku, (typedCents(typed[sku]) / 100).toFixed(2)]));
            const out = await api.post('/instagram/gift-orders/send', { ...body, shown_fee_cents: offer.fee_cents, typed_prices: prices, seen_gifts: seen, ...(typedCost ? { typed_cost_same: same } : {}) });
            setOthers((o) => [...o, ...(out.other_gifts ?? [])]);
            sayAnswer(toast, out);
            onAnswer(out.order);
        } catch (e) { toast.error(new Error(`${who}: ${e.message} If you are not sure it was sent, press Send again here: it is never sent twice.`)); }
        finally { setSending(false); setChecking(false); }
    };
    const why = !body.items.length ? 'Choose at least one size.' : !quote ? 'Compare speeds first.' : !offer ? 'Choose a speed Amazon can ship.'
        : value === null ? 'Type the missing price.' : !body.note.trim() ? 'Write the note for the packing slip.' : '';
    const a = body.address;
    return (<section className="col" style={{ gap: 12 }} aria-label="Send">
      {missing.length ? (<div className="form-grid">{missing.map((sku) => (<Field key={sku} label={`Price of ${sku}`} hint="Amazon gave no price for this size. Type what one costs on Amazon.">
        <input className="input" aria-label={`Price of ${sku}`} inputMode="decimal" placeholder="24.50" value={typed[sku] ?? ''} onChange={(e) => setTyped((t) => ({ ...t, [sku]: e.target.value }))}/>
      </Field>))}</div>) : null}
      <div className="row-wrap" style={{ gap: 8 }}>
        <Button variant="primary" disabled={!!why} onClick={() => setChecking(true)}>Check and send</Button>
        <span className="small muted">{why || `Worth ${moneyText(value + offer.fee_cents, offer.currency)} with Amazon’s fee`}</span>
      </div>
      {checking ? (<ConfirmDialog title="Send this gift?" confirmLabel="Send gift to Amazon" busy={sending} blocked={!!typedCost && same === null} onConfirm={send} onClose={() => setChecking(false)}>
        <p style={{ margin: 0 }}><b>Amazon will pack and ship this, and charge its fee.</b></p>
        <OtherGifts seen={seen}/>
        <dl className="ig-gift-check">
          <dt>Creator</dt><dd>{who}</dd>
          <dt>Gift</dt><dd>{itemsText(items)}</dd>
          <dt>To</dt><dd>{[a.name, a.line1, a.line2, `${a.city}, ${a.state.toUpperCase()} ${a.zip}`].filter(Boolean).join(', ')}</dd>
          <dt>Speed</dt><dd>{body.speed}, arrives {arrivalText(offer)}</dd>
          <dt>Products</dt><dd>{moneyText(value, offer.currency)}</dd>
          <dt>Amazon&rsquo;s fee</dt><dd>{moneyText(offer.fee_cents, offer.currency)}</dd>
          <dt>Worth</dt><dd><b>{moneyText(value + offer.fee_cents, offer.currency)}</b></dd>
        </dl>
        {typedCost ? <SameGift cents={typedCost.cents} value={same} onAnswer={setSame}/> : null}
      </ConfirmDialog>) : null}
    </section>);
}

function OtherGifts({ seen }) {
    return seen.length ? <p style={{ margin: 0 }}><b>This round already has a gift: {seen.join(', ')}.</b> Send another only if you mean to.</p> : null;
}

/** The server's own words: green only when Amazon has the gift. */
function sayAnswer(toast, { order, message, sent }) {
    if (sent) toast.ok(message);
    else if (order.state === 'not_sent' || order.state === 'problem') toast.error(new Error(message));
    else if (message) toast.info(message);
}

const ASKS = {
    cancel: { title: 'Cancel this gift?', button: 'Cancel gift', danger: true, text: 'Amazon is asked to stop it. That works only until Amazon starts packing.' },
    again: { title: 'Send this gift again?', button: 'Send again', text: 'The same gift goes to the same address under the same number, so it cannot arrive twice. Flowmerce first looks whether Amazon has it after all.' },
};

export function GiftActions({ order: o, onChanged, onCorrect }) {
    const toast = useToast();
    const [ask, setAsk] = useState('');
    const [busy, setBusy] = useState(false);
    const [others, setOthers] = useState([]);
    const act = async (what) => {
        setBusy(true);
        try {
            const again = what === 'again';
            const out = await api.post(`/instagram/gift-orders/${o.id}/${again ? 'send-again' : 'cancel'}`, { version: o.version, ...(again ? { shown_fee_cents: o.fee_cents, seen_gifts: others } : {}) });
            setOthers((x) => [...x, ...(out.other_gifts ?? [])]);
            if (o.mode === 'test') toast.ok(`${o.order_ref}: cancelled.`);
            else if (again) sayAnswer(toast, out);
            else toast.info(out.message || `${o.order_ref}: nothing to change.`);
            onChanged();
        } catch (e) {
            toast.error(new Error(`${o.order_ref}: ${e.message}`));
            onChanged(); // a refusal can change the order too, such as a late one found being packed
        } finally { setBusy(false); setAsk(''); }
    };
    const words = ASKS[ask];
    return (<div className="row-wrap" style={{ gap: 6 }}>
      {canCorrect(o) ? <Button size="xs" onClick={() => onCorrect(o)}>Correct and send</Button> : null}
      {o.state === 'not_sent' && o.locked ? <Button size="xs" onClick={() => setAsk('again')}>Send again</Button> : null}
      {canCancel(o) ? <Button size="xs" loading={busy && !ask} onClick={() => (o.mode === 'test' ? act('cancel') : setAsk('cancel'))}>Cancel</Button> : null}
      {words ? (<ConfirmDialog title={words.title} confirmLabel={words.button} danger={words.danger} busy={busy} onConfirm={() => act(ask)} onClose={() => setAsk('')}>
        <p style={{ margin: 0 }}><b>{o.order_ref}</b>: {itemsText(o.items)}</p>
        {ask === 'again' ? <OtherGifts seen={others}/> : null}
        <p style={{ margin: 0 }}>{words.text}{ask === 'again' ? ` Amazon’s fee was ${moneyText(o.fee_cents, o.currency)}; if it is higher now, nothing is sent and the new fee is shown.` : ''}</p>
      </ConfirmDialog>) : null}
    </div>);
}

export function Tracking({ order }) {
    return (order.parcels ?? []).map((p) => (<div key={p.tracking_number ?? 'none'} className="mono">
      {p.url ? <a href={p.url} target="_blank" rel="noreferrer">{p.tracking_number}</a> : `${p.carrier ?? ''} ${p.tracking_number ?? 'no tracking number yet'}`}
    </div>));
}
