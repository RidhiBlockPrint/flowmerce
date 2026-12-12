'use client';
import { useEffect, useRef } from 'react';
import { createAmbient } from './ambient.worker';

/* The same width as the phone rules in globals.css: no moving background there (owner, 8 Dec 2026). */
const PHONE_QUERY = '(max-width: 640px)';
const isPhone = () => typeof matchMedia === 'function' && matchMedia(PHONE_QUERY).matches;
/* The background holds still while the page scrolls, and moves again this long after the last scroll (8 Dec 2026):
 * scrolling then has the screen's whole frame time to itself. */
const SCROLL_SETTLE_MS = 200;

/**
 * The slow "thread" behind every page (drawing in ambient.worker.js). Purely decorative (aria-hidden, no pointer
 * events). It draws every frame with time-based motion, and where the browser allows it the drawing runs in a Web
 * Worker on an OffscreenCanvas, so loading a page never makes it stutter; elsewhere the same drawing runs here.
 * One still frame when the viewer asks for reduced motion; nothing is drawn while the tab is hidden or the page scrolls.
 *
 * The canvas is created here rather than in JSX: a canvas handed to a worker can never be handed over again, and
 * React (strict mode) mounts effects twice in development, so each mount gets a fresh canvas.
 *
 * Not drawn at all on a phone (owner, 8 Dec 2026): the CEO reads Flowmerce mostly on a phone, where a picture that
 * moves all the time only costs battery.
 */
export function AmbientBackground() {
    const ref = useRef(null);
    useEffect(() => {
        const box = ref.current;
        if (!box || isPhone())
            return undefined;
        const canvas = document.createElement('canvas');
        canvas.className = 'ambient-bg';
        box.appendChild(canvas);
        const still = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
        const dims = () => ({ w: window.innerWidth, h: window.innerHeight, dpr: window.devicePixelRatio || 1 });
        let worker = null;
        let local = null;
        if (typeof canvas.transferControlToOffscreen === 'function' && typeof Worker === 'function') {
            try {
                worker = new Worker(new URL('./ambient.worker.js', import.meta.url), { type: 'module' });
                const off = canvas.transferControlToOffscreen();
                worker.postMessage({ type: 'start', canvas: off, still, ...dims() }, [off]);
            } catch {
                worker?.terminate();
                worker = null;
            }
        }
        if (!worker) {
            const { w, h, dpr } = dims();
            try { local = createAmbient(canvas, { w, h, dpr, still }); } catch { /* no 2D canvas: leave the background plain */ }
        }
        const send = (msg) => (worker ? worker.postMessage(msg) : null);
        const onResize = () => {
            const d = dims();
            if (worker) send({ type: 'resize', ...d });
            else local?.resize(d.w, d.h, d.dpr);
        };
        const tell = (type) => (worker ? send({ type }) : local?.[type]());
        const onVis = () => tell(document.hidden ? 'pause' : 'resume');
        let settle = 0;
        const onScroll = () => {
            if (!settle) tell('pause');
            clearTimeout(settle);
            settle = setTimeout(() => { settle = 0; if (!document.hidden) tell('resume'); }, SCROLL_SETTLE_MS);
        };
        window.addEventListener('resize', onResize);
        document.addEventListener('visibilitychange', onVis);
        window.addEventListener('scroll', onScroll, { passive: true });
        return () => {
            clearTimeout(settle);
            window.removeEventListener('resize', onResize);
            document.removeEventListener('visibilitychange', onVis);
            window.removeEventListener('scroll', onScroll);
            worker?.terminate();
            local?.stop();
            canvas.remove();
        };
    }, []);
    return <div ref={ref} aria-hidden="true"/>;
}
