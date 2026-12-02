'use client';
/**
 * Where a picture comes from: Dropbox, one of the store's product photos, a file from this computer, or a link (any https://
 * image address). A computer file goes to POST /api/images/upload and a Dropbox picture to POST /api/dropbox/use; both
 * store it in the brand's Shopify Files and answer with its public URL, which becomes the image URL like a pasted link.
 * `onPick(url, alt)` gives the result to the editor. Used for the featured image and for replacing any picture in the text.
 */
import { useEffect, useRef, useState } from 'react';
import { api, qs } from '../lib/api';
import { Button } from './ui';
import { Icon } from './Icon';
import { DropboxPicker } from './DropboxPicker';

const ACCEPT = 'image/jpeg,image/png,image/webp,image/gif';
const MAX_MB = 15;
const altFromName = (name) => name.replace(/\.[a-z0-9]+$/i, '').replace(/[-_]+/g, ' ').replace(/\s+/g, ' ').trim();

export function ImageSource({ brand, url, alt, onPick, disabled, products, fixedMode }) {
    const [chosenMode, setMode] = useState('dropbox');
    const mode = fixedMode ?? chosenMode;   // the picture studio shows one source at a time, with its own list of sources
    const [link, setLink] = useState(url || '');
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState(null);
    const [drag, setDrag] = useState(false);
    const [picker, setPicker] = useState(false);
    const [filter, setFilter] = useState('');
    const input = useRef(null);
    useEffect(() => { setLink(url || ''); }, [url]);
    const linkOk = /^https:\/\/\S+$/i.test(link.trim());
    const useLink = () => { setError(null); onPick(link.trim(), alt); };
    const upload = async (file) => {
        setError(null);
        if (!file) return;
        if (!ACCEPT.split(',').includes(file.type)) { setError('Choose a JPG, PNG, WebP or GIF image.'); return; }
        if (file.size > MAX_MB * 1024 * 1024) { setError(`The image is larger than ${MAX_MB} MB.`); return; }
        setBusy(true);
        try {
            const name = alt || altFromName(file.name);
            const r = await api.post(`/images/upload${qs({ brand, filename: file.name, alt: name })}`, file);
            setLink(r.url);
            onPick(r.url, name);
        } catch (e) {
            setError(e.message || 'The upload did not work.');
        } finally {
            setBusy(false);
        }
    };
    const photos = (products ?? []).filter((p) => p.image_url && (!filter || p.title.toLowerCase().includes(filter.toLowerCase())));
    return (<div className="imgsrc">
      {fixedMode ? null : <div className="seg sm" role="tablist" aria-label="Picture source">
        <button type="button" role="tab" aria-pressed={mode === 'dropbox'} onClick={() => setMode('dropbox')}><Icon name="folder" size="sm"/>Dropbox</button>
        {products ? <button type="button" role="tab" aria-pressed={mode === 'product'} onClick={() => setMode('product')}><Icon name="store" size="sm"/>Product photo</button> : null}
        <button type="button" role="tab" aria-pressed={mode === 'file'} onClick={() => setMode('file')}><Icon name="upload" size="sm"/>Computer</button>
        <button type="button" role="tab" aria-pressed={mode === 'link'} onClick={() => setMode('link')}><Icon name="link" size="sm"/>Link</button>
      </div>}
      {mode === 'dropbox' ? (<div className="imgsrc-dbx">
          <Button icon="folder" disabled={disabled} onClick={() => setPicker(true)}>Choose from Dropbox</Button>
          <span className="muted xs">Browse or search your Dropbox. The picture is copied into the store&rsquo;s Shopify Files.</span>
        </div>) : null}
      {mode === 'product' ? (<div className="col gap-8">
          <input className="input" value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter by product name" aria-label="Filter product photos"/>
          <div className="imgsrc-products">
            {photos.slice(0, 60).map((p) => (<button key={p.url || p.image_url} type="button" className="dbx-tile" disabled={disabled} title={p.title}
                onClick={() => onPick(p.image_url, p.title)}>
                <img src={p.image_url} alt="" loading="lazy"/><span className="dbx-name">{p.title}</span>
              </button>))}
            {!photos.length ? <div className="muted small">No product photos match.</div> : null}
          </div>
        </div>) : null}
      {mode === 'link' ? (<div className="imgsrc-link">
          <input className="input" placeholder="https://… image address" value={link} disabled={disabled} onChange={(e) => setLink(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && linkOk) useLink(); }} aria-label="Image link"/>
          <Button variant="primary" disabled={disabled || !linkOk || link.trim() === url} onClick={useLink}>Use</Button>
        </div>) : null}
      {mode === 'file' ? (<label className={`imgsrc-drop${drag ? ' drag' : ''}${disabled ? ' off' : ''}`}
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); if (!disabled) upload(e.dataTransfer.files?.[0]); }}>
          <input ref={input} type="file" accept={ACCEPT} hidden disabled={disabled || busy} onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ''; }}/>
          <Icon name={busy ? 'loader' : 'upload'} className={busy ? 'spin' : ''}/>
          <span className="strong small">{busy ? 'Uploading to Shopify…' : 'Drop an image here, or click to choose'}</span>
          <span className="muted xs">JPG, PNG, WebP or GIF up to {MAX_MB} MB. Stored in the store&rsquo;s Shopify Files.</span>
        </label>) : null}
      {error ? <div className="callout warn small" role="alert"><Icon name="alert"/><div>{error}</div></div> : null}
      {picker ? <DropboxPicker brand={brand} onClose={() => setPicker(false)} onPick={(u, a) => { setLink(u); onPick(u, a); }}/> : null}
    </div>);
}
