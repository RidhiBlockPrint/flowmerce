'use client';
/**
 * Updates (owner rule, 2 Dec 2026): status and issue notices never sit as boxes at the top of a page. A page says
 * <Notice tone="warn" title="Automatic blogs are off.">…</Notice> where the box used to be; it draws nothing there and
 * is listed instead under "Updates" in the top bar (next to Tasks), with a count, for as long as the page is open.
 *
 * A small store, not React state, holds the notices: a page re-rendering only refreshes its own entry, and only the
 * Updates button listens, so the page itself never re-renders because of it.
 */
import { createContext, useContext, useEffect, useId, useMemo, useSyncExternalStore } from 'react';
import { Icon } from './Icon';

const NoticeCtx = createContext(null);
const TONE_ORDER = { crit: 0, warn: 1, info: 2, ok: 3 };
export const TONE_ICON = { crit: 'alert', warn: 'alert', info: 'info', ok: 'checkCircle' };

function createStore() {
    let items = new Map();
    let list = [];
    const subs = new Set();
    const emit = () => {
        list = [...items.values()].sort((a, b) => (TONE_ORDER[a.tone] ?? 4) - (TONE_ORDER[b.tone] ?? 4));
        subs.forEach((f) => f());
    };
    return {
        set(id, notice) { items = new Map(items); items.set(id, notice); emit(); },
        remove(id) { if (!items.has(id)) return; items = new Map(items); items.delete(id); emit(); },
        subscribe(f) { subs.add(f); return () => subs.delete(f); },
        get: () => list,
    };
}

const EMPTY = [];
export function NoticeProvider({ children }) {
    const store = useMemo(createStore, []);
    return <NoticeCtx.Provider value={store}>{children}</NoticeCtx.Provider>;
}

/** The notices of the open page, most serious first. */
export function useNotices() {
    const store = useContext(NoticeCtx);
    return useSyncExternalStore(store?.subscribe ?? (() => () => {}), store?.get ?? (() => EMPTY), () => EMPTY);
}

/**
 * List a notice under Updates while this component is mounted. `tone`: crit, warn, info or ok; `icon` overrides the
 * tone's icon; `title` is the bold start; children are the rest (links and buttons work). Draws nothing in place.
 * Outside the app frame (no provider) it draws the old box, so the notice is never lost.
 */
export function Notice({ tone = 'info', icon, title, children }) {
    const store = useContext(NoticeCtx);
    const id = useId();
    useEffect(() => {
        store?.set(id, { id, tone, icon: icon ?? TONE_ICON[tone] ?? 'info', title, body: children });
    });
    useEffect(() => () => store?.remove(id), [store, id]);
    if (store) return null;
    return (<div className={`callout ${tone}`}><Icon name={icon ?? TONE_ICON[tone] ?? 'info'}/><div>{title ? <b>{title} </b> : null}{children}</div></div>);
}
