// On a phone the top bar slides away while the person reads down the page and comes back the moment they scroll up,
// like the bars in iPhone apps (owner approved the Apple motion set on 8 Dec 2026, part D).
//
// This only adds or removes the class .tucked on the top bar; globals.css moves the bar, and only below 640px wide, so
// computers and tablets never see a change. One passive scroll listener, at most one check per screen refresh.
//
// Error strategy: purely a convenience. If anything is missing (no requestAnimationFrame, no top bar) it does nothing
// and the bar simply stays put; nothing is shown to the person and nothing is logged.

export const TUCK_AFTER = 64;   // px from the top: above this the bar always shows
export const MIN_STEP = 6;      // px: smaller movements (a finger resting, a bounce) change nothing

/** Start watching the scroll; returns the function that stops it. */
export function startTopbarTuck(win) {
  if (!win || typeof win.requestAnimationFrame !== 'function' || !win.document) return () => {};
  let state = { tucked: false, anchor: win.scrollY || 0 };
  let queued = false;

  const check = () => {
    queued = false;
    const next = nextTuck(state, win.scrollY || 0);
    if (next.tucked !== state.tucked) win.document.querySelector('.topbar')?.classList.toggle('tucked', next.tucked);
    state = next;
  };
  const onScroll = () => {
    if (!queued) { queued = true; win.requestAnimationFrame(check); }
  };

  win.addEventListener('scroll', onScroll, { passive: true });
  return () => {
    win.removeEventListener('scroll', onScroll);
    win.document.querySelector('.topbar')?.classList.remove('tucked');
  };
}

/**
 * Whether the bar should be tucked after the page moved to `y`, given the last state. The anchor is where the last
 * real movement ended, so a slow scroll made of many tiny steps still counts once it adds up to MIN_STEP.
 */
export function nextTuck(state, y) {
  if (y <= TUCK_AFTER) return { tucked: false, anchor: y };
  const step = y - state.anchor;
  if (step >= MIN_STEP) return { tucked: true, anchor: y };
  if (step <= -MIN_STEP) return { tucked: false, anchor: y };
  return state;
}
