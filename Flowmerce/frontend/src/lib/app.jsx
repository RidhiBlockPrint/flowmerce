'use client';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { brandStep, startingBrand, withBrand } from './address.mjs';
import { addDays, isoDay } from './format';
import { replaceQuery, takeClosedWithBack } from './nav';
import { IS_DEMO } from '../demo';
import { moduleChangeable, settingsItems } from './routes.mjs';
const Ctx = createContext(null);
/* Search Console data settles ~3 days after the fact, so ranges end 3 days ago by default. */
export function presetRange(preset) {
    const to = addDays(isoDay(new Date()), -3);
    const days = { '7d': 7, '28d': 28, '3m': 91, '6m': 182, '12m': 365 };
    return { preset, to, from: addDays(to, -((days[preset] ?? 28) - 1)) };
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
    const [range, setRangeState] = useState(() => {
        const r = load('bo.range', null);
        return r && r.preset !== 'custom' ? presetRange(r.preset) : r ?? presetRange('28d');
    });
    // The address names the brand too, so a copied link opens it; replacing, so a brand change is not a Back step.
    const setBrand = useCallback((b) => {
        brandNow.current = b;
        setBrandState(b);
        save('bo.brand', b);
        replaceQuery(withBrand(window.location.search, b));
    }, []);
    const setRange = useCallback((r) => { setRangeState(r); save('bo.range', r); }, []);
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
        setRange,
    }), [me, refreshMe, brand, setBrand, range, setRange]);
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
 * An address naming another brand the person may see selects it (a link from an alert, or Back to a step taken on that
 * brand); an address naming none gets the brand on screen. A brand the person may not see is not used: logged, and
 * the address gets the brand on screen instead.
 */
export function useBrandInAddress(pathname, query) {
    const { me, brandNow, setBrand } = useApp();
    useEffect(() => {
        const closedPanel = takeClosedWithBack();   // a panel closed with Back: a top-bar click since stands
        const step = brandStep(query, brandNow.current, me.brands.map((b) => b.id));
        if (!step)
            return;
        if (step.adopt && !closedPanel) {
            setBrand(step.adopt);
            return;
        }
        const named = new URLSearchParams(query).get('brand');
        if (named && !step.adopt)
            console.info(`Flowmerce: the link names brand "${named}", which this sign-in cannot open; showing "${brandNow.current}" instead.`);
        replaceQuery(withBrand(query, brandNow.current));
    }, [pathname, query]); // eslint-disable-line react-hooks/exhaustive-deps
}
/** Brand query value for API calls: undefined means both. */
export function useBrandParam() {
    const { brand } = useApp();
    return brand === 'all' ? undefined : brand;
}
