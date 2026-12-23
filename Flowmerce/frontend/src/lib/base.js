/**
 * The sub-path this copy of the app is served under, or "" when it lives at the root of its own address.
 *
 * On the shared Droplet address the app is reached at https://erp.ridhiblockprint.info/flowmerce, so it is built with
 * NEXT_PUBLIC_BASE_PATH=/flowmerce. Next.js adds the path to its own links, files and router calls. Everything the app
 * writes by hand (fetch calls, plain <a href>, form actions, redirects, cookie paths) must go through withBase().
 * Left unset (local) it is "" and nothing changes.
 *
 * NEXT_PUBLIC_* values are fixed into the pages and the sign-in gate when the app is built, so changing it needs a new build.
 */
export const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? '';

/** "/api/x" -> "/flowmerce/api/x" (or unchanged at the root). */
export const withBase = (path) => BASE + path;

/** A browser path that includes the base ("/flowmerce/articles?tab=x") -> the app's own path ("/articles?tab=x"). */
export function stripBase(full) {
  if (BASE && (full === BASE || full.startsWith(BASE + '/') || full.startsWith(BASE + '?'))) return full.slice(BASE.length) || '/';
  return full;
}
