'use client';
/**
 * Pictures: ONE section for every picture of an article (owner request 2026-12-02; it replaces the separate Featured image,
 * Every picture in the text and Pictures in the article cards, which made the editor's right column too long).
 *
 * In the editor's column only a short summary shows: the featured picture, small thumbnails of the pictures in the text,
 * and what needs attention, with an "Open pictures" button. That opens a large window:
 *   left   every place a picture goes, in story order: the featured image, then each section with its pictures, the
 *          planned lifestyle pictures not in the text yet (made, being made or failed) and sections without a picture
 *   right  the chosen place: the picture (click for full screen and zoom), alt text and caption, and
 *          Change picture (the picture studio: AI one at a time, products, Dropbox, made before, upload, link),
 *          Add to the article, Remove.
 * Every change goes into the editor like typing does: nothing is saved until the editor's Save.
 * Server: GET /articles/:id/scenes (planned lifestyle pictures), POST /articles/:id/scenes/retry.
 */
import { useEffect, useMemo, useState } from 'react';
import { api, useApi } from '../lib/api';
import { useApp } from '../lib/app';
import { Dialog, useToast } from './overlays';
import { Button, Field, Pill } from './ui';
import { Icon } from './Icon';
import { Lightbox } from './Lightbox';
import { PictureStudio } from './PictureStudio';
import { edit, parse, placePicture } from './ArticleImages';

const norm = (t) => (t || '').replace(/\s+/g, ' ').trim().toLowerCase();
const INTRO = 'Introduction';
const SCENE = { queued: ['Waiting to be made', 'neutral'], working: ['Being made', 'info'], ready: ['Made, not in the text', 'warn'], failed: ['Failed', 'crit'] };

/** Every place a picture goes, in story order. */
function slotsOf(body, scenes, featured) {
    const doc = new DOMParser().parseFromString(`<body>${body || ''}</body>`, 'text/html');
    const headings = [...doc.body.querySelectorAll('h2')].map((h) => h.textContent.replace(/\s+/g, ' ').trim());
    const pics = parse(body).out.map((p, i) => ({ ...p, index: i }));
    const out = [{ key: 'featured', kind: 'featured', label: 'Featured image', url: featured.url, alt: featured.alt }];
    const sections = [INTRO, ...headings];
    for (const h of sections) {
        const isIntro = h === INTRO;
        const here = pics.filter((p) => (isIntro ? !p.heading : norm(p.heading) === norm(h)));
        here.forEach((p, n) => out.push({ key: `img-${p.index}`, kind: 'image', section: h, label: here.length > 1 ? `${h} (${n + 1})` : h, url: p.src, alt: p.alt, caption: p.caption, captionPlain: p.captionPlain, index: p.index }));
        const waiting = (scenes ?? []).filter((x) => !x.inArticle && norm(x.afterHeading || INTRO) === norm(h));
        waiting.forEach((x) => out.push({ key: `scene-${x.id}`, kind: 'scene', section: h, label: h, url: x.imageUrl, alt: x.alt, scene: x }));
        if (!isIntro && !here.length && !waiting.length && !/faq|frequently asked/i.test(h))
            out.push({ key: `empty-${h}`, kind: 'empty', section: h, label: h });
    }
    const known = new Set(sections.map(norm));   // planned for a heading that is no longer in the text
    (scenes ?? []).filter((x) => !x.inArticle && !known.has(norm(x.afterHeading || INTRO)))
        .forEach((x) => out.push({ key: `scene-${x.id}`, kind: 'scene', section: x.afterHeading || INTRO, label: x.afterHeading || 'Lifestyle picture', url: x.imageUrl, alt: x.alt, scene: x }));
    return out;
}

const thumb = (url, w = 200) => (url ? url + (url.includes('?') ? '&' : '?') + `width=${w}` : '');

export function PicturesPanel({ article, draft, set, setBody, editable, products }) {
    const q = useApi(`/articles/${article.id}/scenes`, { remember: false });
    const scenes = q.data?.scenes ?? [];
    const moving = scenes.some((x) => ['queued', 'working'].includes(x.status)) && q.data?.active;
    useEffect(() => {
        if (!moving) return undefined;
        const t = setInterval(() => q.reload(), 6000);
        return () => clearInterval(t);
    }, [moving]);   // eslint-disable-line react-hooks/exhaustive-deps
    const [open, setOpen] = useState(false);
    const [full, setFull] = useState(null);
    const pics = useMemo(() => parse(draft.body_html).out, [draft.body_html]);
    const failed = scenes.filter((x) => x.status === 'failed').length;
    const waiting = scenes.filter((x) => x.status === 'ready' && !x.inArticle).length;
    const making = scenes.filter((x) => ['queued', 'working'].includes(x.status)).length;
    return (<div className="col gap-12">
      <div className="pics-summary">
        {draft.image_url ? (<button type="button" className="pics-featured" onClick={() => setFull({ src: draft.image_url, alt: draft.image_alt, caption: 'Featured image' })} title="Full screen and zoom">
            <img src={thumb(draft.image_url, 600)} alt={draft.image_alt}/><span className="pics-tag">Featured</span>
          </button>) : <div className="pics-featured empty"><Icon name="image"/><span className="xs muted">No featured image</span></div>}
        {pics.length ? <div className="pics-strip">{pics.slice(0, 10).map((p, i) => (
            <button key={i} type="button" onClick={() => setFull({ src: p.src, alt: p.alt, caption: p.heading ? `Under “${p.heading}”` : '' })} title={p.heading || 'Full screen'}>
              <img src={thumb(p.src)} alt="" loading="lazy"/></button>))}</div> : null}
      </div>
      <div className="row-wrap" style={{ gap: 6 }}>
        <Pill tone={pics.length >= 7 ? 'ok' : pics.length >= 5 ? 'warn' : 'crit'} dot>{pics.length} in the text · aim 7–8</Pill>
        {making ? <Pill tone="info" dot>{making} being made</Pill> : null}
        {waiting ? <Pill tone="warn">{waiting} made, not in the text</Pill> : null}
        {failed ? <Pill tone="crit">{failed} failed</Pill> : null}
      </div>
      <Button variant="primary" icon="image" onClick={() => setOpen(true)}>{editable ? 'Open pictures' : 'View pictures'}</Button>
      {open ? <PicturesWindow article={article} draft={draft} set={set} setBody={setBody} editable={editable} products={products}
        scenes={scenes} scenesInfo={q.data} reloadScenes={q.reload} onClose={() => setOpen(false)}/> : null}
      {full ? <Lightbox src={full.src} alt={full.alt} caption={full.caption} onClose={() => setFull(null)}/> : null}
    </div>);
}

function PicturesWindow({ article, draft, set, setBody, editable, products, scenes, scenesInfo, reloadScenes, onClose }) {
    const { can } = useApp();
    const toast = useToast();
    const body = draft.body_html;
    const slots = useMemo(() => slotsOf(body, scenes, { url: draft.image_url, alt: draft.image_alt }), [body, scenes, draft.image_url, draft.image_alt]);
    const [key, setKey] = useState('featured');
    const [studio, setStudio] = useState(null);
    const [full, setFull] = useState(null);
    const [busy, setBusy] = useState(false);
    const cur = slots.find((x) => x.key === key) ?? slots[0];
    const canEdit = editable && can('article:write');
    const ready = scenes.filter((x) => x.status === 'ready' && !x.inArticle && x.imageUrl && !body.includes(x.imageUrl));
    const failed = scenes.filter((x) => x.status === 'failed');

    const setAlt = (alt) => (cur.kind === 'featured' ? set('image_alt', alt) : setBody(edit(body, cur.index, (img) => img.setAttribute('alt', alt))));
    const setCaption = (text) => setBody(edit(body, cur.index, (img, doc) => {
        let fig = img.closest('figure');
        if (!fig) { fig = doc.createElement('figure'); img.replaceWith(fig); fig.appendChild(img); }
        let cap = fig.querySelector('figcaption');
        if (!text.trim()) { cap?.remove(); return; }
        if (!cap) { cap = doc.createElement('figcaption'); fig.appendChild(cap); }
        cap.textContent = text;
    }));
    const remove = () => {
        if (cur.kind === 'featured') { set('image_url', ''); return; }
        setBody(edit(body, cur.index, (img) => { const fig = img.closest('figure'); (fig && fig.querySelectorAll('img').length === 1 ? fig : img).remove(); }));
        setKey('featured');
    };
    const placeFor = (slot, url, alt) => {
        if (slot.kind === 'featured') { set('image_url', url); if (alt) set('image_alt', alt); return; }
        if (slot.kind === 'image') { setBody(edit(body, slot.index, (img) => { img.setAttribute('src', url); for (const a of ['srcset', 'sizes', 'width', 'height']) img.removeAttribute(a); if (alt) img.setAttribute('alt', alt); })); return; }
        setBody(placePicture(body, slot.section === INTRO ? '' : slot.section, url, alt, ''));
        toast.ok('Picture placed in the article. Save to keep it.');
    };
    const addAll = () => {
        let html = body;
        for (const x of ready) html = placePicture(html, x.afterHeading, x.imageUrl, x.alt, '');
        setBody(html);
        toast.ok(`${ready.length} picture${ready.length === 1 ? '' : 's'} placed in the article. Save to keep them.`);
    };
    // A made (or failed, or waiting) picture nobody wants: it leaves the list, so nothing puts it in the text later.
    const discard = async () => {
        setBusy(true);
        try { await api.post(`/articles/${article.id}/scenes/${cur.scene.id}/discard`); toast.ok('Picture discarded. It will not be added to the article.'); setKey('featured'); reloadScenes(); }
        catch (e) { toast.error(e); } finally { setBusy(false); }
    };
    const retry = async () => {
        setBusy(true);
        try { await api.post(`/articles/${article.id}/scenes/retry`); toast.ok('Making the failed pictures again.'); reloadScenes(); }
        catch (e) { toast.error(e); } finally { setBusy(false); }
    };
    const place = cur.kind === 'featured' ? 'Featured image: the banner on the blog page, blog cards and link previews.'
        : `${cur.section === INTRO ? 'Before the first heading' : `Under “${cur.section}”`}.`;
    return (<Dialog wide title="Pictures" sub="Every picture in this article, in story order. Changes go into the editor; Save to keep them." onClose={onClose}
      footer={<>
        {!scenesInfo?.active && failed.length ? <span className="xs muted" style={{ marginRight: 'auto' }}>Automatic pictures are off or have no Gemini key.</span> : null}
        {canEdit && ready.length ? <Button icon="image" onClick={addAll}>Add {ready.length} made picture{ready.length === 1 ? '' : 's'} to the article</Button> : null}
        {failed.length && can('workflow:run') ? <Button icon="refresh" loading={busy} onClick={retry}>Make {failed.length} failed again</Button> : null}
        <Button variant="primary" onClick={onClose}>Done</Button>
      </>}>
      <div className="pics">
        <nav className="pics-list" aria-label="Pictures in story order">
          {slots.map((x, i) => {
              const sc = x.scene;
              const [label, tone] = sc ? (SCENE[sc.status] ?? SCENE.queued) : x.kind === 'empty' ? ['No picture', 'neutral'] : [null];
              const newSection = i === 0 || slots[i - 1].section !== x.section;
              return (<button key={x.key} type="button" className={`pics-row${cur.key === x.key ? ' on' : ''}`} onClick={() => setKey(x.key)} aria-pressed={cur.key === x.key}>
                <span className={`pics-row-img${x.url ? '' : ' empty'}`}>{x.url ? <img src={thumb(x.url, 160)} alt="" loading="lazy"/> : <Icon name={sc?.status === 'failed' ? 'alert' : sc ? 'loader' : 'plus'} size="sm"/>}</span>
                <span className="pics-row-text">
                  <span className="small strong">{x.kind === 'featured' ? 'Featured image' : newSection ? x.label : `${x.label}`}</span>
                  {label ? <Pill tone={tone}>{label}</Pill> : <span className="xs muted">{x.kind === 'featured' ? (x.url ? 'In use' : 'Not set') : 'In the text'}</span>}
                </span>
              </button>);
          })}
        </nav>
        <section className="pics-detail">
          <div className="small muted">{place}</div>
          {cur.url ? (<button type="button" className="studio-preview" onClick={() => setFull({ src: cur.url, alt: cur.alt })} title="Full screen and zoom">
              <img src={cur.url} alt={cur.alt || ''}/><span className="studio-zoom"><Icon name="fullscreen" size="sm"/>Full screen</span>
            </button>) : (<div className="studio-preview empty"><Icon name={cur.scene?.status === 'failed' ? 'alert' : 'image'}/>
              <span className="muted xs">{cur.scene?.status === 'working' ? 'Being made…' : cur.scene?.status === 'queued' ? 'Waiting to be made' : 'No picture here yet'}</span></div>)}
          {cur.scene ? <div className="small">{cur.scene.description}</div> : null}
          {cur.scene?.error ? <div className="callout warn small"><Icon name="alert"/><div>{cur.scene.error}</div></div> : null}
          {cur.kind === 'featured' || cur.kind === 'image' ? (<>
              <Field label="Alt text" hint="What the picture shows, for search engines and screen readers">
                <input className="input" value={cur.alt || ''} readOnly={!canEdit} onChange={(e) => setAlt(e.target.value)}/></Field>
              {cur.kind === 'image' ? (cur.captionPlain ? <Field label="Caption" hint="Optional, one short line under the picture">
                  <input className="input" value={cur.caption ?? ''} readOnly={!canEdit} onChange={(e) => setCaption(e.target.value)}/></Field>
                : <div className="muted xs">Caption: &ldquo;{cur.caption}&rdquo; (it has a link: change it in the text)</div>) : null}
            </>) : null}
          {canEdit ? (<div className="row-wrap">
              <Button variant="primary" icon="sparkle" onClick={() => setStudio(cur)}>{cur.url ? 'Change picture' : 'Choose or make a picture'}</Button>
              {cur.kind === 'scene' && cur.url && cur.scene.status === 'ready' ? <Button icon="plus" onClick={() => placeFor(cur, cur.url, cur.alt)}>Add to the article</Button> : null}
              {(cur.kind === 'featured' && cur.url) || cur.kind === 'image' ? <Button variant="ghost" icon="x" onClick={remove}>Remove</Button> : null}
              {cur.kind === 'scene' && cur.scene.status !== 'working' ? <Button variant="ghost" icon="x" loading={busy} onClick={discard} title="Throw this picture away: it will not be added to the article">Discard</Button> : null}
            </div>) : null}
        </section>
      </div>
      {studio ? <PictureStudio articleId={article.id} brand={article.brand_id} products={products}
          slot={studio.kind === 'featured' ? 'featured' : `text:${studio.section}`} place={place}
          current={{ url: studio.kind === 'scene' ? '' : studio.url, alt: studio.alt }}
          onUse={(url, alt) => placeFor(studio, url, alt)} onClose={() => setStudio(null)}/> : null}
      {full ? <Lightbox src={full.src} alt={full.alt} onClose={() => setFull(null)}/> : null}
    </Dialog>);
}
