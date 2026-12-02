'use client';
/**
 * Every picture in the article's text, one row each (owner request 2026-12-01: "full access to change each particular
 * image in the blog"). For each picture: where it sits (the heading above it), a preview, and
 *   Replace   - from Dropbox, a product photo, this computer or a link (components/ImageSource.jsx)
 *   Alt text  - what the picture shows
 *   Caption   - when the caption is plain text (a caption with a product link is edited in the text itself)
 *   Remove    - the picture, with its <figure> wrapper when the figure holds nothing else.
 * Changes go into the article's text like typing does: nothing is saved until "Save". `setBody(html)` updates the editor.
 */
import { useMemo, useState } from 'react';
import { Dialog } from './overlays';
import { Button, Field } from './ui';
import { Icon } from './Icon';
import { ImageSource } from './ImageSource';
import { Lightbox } from './Lightbox';
import { PictureStudio } from './PictureStudio';

export function parse(html) {
    const doc = new DOMParser().parseFromString(`<body>${html || ''}</body>`, 'text/html');
    let heading = '';
    const out = [];
    for (const el of doc.body.querySelectorAll('h2, h3, img')) {
        if (el.tagName !== 'IMG') { heading = el.textContent.trim(); continue; }
        const fig = el.closest('figure');
        const cap = fig?.querySelector('figcaption') ?? null;
        out.push({ src: el.getAttribute('src') || '', alt: el.getAttribute('alt') || '', heading,
            caption: cap ? cap.textContent.trim() : null, captionPlain: cap ? cap.children.length === 0 : true });
    }
    return { doc, out };
}

/** Put a picture in the section under `heading`: in place of `oldUrl` when that picture is in the text, otherwise as a new
 * <figure> at the end of the section (before the next h2), or at the end of the article when the heading is not found. */
export function placePicture(html, heading, url, alt, oldUrl) {
    const doc = new DOMParser().parseFromString(`<body>${html || ''}</body>`, 'text/html');
    const old = oldUrl ? [...doc.body.querySelectorAll('img')].find((i) => i.getAttribute('src') === oldUrl) : null;
    if (old) {
        old.setAttribute('src', url);
        for (const a of ['srcset', 'sizes', 'width', 'height']) old.removeAttribute(a);
        if (alt) old.setAttribute('alt', alt);
        return doc.body.innerHTML;
    }
    const fig = doc.createElement('figure');
    const img = doc.createElement('img');
    img.setAttribute('src', url);
    img.setAttribute('alt', alt || '');
    img.setAttribute('loading', 'lazy');
    fig.appendChild(img);
    if (alt) { const cap = doc.createElement('figcaption'); cap.textContent = alt; fig.appendChild(cap); }
    const norm = (t) => t.replace(/\s+/g, ' ').trim().toLowerCase();
    const heads = [...doc.body.querySelectorAll('h2')];
    const at = heads.findIndex((h) => norm(h.textContent) === norm(heading || ''));
    const next = at >= 0 ? heads[at + 1] : null;
    if (at >= 0 && next) next.parentNode.insertBefore(fig, next);
    else doc.body.appendChild(fig);
    return doc.body.innerHTML;
}

export function edit(html, index, change) {
    const { doc } = parse(html);
    const img = doc.body.querySelectorAll('img')[index];
    if (!img) return html;
    change(img, doc);
    return doc.body.innerHTML;
}

export function ArticleImages({ articleId, body, brand, products, editable, setBody }) {
    const pics = useMemo(() => parse(body).out, [body]);
    const [replacing, setReplacing] = useState(null);
    const [full, setFull] = useState(null);
    const setAlt = (i, alt) => setBody(edit(body, i, (img) => img.setAttribute('alt', alt)));
    const setCaption = (i, text) => setBody(edit(body, i, (img, doc) => {
        let fig = img.closest('figure');
        if (!fig) {
            fig = doc.createElement('figure');
            img.replaceWith(fig);
            fig.appendChild(img);
        }
        let cap = fig.querySelector('figcaption');
        if (!text.trim()) { cap?.remove(); return; }
        if (!cap) { cap = doc.createElement('figcaption'); fig.appendChild(cap); }
        cap.textContent = text;
    }));
    const replace = (i, url, alt) => setBody(edit(body, i, (img) => {
        img.setAttribute('src', url);
        for (const a of ['srcset', 'sizes', 'width', 'height']) img.removeAttribute(a);   // they described the old picture
        if (alt) img.setAttribute('alt', alt);
    }));
    const remove = (i) => setBody(edit(body, i, (img) => {
        const fig = img.closest('figure');
        const alone = fig && fig.querySelectorAll('img').length === 1;
        (alone ? fig : img).remove();
    }));
    if (!pics.length)
        return <div className="muted small">No pictures in the text yet. Add them with the picture button in the editor toolbar, or let the AI lifestyle scenes fill them in.</div>;
    return (<div className="artimg">
      {pics.map((p, i) => (<div key={i} className="artimg-row">
          <button type="button" className="artimg-thumb" title="Full screen and zoom" onClick={() => p.src && setFull(p)} style={{ padding: 0, border: 0, cursor: 'zoom-in' }}>
            {p.src ? <img src={p.src} alt="" loading="lazy"/> : <Icon name="image"/>}
          </button>
          <div className="artimg-body">
            <div className="row gap-8" style={{ alignItems: 'baseline', flexWrap: 'wrap' }}>
              <span className="strong small">Picture {i + 1} of {pics.length}</span>
              <span className="muted xs">{p.heading ? `under “${p.heading}”` : 'before the first heading'}</span>
            </div>
            <Field label="Alt text"><input className="input" value={p.alt} readOnly={!editable} onChange={(e) => setAlt(i, e.target.value)}
              placeholder="What the picture shows" aria-label={`Alt text of picture ${i + 1}`}/></Field>
            {p.captionPlain ? (<Field label="Caption" hint="Optional, one short line under the picture">
                <input className="input" value={p.caption ?? ''} readOnly={!editable} onChange={(e) => setCaption(i, e.target.value)} aria-label={`Caption of picture ${i + 1}`}/>
              </Field>) : <div className="muted xs">Caption: &ldquo;{p.caption}&rdquo; (it has a link: change it in the text)</div>}
            {editable ? (<div className="row gap-8">
                <Button size="sm" icon="sparkle" onClick={() => setReplacing(i)}>Change picture</Button>
                <Button size="sm" variant="ghost" icon="x" onClick={() => remove(i)}>Remove</Button>
              </div>) : null}
          </div>
        </div>))}
      {replacing !== null && articleId ? (<PictureStudio articleId={articleId} brand={brand} products={products}
          slot={`text:${pics[replacing]?.heading || 'Introduction'}`}
          place={`Picture ${replacing + 1}${pics[replacing]?.heading ? `, under “${pics[replacing].heading}”` : ''}. The new picture keeps its place and caption.`}
          current={{ url: pics[replacing]?.src, alt: pics[replacing]?.alt }}
          onUse={(url, alt) => replace(replacing, url, alt)} onClose={() => setReplacing(null)}/>) : null}
      {replacing !== null && !articleId ? (<Dialog wide title={`Replace picture ${replacing + 1}`} onClose={() => setReplacing(null)}>
          <ImageSource brand={brand} products={products} url="" onPick={(url, alt) => { replace(replacing, url, alt); setReplacing(null); }}/>
        </Dialog>) : null}
      {full ? <Lightbox src={full.src} alt={full.alt} caption={full.heading ? `Under “${full.heading}”` : ''} onClose={() => setFull(null)}/> : null}
    </div>);
}
