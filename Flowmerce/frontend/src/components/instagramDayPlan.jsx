'use client';
/*
 * Instagram: the day plan's two helps on a post (owner, 29 Dec 2026: a carousel in 2 days, a Reel in 3;
 * docs/plans/instagram-day-plan.md). Shown while INSTAGRAM_DAY_PLAN is on (the post's answer carries `day_plan`).
 *   PicturePrompts  a folded section on a carousel. Opened, it asks once for one prompt a slide, each built by the server
 *                   from the saved Script, Shot list and products, with the product photos to attach. "Shoot it if you
 *                   can" comes first; a slide made with a prompt is AI-made, and the section says to tick it and to
 *                   switch Instagram's AI label on. A slide the server gives no prompt (it names a product without a
 *                   photo, or more than three) says why instead; a slide whose prompt leaves the Shot list out (it
 *                   names a product the picture does not show) says so under its photos. After a save of the post it
 *                   asks again, so a copied prompt never holds older words or products.
 *   SuggestTime     a button beside the post's time: the two busiest hours of that weekday at the store, and "Use" to
 *                   put the start of them in the time box (saved with the post's other changes).
 * Opening a post asks for nothing more: each is one request, made only on a press. Nothing is saved, sent or paid for.
 * A read that fails says so in a toast (the time) or in the section with Try again (the prompts); what the server cannot
 * build is said in a plain line. View-only people read and copy; only people who can change the post see "Use".
 */
import { useState } from 'react';
import { api, useApi } from '../lib/api';
import { bestTimeLine, bestTimePath, copiedText, leftOutText } from '../lib/instagramDayPlan';
import { useToast } from './overlays';
import { Button, ErrorState, LoadingBlock } from './ui';

/** `version`: the post's saved version; the prompts are read again when it changes. */
export function PicturePrompts({ postId, version }) {
    const [open, setOpen] = useState(false);
    return (<details className="more" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>Picture prompts for Higgsfield or Gemini</summary>
      {open ? <Prompts key={version} postId={postId}/> : null}
    </details>);
}

function Prompts({ postId }) {
    const q = useApi(`/instagram/posts/${encodeURIComponent(postId)}/picture-prompts`, { remember: false });
    if (q.error) return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={3}/>;
    if (!q.data.available) return <p className="small muted" role="status" style={{ margin: '8px 0 0' }}>{q.data.why}</p>;
    return (<div className="col" style={{ gap: 10, marginTop: 8 }}>
      <p className="small" style={{ margin: 0 }}><b>{q.data.shoot_first}</b></p>
      <p className="small muted" style={{ margin: 0 }}>Built from the saved Script, Shot list and products. Save the post first if you changed them.</p>
      {q.data.no_photo.length ? <p className="small" role="status" style={{ margin: 0 }}>{leftOutText(q.data.no_photo)}</p> : null}
      {q.data.slides.map((slide) => (slide.prompt ? <SlidePrompt key={slide.n} slide={slide}/> : <SlideWithout key={slide.n} slide={slide}/>))}
      <p className="small" role="note" style={{ margin: 0 }}>{q.data.ai_label}</p>
    </div>);
}

function SlidePrompt({ slide }) {
    const toast = useToast();
    const copy = async () => {
        try { await navigator.clipboard.writeText(slide.prompt); toast.ok(copiedText(slide)); }
        catch { toast.error(new Error('The browser did not allow copying. Open the prompt below and copy it by hand.')); }
    };
    return (<section className="card" aria-label={`Slide ${slide.n}`} style={{ padding: 10 }}>
      <div className="row-wrap" style={{ gap: 8, alignItems: 'flex-start' }}>
        <div style={{ flex: '1 1 220px', minWidth: 0 }}><b>Slide {slide.n}</b><p className="small" style={{ margin: '2px 0 0' }}>{slide.scene}</p></div>
        <Button size="sm" icon="copy" onClick={copy}>Copy prompt</Button>
      </div>
      <ul className="small" style={{ margin: '6px 0 0', paddingLeft: 18 }}>
        {slide.products.map((p) => <li key={p.photo}>Attach: <a href={p.photo} target="_blank" rel="noreferrer">{p.title} (photo)</a></li>)}
      </ul>
      {slide.note ? <p className="small" role="status" style={{ margin: '6px 0 0' }}>{slide.note}</p> : null}
      <details className="more" style={{ marginTop: 8, paddingTop: 6 }}><summary>Read the prompt</summary><p className="small" style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', margin: '6px 0 0' }}>{slide.prompt}</p></details>
    </section>);
}

/** A slide the server gives no prompt, and why (its product has no photo, or it names too many). */
function SlideWithout({ slide }) {
    return (<section className="card" aria-label={`Slide ${slide.n}`} style={{ padding: 10 }}>
      <b>Slide {slide.n}</b><p className="small" style={{ margin: '2px 0 0' }}>{slide.scene}</p>
      <p className="small" role="status" style={{ margin: '6px 0 0' }}><b>No prompt.</b> {slide.why}</p>
    </section>);
}

export function SuggestTime({ brand, day, canChange, onUse }) {
    const toast = useToast();
    const [found, setFound] = useState(null); // { day, answer }: a suggestion holds for one date
    const [busy, setBusy] = useState(false);
    const ask = async () => {
        setBusy(true);
        try { setFound({ day, answer: await api.get(bestTimePath(brand, day)) }); }
        catch (e) { toast.error(e); }
        finally { setBusy(false); }
    };
    const shown = found?.day === day ? found.answer : null;
    return (<div className="row-wrap" style={{ gap: 8, alignItems: 'center' }}>
      <Button size="sm" variant="ghost" icon="clock" loading={busy} onClick={ask}>Suggest a time</Button>
      {shown ? <span className="small" role="status">{bestTimeLine(shown)}</span> : null}
      {shown?.available && canChange ? <Button size="sm" onClick={() => onUse(shown.time)}>Use {shown.time}</Button> : null}
    </div>);
}
