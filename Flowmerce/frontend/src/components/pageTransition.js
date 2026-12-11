// Moving to another page from the sidebar fades the old page into the new one while the top bar and the sidebar stay
// still (owner approved 8 Dec 2026, the second step after the Apple motion set).
//
// It uses the browser's own page-change fade (document.startViewTransition): the browser takes a picture of the page,
// the app moves to the new page, and the two pictures are faded across. Shell.jsx reports every page that comes on
// screen with `arrived(pathname, query)` (the app's own address, without the demo build's base path); the fade ends when
// the page it was heading for arrives, or after MAX_WAIT_MS (a slow answer from the hosted app), so the screen never looks
// frozen and the page then changes as it does today. Only the latest fade counts: a second click during a fade takes
// over, and only the latest fade may take the names off. globals.css draws the fade and names the top bar and sidebar
// only while .page-changing is on the page (a name left on would stop the top bar's glass blurring).
//
// Error strategy: purely decorative. Without the browser feature, with less motion asked for, for a click with a
// modifier key (new tab) or a link to the page already open, it steps aside and the link works exactly as before.
// Nothing is shown to the person and nothing is logged.

export const MAX_WAIT_MS = 600;
const CHANGING = 'page-changing';

/** Make one page changer for the app. `go(href)` moves to a page; returns { onLinkClick, arrived }. */
export function createPageChanger(win, go) {
  let here = null;        // the page on screen, as pageKey()
  let latest = 0;         // number of the latest fade
  let heading = null;     // { key, done } of the latest fade, while it waits for its page

  /** A page is on screen: remember it, and end the latest fade if this is the page it was heading for. */
  const arrived = (pathname, query = '') => {
    here = pageKey(pathname, query);
    if (heading && heading.key === here) heading.done();
  };

  const fadeTo = (href) => {
    const id = ++latest;
    const key = hrefKey(href);
    const root = win.document.documentElement;
    root.classList.add(CHANGING);
    const fade = win.document.startViewTransition(() => new Promise((resolve) => {
      const timer = win.setTimeout(done, MAX_WAIT_MS);
      function done() {
        win.clearTimeout(timer);
        if (heading?.done === done) heading = null;
        resolve();
      }
      if (id !== latest) { done(); return; }     // a later click took over: let this one go at once
      heading = { key, done };
      go(href);
    }));
    fade.finished.finally(() => { if (id === latest) root.classList.remove(CHANGING); });
  };

  /** For a sidebar link's onClick: takes the click over only when the fade should run. */
  const onLinkClick = (event, href) => {
    if (!shouldFade(win, event) || here === hrefKey(href)) return;
    event.preventDefault();
    fadeTo(href);
  };

  return { onLinkClick, arrived };
}

/** Whether this click may fade: a plain left click, where the browser can and the person wants it. */
export function shouldFade(win, event) {
  if (!win || typeof win.document?.startViewTransition !== 'function') return false;
  if (typeof win.matchMedia !== 'function' || win.matchMedia('(prefers-reduced-motion: reduce)').matches) return false;
  if (event.defaultPrevented || event.button !== 0) return false;
  return !(event.metaKey || event.ctrlKey || event.shiftKey || event.altKey);
}

/** One way of writing a page's address, so a link and the page on screen compare equal: no trailing slash, '?' query. */
export function pageKey(pathname, query = '') {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname;
  const q = String(query).replace(/^\?/, '');
  return q ? `${path}?${q}` : path;
}

/** The page key of a sidebar link such as '/cro?tab=landing'. */
export function hrefKey(href) {
  const url = new URL(href, 'http://flowmerce.local');
  return pageKey(url.pathname, url.search);
}
