'use client';
/**
 * Pictures in a picture-led blog (owner request 2026-11-30: "more images with less content", so a blog also works as
 * marketing content in emails). Shows how many pictures the text holds (aim: 5 or more) and the AI lifestyle scenes Claude
 * named for it (services/blog_scenes.py); aim: 7-8 pictures, one per section, telling the title's journey in order: each with its picture once made, and whether it is in the text yet.
 * "Add to the article" puts made pictures into the text (an approved article then goes back to review); "Make again"
 * retries failed ones. GET /articles/:id/scenes.
 */
import { useEffect, useState } from 'react';
import { api, useApi } from '../lib/api';
import { useApp } from '../lib/app';
import { Button, Pill } from './ui';
import { Icon } from './Icon';
import { useToast } from './overlays';
import { Lightbox } from './Lightbox';
import { PictureStudio } from './PictureStudio';
import { placePicture } from './ArticleImages';

const STATUS = { queued: ['Waiting', 'neutral'], working: ['Being made', 'info'], ready: ['Made', 'ok'], failed: ['Failed', 'crit'] };

export function BlogScenes({ articleId, body, editable, dirty, onChanged, brand, products, setBody }) {
    const { can } = useApp();
    const toast = useToast();
    const q = useApi(`/articles/${articleId}/scenes`, { remember: false });
    const [busy, setBusy] = useState('');
    const [full, setFull] = useState(null);
    const [studio, setStudio] = useState(null);
    const d = q.data;
    const moving = d?.scenes.some((x) => ['queued', 'working'].includes(x.status)) && d.active;
    useEffect(() => {
        if (!moving)
            return undefined;
        const t = setInterval(() => q.reload(), 6000);
        return () => clearInterval(t);
    }, [moving]); // eslint-disable-line react-hooks/exhaustive-deps
    const pictures = (body.match(/<img\b/gi) ?? []).length;
    const act = async (key, path, ok) => {
        setBusy(key);
        try {
            const r = await api.post(`/articles/${articleId}/scenes/${path}`);
            toast.ok(typeof ok === 'function' ? ok(r) : ok);
            q.reload();
            onChanged?.();
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy('');
        }
    };
    const waiting = (d?.scenes ?? []).filter((x) => x.status === 'ready' && !x.inArticle);
    const failed = (d?.scenes ?? []).filter((x) => x.status === 'failed');
    return (<div className="col gap-12">
      <div className="row-wrap" style={{ gap: 8 }}>
        <Pill tone={pictures >= 7 ? 'ok' : pictures >= 5 ? 'warn' : 'crit'} dot>{pictures} picture{pictures === 1 ? '' : 's'} in the text</Pill>
        <span className="muted xs">Aim for 7–8, one per section, telling the title&rsquo;s journey in order: product photos, plus the lifestyle pictures below.</span>
      </div>
      {!d ? null : !d.scenes.length ? <div className="muted small">No lifestyle pictures were planned for this article. New drafts from Claude name up to 5.</div> : (<>
          {!d.active ? <div className="callout warn small"><Icon name="alert"/><div>Automatic images are off{d.configured ? '' : ' (no image API key is set)'}, so these lifestyle pictures wait. Switch them on under SEO &amp; Blog → Overview → Featured images.</div></div> : null}
          <div className="scene-list">
            {d.scenes.map((x) => {
                const [label, tone] = STATUS[x.status] ?? STATUS.queued;
                return (<div key={x.id} className="scene-item">
                  {x.imageUrl ? <button type="button" onClick={() => setFull(x)} title="Full screen and zoom" style={{ padding: 0, border: 0, background: 'none', cursor: 'zoom-in' }}>
                      <img src={x.imageUrl} alt={x.alt} className="scene-thumb"/></button> : <span className="scene-thumb empty"><Icon name="image"/></span>}
                  <div className="scene-text">
                    <div className="row-wrap" style={{ gap: 6 }}><Pill tone={tone} dot={x.status === 'working'}>{label}</Pill>{x.inArticle ? <Pill tone="ok">In the text</Pill> : null}</div>
                    <div className="small">{x.description}</div>
                    {x.afterHeading ? <div className="muted xs">Under “{x.afterHeading}”</div> : null}
                    {x.error ? <div className="xs" style={{ color: 'var(--crit)' }}>{x.error}</div> : null}
                    {editable && setBody && can('article:write') && x.status !== 'working' ? <div><Button size="sm" icon="sparkle" onClick={() => setStudio(x)}>
                      {x.imageUrl ? 'Change picture' : 'Choose or make a picture'}</Button></div> : null}
                  </div>
                </div>);
            })}
          </div>
          <div className="row-wrap" style={{ gap: 8 }}>
            {waiting.length && editable && can('article:write') ? <Button size="sm" variant="primary" icon="image" loading={busy === 'insert'} disabled={dirty}
              title={dirty ? 'Save your edits first' : 'Puts the made pictures under their headings as a new version'}
              onClick={() => act('insert', 'insert', (r) => `${r.added} picture${r.added === 1 ? '' : 's'} added to the article.`)}>Add {waiting.length} to the article</Button> : null}
            {failed.length && can('workflow:run') ? <Button size="sm" icon="refresh" loading={busy === 'retry'} onClick={() => act('retry', 'retry', 'Making them again.')}>Make again</Button> : null}
          </div>
        </>)}
      {full ? <Lightbox src={full.imageUrl} alt={full.alt} caption={full.afterHeading ? `Under “${full.afterHeading}”` : ''} onClose={() => setFull(null)}/> : null}
      {studio ? <PictureStudio articleId={articleId} brand={brand} products={products} slot={`text:${studio.afterHeading || 'Introduction'}`}
          place={`Lifestyle picture${studio.afterHeading ? ` under “${studio.afterHeading}”` : ''}. Save the article afterwards to keep it.`}
          current={{ url: studio.inArticle ? studio.imageUrl : '', alt: studio.alt }}
          onUse={(url, alt) => { setBody(placePicture(body, studio.afterHeading, url, alt, studio.inArticle ? studio.imageUrl : '')); toast.ok('Picture placed in the article. Save to keep it.'); }}
          onClose={() => setStudio(null)}/> : null}
    </div>);
}
