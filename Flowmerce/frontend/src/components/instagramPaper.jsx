'use client';
/*
 * Instagram: words drawn on paper only (an edit brief, a shoot day), and a Story's frames as every print shows them. While this is on the page its children stand in the
 * page body, hidden on screen, and the browser's print window opens once; globals.css (.ig-brief) prints nothing else.
 * `onDone` is called when that window closes, whether or not it printed, so the caller takes this off the page again.
 */
import { useEffect } from 'react';
import { createPortal } from 'react-dom';

/** A Story's frames, one a line, with the sticker and the picture of each. */
export function FramesOnPaper({ frames }) {
    return (<section><h2>Story frames</h2><ol>{frames.map((f, i) => (
      <li key={i}>{f.text}{f.sticker ? ` · Sticker: ${f.sticker}` : ''}{f.asset ? ` · Picture: ${f.asset}` : ''}</li>))}</ol></section>);
}

export function OnPaper({ className = '', onDone, children }) {
    useEffect(() => {
        window.addEventListener('afterprint', onDone);
        // A moment later, and called off when taken away: the development app puts every new piece on the page twice.
        const soon = setTimeout(() => window.print());
        return () => { clearTimeout(soon); window.removeEventListener('afterprint', onDone); };
    }, []); // eslint-disable-line react-hooks/exhaustive-deps -- once, when it is put on the page: never print twice
    return createPortal(<article className={`ig-brief ${className}`} aria-hidden="true">{children}</article>, document.body);
}
