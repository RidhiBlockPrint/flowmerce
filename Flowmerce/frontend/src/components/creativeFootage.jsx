'use client';
/* Creative Strategist > To make: the footage and the product of a brief (step 4, part B, owner 22 Dec 2026;
 * CREATIVE_FOOTAGE). Clips are found in Dropbox and stay there; the brief keeps where they are. The product gives its price,
 * sizes, photos and units sold: NO spend and NO revenue. Nothing is searched until a person asks. Errors: a refused save
 * or a failed search shows the server's reason and keeps what was typed. */
import { useState } from 'react';
import { qs, useApi } from '../lib/api';
import { fmtDateTime } from '../lib/format';
import { dropboxLink, ideaPhotos, price, priceRange, searchIdeas, soldLine } from '../lib/creativeFootage';
import { Icon } from './Icon';
import { Button, Card, Empty, ErrorState, Field, LoadingBlock } from './ui';
import { Dialog } from './overlays';
import { withBase } from '../lib/base';

const NOT_READY = 'Material cannot be kept yet: new-database-sql/creative_footage.sql has not been run in Supabase.';
const closed = (c) => c.stage === 'live' || c.stage === 'dropped';

function Thumb({ brand, id, file }) {
    const [gone, setGone] = useState(false);
    if (gone) return <span className="cv-nopic" title="Moved or renamed in Dropbox, or no preview"><Icon name={file.type}/></span>;
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={withBase(`/api/creative/board/${encodeURIComponent(id)}/thumb${qs({ brand, path: file.path })}`)} alt={`Preview of ${file.name}`} loading="lazy" onError={() => setGone(true)}/>;
}

export function Footage({ brand, c, locked, busy, save }) {
    const [finding, setFinding] = useState(false);
    const { files, ready, product } = c.material;
    const fixed = locked || !ready || closed(c);
    return (<Card title="Footage" sub="Clips and pictures from Dropbox to use" actions={closed(c) ? null : <Button size="sm" icon="search" disabled={fixed} onClick={() => setFinding(true)}>Find footage</Button>}>
      {!ready ? <p className="small muted" style={{ margin: 0 }}>{NOT_READY}</p>
          : files.length ? (<ul className="cf-clips">{files.map((f) => (<li key={f.path}>
              <Thumb brand={brand} id={c.id} file={f}/>
              <a href={dropboxLink(f.path)} target="_blank" rel="noreferrer">{f.name} <Icon name="external" size="sm"/></a>
              {closed(c) ? null : <span><Button size="sm" variant="ghost" loading={busy === 'footage'} disabled={fixed} onClick={() => save({ footage: { remove: f.path } })}>Take off</Button></span>}</li>))}</ul>)
              : <p className="small muted" style={{ margin: 0 }}>Nothing attached yet. Find the clips or pictures the editor should use.</p>}
      {finding ? <FindFootage brand={brand} c={c} product={product} locked={fixed} save={save} onClose={() => setFinding(false)}/> : null}
    </Card>);
}

function FindFootage({ brand, c, product, locked, save, onClose }) {
    const [typed, setTyped] = useState('');
    const [words, setWords] = useState('');
    const q = useApi(words ? `/creative/board/footage${qs({ q: words })}` : null, { remember: false });
    const on = new Set(c.material.files.map((f) => f.path));
    const look = (w) => { setTyped(w); setWords(w.trim()); };
    return (<Dialog title="Find footage" sub="Pictures and videos in Dropbox, by file name" onClose={onClose} wide footer={<Button onClick={onClose}>Done</Button>}>
      <div className="col" style={{ gap: 14 }}>
        <form onSubmit={(e) => { e.preventDefault(); look(typed); }} className="cv-search">
          <Field label="Words in the file name"><input className="input" data-autofocus value={typed} maxLength={200} onChange={(e) => setTyped(e.target.value)}/></Field>
          <Button type="submit" icon="search" disabled={typed.trim().length < 2}>Search</Button></form>
        <div className="row-wrap" style={{ gap: 8 }}>{searchIdeas(c.brief, product).map((w) => <Button key={w} size="sm" variant="ghost" onClick={() => look(w)}>{w}</Button>)}</div>
        {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !words ? null : q.loading || !q.data ? <LoadingBlock rows={3}/> : q.data.files.length ? (<ul className="cv-files">{q.data.files.map((f) => (<li key={f.path}>
            <Thumb brand={brand} id={c.id} file={f}/>
            <span><b>{f.name}</b><span className="small muted">{f.path.slice(0, f.path.lastIndexOf('/')) || '/'}</span></span>
            {on.has(f.path) ? <span className="small">On this brief</span> : <Button size="sm" disabled={locked} onClick={() => save({ footage: { add: f.path } })}>Attach</Button>}</li>))}</ul>)
            : <Empty icon="video" title="Nothing found">Try one word of the file name, such as the product or the ad’s code.</Empty>}
      </div>
    </Dialog>);
}

export function ProductFacts({ brand, c, locked, busy, save }) {
    const [choosing, setChoosing] = useState(false);
    const { product: p, ready } = c.material;
    const fixed = locked || !ready || closed(c);
    const photos = ideaPhotos(c.brief.photos, p);
    const facts = p ? [['Price', priceRange(p)], ['Sold', soldLine(p)]].filter(([, v]) => v) : [];
    return (<Card title="Product" actions={closed(c) ? null : <Button size="sm" disabled={fixed} onClick={() => setChoosing(!choosing)}>{choosing ? 'Close' : p ? 'Change' : 'Choose'}</Button>}>
      <div className="col" style={{ gap: 12 }}>
        {choosing ? <ChooseProduct brand={brand} locked={fixed} onChoose={async (handle) => { if (await save({ product: handle })) setChoosing(false); }}/> : null}
        {p ? (<>
            {p.page ? <a href={p.page} target="_blank" rel="noreferrer"><b>{p.title}</b> <Icon name="external" size="sm"/></a> : <b>{p.title}</b>}
            {facts.length ? <dl className="cb-facts">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl> : null}
            {p.sizes.length ? <dl className="cf-sizes">{p.sizes.map((s) => <div key={s.size}><dt>{s.size}</dt><dd>{price(s.price, p.currency)}</dd></div>)}</dl> : null}
            {p.moreSizes ? <p className="small muted" style={{ margin: 0 }}>More sizes are on the product page.</p> : null}
            <div className="cb-photos cf-photos">{p.photos.map((url, i) => (<a key={url} href={url} target="_blank" rel="noreferrer">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={url} alt={`${p.title}, photo ${i + 1}`} loading="lazy" referrerPolicy="no-referrer"/></a>))}</div>
            <div className="row-wrap" style={{ gap: 8 }}>
              {closed(c) ? null : <Button size="sm" variant={p.readAt ? 'ghost' : 'primary'} icon="refresh" loading={busy === 'product'} disabled={fixed} onClick={() => save({ product: p.handle })}>{p.readAt ? 'Read again' : 'Read price, sizes and photos'}</Button>}
              {p.readAt ? <span className="small muted">From the store, {fmtDateTime(p.readAt)}</span> : null}</div>
          </>) : <p className="small muted" style={{ margin: 0 }}>{ready ? 'No product chosen. Choose one to see its price, sizes, photos and how many were sold.' : NOT_READY}</p>}
        {photos.length ? (<div><span className="cw-label">Products this brief started with</span>
            <div className="cb-photos cf-photos mt-12">{photos.map((x) => (<a key={x.url} href={x.url} target="_blank" rel="noreferrer">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={x.url} alt={x.title} loading="lazy" referrerPolicy="no-referrer"/><span className="small">{x.title}</span></a>))}</div></div>) : null}
        {c.brief.landingPage ? <p className="small" style={{ margin: 0 }}><a href={c.brief.landingPage} target="_blank" rel="noreferrer">Page the ad opens <Icon name="external" size="sm"/></a></p> : null}
      </div>
    </Card>);
}

function ChooseProduct({ brand, locked, onChoose }) {
    const [typed, setTyped] = useState('');
    const [words, setWords] = useState('');
    const q = useApi(words ? `/creative/board/products${qs({ brand, q: words })}` : null, { remember: false });
    return (<div className="col" style={{ gap: 10 }}>
      <form onSubmit={(e) => { e.preventDefault(); setWords(typed.trim()); }} className="cv-search">
        <Field label="Product name"><input className="input" value={typed} maxLength={200} onChange={(e) => setTyped(e.target.value)}/></Field>
        <Button type="submit" icon="search" disabled={typed.trim().length < 2}>Search</Button></form>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !words ? null : q.loading || !q.data ? <LoadingBlock rows={2}/>
          : q.data.products.length ? <ul className="cf-found">{q.data.products.map((x) => <li key={x.handle}><button type="button" disabled={locked} onClick={() => onChoose(x.handle)}>{x.title}</button></li>)}</ul>
              : <p className="small muted" style={{ margin: 0 }}>No product with these words. Try one word of its name.</p>}
    </div>);
}
