'use client';
import { useEffect, useRef, useState } from 'react';
import { Icon } from './Icon';
import { ARTICLE_STATUS, SHOPIFY_STATE, fmtDate, fmtDateTime, fmtUtc, fmtZoned, timeAgo } from '../lib/format';
export function Button({ variant = 'secondary', size = 'md', icon, loading, iconOnly, children, className = '', disabled, ...rest }) {
    const cls = ['btn', variant !== 'secondary' && variant, size !== 'md' && size, iconOnly && 'icon-only', className].filter(Boolean).join(' ');
    return (<button type="button" className={cls} disabled={disabled || loading} aria-busy={loading || undefined} {...rest}>
      {loading ? <Icon name="loader" className="spin" size={size === 'md' ? undefined : 'sm'}/> : icon ? <Icon name={icon} size={size === 'md' ? undefined : 'sm'}/> : null}
      {iconOnly ? null : children}
    </button>);
}
export function Pill({ tone = 'neutral', dot, children, title }) {
    return <span className={`pill ${tone}`} title={title}>{dot ? <span className="dot"/> : null}{children}</span>;
}
export function StatusPill({ status }) {
    const s = ARTICLE_STATUS[status] ?? { label: status, tone: 'neutral' };
    return <Pill tone={s.tone} dot>{s.label}</Pill>;
}
export function LivePill({ live, differs }) {
    if (!live)
        return null;
    return <Pill tone="live" title={differs ? 'The working copy has changes that are not live yet' : 'Visible on the storefront'}>Live{differs ? ' · edits pending' : ''}</Pill>;
}
/** What Shopify shows for the article now. A future publication date set in Shopify admin reads as scheduled in Shopify,
 *  which is different from a Flowmerce schedule (status "scheduled") and from a hidden draft. */
export function ShopifyStatePill({ state, at, hideLive, compact }) {
    const s = SHOPIFY_STATE[state];
    if (!s || (hideLive && state === 'live'))
        return null;
    return <Pill tone={s.tone} title={state === 'scheduled_in_shopify' ? `Hidden now. Shopify admin has a future publication date (${fmtUtc(at)}), so Shopify will show it then. Flowmerce did not schedule this.` : s.label}>{s.short}{state === 'scheduled_in_shopify' && at && !compact ? ` · ${fmtZoned(at)}` : ''}</Pill>;
}
export function BrandTag({ id, brands }) {
    const short = brands?.find((b) => b.id === id)?.short ?? (id === 'ridhi' ? 'Ridhi' : 'CPC');
    return <span className={`pill ${id}`}><span className={`brand-dot ${id}`}/>{short}</span>;
}
/** Where a number came from. Every metric on screen carries one of these. */
export function SourceBadge({ source, kind, label, at, period, compact }) {
    const k = kind ?? source?.kind ?? 'none';
    const text = label ?? (compact
        ? (k === 'api' ? 'Live' : k === 'excel' ? 'Excel' : k === 'demo' ? 'Demo' : 'No data')
        : (k === 'api' ? 'Live API' : k === 'excel' ? 'Excel import' : k === 'demo' ? 'Demo data — not real' : 'No data'));
    const when = at ?? source?.syncedAt ?? null;
    const per = period ?? source?.coverage ?? null;
    const tip = [text, when ? `synced ${fmtDateTime(when)}` : '', per?.from ? `covers ${fmtDate(per.from)} – ${fmtDate(per.to)}` : ''].filter(Boolean).join(' · ');
    return (<span className={`source ${k ?? 'none'}`} title={tip}>
      <span className="sw"/>
      {text}
      {when && k !== 'demo' && !compact ? <span className="faint">· {timeAgo(when)}</span> : null}
    </span>);
}
export function Card({ title, sub, actions, children, foot, className = '', flush, onClick }) {
    return (<section className={`card ${flush ? 'flush' : ''} ${onClick ? 'clickable' : ''} ${className}`} onClick={onClick}>
      {title || actions ? (<div className="card-head">
          <div style={{ minWidth: 0 }}>
            {title ? <h2 className="card-title">{title}</h2> : null}
            {sub ? <div className="card-sub">{sub}</div> : null}
          </div>
          {actions ? <div className="row" style={{ marginLeft: 'auto' }}>{actions}</div> : null}
        </div>) : null}
      <div className="card-body">{children}</div>
      {foot ? <div className="card-foot">{foot}</div> : null}
    </section>);
}
export function PageHead({ title, sub, actions, crumbs }) {
    return (<div className="page-head">
      <div style={{ minWidth: 0 }}>
        {crumbs ? <div className="crumbs">{crumbs}</div> : null}
        <h1 className="page-title">{title}</h1>
        {sub ? <p className="page-sub">{sub}</p> : null}
      </div>
      {actions ? <div className="page-actions">{actions}</div> : null}
    </div>);
}
export function Empty({ icon = 'inbox', title, children, action }) {
    return (<div className="empty">
      <Icon name={icon}/>
      <h3>{title}</h3>
      {children ? <p>{children}</p> : null}
      {action}
    </div>);
}
/**
 * A page that compares one store at a time, opened with All in the top bar (owner rule, 2 Dec 2026: the top bar is
 * the only brand switch, and All never shows one brand's figures as if they were both).
 */
export function OneBrandOnly({ title, crumbs, what }) {
    return (<>
      <PageHead title={title} crumbs={crumbs}/>
      <div className="card mt-16"><Empty icon="store" title="Pick Ridhi or CPC in the top bar">{what} works one brand at a time, so it does not show figures while All is selected.</Empty></div>
    </>);
}
export function ErrorState({ error, onRetry }) {
    if (!error)
        return null;
    return (<div className="callout crit" role="alert">
      <Icon name="alert"/>
      <div style={{ flex: 1 }}>
        <b>Could not load this.</b> {error.message}
      </div>
      {onRetry ? <Button size="sm" onClick={onRetry} icon="refresh">Retry</Button> : null}
    </div>);
}
export function Skeleton({ h = 16, w = '100%', r }) {
    return <div className="skeleton" style={{ height: h, width: w, borderRadius: r }} aria-hidden/>;
}
export function LoadingBlock({ rows = 4 }) {
    return (<div className="col gap-12" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => <Skeleton key={i} h={i === 0 ? 22 : 14} w={i === 0 ? '40%' : `${90 - i * 9}%`}/>)}
    </div>);
}
/**
 * A page's tab bar. Tabs marked `advanced: true` (set up once, rarely opened) sit behind an "Advanced" toggle at the end
 * of the bar, so the everyday tabs stay uncluttered; they show while one of them is open.
 */
export function Tabs({ tabs, value, onChange }) {
    const daily = tabs.filter((t) => !t.advanced);
    const advanced = tabs.filter((t) => t.advanced);
    const [showAdvanced, setShowAdvanced] = useState(false);
    const open = showAdvanced || advanced.some((t) => t.key === value);
    const tab = (t, cls = 'tab') => (<button key={t.key} role="tab" className={cls} aria-selected={t.key === value} onClick={() => onChange(t.key)}>{t.label}</button>);
    return (<div className="tabs" role="tablist">
      {daily.map((t) => tab(t))}
      {advanced.length ? (<>
        <button type="button" className={`tab tab-toggle${open ? ' open' : ''}`} aria-expanded={open} onClick={() => setShowAdvanced((o) => !o)}
          title={open ? 'Hide the advanced tabs' : `Advanced: ${advanced.map((t) => t.label).join(', ')}`}>
          <Icon name="settings" size="sm"/>Advanced<Icon name={open ? 'chevronLeft' : 'chevronRight'} size="sm"/>
        </button>
        {open ? advanced.map((t) => tab(t, 'tab tab-adv')) : null}
      </>) : null}
    </div>);
}
export function Field({ label, hint, children, counter, full }) {
    let cls = '';
    if (counter)
        cls = counter.n > counter.max || (counter.min !== undefined && counter.n > 0 && counter.n < counter.min) ? 'bad' : counter.n >= (counter.min ?? 1) ? 'good' : '';
    return (<div className={`field ${full ? 'full' : ''}`}>
      <label>
        {label}
        {counter ? <span className={`counter ${cls}`}>{counter.n}{counter.min !== undefined ? ` / ${counter.min}–${counter.max}` : ` / ${counter.max}`}</span> : null}
      </label>
      {children}
      {hint ? <div className="hint">{hint}</div> : null}
    </div>);
}
export function Delta({ value, invert }) {
    if (value === null || !Number.isFinite(value))
        return <span className="delta flat">—</span>;
    const good = invert ? value < 0 : value > 0;
    const flat = Math.abs(value) < 0.005;
    return (<span className={`delta ${flat ? 'flat' : good ? 'up' : 'down'}`} title="Change against the previous period of equal length">
      {flat ? null : <Icon name={value > 0 ? 'arrowUp' : 'arrowDown'} size="sm"/>}
      {Math.abs(value * 100).toFixed(Math.abs(value) < 0.1 ? 1 : 0)}%
    </span>);
}
export function Menu({ trigger, children, align = 'right', up }) {
    const [open, setOpen] = useState(false);
    const ref = useRef(null);
    useEffect(() => {
        if (!open)
            return;
        const onDoc = (e) => { if (ref.current && !ref.current.contains(e.target))
            setOpen(false); };
        const onKey = (e) => { if (e.key === 'Escape')
            setOpen(false); };
        document.addEventListener('mousedown', onDoc);
        document.addEventListener('keydown', onKey);
        return () => { document.removeEventListener('mousedown', onDoc); document.removeEventListener('keydown', onKey); };
    }, [open]);
    return (<div ref={ref} style={{ position: 'relative', display: 'inline-flex' }}>
      {trigger(() => setOpen((o) => !o))}
      {open ? <div className="menu" role="menu" style={{ [up ? 'bottom' : 'top']: 'calc(100% + 6px)', [align]: 0 }}>{children(() => setOpen(false))}</div> : null}
    </div>);
}
export function Kv({ items }) {
    return <dl className="kv">{items.map(([k, v], i) => <div key={i} style={{ display: 'contents' }}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>;
}
export function RoleTag({ role }) {
    if (!role)
        return <span className="faint">—</span>;
    const label = role === 'seo_manager' ? 'SEO Manager' : role === 'reviewer' ? 'Reviewer' : role === 'admin' ? 'Admin' : role;
    return <span className="pill outline">{label}</span>;
}

/** Rows shown at a time in every list; the rest are on the next pages. */
export const PAGE_SIZE = 10;
/**
 * Shows `size` rows at a time with Previous / Next below. `children` receives the rows of the current page.
 * `resetKey` returns the list to page 1 when a filter or search changes.
 */
export function Paged({ rows, size = PAGE_SIZE, resetKey = '', children }) {
    const [page, setPage] = useState(0);
    useEffect(() => { setPage(0); }, [resetKey]);
    const pages = Math.max(1, Math.ceil(rows.length / size));
    const cur = Math.min(page, pages - 1);
    const slice = rows.slice(cur * size, cur * size + size);
    return (<>
      {children(slice)}
      {rows.length > size ? (<div className="card-foot pager">
          <span className="muted small">{cur * size + 1}–{Math.min((cur + 1) * size, rows.length)} of {rows.length}</span>
          <span className="spacer"/>
          <Button size="sm" icon="chevronLeft" disabled={cur === 0} onClick={() => setPage(cur - 1)}>Previous</Button>
          <span className="small muted">Page {cur + 1} of {pages}</span>
          <Button size="sm" disabled={cur >= pages - 1} onClick={() => setPage(cur + 1)}>Next <Icon name="chevronRight" size="sm"/></Button>
        </div>) : null}
    </>);
}
