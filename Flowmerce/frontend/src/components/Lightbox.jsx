'use client';
/**
 * A picture in full screen with zoom (owner request 2026-12-02). Mouse wheel, the + and − buttons or the + / − keys zoom;
 * double-click switches between "fit" and 250%; drag to move around a zoomed picture; 0 fits it again; Esc closes.
 * It sits above any dialog: its Escape is caught first, so closing it leaves the dialog underneath open.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Icon } from './Icon';

const MIN = 1;
const MAX = 8;
const clamp = (z) => Math.min(MAX, Math.max(MIN, z));

export function Lightbox({ src, alt, caption, onClose }) {
    const [zoom, setZoom] = useState(1);
    const [pos, setPos] = useState({ x: 0, y: 0 });
    const drag = useRef(null);
    const zoomTo = useCallback((z) => { const n = clamp(z); setZoom(n); if (n === 1) setPos({ x: 0, y: 0 }); }, []);
    useEffect(() => {
        const onKey = (e) => {
            if (e.key === 'Escape') { e.stopPropagation(); e.preventDefault(); onClose(); }
            else if (e.key === '+' || e.key === '=') zoomTo(zoom * 1.25);
            else if (e.key === '-') zoomTo(zoom / 1.25);
            else if (e.key === '0') zoomTo(1);
        };
        window.addEventListener('keydown', onKey, true);
        return () => window.removeEventListener('keydown', onKey, true);
    }, [zoom, zoomTo, onClose]);
    const onWheel = (e) => zoomTo(zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15));
    const down = (e) => { if (zoom > 1) { drag.current = { x: e.clientX - pos.x, y: e.clientY - pos.y }; e.currentTarget.setPointerCapture(e.pointerId); } };
    const move = (e) => { if (drag.current) setPos({ x: e.clientX - drag.current.x, y: e.clientY - drag.current.y }); };
    const up = () => { drag.current = null; };
    return createPortal(<div className="lightbox" role="dialog" aria-modal="true" aria-label={alt || 'Picture in full screen'}
        onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="lightbox-bar">
        <span className="lightbox-cap">{caption || alt}</span>
        <button type="button" className="lightbox-btn" onClick={() => zoomTo(zoom / 1.25)} aria-label="Zoom out" disabled={zoom <= MIN}><Icon name="zoomOut"/></button>
        <button type="button" className="lightbox-btn lightbox-pct" onClick={() => zoomTo(1)} title="Fit to the screen (0)">{Math.round(zoom * 100)}%</button>
        <button type="button" className="lightbox-btn" onClick={() => zoomTo(zoom * 1.25)} aria-label="Zoom in" disabled={zoom >= MAX}><Icon name="zoomIn"/></button>
        <a className="lightbox-btn" href={src} target="_blank" rel="noreferrer" aria-label="Open the original in a new tab" title="Open the original"><Icon name="external"/></a>
        <button type="button" className="lightbox-btn" onClick={onClose} aria-label="Close" autoFocus><Icon name="close"/></button>
      </div>
      <div className={`lightbox-stage${zoom > 1 ? ' zoomed' : ''}`} onWheel={onWheel} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}
        onDoubleClick={() => zoomTo(zoom > 1 ? 1 : 2.5)} onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
        <img src={src} alt={alt || ''} draggable={false}
          style={{ transform: `translate(${pos.x}px, ${pos.y}px) scale(${zoom})`, transition: drag.current ? 'none' : 'transform 120ms ease-out' }}/>
      </div>
      <div className="lightbox-hint">Scroll or + / − to zoom · double-click to switch · drag to move · Esc to close</div>
    </div>, document.body);
}
