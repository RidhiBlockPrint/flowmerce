'use client';
/**
 * Thin helpers over the Next.js App Router (next/navigation) that keep the page code short:
 * `useNavigate()` pushes a route, `useSearchParams()` returns [params, setParams] where setParams
 * rewrites the query string of the current page (optionally replacing the history entry).
 *
 * The rules for what the address holds (brand, Back steps, depth) are in lib/address.mjs.
 */
import { useRouter, useSearchParams as useNextSearchParams } from 'next/navigation';
import { useCallback } from 'react';
import { DEPTH_KEY, addressStep, choiceFrom, depthOnArrival, keepBrand, stepKey, stepsBackTo, withChoice } from './address.mjs';

export { useParams, usePathname } from 'next/navigation';

export function useNavigate() {
  const router = useRouter();
  return useCallback((to) => router.push(to), [router]);
}

/**
 * Tabs, filters and pages live in the query string. Changing only the query string goes through the browser's own
 * history API, which Next.js watches (useSearchParams updates at once), instead of router.replace/push: those ask the
 * server for the page again before anything changes on screen, which made every tab or filter click wait one extra
 * round trip (~135 ms on the hosted copy) before the tab even highlighted and its data request could start.
 *
 * A move to another tab is always a new Back step, even when the page asks to replace (owner, 18 Dec 2026: Back used
 * to skip the tab a person came from). The brand in the address is left as it is: only the top bar changes it.
 */
export function useSearchParams() {
  const sp = useNextSearchParams();
  const setSp = useCallback((next, opts = {}) => {
    const current = window.location.search;
    const q = keepBrand(new URLSearchParams(next).toString(), current);
    const url = addressFor(q);
    if (addressStep(current, q, opts) === 'replace') replaceAddress(url);
    else {
      const from = hereKey();
      pushAddress(url);
      cameFrom.set(hereKey(), from);
    }
  }, []);
  return [sp, setSp];
}

/**
 * A choice kept in the address (a filter, sort or view) instead of only on screen, so a shared link opens the same view:
 * returns [value, setValue]. Changing it replaces the current step (no Back step per click). `opts`: { allowed, fallback }
 * (lib/address.mjs choiceFrom).
 */
export function useQueryChoice(key, opts = {}) {
  const [sp, setSp] = useSearchParams();
  const fallback = opts.fallback ?? '';
  const value = choiceFrom(sp.toString(), key, opts);
  const setValue = useCallback((v) => setSp(withChoice(window.location.search, key, v, fallback), { replace: true }), [setSp, key, fallback]);
  return [value, setValue];
}

/** Each step this page load added with setSp, to the step it was added on (step keys), so closing a panel can go
 *  Back instead of leaving a second step on the same view. */
const cameFrom = new Map();

/**
 * Closes what is open (panels named in the address) and shows query `next`: goes Back past every panel step this page
 * load opened on the way, so a later Back does not land on the same view again; otherwise (opened from a shared link)
 * replaces the address.
 */
export function closeStep(next) {
  const q = keepBrand(new URLSearchParams(next).toString(), window.location.search);
  const steps = stepsBackTo(cameFrom, hereKey(), stepKey(window.location.pathname, q), depthHere());
  if (steps > 0) window.history.go(-steps);
  else replaceQuery(q);
}

/** Replaces the current step's query string with `q`, keeping the page and the step's depth. */
export function replaceQuery(q) {
  replaceAddress(addressFor(q));
}

function replaceAddress(url) {
  window.history.replaceState({ [DEPTH_KEY]: depthHere() }, '', url);
}

/** Adds a step one deeper than the current one. */
function pushAddress(url) {
  window.history.pushState({ [DEPTH_KEY]: depthHere() + 1 }, '', url);
}

let lastDepth = null;   // the depth of the step last on screen in this page load
let poppedTo = null;    // the address Back or Forward last went to
let throughHistory = false;   // whether the step now on screen was reached with Back or Forward
// Listened for as soon as this file loads, so before Next.js: its own Back handler draws the earlier page at once, and
// a listener added later only hears of the Back after that page's markStepDepth has run (found 18 Dec 2026).
if (typeof window !== 'undefined') window.addEventListener('popstate', () => { poppedTo = window.location.href; });

/** Whether the step now on screen was reached with Back or Forward (also a panel closed with Back), not by a link or
 *  a click: lib/app.jsx then keeps the brand chosen in the top bar. */
export function cameThroughHistory() {
  return throughHistory;
}

/**
 * Called by the frame each time a page or tab comes on screen: a step Next.js made on its own (a sidebar link) gets
 * its depth written into its history state, without changing the address.
 */
export function markStepDepth() {
  const byBack = poppedTo === window.location.href;   // only this arrival: a later sidebar step is not a Back
  poppedTo = null;
  throughHistory = byBack;
  const depth = depthOnArrival(window.history.state, lastDepth, { byBack });
  lastDepth = depth;
  if (window.history.state?.[DEPTH_KEY] !== depth) window.history.replaceState({ [DEPTH_KEY]: depth }, '');
}

/** The current page's address with query `q`. window.location.pathname keeps the base path and trailing slash of the
 *  static demo build. */
function addressFor(q) {
  return (q ? `${window.location.pathname}?${q}` : window.location.pathname) + window.location.hash;
}

function hereKey() {
  return stepKey(window.location.pathname, window.location.search);
}

/** The current step's depth: the one it stored, else the one last marked (Next.js rewrites a step's state when a
 *  sidebar link to the page already open is clicked). */
function depthHere() {
  const stored = window.history.state?.[DEPTH_KEY];
  return Number.isInteger(stored) ? stored : lastDepth ?? 0;
}
