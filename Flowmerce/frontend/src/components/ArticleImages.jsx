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

function parse(html) {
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

function edit(html, index, change) {
    const { doc } = parse(html);
    const img = doc.body.querySelectorAll('img')[index];
    if (!img) return html;
    change(img, doc);
    return doc.body.innerHTML;
}

export function ArticleImages({ body, brand, products, editable, setBody }) {
    const pics = useMemo(() => parse(body).out, [body]);
    const [replacing, setReplacing] = useState(null);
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
          <a href={p.src} target="_blank" rel="noreferrer" className="artimg-thumb" title="Open the picture in a new tab">
            {p.src ? <img src={p.src} alt="" loading="lazy"/> : <Icon name="image"/>}
          </a>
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
                <Button size="sm" icon="refresh" onClick={() => setReplacing(i)}>Replace</Button>
                <Button size="sm" variant="ghost" icon="x" onClick={() => remove(i)}>Remove</Button>
              </div>) : null}
          </div>
        </div>))}
      {replacing !== null ? (<Dialog wide title={`Replace picture ${replacing + 1}`} onClose={() => setReplacing(null)}
          sub={`${pics[replacing]?.heading ? `Under “${pics[replacing].heading}”. ` : ''}The new picture keeps its place and caption. Check its alt text afterwards.`}>
          <ImageSource brand={brand} products={products} url=""
            onPick={(url, alt) => { replace(replacing, url, alt); setReplacing(null); }}/>
        </Dialog>) : null}
    </div>);
}
