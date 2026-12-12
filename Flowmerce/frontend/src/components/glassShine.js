// The shine on the glass follows the mouse (owner chose this "option 3" glass on 8 Dec 2026).
//
// On a computer with a mouse, moving over a glass part slides its soft light toward the pointer: this sets
// --shine-x / --shine-y / --shine-a on that part, and globals.css paints the light there. One listener for the whole
// app, at most one update per screen refresh, and nothing at all on touch screens or when the person asks for less
// motion (the light then stays still in its default place).
//
// Error strategy: purely decorative. If anything is missing (no matchMedia, no requestAnimationFrame) it does
// nothing and the glass keeps its still light; nothing is shown to the person and nothing is logged.

// The glass parts that carry a shine. Keep in step with the glass section of globals.css (a test checks each one is
// there). Messages (.toast) are left out: they sit in a corner, away from the mouse.
export const GLASS_PARTS = [
  '.topbar', '.menu', '.dp-panel', '.monthpicker-pop', '.tag-reminder', ".seg button[aria-pressed='true']",
  '.drawer', '.dialog', '.sidebar.open', '.search-results',
];

const SELECTOR = GLASS_PARTS.join(', ');
const FOLLOW_STRENGTH = 0.7;   // the light is a little brighter while it follows the mouse (still: 0.45)

/** Start the shine; returns the function that stops it. Does nothing where it should not run. */
export function startGlassShine(win) {
  if (!followsPointer(win)) return () => {};
  let current = null;
  let spot = null;
  let queued = false;

  const paint = () => {
    queued = false;
    if (current && spot) setShine(current, spot);
  };
  const onMove = (e) => {
    const part = e.target instanceof win.Element ? e.target.closest(SELECTOR) : null;
    if (part !== current) { clearShine(current); current = part; }
    if (!part) return;
    spot = shineSpot(part.getBoundingClientRect(), e.clientX, e.clientY);
    if (!queued) { queued = true; win.requestAnimationFrame(paint); }
  };
  const onLeave = () => { clearShine(current); current = null; };

  win.document.addEventListener('pointermove', onMove, { passive: true });
  win.document.documentElement.addEventListener('pointerleave', onLeave);
  return () => {
    win.document.removeEventListener('pointermove', onMove);
    win.document.documentElement.removeEventListener('pointerleave', onLeave);
    onLeave();
  };
}

/** Whether this screen should move the shine: a real mouse, hovering, and no request for less motion. */
export function followsPointer(win) {
  if (!win || typeof win.matchMedia !== 'function' || typeof win.requestAnimationFrame !== 'function') return false;
  return win.matchMedia('(hover: hover) and (pointer: fine)').matches
    && !win.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/** Where the light sits inside a part, in the part's own pixels, kept inside its edges. Null for a part of no size. */
export function shineSpot(rect, clientX, clientY) {
  if (!rect || rect.width <= 0 || rect.height <= 0) return null;
  return {
    x: Math.round(clamp(clientX - rect.left, 0, rect.width)),
    y: Math.round(clamp(clientY - rect.top, 0, rect.height)),
  };
}

function clamp(n, lo, hi) { return Math.min(hi, Math.max(lo, n)); }

function setShine(part, spot) {
  part.style.setProperty('--shine-x', `${spot.x}px`);
  part.style.setProperty('--shine-y', `${spot.y}px`);
  part.style.setProperty('--shine-a', String(FOLLOW_STRENGTH));
}

function clearShine(part) {
  if (!part) return;
  for (const name of ['--shine-x', '--shine-y', '--shine-a']) part.style.removeProperty(name);
}
