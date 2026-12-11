/**
 * Which loading outline each page shows while its data arrives (owner approved 8 Dec 2026): Home's tiles, an overview's
 * cards, or a list's rows, so the wait looks like the page that is coming. components/LoadGate.jsx draws the outlines.
 *
 * One entry per page or tab, matched on the exact path (an article's own page under /articles is not the list); a page
 * with no entry gets the general outline. `tabs` lists the ?tab= values the entry covers; '' is the page opened without
 * a tab (its first tab in lib/routes.mjs).
 *
 * Plain JavaScript with no React, so it can be tested on its own (tests/page-change.test.mjs).
 */
export const OUTLINES = ['home', 'overview', 'list', 'general'];

export const PAGE_OUTLINES = [
  { path: '/', outline: 'home' },
  { path: '/blog', outline: 'overview' },
  { path: '/shipping', tabs: ['', 'overview'], outline: 'overview' },
  { path: '/shipping', tabs: ['production', 'shipments', 'checks'], outline: 'list' },
  { path: '/cro', tabs: ['', 'overview'], outline: 'overview' },
  { path: '/cro', tabs: ['landing', 'products'], outline: 'list' },
  { path: '/ads', tabs: ['', 'overview'], outline: 'overview' },
  { path: '/ads', tabs: ['campaigns'], outline: 'list' },
  { path: '/creative', tabs: ['', 'overview'], outline: 'overview' },
  { path: '/articles', outline: 'list' },
  { path: '/publishing', outline: 'list' },
];

/** The outline for a page: the first entry matching its path and tab, otherwise the general one. */
export function outlineFor(pathname, tab = '') {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname;
  const entry = PAGE_OUTLINES.find((e) => e.path === path && (!e.tabs || e.tabs.includes(tab ?? '')));
  return entry ? entry.outline : 'general';
}
