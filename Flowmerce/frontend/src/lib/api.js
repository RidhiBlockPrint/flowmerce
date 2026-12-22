'use client';
import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { IS_DEMO, demoDownload, demoRequest } from '../demo';
import { stripBase, withBase } from './base';

/**
 * The page load gate (components/LoadGate.jsx, logic in lib/loadGate.js). useApi reports a page's first requests to
 * it so the page appears all at once. Outside a gate (the shell's own data) it is null and nothing changes.
 */
export const LoadGateContext = createContext(null);
export class ApiError extends Error {
    status;
    code;
    details;
    constructor(status, message, code = 'error', details) {
        super(message);
        this.status = status;
        this.code = code;
        this.details = details;
    }
}
async function request(method, path, body, init = {}) {
    // Demo / preview: answer from the browser. Nothing is sent over the network.
    if (IS_DEMO) {
        try {
            return await demoRequest(method, path, body, init.signal);
        }
        catch (e) {
            if (e.name === 'AbortError' || e instanceof ApiError)
                throw e;
            throw new ApiError(e.status ?? 500, e.message, e.code, e.details);
        }
    }
    const headers = { 'X-Requested-With': 'blog-ops', Accept: 'application/json' };
    let payload;
    if (body instanceof ArrayBuffer || body instanceof Blob) {
        headers['Content-Type'] = 'application/octet-stream';
        payload = body;
    }
    else if (body !== undefined) {
        headers['Content-Type'] = 'application/json';
        payload = JSON.stringify(body);
    }
    let res;
    try {
        res = await fetch(withBase('/api' + path), { method, headers: { ...headers, ...init.headers }, body: payload, credentials: 'same-origin', signal: init.signal });
    }
    catch (e) {
        if (e.name === 'AbortError')
            throw e;
        throw new ApiError(0, 'Cannot reach the server. Check your connection and that the API is running.', 'network');
    }
    const text = await res.text();
    const json = text ? (() => { try {
        return JSON.parse(text);
    }
    catch {
        return null;
    } })() : null;
    if (res.status === 401 && json?.code === 'signed_out')
        toSignIn();
    if (!res.ok)
        throw new ApiError(res.status, json?.error || `Request failed (${res.status})`, json?.code, json?.details);
    return json;
}
/**
 * Hosted copy: the sign-in session ended (it expired, the person was signed out or deactivated, or a password
 * changed). /auth/logout?expired=1 clears the old cookie and shows the sign-in page, which then comes back here.
 */
let leaving = false;
function toSignIn() {
    if (typeof window === 'undefined' || leaving || window.location.pathname === withBase('/login'))
        return;
    leaving = true;
    // The browser's path includes the base path (e.g. /flowmerce); "next" must be the app's own path without it,
    // because the sign-in gate adds the base path again when it sends the person back.
    const here = stripBase(window.location.pathname + window.location.search);
    window.location.assign(withBase(`/auth/logout?expired=1${here === '/' ? '' : `&next=${encodeURIComponent(here)}`}`));
}
/**
 * Answers already shown in this tab, by path, so going back to a tab, filter or page shows its last answer at once
 * while useApi asks the server again in the background (stale-while-revalidate). Any change (POST/PATCH/DELETE)
 * empties it, and `generation` stops a read that started before a change from saving its older answer afterwards.
 */
const CACHE_MAX = 60;
const cache = new Map();
let generation = 0;
function cacheGet(path) {
    return cache.has(path) ? cache.get(path) : undefined;
}
function cacheSet(path, data) {
    cache.delete(path);
    cache.set(path, data);
    while (cache.size > CACHE_MAX)
        cache.delete(cache.keys().next().value);
}
function forgetAll() {
    generation += 1;
    cache.clear();
}
async function change(method, path, body, init) {
    forgetAll();
    try {
        return await request(method, path, body, init);
    }
    finally {
        forgetAll();
    }
}
export const api = {
    get: (path, signal) => request('GET', path, undefined, { signal }),
    post: (path, body, headers) => change('POST', path, body ?? {}, { headers }),
    patch: (path, body) => change('PATCH', path, body),
    put: (path, body) => change('PUT', path, body),
    del: (path) => change('DELETE', path),
};
export function qs(params) {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(params))
        if (v !== undefined && v !== null && v !== '' && v !== false)
            p.set(k, String(v));
    const s = p.toString();
    return s ? `?${s}` : '';
}
/**
 * Fetch on mount and whenever `path` changes. A null path skips the request.
 * A path already answered in this tab shows that answer straight away (no skeleton) and is refreshed in the
 * background; `loading` stays true until the fresh answer arrives. `reload()` always asks the server.
 * `{ remember: false }` neither shows nor keeps a remembered answer: for data that must never be shown out of date
 * (the article editor).
 * `{ parts }` is for a combined read (backend seo/bundles.py, shipping /overview): `path` answers one object holding
 * several answers, and `parts` maps each key to the address that answers that part on its own ({ key: '/x?brand=…' }).
 * Each part is remembered under its own address too, so the pages that read it alone open from memory; when every
 * part is already remembered, the combined answer shows at once. In the demo each part is asked for separately.
 */
function partsGet(parts) {
    if (!parts)
        return undefined;
    const out = {};
    for (const [k, p] of Object.entries(parts)) {
        const v = cacheGet(p);
        if (v === undefined)
            return undefined;
        out[k] = v;
    }
    return out;
}
async function getCombined(path, parts, signal) {
    if (!IS_DEMO || !parts)
        return api.get(path, signal);
    const keys = Object.keys(parts);
    const vals = await Promise.all(keys.map((k) => api.get(parts[k], signal).catch((e) => {
        if (e.name === 'AbortError') throw e;
        return { __error: { status: e.status ?? 0, error: e.message, code: e.code ?? 'error' } };
    })));
    return Object.fromEntries(keys.map((k, i) => [k, vals[i]]));
}
/**
 * One part of a combined useApi answer, shaped like a useApi result of its own (for components that take a query).
 * A part the server could not read comes back as { __error } (GET /api/batch) and becomes that part's own error.
 */
export function partOf(q, key) {
    const v = q.data?.[key];
    // setData changes only this part (a card that edits its own data in place, e.g. a status change).
    const setData = (next) => q.setData((all) => ({ ...all, [key]: typeof next === 'function' ? next(all?.[key]) : next }));
    if (v && v.__error)
        return { ...q, setData, data: null, error: new ApiError(v.__error.status, v.__error.error, v.__error.code) };
    return { ...q, setData, data: v ?? null };
}
/**
 * A card's data: the part its page already read in a batch (`given`), or else its own request for `path`. Lets a
 * card used on several pages take its data from the page's one request instead of sending its own.
 */
export function useApiOr(given, path, opts) {
    const own = useApi(given ? null : path, opts);
    return given ?? own;
}
/**
 * Several reads in one request (GET /api/batch, backend seo/bundles.py): `parts` maps a name to the address that
 * answers it alone ({ q: `/cro/overview${qs(...)}` }), or null to skip it. Returns the same names, each shaped like
 * its own useApi result; reload() on any of them asks for all of them again. Each part is also remembered under its
 * own address, so a page that reads it alone opens from memory.
 */
export function useBatch(parts, opts = {}) {
    const live = Object.fromEntries(Object.entries(parts).filter(([, p]) => p));
    const path = Object.keys(live).length ? `/batch${qs(live)}` : null;
    const q = useApi(path, { ...opts, parts: live });
    return Object.fromEntries(Object.keys(parts).map((k) => [k, live[k] ? partOf(q, k) : { data: null, error: null, loading: false, reload: q.reload }]));
}
export function useApi(path, { remember = true, parts } = {}) {
    const partsRef = useRef(parts);
    partsRef.current = parts;
    const recall = (p) => (remember && p ? (cacheGet(p) ?? partsGet(partsRef.current)) : undefined);
    const [data, setData] = useState(() => recall(path) ?? null);
    const [error, setError] = useState(null);
    const [loading, setLoading] = useState(!!path);
    const [tick, setTick] = useState(0);
    const first = useRef(recall(path) === undefined);
    const pathRef = useRef(path);
    pathRef.current = path;
    const rememberRef = useRef(remember);
    rememberRef.current = remember;
    const gate = useContext(LoadGateContext);
    const gateDone = useRef(null);
    // Before the first paint: a first load with nothing to show (no remembered answer) holds its page's gate until it
    // answers. Counting here, not in the fetch effect below, lets a page or tab that needs no new data show at once.
    useLayoutEffect(() => {
        if (!gate || !path || !first.current || (rememberRef.current && (cacheGet(path) ?? partsGet(partsRef.current)) !== undefined))
            return undefined;
        const done = gate.track();
        gateDone.current = done;
        return () => { done(); if (gateDone.current === done) gateDone.current = null; };
    }, [gate, path, tick]);
    useEffect(() => {
        if (!path) {
            setLoading(false);
            return;
        }
        const hit = rememberRef.current ? (cacheGet(path) ?? partsGet(partsRef.current)) : undefined;
        if (hit !== undefined) {
            setData(hit);
            first.current = false;
        }
        const ctl = new AbortController();
        const gen = generation;
        setLoading(true);
        setError(null);
        const parts = partsRef.current;
        getCombined(path, parts, ctl.signal)
            .then((d) => {
            if (gen === generation && rememberRef.current) {
                cacheSet(path, d);
                for (const [k, p] of Object.entries(parts ?? {}))
                    if (d?.[k] != null && !d[k].__error)
                        cacheSet(p, d[k]);
            }
            setData(d);
            first.current = false;
        })
            .catch((e) => { if (e.name !== 'AbortError')
            setError(e instanceof ApiError ? e : new ApiError(0, String(e))); })
            .finally(() => {
            if (ctl.signal.aborted)
                return;   // a cancelled load: the layout effect's cleanup already released the gate
            // Read the ref now, not when the request started: a new page or tab may have opened a new gate meanwhile.
            const release = gateDone.current;
            gateDone.current = null;
            release?.();
            setLoading(false);
        });
        return () => ctl.abort();
    }, [path, tick]);
    const reload = useCallback(() => setTick((t) => t + 1), []);
    // A page that edits its data in place (setData) keeps the saved answer in step, so coming back shows the edit.
    const setBoth = useCallback((v) => setData((prev) => {
        const next = typeof v === 'function' ? v(prev) : v;
        if (pathRef.current && rememberRef.current)
            cacheSet(pathRef.current, next);
        return next;
    }), []);
    return { data, error, loading, reload, setData: setBoth, initialLoading: loading && first.current };
}
export async function download(path) {
    if (IS_DEMO) {
        try {
            const { filename, blob } = await demoDownload(path);
            return saveBlob(blob, filename);
        }
        catch (e) {
            throw new ApiError(e.status ?? 500, e.message, e.code);
        }
    }
    const res = await fetch(withBase('/api' + path), { credentials: 'same-origin', headers: { 'X-Requested-With': 'blog-ops' } });
    if (!res.ok) {
        const j = await res.json().catch(() => null);
        if (res.status === 401 && j?.code === 'signed_out')
            toSignIn();
        throw new ApiError(res.status, j?.error || 'Download failed');
    }
    const cd = res.headers.get('Content-Disposition') || '';
    const name = (cd.match(/filename="([^"]+)"/) || [])[1] || 'download.xlsx';
    return saveBlob(await res.blob(), name);
}
function saveBlob(blob, name) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
}
