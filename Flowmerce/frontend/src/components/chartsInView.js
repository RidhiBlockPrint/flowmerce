// Charts draw themselves when their card scrolls into view, not all at once when the page opens, so the person sees
// every chart draw (owner approved the Apple motion set on 8 Dec 2026, part F).
//
// globals.css pauses each chart's drawing while the page carries .charts-wait and its card has no [data-seen]. This
// file adds .charts-wait only once it is running, then marks each card [data-seen] the first time it comes on screen.
// One IntersectionObserver for the whole app; new cards are picked up when elements are added (text changes, such as
// figures counting up, are ignored), at most once per screen refresh.
//
// Error strategy: purely decorative. Where the browser lacks a needed part, or the person asks for less motion, it
// never starts, the page never gets .charts-wait, and every chart draws on open as before. Nothing is shown or logged.

const CARDS = ':is(.card, .kpi):not([data-watched])';
const START_INSIDE = '0px 0px -10% 0px';   // a card counts as seen once it is a little way onto the screen

/** Start watching; returns the function that stops it (and lets every chart draw). */
export function startChartsInView(win) {
  if (!canWatch(win)) return () => {};
  const doc = win.document;
  const seen = new win.IntersectionObserver(markSeen, { rootMargin: START_INSIDE });
  let queued = false;

  function markSeen(entries) {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.setAttribute('data-seen', '');
      seen.unobserve(entry.target);
    }
  }
  const watchNewCards = () => {
    queued = false;
    for (const card of doc.querySelectorAll(CARDS)) {
      card.setAttribute('data-watched', '');
      seen.observe(card);
    }
  };
  const added = new win.MutationObserver((records) => {
    if (queued || !addsElements(records)) return;
    queued = true;
    win.requestAnimationFrame(watchNewCards);
  });

  doc.documentElement.classList.add('charts-wait');
  watchNewCards();
  added.observe(doc.body, { childList: true, subtree: true });
  return () => {
    added.disconnect();
    seen.disconnect();
    doc.documentElement.classList.remove('charts-wait');
  };
}

/** Whether this browser and person get the wait: all the parts are there and no one asked for less motion. */
export function canWatch(win) {
  if (!win || !win.document?.body) return false;
  if (typeof win.IntersectionObserver !== 'function' || typeof win.MutationObserver !== 'function') return false;
  if (typeof win.requestAnimationFrame !== 'function' || typeof win.matchMedia !== 'function') return false;
  return !win.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/** Whether any of these changes added an element (a new card may be among them); text-only changes do not count. */
export function addsElements(records) {
  return records.some((r) => Array.from(r.addedNodes ?? []).some((node) => node.nodeType === 1));
}
