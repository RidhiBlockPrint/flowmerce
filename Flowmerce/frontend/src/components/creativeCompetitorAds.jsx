'use client';
/*
 * Creative Strategist > Competitor ads (owner, 10 Dec 2026; docs/plans/competitors.md), shown while
 * CREATIVE_COMPETITOR_ADS is on. The team logs competitors' ads by hand; nothing is read from their sites.
 *
 *   CompetitorAdsTab  one request on open (GET /api/creative/competitor-ads): ours-vs-theirs first (hook type and product
 *                     type against every tagged ad of ours; offer and format for competitors only, our tags hold
 *                     neither), then the log, 15 a page, newest first.
 *   AdDialog          log or change one ad with the playbook's handoff fields. The competitor list and the tag words
 *                     load when it opens (GET /api/creative/competitor-ads/competitors, /api/creative/taxonomy).
 *                     A pasted or chosen screenshot is shrunk in the browser (longest side SHOT_MAX px, JPEG) and
 *                     kept in a private bucket before the ad is saved.
 * Saves fail loudly with what to do (toast); the page itself shows an explained error.
 */
import { useEffect, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { withBase } from '../lib/base';
import { emptyAd, isLongRunning, leaders, runningDays, sharePct } from '../lib/competitors';
import { fmtDay } from '../lib/format';
import { tagLabel } from './creativeTags';
import { ExplainedError } from './cro';
import { Icon } from './Icon';
import { Dialog, useToast } from './overlays';
import { Button, Card, Field, LoadingBlock, Pill } from './ui';

const SHOT_MAX = 1200;    // px, longest side of a kept screenshot
const SHOT_QUALITY = 0.82;
const FIELDS = [
    { key: 'hook_type', label: 'Hook type', ours: true },
    { key: 'category', label: 'Product type', ours: true },
    { key: 'offer', label: 'Offer', ours: false },
    { key: 'format', label: 'Format', ours: false },
];

export function CompetitorAdsTab({ brand, today }) {
    const [page, setPage] = useState(0);
    const q = useApi(`/creative/competitor-ads${qs({ brand, page })}`);
    const [open, setOpen] = useState(null);   // the ad being changed, or {} for a new one
    if (q.error) return <ExplainedError error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={5}/>;
    const d = q.data;
    const pages = Math.max(1, Math.ceil(d.total / d.page_size));
    return (<div className="layout-grid">
      <CompareCard d={d} onAdd={() => setOpen({})}/>
      <Card className="span-12" title={`Logged ads (${d.total})`} sub="Study the hook, borrow the structure, make an original version with our own products. Ads running 30+ days are marked."
        actions={<Button size="sm" variant="primary" icon="plus" onClick={() => setOpen({})}>Log an ad</Button>}>
        {d.ads.length ? (<ul className="col" style={{ gap: 10, listStyle: 'none', margin: 0, padding: 0 }}>
          {d.ads.map((a) => <AdRow key={a.id} ad={a} today={today} onEdit={() => setOpen(a)}/>)}
        </ul>) : <div className="muted small">No competitor ads logged yet. Press &ldquo;Log an ad&rdquo; and paste an ad&rsquo;s link from the Meta Ad Library.</div>}
        {pages > 1 ? (<div className="row mt-12" style={{ gap: 8, justifyContent: 'flex-end', alignItems: 'center' }}>
          <Button size="sm" variant="ghost" iconOnly icon="chevronLeft" aria-label="Newer ads" disabled={page === 0} onClick={() => setPage(page - 1)}/>
          <span className="muted small">Page {page + 1} of {pages}</span>
          <Button size="sm" variant="ghost" iconOnly icon="chevronRight" aria-label="Older ads" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}/>
        </div>) : null}
      </Card>
      {open ? <AdDialog brand={brand} ad={open} onClose={() => setOpen(null)} onSaved={() => { setOpen(null); q.reload(); }}/> : null}
    </div>);
}

function CompareCard({ d, onAdd }) {
    const lead = leaders(d.shares.hook_type ?? []);
    const ours = lead.ours ? `ours lead with ${tagLabel(lead.ours.value)} (${sharePct(lead.ours.share)})` : '';
    const title = !d.counts.theirs ? 'Log competitor ads to compare them with ours'
        : lead.theirs ? `Competitors lead with ${tagLabel(lead.theirs.value)} hooks (${sharePct(lead.theirs.share)})${ours ? `; ${ours}` : ''}.`
            : `No hook type leads the competitor ads yet${ours ? `; ${ours}` : ''}.`;
    return (<Card className="span-12" title={title} sub={`${d.counts.theirs} competitor ads logged · ${d.counts.ours} of our ads tagged. Shares of each, by tag.`}
      actions={d.counts.theirs ? null : <Button size="sm" icon="plus" onClick={onAdd}>Log an ad</Button>}>
      {/* Hook type is the long list: it fills the left half and the three short ones stack beside it, so no gap is left. */}
      <div className="layout-grid">
        <div className="span-6"><ShareBlock field={FIELDS[0]} rows={d.shares[FIELDS[0].key]}/></div>
        <div className="span-6 col" style={{ gap: 16 }}>
          {FIELDS.slice(1).map((f) => <ShareBlock key={f.key} field={f} rows={d.shares[f.key]}/>)}
        </div>
      </div>
    </Card>);
}

function ShareBlock({ field, rows }) {
    return (<div>
      <div className="small strong mb-8">{field.label}{field.ours ? '' : <span className="muted"> · competitors only (our tags have no {field.label.toLowerCase()})</span>}</div>
      <ShareTable rows={rows ?? []} ours={field.ours}/>
    </div>);
}

/** One field's shares; every tag shows, since the word lists are short (14 hook types at most). */
function ShareTable({ rows, ours }) {
    if (!rows.length) return <div className="muted small">Nothing tagged yet.</div>;
    return (<div className="table-wrap"><table className="t compact">
      <thead><tr><th>Tag</th><th className="r">Competitors</th>{ours ? <th className="r">Ours</th> : null}</tr></thead>
      <tbody>{rows.map((r) => (<tr key={r.value}>
        <td>{tagLabel(r.value)}</td>
        <td className="r num">{sharePct(r.theirs_share)} <span className="muted xs">({r.theirs})</span></td>
        {ours ? <td className="r num">{sharePct(r.ours_share)} <span className="muted xs">({r.ours ?? 0})</span></td> : null}
      </tr>))}</tbody>
    </table></div>);
}

function AdRow({ ad, today, onEdit }) {
    const days = runningDays(ad.first_seen, today);
    const tags = ['hook_type', 'offer', 'format', 'category'].filter((k) => ad[k]);
    return (<li className="row" style={{ gap: 12, alignItems: 'flex-start', borderBottom: '1px solid var(--line)', paddingBottom: 10 }}>
      {ad.screenshot_path ? <a href={withBase(`/api/creative/competitor-ads/screenshot/${ad.screenshot_path}`)} target="_blank" rel="noopener noreferrer" style={{ flex: 'none' }}>
        <img src={withBase(`/api/creative/competitor-ads/screenshot/${ad.screenshot_path}`)} alt={`Screenshot of the ${ad.competitor?.name ?? 'competitor'} ad`} width={72} height={72} loading="lazy" style={{ objectFit: 'cover', borderRadius: 8 }}/></a>
          : <span className="muted" style={{ flex: 'none', width: 72, height: 72, display: 'grid', placeItems: 'center', borderRadius: 8, background: 'var(--muted-bg, rgba(0,0,0,.04))' }}><Icon name="image"/></span>}
      <div style={{ flex: 1, minWidth: 0 }}>
        <div className="row" style={{ gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
          <span className="strong">{ad.competitor?.name ?? 'Competitor'}</span>
          {tags.map((k) => <Pill key={k}>{tagLabel(ad[k])}</Pill>)}
          {days !== null ? <Pill tone={isLongRunning(days) ? 'ok' : 'neutral'} title={`First seen running ${fmtDay(ad.first_seen)}`}>{isLongRunning(days) ? `Running ${days} days` : `${days} days`}</Pill> : null}
        </div>
        {ad.hook_text ? <div className="small" style={{ marginTop: 4 }}>&ldquo;{ad.hook_text}&rdquo;</div> : null}
        <div className="muted xs" style={{ marginTop: 4 }}>{[ad.angle && `Angle: ${ad.angle}`, ad.proof && `Proof: ${ad.proof}`, ad.cta && `CTA: ${ad.cta}`].filter(Boolean).join(' · ')}</div>
        <div className="row xs" style={{ gap: 12, marginTop: 4, flexWrap: 'wrap' }}>
          <a href={ad.ad_link} target="_blank" rel="noopener noreferrer">Open the ad <Icon name="external" size="sm"/></a>
          {ad.landing_page ? <a href={ad.landing_page} target="_blank" rel="noopener noreferrer">Landing page <Icon name="external" size="sm"/></a> : null}
          <span className="muted">Logged {fmtDay(ad.added_at?.slice(0, 10))}</span>
        </div>
      </div>
      <Button size="sm" variant="ghost" icon="edit" onClick={onEdit} aria-label={`Change the ${ad.competitor?.name ?? ''} ad`}>Edit</Button>
    </li>);
}

/* ------------------------------------------------------------------ log or change one ad */
function AdDialog({ brand, ad, onClose, onSaved }) {
    const toast = useToast();
    const isNew = !ad.id;
    const choices = useApi(`/creative/competitor-ads/competitors${qs({ brand })}`);
    const tax = useApi('/creative/taxonomy').data;
    const [f, setF] = useState(() => ({ ...emptyAd(), ...Object.fromEntries(Object.keys(emptyAd()).map((k) => [k, ad[k] ?? ''])) }));
    const [shot, setShot] = useState(null);   // { url } preview of a newly kept picture
    const [busy, setBusy] = useState('');     // 'picture' | 'save'
    useEffect(() => () => { if (shot?.url) URL.revokeObjectURL(shot.url); }, [shot]);
    const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
    const keepPicture = async (file) => {
        if (!file || !file.type.startsWith('image/')) { toast.error('Paste or choose a picture of the ad.'); return; }
        setBusy('picture');
        try {
            const blob = await shrink(file);
            const res = await api.post(`/creative/competitor-ads/screenshot${qs({ brand })}`, blob, { 'Content-Type': blob.type });
            setShot({ url: URL.createObjectURL(blob) });
            setF((x) => ({ ...x, screenshot_path: res.path }));
        } catch (e) { toast.error(e); }
        finally { setBusy(''); }
    };
    const save = async () => {
        setBusy('save');
        try {
            if (isNew) await api.post(`/creative/competitor-ads${qs({ brand })}`, f);
            else await api.patch(`/creative/competitor-ads/${ad.id}${qs({ brand })}`, f);
            toast.ok(isNew ? 'Competitor ad logged.' : 'Competitor ad changed.');
            onSaved();
        } catch (e) { toast.error(e); setBusy(''); }
    };
    const pick = (key, label, list) => (<Field label={label}><select className="input" value={f[key]} onChange={set(key)}>
      <option value="">Not set</option>{(list ?? []).map((v) => <option key={v} value={v}>{tagLabel(v)}</option>)}</select></Field>);
    const picture = shot?.url ?? (f.screenshot_path ? withBase(`/api/creative/competitor-ads/screenshot/${f.screenshot_path}`) : null);
    return (<Dialog wide title={isNew ? 'Log a competitor ad' : 'Change this competitor ad'} sub="Manual entry: paste the link and a screenshot, then tag it like our own ads." onClose={onClose}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" loading={busy === 'save'} disabled={!!busy || !f.competitor_id || !f.ad_link.trim()} onClick={save}>{isNew ? 'Log ad' : 'Save'}</Button></>}>
      <div className="layout-grid">
        <div className="span-6"><Field label="Competitor">
          {choices.error ? <ExplainedError error={choices.error} onRetry={choices.reload}/> : (<select className="input" value={f.competitor_id} onChange={set('competitor_id')} data-autofocus>
            <option value="">{choices.data ? 'Choose…' : 'Loading…'}</option>
            {(choices.data?.competitors ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}{c.kind === 'direct' ? ' (direct)' : ''}</option>)}
          </select>)}</Field></div>
        <div className="span-6"><Field label="Ad link" hint="Its Meta Ad Library page, or the post's link."><input className="input" value={f.ad_link} maxLength={1000} onChange={set('ad_link')} placeholder="https://www.facebook.com/ads/library/?id=…"/></Field></div>
        <div className="span-12" onPaste={(e) => keepPicture([...e.clipboardData.files][0])}>
          <Field label="Screenshot" hint="Paste it here (Ctrl+V) or choose a file. It is shrunk before it is kept, and only Flowmerce can open it.">
            <div className="row" style={{ gap: 12, alignItems: 'center' }}>
              {picture ? <img src={picture} alt="Screenshot of the ad" width={96} height={96} style={{ objectFit: 'cover', borderRadius: 8 }}/> : null}
              <input type="file" accept="image/jpeg,image/png,image/webp" aria-label="Choose a screenshot" disabled={!!busy} onChange={(e) => keepPicture(e.target.files?.[0])}/>
              {busy === 'picture' ? <span className="muted small"><Icon name="loader" className="spin" size="sm"/> Keeping the picture…</span> : null}
            </div>
          </Field>
        </div>
        <div className="span-6">{pick('hook_type', 'Hook type', tax?.hook_type)}</div>
        <div className="span-6"><Field label="3-second hook (words said or shown)"><input className="input" value={f.hook_text} maxLength={300} onChange={set('hook_text')}/></Field></div>
        <div className="span-6"><Field label="Angle"><input className="input" value={f.angle} maxLength={300} onChange={set('angle')} placeholder="e.g. designer look for less"/></Field></div>
        <div className="span-6"><Field label="Proof"><input className="input" value={f.proof} maxLength={300} onChange={set('proof')} placeholder="e.g. reviews, a demo, a comparison"/></Field></div>
        <div className="span-6">{pick('offer', 'Offer', tax?.offer)}</div>
        <div className="span-6"><Field label="Call to action"><input className="input" value={f.cta} maxLength={100} onChange={set('cta')} placeholder="e.g. Shop now"/></Field></div>
        <div className="span-6">{pick('format', 'Format', tax?.format)}</div>
        <div className="span-6">{pick('category', 'Product type', tax?.category)}</div>
        <div className="span-6"><Field label="Landing page"><input className="input" value={f.landing_page} maxLength={1000} onChange={set('landing_page')} placeholder="https://…"/></Field></div>
        <div className="span-6"><Field label="First seen running" hint="The Ad Library's &ldquo;Started running on&rdquo; date."><input className="input" type="date" value={f.first_seen} onChange={set('first_seen')}/></Field></div>
        <div className="span-12"><Field label="Note" counter={{ n: f.note.length, max: 1000 }}><textarea className="input" rows={2} value={f.note} maxLength={1000} onChange={set('note')}/></Field></div>
      </div>
    </Dialog>);
}

/** A picture shrunk to SHOT_MAX px on its longest side, as a JPEG blob (browser only). */
async function shrink(file) {
    const img = await createImageBitmap(file);
    const scale = Math.min(1, SHOT_MAX / Math.max(img.width, img.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(img.width * scale);
    canvas.height = Math.round(img.height * scale);
    canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
    img.close();
    return await new Promise((resolve, reject) => canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('The picture could not be read.'))), 'image/jpeg', SHOT_QUALITY));
}
