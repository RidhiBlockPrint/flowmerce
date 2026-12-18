'use client';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { RANGE_DAYS, brandStep, keptBrandStep, keptRangeStep, rangeFromLink, rangeStep, startingBrand, withBrand, withRange } from './address.mjs';
import { addDays, isoDay } from './format';
import { cameThroughHistory, replaceQuery } from './nav';
import { IS_DEMO } from '../demo';
import { moduleChangeable, settingsItems, usesRange } from './routes.mjs';
const Ctx = createContext(null);
/* Search Console data settles ~3 days after the fact, so ranges end 3 days ago by default. */
export function presetRange(preset) {
    const to = addDays(isoDay(new Date()), -3);
    return { preset, to, from: addDays(to, -((RANGE_DAYS[preset] ?? 28) - 1)) };
}
function load(key, fallback) {
    try {
        const v = localStorage.getItem(key);
        return v ? JSON.parse(v) : fallback;
    }
    catch {
        return fallback;
    }
}
function save(key, v) {
    try {
        localStorage.setItem(key, JSON.stringify(v));
    }
    catch { /* private mode */ }
}
export function AppProvider({ me, refreshMe, children }) {
    // A shared link opens the brand it names and this browser remembers it, as a click on the top bar would (owner,
    // 18 Dec 2026). AppProvider renders only in the browser, once /auth/me has answered.
    const [brand, setBrandState] = useState(() => {
        const start = startingBrand(window.location.search, load('bo.brand', 'all'), me.brands.map((b) => b.id));
        save('bo.brand', start);
        return start;
    });
    const brandNow = useRef(brand);
    // The SEO pages' date range: a link's (?range=) first, remembered as a click on the range picker would be; else the
    // one remembered in this browser.
    const [range, setRangeState] = useState(() => {
        const linked = rangeFromLink(window.location.search);
        if (linked)
            save('bo.range', linked);
        const r = linked ?? load('bo.range', null);
        return r && r.preset !== 'custom' ? presetRange(r.preset) : r ?? presetRange('28d');
    });
    const rangeNow = useRef(range);
    // The address names the brand too, so a copied link opens it; replacing, so a brand change is not a Back step.
    const setBrand = useCallback((b) => {
        brandNow.current = b;
        setBrandState(b);
        save('bo.brand', b);
        replaceQuery(withBrand(window.location.search, b));
    }, []);
    const keepRange = useCallback((r) => { rangeNow.current = r; setRangeState(r); save('bo.range', r); }, []);
    // Only the top bar's range picker sets it, and it shows only on range pages: the address names the range there too,
    // so a copied link opens it.
    const setRange = useCallback((r) => {
        keepRange(r);
        replaceQuery(withRange(window.location.search, r));
    }, [keepRange]);
    useEffect(() => {
        document.documentElement.dataset.brand = brand;
    }, [brand]);
    const value = useMemo(() => ({
        me,
        refreshMe,
        can: (p) => me.permissions.includes(p),
        brand,
        brandNow,
        setBrand,
        brandOf: (id) => me.brands.find((b) => b.id === id),
        range,
        rangeNow,
        keepRange,
        setRange,
    }), [me, refreshMe, brand, setBrand, range, keepRange, setRange]);
    return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
export function useApp() {
    const c = useContext(Ctx);
    if (!c)
        throw new Error('useApp outside provider');
    return c;
}
/** Whether the signed-in person may change things in a module (its section is at "full"), so a screen can leave out
 *  buttons that would only be refused. Always true on your own computer and in the demo. Hiding is a convenience: the
 *  server refuses the change anyway (backend seo/section_access.py). */
export function useChangeable(moduleId) {
    const { me } = useApp();
    return moduleChangeable(moduleId, me.access?.levels);
}
/** The Settings pages the signed-in person sees, in menu order (routes.mjs settingsItems). `hosted` pages (Team) exist
 *  only where people sign in: not on your own computer, and not in the demo. */
export function useSettingsPages() {
    const { me, can } = useApp();
    return settingsItems(can, { signIn: !me.localOperator && !IS_DEMO, access: me.access });
}
/**
 * Keeps the brand on screen and the address in step each time the page or its query changes (the frame calls it once).
 * An address naming another brand the person may see selects it (a shared link, a link from an alert); an address
 * naming none gets the brand on screen. Back and Forward keep the brand chosen in the top bar (owner, 18 Dec 2026): the
 * step they reach gets it in its address, whatever brand it was viewed on. A brand the person may not see is not used: logged, and
 * the address gets the brand on screen instead.
 */
export function useBrandInAddress(pathname, query) {
    const { me, brandNow, setBrand } = useApp();
    useEffect(() => {
        const byHistory = cameThroughHistory();
        const step = byHistory ? keptBrandStep(query, brandNow.current) : brandStep(query, brandNow.current, me.brands.map((b) => b.id));
        if (!step)
            return;
        if (step.adopt) {
            setBrand(step.adopt);
            return;
        }
        const named = new URLSearchParams(query).get('brand');
        if (named && !byHistory)
            console.info(`Flowmerce: the link names brand "${named}", which this sign-in cannot open; showing "${brandNow.current}" instead.`);
        replaceQuery(withBrand(window.location.search, brandNow.current));   // the latest address: the range may be written too
    }, [pathname, query]); // eslint-disable-line react-hooks/exhaustive-deps
}
/**
 * On the pages with the range picker (routes.mjs usesRange), keeps the date range and the address in step: a link
 * naming another range selects it; an address naming none gets the range on screen. Back and Forward keep the range
 * on screen (owner, 18 Dec 2026), like the brand: the step they reach gets it in its address.
 */
export function useRangeInAddress(pathname, query) {
    const { rangeNow, keepRange } = useApp();
    useEffect(() => {
        if (!usesRange(pathname))
            return;
        // The latest address: the brand keeper may have just written it.
        const here = window.location.search;
        const step = cameThroughHistory() ? keptRangeStep(here, rangeNow.current) : rangeStep(here, rangeNow.current);
        if (!step)
            return;
        if (step.adopt) {
            keepRange(step.adopt.preset === 'custom' ? step.adopt : presetRange(step.adopt.preset));
            return;
        }
        replaceQuery(step.write);
    }, [pathname, query]); // eslint-disable-line react-hooks/exhaustive-deps
}
/** Brand query value for API calls: undefined means both. */
export function useBrandParam() {
    const { brand } = useApp();
    return brand === 'all' ? undefined : brand;
}
