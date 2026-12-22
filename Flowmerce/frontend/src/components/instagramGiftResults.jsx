'use client';
/*
 * Instagram > Gift orders, what gifts cost and brought in (owner, 22 Dec 2026, "build part 4";
 * docs/plans/instagram-gift-go-live.md, 2.5 and 2.6), while INSTAGRAM_GIFT_RESULTS is on:
 *   GiftTotals     on top of Gift orders: gifts sent in the period, products, Amazon's fees and the worth. It comes with the
 *                  page's one request. Results by creator is read only when opened; the report opens in a drawer.
 *   ReportDrawer   the weekly Attribution report: upload, the names that hold no gift number, and the saved reports.
 *   NoLink         in the list, a gift that shipped without its Amazon link; it opens the round.
 *   RoundGifts     in a round's panel: its real gifts, each one's Amazon link to paste and copy, its sales, the result, and
 *                  whether a gift cost typed by hand is the same gift.
 *   SameGift       that same question in the last check before a gift is sent.
 * Amounts show to Full access only; the server empties them for everybody else. Saves fail loudly, in a toast that names the
 * gift, the round or the days. Figures that cannot be read say so in their place; the rest of the page still works.
 */
import { useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useChangeable } from '../lib/app';
import { fmtDateTime, fmtDay, fmtInt } from '../lib/format';
import { IG_ROWS } from '../lib/instagram';
import { PERIODS, handleText } from '../lib/instagramCreators';
import { BRAND_NAMES, RESULTS_SQL, leftOutText, linkSalesText, resultOf, showsProfit, totalsNotes, uploadProblem, uploadedText, usd } from '../lib/instagramGiftResults';
import { STATES } from '../lib/instagramGifts';
import { useSearchParams } from '../lib/nav';
import { copy } from './instagramGiftAddress';
import { pageFoot } from './instagramWork';
import { Notice } from './notices';
import { ConfirmDialog, Drawer, useToast } from './overlays';
import { BrandTag, Button, Card, Empty, ErrorState, Field, LoadingBlock, Paged, Pill } from './ui';

const TONE = { neg: { color: 'var(--crit)' }, pos: { color: 'var(--ok)' }, muted: { color: 'var(--muted)' } };

/** Run one save: busy while it goes, a toast that names `what` when it fails; true when it was saved. */
function useSave() {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const save = async (what, call, ok) => {
        setBusy(true);
        try {
            const out = await call();
            toast.ok(typeof ok === 'function' ? ok(out) : ok);
            if (out?.history_written === false) toast.info(`${what}: saved, but the round's history line was not written.`);
            return true;
        } catch (e) { toast.error(new Error(`${what}: ${e.message}`)); return false; }
        finally { setBusy(false); }
    };
    return { save, busy };
}

// ------------------------------------------------------------------------------------------------ on top of Gift orders
export function GiftTotals({ totals: t, period, setPeriod, brand, onChanged }) {
    const canChange = useChangeable('instagram');
    const [open, setOpen] = useState(false);
    const [report, setReport] = useState(false);
    const [uploaded, setUploaded] = useState(0);
    if (t.state === 'no_table') return <Notice tone="warn" title="Gift totals are not set up yet">Run new-database-sql/{RESULTS_SQL} in Supabase, then reload.</Notice>;
    const closeReport = () => { setReport(false); setUploaded((n) => n + 1); onChanged(); };
    return (<Card className="span-12" title="What the gifts cost" sub={t.state === 'ok' ? `Gifts sent ${fmtDay(t.first)} to ${fmtDay(t.last)}` : ''}
      actions={<PeriodPicker period={period} setPeriod={setPeriod}/>}>
      {t.state === 'ok' ? <TotalFigures t={t}/> : <p className="small" style={{ margin: 0 }}><Pill tone="warn">Not available</Pill> The totals could not be read just now; the orders below are complete.</p>}
      <div className="row-wrap" style={{ gap: 8, marginTop: 12 }}>
        <Button size="sm" variant="ghost" icon={open ? 'chevronDown' : 'chevronRight'} aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Hide results by creator' : 'Results by creator'}</Button>
        {canChange ? <Button size="sm" variant="ghost" icon="upload" onClick={() => setReport(true)}>Amazon sales report</Button> : null}
      </div>
      {open ? <ResultsByCreator key={uploaded} brand={brand} period={period} canChange={canChange}/> : null}
      {report ? <ReportDrawer brand={brand} onClose={closeReport}/> : null}
    </Card>);
}

function PeriodPicker({ period, setPeriod }) {
    return (<span className="seg sm" role="group" aria-label="Period">{PERIODS.map((p) => (
      <button key={p} type="button" aria-pressed={period === p} onClick={() => setPeriod(p)}>{p} days</button>))}</span>);
}

function TotalFigures({ t }) {
    return (<div className="ig-res">
      <div className="ig-res-figs">
        <Tile label="Gifts sent" value={fmtInt(t.gifts)} hint={`${fmtInt(t.units)} piece${t.units === 1 ? '' : 's'}`}/>
        <Tile label="Products" value={usd(t.value_cents)} hint="At Amazon’s price when sent"/>
        <Tile label="Amazon’s fees" value={usd(t.fee_cents)} hint="Amazon’s quote when sent"/>
        <Tile label="Worth" value={usd(t.worth_cents)} hint="Products and fees"/>
      </div>
      {totalsNotes(t).map((n) => <p key={n} className="small muted" style={{ margin: 0 }}>{n}</p>)}
    </div>);
}

function Tile({ label, value, hint }) {
    return (<div className="kpi"><span className="kpi-label">{label}</span><span className="kpi-value"><span>{value}</span></span><span className="small muted">{hint}</span></div>);
}

// ------------------------------------------------------------------------------------------------ results by creator
function ResultsByCreator({ brand, period, canChange }) {
    const q = useApi(`/instagram/gift-orders/results${qs({ brand, days: period })}`);
    if (q.error) return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={4}/>;
    const d = q.data;
    if (!d.creators.length) return <Empty icon="truck" title="No gifts in this period">Choose a longer period.</Empty>;
    const profit = showsProfit(d.left_percent);
    const brands = Object.entries(d.brands).filter(([, sum]) => sum.creators);
    return (<section aria-label="Results by creator" className="col" style={{ gap: 10, marginTop: 8 }}>
      <p className="small muted" style={{ margin: 0 }}>Everything the gifts sent in this period brought in so far. Sales minus worth is not yet profit: the products sold also cost money.</p>
      {d.code_read ? null : <p className="small" style={{ margin: 0 }}><Pill tone="warn">Not available</Pill> Code sales could not be read just now, so some results are left empty.</p>}
      <div className="table-wrap"><table className="t compact ig-gift-t">
        <ResultHead first="Brand" profit={profit}/>
        <tbody>
          {brands.map(([b, sum]) => <SumRow key={b} name={<BrandTag id={b}/>} sum={sum} profit={profit}/>)}
          {brands.length > 1 ? <SumRow name={<b>Both brands</b>} sum={d.total} profit={profit}/> : null}
        </tbody>
      </table></div>
      <Paged rows={d.creators} size={IG_ROWS} resetKey={`${brand}|${period}`}>{(rows) => (<div className="table-wrap"><table className="t compact ig-gift-t">
        <ResultHead first="Creator" profit={profit}/>
        <tbody>{rows.map((x) => <CreatorRow key={`${x.creator_id}|${x.brand}`} x={x} profit={profit}/>)}</tbody>
      </table></div>)}</Paged>
      {d.creators_total > d.creators.length ? <p className="small muted" style={{ margin: 0 }}>The first {d.creators.length} of {d.creators_total} creators are shown; the brand totals count them all.</p> : null}
      {canChange ? <Margins percent={d.left_percent ?? {}} onSaved={q.reload}/> : null}
    </section>);
}

function ResultHead({ first, profit }) {
    return (<thead><tr><th>{first}</th><th className="num">Gifts</th><th className="num">Worth</th><th className="num" title="From the gifts' Amazon links">Amazon sales</th>
      <th className="num" title="From the creators' discount codes in our own store">Code sales</th><th className="num">Sales minus worth</th>{profit ? <th className="num">Estimated profit</th> : null}</tr></thead>);
}

function SumRow({ name, sum, profit }) {
    const note = leftOutText(sum);
    return (<tr>
      <td className="ig-gift-wide">{name}{note ? <div className="small muted">{note}</div> : null}</td>
      <td className="num" data-label="Gifts">{fmtInt(sum.gifts)}</td><td className="num" data-label="Worth">{usd(sum.worth_cents)}</td>
      <td className="num" data-label="Amazon sales">{usd(sum.amazon_cents)}</td><td className="num" data-label="Code sales">{usd(sum.code_cents)}</td>
      <td className="num" data-label="Sales minus worth"><b>{usd(sum.result_cents)}</b></td>
      {profit ? <td className="num" data-label="Estimated profit">{usd(sum.profit_cents)}</td> : null}
    </tr>);
}

function CreatorRow({ x, profit }) {
    const result = resultOf(x);
    return (<tr>
      <td className="ig-gift-wide">{x.handle ? handleText(x.handle) : <span className="muted">{x.label}</span>} <BrandTag id={x.brand}/></td>
      <td className="num" data-label="Gifts">{fmtInt(x.gifts)}</td><td className="num" data-label="Worth">{usd(x.worth_cents)}</td>
      <td className="num" data-label="Amazon sales">{usd(x.amazon_cents)}</td><td className="num" data-label="Code sales">{usd(x.code_cents)}</td>
      <td className="num" data-label="Sales minus worth" title={result.why}><span style={TONE[result.tone]}>{result.text}</span></td>
      {profit ? <td className="num" data-label="Estimated profit">{usd(x.profit_cents)}</td> : null}
    </tr>);
}

/** What is left of $100 sold (the owner's figure, L3): with it the table also shows an estimated profit. */
function Margins({ percent, onSaved }) {
    const { save, busy } = useSave();
    const [typed, setTyped] = useState(() => Object.fromEntries(Object.keys(BRAND_NAMES).map((b) => [b, String(percent[b] ?? '')])));
    const store = async () => { if (await save('What is left of $100', () => api.post('/instagram/gift-orders/margins', typed), 'Saved.')) onSaved(); };
    return (<div className="row-wrap" style={{ gap: 8, alignItems: 'flex-end' }}>
      {Object.entries(BRAND_NAMES).map(([b, name]) => (<Field key={b} label={`${name}: left of $100 sold`}>
        <input className="input sm" style={{ width: 110 }} inputMode="numeric" maxLength={3} aria-label={`${name}: what is left of $100 sold`} value={typed[b]} onChange={(e) => setTyped((t) => ({ ...t, [b]: e.target.value }))}/></Field>))}
      <Button size="sm" loading={busy} onClick={store}>Save</Button>
      <span className="small muted">After product cost and Amazon&rsquo;s fees. Empty: no estimated profit.</span>
    </div>);
}

// ------------------------------------------------------------------------------------------------ the weekly report
function ReportDrawer({ brand, onClose }) {
    const [page, setPage] = useState(0);
    const q = useApi(`/instagram/gift-orders/reports${qs({ brand, page: page || undefined })}`, { remember: false });
    return (<Drawer title="Amazon sales report" onClose={onClose}>
      <div className="col" style={{ gap: 18, padding: '16px 18px 24px' }}>
        <p className="small" style={{ margin: 0 }}>Once a week, download the report of our creator links from Amazon Attribution and upload it here unchanged (.csv or .xlsx). Each gift is found by its number in the campaign or ad group name.</p>
        <Upload brand={brand} onSaved={q.reload}/>
        {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !q.data ? <LoadingBlock rows={4}/> : (<>
          <Names names={q.data.names} total={q.data.names_total} onSaved={q.reload}/>
          <Reports d={q.data} page={page} setPage={setPage} onSaved={q.reload}/>
        </>)}
      </div>
    </Drawer>);
}

function Upload({ brand, onSaved }) {
    const { save, busy } = useSave();
    const [form, setForm] = useState({ brand: BRAND_NAMES[brand] ? brand : '', first: '', last: '', file: null });
    const [boxes, setBoxes] = useState(0); // a new file box after each upload, so the same file can be chosen again
    const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));
    const why = uploadProblem(form);
    const upload = async () => {
        const address = `/instagram/gift-orders/reports${qs({ brand: form.brand, first: form.first, last: form.last })}`;
        if (await save(form.file.name, () => api.post(address, form.file), uploadedText)) { setForm((f) => ({ ...f, file: null })); setBoxes((n) => n + 1); onSaved(); }
    };
    return (<section aria-label="Upload a report" className="col" style={{ gap: 10 }}>
      <div className="form-grid">
        <Field label="Brand"><select className="input" aria-label="Brand of the report" value={form.brand} onChange={(e) => set('brand', e.target.value)}>
          <option value="">Choose</option>{Object.entries(BRAND_NAMES).map(([b, name]) => <option key={b} value={b}>{name}</option>)}</select></Field>
        <Field label="First day" hint="The period you chose in Amazon."><input className="input" type="date" aria-label="First day of the report" value={form.first} onChange={(e) => set('first', e.target.value)}/></Field>
        <Field label="Last day"><input className="input" type="date" aria-label="Last day of the report" value={form.last} onChange={(e) => set('last', e.target.value)}/></Field>
        <Field label="Report file"><input key={boxes} className="input" style={{ height: 'auto' }} type="file" aria-label="Report file" accept=".csv,.xlsx" onChange={(e) => set('file', e.target.files?.[0] ?? null)}/></Field>
      </div>
      <div className="row-wrap" style={{ gap: 8 }}><Button variant="primary" icon="upload" loading={busy} disabled={!!why} onClick={upload}>Upload report</Button>
        <span className="small muted">{why || 'The same days again replace the earlier report.'}</span></div>
    </section>);
}

function Names({ names, total, onSaved }) {
    if (!names.length) return null;
    return (<section aria-label="Names without a gift number" className="col" style={{ gap: 6 }}>
      <h3 className="card-title">Names without a gift number</h3>
      <p className="small muted" style={{ margin: 0 }}>If a name is one of our creators&rsquo; links, type its gift number. Later reports remember it.</p>
      <Paged rows={names} size={IG_ROWS}>{(rows) => rows.map((n) => <NameRow key={`${n.brand}|${n.name}|${n.gift}`} n={n} onSaved={onSaved}/>)}</Paged>
      {total > names.length ? <p className="small muted" style={{ margin: 0 }}>The first {names.length} of {fmtInt(total)} names are shown, the most sales first.</p> : null}
    </section>);
}

function NameRow({ n, onSaved }) {
    const { save, busy } = useSave();
    const [gift, setGift] = useState(n.gift ?? '');
    const store = async () => {
        const send = () => api.post('/instagram/gift-orders/reports/name', { brand: n.brand, name: n.name, gift });
        if (await save(n.name, send, (out) => (out.gift ? `${n.name}: linked to ${out.gift}.` : `${n.name}: no longer linked.`))) onSaved();
    };
    return (<div className="row-wrap" style={{ gap: 8, padding: '8px 0', borderTop: '1px solid var(--line-2)' }}>
      <span className="small" style={{ flex: '1 1 180px', minWidth: 0, overflowWrap: 'anywhere' }}><BrandTag id={n.brand}/> {n.name}<br/><span className="muted">{fmtInt(n.purchases)} order{n.purchases === 1 ? '' : 's'} · {usd(n.sales_cents)}</span></span>
      <input className="input sm" style={{ width: 210 }} aria-label={`Gift number for ${n.name}`} placeholder="RBP-GIFT-20261222-01" value={gift} onChange={(e) => setGift(e.target.value)}/>
      <Button size="sm" loading={busy} disabled={gift.trim() === (n.gift ?? '')} onClick={store}>Save</Button>
    </div>);
}

function Reports({ d, page, setPage, onSaved }) {
    const { save, busy } = useSave();
    const [gone, setGone] = useState(null);
    const days = (r) => `${fmtDay(r.first_day)} to ${fmtDay(r.last_day)}`;
    const remove = async () => {
        const send = () => api.post('/instagram/gift-orders/reports/remove', { brand: gone.brand, first: gone.first_day, last: gone.last_day });
        if (await save(days(gone), send, `${days(gone)}: removed.`)) { setPage(0); onSaved(); }
        setGone(null);
    };
    return (<section aria-label="Saved reports" className="col" style={{ gap: 6 }}>
      <h3 className="card-title">Saved reports</h3>
      {d.reports.length ? (<div className="table-wrap"><table className="t compact ig-gift-t">
        <thead><tr><th>Days</th><th className="num">Names</th><th className="num">Gifts found</th><th className="num">Sales</th><th>Uploaded</th><th aria-label="Actions"/></tr></thead>
        <tbody>{d.reports.map((r) => (<tr key={`${r.brand}|${r.first_day}|${r.last_day}`}>
          <td className="ig-gift-wide"><BrandTag id={r.brand}/> {days(r)}</td><td className="num" data-label="Names">{fmtInt(r.names)}</td><td className="num" data-label="Gifts found">{fmtInt(r.matched)}</td>
          <td className="num" data-label="Sales">{usd(r.sales_cents)}</td><td className="small" data-label="Uploaded">{fmtDateTime(r.uploaded_at)}<br/><span className="muted">{r.uploaded_by}</span></td>
          <td className="ig-gift-wide"><Button size="xs" onClick={() => setGone(r)}>Remove</Button></td>
        </tr>))}</tbody>
      </table></div>) : <p className="small muted" style={{ margin: 0 }}>No report yet.</p>}
      {pageFoot({ page, total: d.total, size: d.page_size, onPage: setPage })}
      {gone ? (<ConfirmDialog title="Remove this report?" confirmLabel="Remove report" danger busy={busy} onConfirm={remove} onClose={() => setGone(null)}>
        <p style={{ margin: 0 }}><b>{BRAND_NAMES[gone.brand]}, {days(gone)}</b>: its clicks and sales leave the results, and names linked only in it are forgotten. To get them back, upload the file again.</p>
      </ConfirmDialog>) : null}
    </section>);
}

// ------------------------------------------------------------------------------------------------ in the round's panel
/** A gift that left without its Amazon link: its sales cannot be followed. Opens the round, where the link is pasted. */
export function NoLink({ order }) {
    const [, setSp] = useSearchParams();
    const openRound = () => { const next = new URLSearchParams(window.location.search); next.set('collab', order.collab_id); setSp(next); };
    return <div><button type="button" className="link-btn" onClick={openRound}>No Amazon link: add it</button></div>;
}

export function RoundGifts({ round, gifts, onChanged }) {
    const canChange = useChangeable('instagram');
    if (!gifts || (gifts.state === 'ok' && !gifts.gifts.length)) return null;
    const who = `${handleText(round.handle)} · round ${round.round}`;
    return (<section aria-label="Gifts and Amazon links" className="col" style={{ gap: 10 }}>
      <h3 className="card-title">Gifts and Amazon links</h3>
      {gifts.state === 'no_table' ? <p className="small muted" style={{ margin: 0 }}>Not set up yet: run new-database-sql/{RESULTS_SQL} in Supabase, then reload.</p> : null}
      {gifts.state === 'unavailable' ? <p className="small" style={{ margin: 0 }}><Pill tone="warn">Not available</Pill> The gifts could not be read just now; try again later.</p> : null}
      {gifts.state === 'ok' ? (<>
        {gifts.gifts.map((g) => <RoundGift key={`${g.id}|${g.link}`} g={g} canChange={canChange} onChanged={onChanged}/>)}
        <RoundResult r={gifts.result}/>
        {gifts.ask_same_gift || (gifts.same_gift !== null && gifts.typed_cents !== null) ? <TypedCost round={round} who={who} gifts={gifts} canChange={canChange} onChanged={onChanged}/> : null}
      </>) : null}
    </section>);
}

function RoundGift({ g, canChange, onChanged }) {
    const toast = useToast();
    const { save, busy } = useSave();
    const [url, setUrl] = useState(g.link ?? '');
    const [label, tone] = STATES[g.shown_state] ?? [g.shown_state, 'neutral'];
    const store = async () => {
        const send = () => api.post(`/instagram/gift-orders/${g.id}/link`, { url });
        if (await save(g.order_ref, send, (out) => (out.url ? `${g.order_ref}: Amazon link saved.` : `${g.order_ref}: Amazon link taken away.`))) onChanged();
    };
    return (<div className="col" style={{ gap: 6 }}>
      <div className="row-wrap" style={{ gap: 8 }}>
        <span className="mono small">{g.order_ref}</span><Pill tone={tone}>{label}</Pill><span className="small">Worth {usd(g.worth_cents)}</span>
        <Button size="xs" onClick={() => copy(g.order_ref, toast, 'Gift number copied. Use it as the name in Amazon Attribution.')}>Copy number</Button>
        {g.link ? <Button size="xs" icon="link" onClick={() => copy(g.link, toast)}>Copy Amazon link</Button> : null}
      </div>
      {g.link_missing ? <p className="small" style={{ margin: 0 }}><Pill tone="warn">No Amazon link</Pill> This gift has shipped, so its sales cannot be followed until a link is saved.</p> : null}
      {canChange ? (<div className="row" style={{ gap: 8 }}>
        <input className="input sm" style={{ flex: 1, minWidth: 0 }} type="url" aria-label={`Amazon link of ${g.order_ref}`} placeholder="https://www.amazon.com/…?maas=…" value={url} onChange={(e) => setUrl(e.target.value)}/>
        <Button size="sm" loading={busy} disabled={url.trim() === (g.link ?? '')} onClick={store}>Save link</Button>
      </div>) : null}
      {g.link || g.amazon ? <span className="small muted">{linkSalesText(g.amazon)}</span> : null}
    </div>);
}

function RoundResult({ r }) {
    if (!r.gifts) return null;
    const result = resultOf(r);
    return (<dl className="ig-gift-check small">
      <dt>Worth of the gifts</dt><dd>{usd(r.worth_cents)}</dd>
      <dt>Amazon sales</dt><dd>{usd(r.amazon_cents)}</dd>
      <dt>Code sales</dt><dd>{usd(r.code_cents)}</dd>
      <dt>Sales minus worth</dt><dd title={result.why}><b style={TONE[result.tone]}>{result.text}</b>{r.result_cents === null ? null : <span className="muted"> not yet profit</span>}</dd>
      {r.profit_cents === null ? null : <><dt>Estimated profit</dt><dd><b>{usd(r.profit_cents)}</b></dd></>}
    </dl>);
}

function TypedCost({ round, who, gifts, canChange, onChanged }) {
    const { save, busy } = useSave();
    const answer = async (same) => {
        if (same === gifts.same_gift) return;
        if (await save(who, () => api.post('/instagram/gift-orders/typed-cost', { collab_id: round.id, same }), 'Saved.')) onChanged();
    };
    return <SameGift cents={gifts.typed_cents} value={gifts.same_gift} disabled={busy || !canChange} onAnswer={answer}/>;
}

/** "Is the typed cost this same gift?": Yes counts the order only, No counts both. */
export function SameGift({ cents, value, disabled = false, onAnswer }) {
    return (<div className="row-wrap" style={{ gap: 8 }}>
      <span className="small">This round has a gift cost typed by hand{cents === null || cents === undefined ? '' : ` (${usd(cents)})`}. Is it this same gift?</span>
      <span className="seg sm" role="group" aria-label="Is the typed cost this same gift?">{[[true, 'Yes'], [false, 'No, another gift']].map(([v, label]) => (
        <button key={label} type="button" aria-pressed={value === v} disabled={disabled} onClick={() => onAnswer(v)}>{label}</button>))}</span>
    </div>);
}
