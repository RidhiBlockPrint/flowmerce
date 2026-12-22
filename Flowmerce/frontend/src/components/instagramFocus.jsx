'use client';
/*
 * The month's focus, above "This week's ideas" on Instagram > Content while INSTAGRAM_CONTENT_ENGINE is on (owner,
 * 22 Dec 2026; docs/plans/instagram-content-planner-fixes.md, 3.1): what each store has coming, the products to push and
 * how many posts the team can film a week. Everything in it is optional.
 *
 *   MonthFocus   one part per store the top bar shows: the month its next ideas are for, with arrows to the other months
 *                that came with the page, and which days those ideas are for (or why there are none). It asks nothing
 *                itself: its data comes with Content's one request (`engine.stores`).
 *   "Set focus"  the three fields in a dialog, so the board's own refresh never takes away what is being typed. It keeps the
 *                month and version it was opened with: a colleague's save meanwhile is refused, never written over.
 *   "Write ideas again"  one store's ideas anew from the study already paid for, after a change; asks first, with the
 *                cost. Ideas somebody changed stay.
 * A save that failed, also because somebody saved first, is a toast naming the store and month and keeps the dialog
 * open. A focus that cannot be read, or whose SQL file is not run, is listed under Updates; the ideas still come.
 */
import { useState } from 'react';
import { api } from '../lib/api';
import { useChangeable } from '../lib/app';
import { BRAND_NAME } from '../lib/instagramCreators';
import { focusFacts, monthName, needsProducts, nextIdeas } from '../lib/instagram';
import { BestSellers } from './instagramBestSellers';
import { Products } from './instagramPost';
import { Notice } from './notices';
import { ConfirmDialog, Dialog, useToast } from './overlays';
import { BrandTag, Button, Card, Field } from './ui';

export function MonthFocus({ engine, reload }) {
    const [open, setOpen] = useState(null);   // { kind: 'focus' | 'again', brand, focus }: the focus as it was when opened
    const close = () => setOpen(null);
    const done = () => { close(); reload(); };
    return (<>
      {engine.no_focus ? <Notice tone="warn" title="The month's focus cannot be used now.">{engine.no_focus} The ideas are written without it.</Notice>
        : <StoresFocus engine={engine} onOpen={setOpen}/>}
      {open?.kind === 'focus' ? <FocusForm brand={open.brand} focus={open.focus} onClose={close} onSaved={done}/> : null}
      {open?.kind === 'again' ? <WriteAgain brand={open.brand} budget={engine.budget} onClose={close} onStarted={done}/> : null}
    </>);
}

function StoresFocus({ engine, onOpen }) {
    return (<Card className="ig-focus" title="Month's focus" sub="What the next ideas should serve. Everything here is optional.">
      <div className="ig-focus-stores">
        {Object.entries(engine.stores).map(([brand, store]) => <StoreFocus key={brand} brand={brand} store={store} engine={engine} onOpen={onOpen}/>)}
      </div>
    </Card>);
}

function StoreFocus({ brand, store, engine, onOpen }) {
    const canChange = useChangeable('instagram');
    const [month, setMonth] = useState(null);   // null: the month the next ideas are for
    const at = Math.max(0, store.focus.findIndex((f) => f.month === (month ?? store.month)));
    const focus = store.focus[at];
    const go = (by) => setMonth(store.focus[at + by].month);
    const facts = focusFacts(focus);
    return (<section aria-label={`${BRAND_NAME[brand]}: month's focus`}>
      <div className="ig-focus-head">
        <BrandTag id={brand}/>
        <Button size="sm" variant="ghost" iconOnly icon="chevronLeft" aria-label="Earlier month" disabled={!at} onClick={() => go(-1)}/>
        <h3>{monthName(focus.month)}</h3>
        <Button size="sm" variant="ghost" iconOnly icon="chevronRight" aria-label="Later month" disabled={at === store.focus.length - 1} onClick={() => go(1)}/>
      </div>
      {facts.length ? <dl>{facts.map(([label, words]) => <div key={label}><dt>{label}</dt><dd>{words}</dd></div>)}</dl>
        : <p className="muted">No focus for {monthName(focus.month)} yet.</p>}
      {needsProducts(focus) ? <p className="ig-focus-hint">{NEEDS_PRODUCTS}</p> : null}
      <p className="small muted">{nextIdeas(store)}</p>
      {canChange ? (<div className="row-wrap" style={{ gap: 6 }}>
        <Button size="sm" icon="edit" onClick={() => onOpen({ kind: 'focus', brand, focus })}>{facts.length ? 'Change focus' : 'Set focus'}</Button>
        {engine.studied ? <Button size="sm" variant="ghost" icon="refresh" disabled={engine.running} onClick={() => onOpen({ kind: 'again', brand })}>Write ideas again</Button> : null}
      </div>) : null}
    </section>);
}

const NEEDS_PRODUCTS = 'Choose the products too: without one Flowmerce cannot use this. For a launch, add them once they are in the shop, about three weeks before.';

function FocusForm({ brand, focus, onClose, onSaved }) {
    const toast = useToast();
    const [draft, setDraft] = useState({ coming: focus.coming, products: focus.products, posts_a_week: focus.posts_a_week ?? '' });
    const [saving, setSaving] = useState(false);
    const set = (k, v) => setDraft((x) => ({ ...x, [k]: v }));
    const name = `${BRAND_NAME[brand]}, ${monthName(focus.month)}`;
    const save = async () => {
        setSaving(true);
        try {
            await api.put('/instagram/focus', { brand, month: focus.month, version: focus.version, ...draft });
            toast.ok(`Focus saved: ${name}.`);
            onSaved();
        }
        catch (e) { toast.error(new Error(`Focus of ${name}: ${e.message}`)); setSaving(false); }
    };
    return (<Dialog title={`Focus: ${monthName(focus.month)}`} sub={BRAND_NAME[brand]} onClose={onClose} wide footer={<>
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" icon="check" loading={saving} disabled={saving} onClick={save}>Save focus</Button>
      </>}>
      <div className="col" style={{ gap: 12 }}>
        <Field label="What is coming" counter={{ n: draft.coming.length, max: 1000 }}>
          <textarea className="input" aria-label="What is coming" rows={3} maxLength={1000} placeholder="New quilt range from 8 February" value={draft.coming} onChange={(e) => set('coming', e.target.value)} data-autofocus/></Field>
        <Products brand={brand} value={draft.products} label="Products to push (up to 10)" onChange={(v) => set('products', v)}
          more={<BestSellers brand={brand} chosen={draft.products} onAdd={(x) => setDraft((d) => ({ ...d, products: [...d.products, x] }))}/>}/>
        {needsProducts(draft) ? <p className="ig-focus-hint">{NEEDS_PRODUCTS}</p> : null}
        <Field label="Posts to film a week" hint="0 to 7. Empty: one for every day of the weekly series.">
          <input className="input" type="number" min={0} max={7} step={1} style={{ width: 96 }} aria-label="Posts to film a week" value={draft.posts_a_week} onChange={(e) => set('posts_a_week', e.target.value)}/></Field>
        <p className="small muted">Offers and prices stay with people: Flowmerce never writes one, even when it is named here. Ideas already written do not change until you press Write ideas again.</p>
      </div>
    </Dialog>);
}

/** Ask before spending: what one store's new list costs at most, and what happens to the ideas shown. */
function WriteAgain({ brand, budget, onClose, onStarted }) {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const start = async () => {
        setBusy(true);
        try { await api.post('/instagram/content/write-again', { brand }); toast.ok(`Writing ${BRAND_NAME[brand]}'s ideas again: about 3 minutes.`); onStarted(); }
        catch (e) { toast.error(new Error(`${BRAND_NAME[brand]}: ${e.message}`)); setBusy(false); }
    };
    return (<ConfirmDialog title={`Write ${BRAND_NAME[brand]}'s ideas again?`} confirmLabel="Write again" busy={busy} onConfirm={start} onClose={onClose}>
      <p>This costs up to ${budget.ideas_usd.toFixed(2)} of Claude, from the study already read this week. This week has used ${budget.spent_usd.toFixed(2)} of its ${budget.limit_usd.toFixed(2)}.</p>
      <p>New ideas take the place of this store's ideas nobody has changed. Ideas you changed or commented on stay, and so do the other store's.</p>
    </ConfirmDialog>);
}
