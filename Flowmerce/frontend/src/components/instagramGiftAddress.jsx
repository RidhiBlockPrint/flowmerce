'use client';
/*
 * A gift round's private address link (owner, 22 Dec 2026; docs/plans/instagram-gift-go-live.md 2.2), while
 * INSTAGRAM_GIFT_ADDRESS_LINK is on: Copy address link, New link, and Address received. The team sends the link to the
 * creator themselves. The link is shown once, when it is made: only its fingerprint is stored, so it cannot be shown
 * again. The address itself is not here; it fills the gift form (instagramGifts.jsx). A link that could not be made
 * fails loudly, naming the round; one that could not be copied stays on the screen to copy by hand.
 */
import { useState } from 'react';
import { api } from '../lib/api';
import { useChangeable } from '../lib/app';
import { fmtDay } from '../lib/format';
import { addressLink } from '../lib/giftAddress.mjs';
import { handleText } from '../lib/instagramCreators';
import { giftable } from '../lib/instagramGifts';
import { ConfirmDialog, useToast } from './overlays';
import { Button } from './ui';

const STATE_TEXT = {
    no_table: () => 'The address-link table is not in the database yet: run new-database-sql/instagram_gift_address.sql in Supabase, then reload.',
    none: () => 'No link yet. The creator fills in their own address, without signing in, and it fills the gift form.',
    waiting: (at) => `Link made, no address yet. It works until ${fmtDay(at)}.`,
    expired: () => 'The link ran out before an address came. Make a new one.',
    received: (at) => `Address received ${fmtDay(at)}. It fills the gift form, and is deleted once Amazon has the gift.`,
};
const ASK_FIRST = {
    waiting: 'The link you already made stops working.',
    received: 'The address already received is deleted, and the creator has to send it again.',
};

export function AddressLink({ round, link, onMade, onFailed }) {
    const toast = useToast();
    const canChange = useChangeable('instagram');
    const [url, setUrl] = useState('');
    const [asking, setAsking] = useState(false);
    const [busy, setBusy] = useState(false);
    if (!link || (link.state === 'none' && !giftable(round))) return null;
    const make = async () => {
        setBusy(true);
        try {
            const out = await api.post('/instagram/gift-orders/address-link', { collab_id: round.id, replace_received: link.state === 'received' });
            const made = addressLink(window.location.origin, process.env.NEXT_PUBLIC_BASE_PATH, out.secret);
            setUrl(made);
            await copy(made, toast);
            onMade(out.address_link);
        } catch (e) {
            toast.error(new Error(`${handleText(round.handle)} · round ${round.round}: ${e.message}`));
            setUrl('');   // the earlier link may already have stopped: show what is stored now
            onFailed();
        }
        finally { setBusy(false); setAsking(false); }
    };
    return (<section aria-label="Delivery address" className="col" style={{ gap: 6 }}>
      <h3 className="card-title">Delivery address</h3>
      <p className="small" style={{ margin: 0 }}>{STATE_TEXT[link.state](link.at)}</p>
      {url ? (<div className="row" style={{ gap: 8 }}>
        <input className="input sm" readOnly aria-label="Private address link" value={url} onFocus={(e) => e.target.select()} style={{ flex: 1, minWidth: 0 }}/>
        <Button size="sm" onClick={() => copy(url, toast)}>Copy</Button>
      </div>) : null}
      {canChange && giftable(round) && link.state !== 'no_table' ? (<div><Button size="sm" icon="link" loading={busy} disabled={busy} onClick={() => (ASK_FIRST[link.state] ? setAsking(true) : make())}>
        {link.state === 'none' ? 'Copy address link' : 'New link'}</Button></div>) : null}
      {asking ? (<ConfirmDialog title="Make a new address link?" confirmLabel="Make new link" busy={busy} onConfirm={make} onClose={() => setAsking(false)}>
        <p className="small">{ASK_FIRST[link.state]}</p></ConfirmDialog>) : null}
    </section>);
}

export async function copy(text, toast, done = 'Link copied. Send it to the creator yourself.') {
    try { await navigator.clipboard.writeText(text); toast.ok(done); }
    catch { toast.info('The link is ready, but the browser did not copy it. Copy it from the box.'); }
}
