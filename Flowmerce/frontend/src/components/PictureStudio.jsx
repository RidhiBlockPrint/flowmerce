'use client';
/**
 * The picture studio (owner request 2026-12-02, option C): one window to choose the picture for one place in an article,
 * the featured image or the picture under a heading.
 *   Sources, in a list on the left: AI picture, Product photos, Dropbox, Made before, Upload or link.
 *   AI picture: ONE picture at a time to keep the cost down. "Make again" makes a new one from the same plan; "Change this
 *   picture" sends the picture on screen back with the person's words ("warmer light, fewer candles"). Products the plan
 *   names always go along as reference photos, so they stay exactly as they are (server: services/picture_studio.py).
 *   On the right: the chosen picture (click it for full screen and zoom), its alt text, and "Use this picture".
 * Nothing changes in the article until "Use this picture", and nothing is saved until the editor's Save.
 * GET /articles/:id/studio, POST /articles/:id/studio/make.
 */
import { useEffect, useState } from 'react';
import { api, qs } from '../lib/api';
import { Dialog, useToast } from './overlays';
import { Button, Field, Pill } from './ui';
import { Icon } from './Icon';
import { ImageSource } from './ImageSource';
import { Lightbox } from './Lightbox';

const SOURCES = [
    ['ai', 'AI picture', 'sparkle'],
    ['product', 'Product photos', 'store'],
    ['dropbox', 'Dropbox', 'folder'],
    ['earlier', 'Made before', 'history'],
    ['file', 'Upload', 'upload'],
    ['link', 'Link', 'link'],
];

export function PictureStudio({ articleId, brand, products, slot, place, current, onUse, onClose }) {
    const toast = useToast();
    const [source, setSource] = useState('ai');
    const [pick, setPick] = useState(current?.url ? { url: current.url, alt: current.alt || '' } : null);
    const [alt, setAlt] = useState(current?.alt || '');
    const [note, setNote] = useState('');
    const [noteError, setNoteError] = useState('');
    const [busy, setBusy] = useState('');
    const [full, setFull] = useState(null);
    const [data, setData] = useState(null);
    const [watch, setWatch] = useState(null);   // id of the picture being made
    const [chosen, setChosen] = useState(null);   // the products in the picture [{title, url}]; null until the suggestion arrives
    const load = () => api.get(`/articles/${articleId}/studio${qs({ slot })}`).then((d) => {
        setData(d);
        setChosen((c) => c ?? (d.suggested ?? []));
    }).catch((e) => toast.error(e));
    useEffect(() => { load(); }, [articleId]);   // eslint-disable-line react-hooks/exhaustive-deps
    const mine = (data?.made ?? []).filter((x) => x.slot === slot);
    const making = mine.find((x) => x.status === 'working');
    useEffect(() => {
        if (!making) return undefined;
        const t = setInterval(load, 4000);
        return () => clearInterval(t);
    }, [making?.id]);   // eslint-disable-line react-hooks/exhaustive-deps
    useEffect(() => {   // the picture just made appears on the right by itself
        if (!watch) return;
        const done = (data?.made ?? []).find((x) => x.id === watch && x.status !== 'working');
        if (!done) return;
        setWatch(null);
        if (done.status === 'ready') { choose(done.imageUrl, done.alt); toast.ok('Your new picture is ready.'); }
        else toast.error(new Error(done.error || 'The picture could not be made.'));
    }, [data, watch]);   // eslint-disable-line react-hooks/exhaustive-deps
    const choose = (url, a) => { setPick({ url, alt: a || '' }); if (a && (!alt || alt === pick?.alt)) setAlt(a); };
    const make = async (mode) => {
        if (mode === 'change' && !note.trim()) { setNoteError('Describe what to change first.'); return; }
        if (mode === 'change' && !pick?.url) { setNoteError('Choose a picture to change first.'); return; }
        if (!chosen?.length) { setNoteError('Choose at least one product: pictures show only our own products.'); return; }
        setBusy(mode);
        try {
            const r = await api.post(`/articles/${articleId}/studio/make`, { slot, mode, instruction: note.trim(), baseUrl: mode === 'change' ? pick.url : '',
                products: chosen.map((p) => p.title) });
            setWatch(r.id);
            await load();
        } catch (e) { toast.error(e); } finally { setBusy(''); }
    };
    const cost = data?.costUsd ? `about $${data.costUsd.toFixed(2)}` : '';
    const blocked = data && (!data.configured ? 'No image API key is set on the server.' : !data.room ? "Today's or this month's picture limit is reached." : '');
    const earlier = [
        ...(data?.made ?? []).filter((x) => x.status === 'ready').map((x) => ({ url: x.imageUrl, alt: x.alt, label: `${x.slot === 'featured' ? 'Featured' : x.slot.slice(5)} · ${x.mode === 'change' ? `changed: ${x.instruction}` : 'made'}` })),
        ...(data?.earlier ?? []).map((x) => ({ url: x.imageUrl, alt: x.alt, label: x.label })),
    ];
    return (<Dialog wide title="Picture studio" sub={place} onClose={onClose}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" icon="check" disabled={!pick?.url || (pick.url === current?.url && alt === (current?.alt || ''))}
          onClick={() => { onUse(pick.url, alt.trim()); onClose(); }}>Use this picture</Button>
      </>}>
      <div className="studio">
        <nav className="studio-nav" aria-label="Where the picture comes from">
          {SOURCES.filter(([k]) => k !== 'product' || products?.length).map(([k, label, icon]) => (
            <button key={k} type="button" className={`studio-src${source === k ? ' on' : ''}`} aria-pressed={source === k} onClick={() => setSource(k)}>
              <Icon name={icon} size="sm"/>{label}{k === 'earlier' && earlier.length ? <span className="muted xs">{earlier.length}</span> : null}
            </button>))}
        </nav>

        <section className="studio-main">
          {source === 'ai' ? (<div className="col gap-12">
              <div className="small">One picture at a time{cost ? `, ${cost} each` : ''}. Products in the plan are copied exactly from their store photos.</div>
              {blocked ? <div className="callout warn small"><Icon name="alert"/><div>{blocked}</div></div> : null}
              {making ? (<div className="studio-making"><Icon name="loader" className="spin"/><div>
                  <div className="strong small">{making.mode === 'change' ? 'Changing the picture…' : 'Making a new picture…'}</div>
                  <div className="muted xs">Usually 20 to 60 seconds. You can look at other sources meanwhile.</div></div></div>) : null}
              <ProductChooser products={products} chosen={chosen} onChange={(c) => { setChosen(c); setNoteError(''); }}/>
              <Field label="Describe a change (optional for “Make again”)" hint="For example: warmer evening light, fewer candles, show more of the runner">
                <textarea className="textarea" rows={3} maxLength={600} value={note} onChange={(e) => { setNote(e.target.value); setNoteError(''); }}
                  placeholder="Warmer light, fewer candles, show more of the runner" aria-invalid={!!noteError}/>
              </Field>
              {noteError ? <div className="xs" style={{ color: 'var(--crit)' }} role="alert">{noteError}</div> : null}
              <div className="row-wrap">
                <Button icon="sparkle" loading={busy === 'change'} disabled={!!blocked || !!making || !!busy} onClick={() => make('change')}
                  title="Sends the picture on the right back with your words; the rest stays the same">Change this picture</Button>
                <Button variant="ghost" icon="refresh" loading={busy === 'remake'} disabled={!!blocked || !!making || !!busy} onClick={() => make('remake')}
                  title="A fresh picture from the same plan, plus your note if you wrote one">Make again</Button>
              </div>
              {mine.length ? (<div className="col gap-8">
                  <span className="xs strong">Made for this place</span>
                  <div className="studio-grid">{mine.map((x) => <Tile key={x.id} x={x} on={pick?.url === x.imageUrl} onPick={() => choose(x.imageUrl, x.alt)} onFull={() => setFull({ src: x.imageUrl, alt: x.alt })}/>)}</div>
                </div>) : <div className="muted xs">Nothing made here yet. “Make again” makes the first picture from the article&rsquo;s plan.</div>}
            </div>) : null}

          {['product', 'dropbox', 'file', 'link'].includes(source) ? (
            <ImageSource fixedMode={source} brand={brand} products={products} url="" alt={alt} onPick={(url, a) => choose(url, a)}/>) : null}

          {source === 'earlier' ? (earlier.length ? <div className="studio-grid">{earlier.map((x) => (
              <Tile key={x.url} x={{ status: 'ready', imageUrl: x.url, alt: x.alt, label: x.label }} on={pick?.url === x.url}
                onPick={() => choose(x.url, x.alt)} onFull={() => setFull({ src: x.url, alt: x.alt })}/>))}</div>
            : <div className="muted small">No pictures were made for this article yet.</div>) : null}
        </section>

        <aside className="studio-side">
          {pick?.url ? (<button type="button" className="studio-preview" onClick={() => setFull({ src: pick.url, alt })} title="Full screen and zoom">
              <img src={pick.url} alt={alt}/><span className="studio-zoom"><Icon name="fullscreen" size="sm"/>Full screen</span>
            </button>) : <div className="studio-preview empty"><Icon name="image"/><span className="muted xs">Choose or make a picture</span></div>}
          {pick?.url && pick.url === current?.url ? <Pill tone="ok">In use now</Pill> : pick?.url ? <Pill tone="info">Not used yet</Pill> : null}
          <Field label="Alt text" hint="What the picture shows"><input className="input" value={alt} onChange={(e) => setAlt(e.target.value)}/></Field>
        </aside>
      </div>
      {full ? <Lightbox src={full.src} alt={full.alt} onClose={() => setFull(null)}/> : null}
    </Dialog>);
}

const MAX_PRODUCTS = 3;

/** The products the picture is made from (owner rule 2026-12-02: only our own products, copied exactly; every fabric in
 * the picture is one of them). Starts with Flowmerce's suggestion; remove any, or search the store's catalogue to add,
 * at most 3. Their real photos go to the image service with the request. */
function ProductChooser({ products, chosen, onChange }) {
    const [find, setFind] = useState('');
    const list = chosen ?? [];
    const words = find.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const hits = words.length ? (products ?? []).filter((p) => p.image_url && words.every((w) => p.title.toLowerCase().includes(w))
        && !list.some((c) => c.title === p.title)).slice(0, 8) : [];
    const full = list.length >= MAX_PRODUCTS;
    return (<div className="col gap-8">
      <div className="row-wrap" style={{ alignItems: 'baseline', gap: 6 }}>
        <span className="small strong">Products in the picture</span>
        <span className="xs muted">Every fabric shown is one of these, copied exactly. Up to {MAX_PRODUCTS}.</span>
      </div>
      {chosen === null ? <div className="xs muted row"><Icon name="loader" size="sm" className="spin"/>Finding the products for this place…</div>
        : list.length ? <div className="studio-chosen">{list.map((p) => (<span key={p.title} className="studio-chip">
            <img src={p.url + (p.url.includes('?') ? '&' : '?') + 'width=120'} alt=""/>
            <span className="xs">{p.title}</span>
            <button type="button" aria-label={`Remove ${p.title}`} onClick={() => onChange(list.filter((c) => c.title !== p.title))}><Icon name="x" size="sm"/></button>
          </span>))}</div>
        : <div className="callout warn small"><Icon name="alert"/><div>No product chosen. Add at least one: pictures show only our own products.</div></div>}
      <input className="input" value={find} onChange={(e) => setFind(e.target.value)} disabled={full}
        placeholder={full ? `${MAX_PRODUCTS} products chosen: remove one to add another` : 'Search the catalogue to add: runner agate, napkins emerald…'} aria-label="Search products to add"/>
      {hits.length ? <div className="studio-hits">{hits.map((p) => (<button key={p.url || p.title} type="button" className="studio-hit"
          onClick={() => { onChange([...list, { title: p.title, url: p.image_url }]); setFind(''); }}>
          <img src={p.image_url + (p.image_url.includes('?') ? '&' : '?') + 'width=120'} alt="" loading="lazy"/><span className="xs">{p.title}</span>
        </button>))}</div> : words.length && !full ? <div className="xs muted">No product of this store matches.</div> : null}
    </div>);
}

function Tile({ x, on, onPick, onFull }) {
    if (x.status === 'working')
        return <div className="studio-tile working"><Icon name="loader" className="spin"/><span className="xs muted">Being made</span></div>;
    if (x.status === 'failed')
        return <div className="studio-tile failed" title={x.error}><Icon name="alert"/><span className="xs">{x.error || 'Failed'}</span></div>;
    return (<div className={`studio-tile${on ? ' on' : ''}`}>
      <button type="button" className="studio-tile-img" onClick={onPick} aria-pressed={on} title={x.label || x.instruction || 'Choose this picture'}>
        <img src={x.imageUrl + (x.imageUrl.includes('?') ? '&' : '?') + 'width=400'} alt={x.alt || ''} loading="lazy"/>
      </button>
      <button type="button" className="studio-tile-full" onClick={onFull} aria-label="Full screen"><Icon name="fullscreen" size="sm"/></button>
      {x.label || x.instruction ? <span className="studio-tile-label xs">{x.label || x.instruction}</span> : null}
    </div>);
}
