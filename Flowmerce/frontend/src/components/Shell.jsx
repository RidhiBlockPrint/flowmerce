'use client';
import { Suspense, createContext, useCallback, useContext, useEffect, useLayoutEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { usePathname, useRouter, useSearchParams as useQuery } from 'next/navigation';
import { markStepDepth, useNavigate } from '../lib/nav';
import { backStaysInApp, linkWithBrand } from '../lib/address.mjs';
import { Icon } from './Icon';
import { Logo } from './Logo';
import { Button, Menu, BrandTag } from './ui';
import { Dialog, Drawer, useToast } from './overlays';
import { currentPasswordNeeded, passwordProblem } from '../lib/passwords.mjs';
import { api, qs, useApi, useBatch } from '../lib/api';
import { withBase } from '../lib/base';
import { useApp, useBrandInAddress, useRangeInAddress, useSettingsPages, presetRange } from '../lib/app';
import { fmtDate, timeAgo } from '../lib/format';
import { DemoBanner } from './DemoBanner';
import { AmbientBackground } from './AmbientBackground';
import { startGlassShine } from './glassShine';
import { startTopbarTuck } from './topbarTuck';
import { startChartsInView } from './chartsInView';
import { createPageChanger } from './pageTransition';
import { LoadGate, PagePlaceholder } from './LoadGate';
import { Notice, NoticeProvider, useNotices } from './notices';
import { IS_DEMO } from '../demo';
import {
  NAV, SETTINGS, firstAllowedPath, hrefOf, itemActive, moduleAllowed, moduleChangeable, moduleLists, moduleOf, navItemShown, pagesOf, parentOf,
  pageAllowed, pathMatches, showsSearch, usesRange,
} from '../lib/routes.mjs';
export function Shell({ children }) {
    const { me, can, brand } = useApp();
    const [navOpen, setNavOpen] = useState(false);
    const strip = useTabletWidth() && !navOpen;
    const [tasksOpen, setTasksOpen] = useState(false);
    const loc = { pathname: usePathname() ?? '/' };
    useEffect(() => { setNavOpen(false); setTasksOpen(false); }, [loc.pathname]);
    useEffect(() => startGlassShine(window), []);   // the glass's light follows the mouse on computers
    useEffect(() => startTopbarTuck(window), []);   // on phones the top bar slides away while reading down
    useEffect(() => startChartsInView(window), []);   // charts draw when their card scrolls into view
    // Sidebar links fade the old page into the new one (components/pageTransition.js); made once the page runs in a browser.
    const router = useRouter();
    // Made in the first render, so it hears the first page arrive; on the server it has no window and never fades.
    const pageChanger = useRef(null);
    pageChanger.current ??= createPageChanger(typeof window === 'undefined' ? undefined : window, (href) => router.push(href));
    const onNavClick = useCallback((event, href) => pageChanger.current?.onLinkClick(event, href), []);
    useEffect(() => {
        if (!navOpen)
            return undefined;
        const onKey = (e) => { if (e.key === 'Escape') setNavOpen(false); };
        document.addEventListener('keydown', onKey);
        return () => document.removeEventListener('keydown', onKey);
    }, [navOpen]);
    // What every page's frame needs, in one request (GET /api/batch): the Publishing count, the task list and, on
    // SEO & Blog pages, Claude's budget for the warning banner (it used to be asked for twice on each Blog page).
    const pubQs = qs({ brand: brand === 'all' ? undefined : brand });
    const inBlog = moduleOf(loc.pathname) === 'seo' && !IS_DEMO;
    // Hosted per-person sign-in: only the modules this person may open (everything when sections is unset), and
    // nothing asked for on their behalf from a section they cannot open or change (the server would refuse it).
    const sections = me.access?.sections;
    const seoOpen = moduleAllowed('seo', sections);
    const frame = useBatch({ tasks: seoOpen ? '/tasks' : null, publishing: seoOpen ? `/publishing${pubQs}` : null, budget: inBlog ? '/ai/budget' : null });
    // A module switched off as a whole (`switch` on its entry, e.g. Instagram) leaves the sidebar.
    const allowedModules = NAV.filter((e) => e.kind === 'module' && moduleAllowed(e.id, sections) && navItemShown(e, can, me?.pagesOff ?? []));
    const homePath = loc.pathname === '/' && !moduleAllowed('home', sections) ? firstAllowedPath(sections) : null;
    const settingsPages = useSettingsPages();
    // No Home: their first section. Replace, not push, so the Back button does not land on / and bounce again.
    useEffect(() => { if (homePath) router.replace(homePath); }, [homePath, router]);
    const { publishing: counts, tasks } = frame;
    // What is left to tag in Creative Strategist, for the menu's number, the Tasks list and the daily reminder. Its own
    // request, so the rest of the frame never waits for the ads database; asked again on moving to another module and
    // after tags change (the Creative pages say so).
    // Only for people who may tag (Creative at "full"): a to-do list is no use to someone who can only look.
    const tagger = !IS_DEMO && moduleAllowed('creative', sections) && moduleChangeable('creative', me.access?.levels);
    const toTag = useApi(tagger ? '/creative/to-tag' : null);
    const { reload: reloadToTag, setData: setToTag } = toTag;
    const module = moduleOf(loc.pathname);
    const lastModule = useRef(module);
    useEffect(() => {
        if (lastModule.current !== module)
            reloadToTag();
        lastModule.current = module;
        const recount = () => { if (tagger) api.get('/creative/to-tag?fresh=1').then(setToTag).catch(() => { /* the next module move asks again */ }); };
        window.addEventListener('flowmerce:tags', recount);
        return () => window.removeEventListener('flowmerce:tags', recount);
    }, [module, reloadToTag, setToTag, tagger]);
    const allTasks = [...(tasks.data ?? []), ...planTasks(toTag.data, !(me?.pagesOff ?? []).includes('creativeToMake')), ...tagTasks(toTag.data)];
    const lastPath = useRef(loc.pathname);
    const lastBlog = useRef(inBlog);
    useEffect(() => {
        // Refresh after moving to another page, so the badge, the task list and the budget stay current. Moving into
        // or out of SEO & Blog changes the request itself, which reads afresh already.
        if (lastPath.current === loc.pathname)
            return;
        lastPath.current = loc.pathname;
        if (lastBlog.current === inBlog)
            tasks.reload();
        lastBlog.current = inBlog;
    }, [loc.pathname]); // eslint-disable-line react-hooks/exhaustive-deps
    const inSettings = moduleOf(loc.pathname) === 'settings';
    const pendingPublish = counts.data?.requests.filter((r) => r.status === 'pending' || r.status === 'failed').length ?? 0;
    const badges = { publishing: pendingPublish, newAds: (toTag.data ?? []).reduce((n, b) => n + (brand === 'all' || brand === b.brand ? b.ads : 0), 0) };
    const failedPublish = counts.data?.requests.some((r) => r.status === 'failed') ?? false;
    return (<NoticeProvider><PageChange.Provider value={onNavClick}>
      <a className="skip-link" href="#main">Skip to content</a>
      {IS_DEMO ? <DemoBanner /> : null}
      <AmbientBackground />
      <div className="shell">
        {navOpen ? <div className="sidebar-scrim" onClick={() => setNavOpen(false)}/> : null}
        <aside id="sidebar" className={`sidebar ${navOpen ? 'open' : ''}`} aria-label="Main navigation" {...(navOpen ? { role: 'dialog', 'aria-modal': true } : {})}>
          <Link href={linkWithBrand('/', brand)} className="logo" onClick={(e) => onNavClick(e, linkWithBrand('/', brand))}>
            <Logo size={20} tagline />
          </Link>
          <button type="button" className="btn ghost icon-only sidebar-close" aria-label="Close navigation" onClick={() => setNavOpen(false)}><Icon name="close"/></button>
          {inSettings ? (<SettingsNav items={settingsPages}/>) : (<nav aria-label="Modules">
            <Suspense fallback={null}>
              {NAV.filter((e) => e.kind !== 'module' && moduleAllowed(e.id, sections)).map((e) => <HomeNav key={e.id} entry={e}/>)}
              {allowedModules.length ? <div className="nav-label nav-modules">Modules</div> : null}
              {allowedModules.map((e) => <ModuleNav key={e.id} entry={e} can={can} pagesOff={me?.pagesOff} sections={sections} counts={badges} alert={failedPublish} strip={strip} openNav={() => setNavOpen(true)}/>)}
            </Suspense>
          </nav>)}
          {/* The account menu has no room in the strip (it would be cut off, hiding Sign out): there the chip opens the full sidebar. */}
          <div className="sidebar-foot" onClickCapture={strip ? (e) => { if (e.target.closest('.user-chip')) { e.stopPropagation(); setNavOpen(true); } } : undefined}>
            {inSettings || !settingsPages.length ? null : <NavItem to={settingsPages[0].to} icon={SETTINGS.icon} module="settings" active={false}>{SETTINGS.label}</NavItem>}
            {IS_DEMO ? <DemoUserChip /> : <LocalOperatorBadge />}
          </div>
        </aside>
        <div className="main">
          <header className="topbar">
            <Button className="menu-btn" variant="ghost" iconOnly icon="menu" aria-label="Open navigation" aria-controls="sidebar" aria-expanded={navOpen} onClick={() => setNavOpen(true)}/>
            <BrandSwitch />
            {showsSearch(loc.pathname) && seoOpen ? <GlobalSearch /> : null}
            <div className="row" style={{ marginLeft: 'auto' }}>
              {usesRange(loc.pathname) ? <RangePicker /> : null}
              <UpdatesButton path={loc.pathname}/>
              {(<Button variant="ghost" icon="tasks" onClick={() => setTasksOpen(true)} aria-label={`My tasks (${allTasks.length})`}>
                  <span className="hide-sm">Tasks</span>
                  {allTasks.length ? <span className="pill accent" style={{ height: 18, padding: '0 6px' }}>{allTasks.length}</span> : null}
                </Button>)}
            </div>
          </header>
          <main className="content" id="main" tabIndex={-1}>
            {loc.pathname !== '/' ? <div className="page-back"><BackButton /></div> : null}
            {inBlog ? <ClaudeBudgetBanner b={frame.budget}/> : null}
            {/* Each page (and each ?tab=) appears all at once, when its data has answered: components/LoadGate.jsx */}
            {pageAllowed(loc.pathname, { access: me.access, settingsPages })
              ? <Suspense fallback={<PagePlaceholder/>}><PageArrival changer={pageChanger}/><AddressKeeper/><LoadGate>{children}</LoadGate></Suspense>
              : (<div className="callout info" role="note"><Icon name="lock"/>
                  <div><b>{inSettings ? 'This Settings page is not part of your access.' : 'You have not been given this section.'}</b> Ask the owner to add it to your access if you need it.</div>
                </div>)}
          </main>
        </div>
      </div>
      <TagReminder rows={toTag.data}/>
      {tasksOpen ? <TasksDrawer tasks={allTasks} loading={tasks.loading} onClose={() => setTasksOpen(false)}/> : null}
    </PageChange.Provider></NoticeProvider>);
}
/** The sidebar links' click handler for the page-change fade (no-op on the server and until the page runs). */
const PageChange = createContext(() => {});
/** Tells the page-change fade which page (or tab) is on screen: runs right after it is laid out, before it is drawn.
 *  The app's own address, so the demo build's base path never makes the open page look like another one. */
function PageArrival({ changer }) {
    const pathname = usePathname() ?? '/';
    const query = useQuery()?.toString() ?? '';
    useLayoutEffect(() => { changer.current?.arrived(pathname, query); }, [changer, pathname, query]);
    return null;
}
/** Keeps the address in step with the page on screen: each step's depth (for the Back button), the brand and, on the
 *  SEO range pages, the date range (lib/address.mjs). */
function AddressKeeper() {
    const pathname = usePathname() ?? '/';
    const query = useQuery()?.toString() ?? '';
    useLayoutEffect(() => { markStepDepth(); }, [pathname, query]);
    useBrandInAddress(pathname, query);
    useRangeInAddress(pathname, query);
    return null;
}
/**
 * Updates: the open page's status and issue notices (components/notices.jsx), most serious first, instead of boxes at
 * the top of the page. Shown only when there is something to say; the count turns red or amber with the worst one.
 */
function UpdatesButton({ path }) {
    const notices = useNotices();
    const [open, setOpen] = useState(false);
    useEffect(() => { setOpen(false); }, [path]);
    if (!notices.length) return null;
    const worst = notices[0].tone;
    return (<>
      <Button variant="ghost" icon="alert" onClick={() => setOpen(true)} aria-label={`Updates (${notices.length})`}>
        <span className="hide-sm">Updates</span>
        <span className={`pill ${worst === 'crit' ? 'crit' : worst === 'warn' ? 'warn' : 'info'}`} style={{ height: 18, padding: '0 6px' }}>{notices.length}</span>
      </Button>
      {open ? (<Drawer title={`Updates · ${notices.length}`} onClose={() => setOpen(false)}>
        <div className="updates-list">
          {notices.map((n) => (<div key={n.id} className={`updates-item tone-${n.tone}`}>
            <Icon name={n.icon}/>
            <div className="small">{n.title ? <b>{n.title} </b> : null}{n.body}</div>
          </div>))}
        </div>
      </Drawer>) : null}
    </>);
}
/** On SEO & Blog pages: a warning when Claude's limit or the month's budget is nearly used. `b` comes with the frame's
 * request, which is read again on each page. */
function ClaudeBudgetBanner({ b }) {
    const w = b.data?.warning;
    return w ? <Notice tone={w.level === 'crit' ? 'crit' : 'warn'} title="Claude budget.">{w.message}</Notice> : null;
}
/** Goes back one page; when no earlier Flowmerce page is in this tab (a link opened from a message or email), goes to
 *  the parent section or Home instead of leaving Flowmerce. */
function BackButton() {
    const router = useRouter();
    const pathname = usePathname() ?? '/';
    const back = () => {
        if (backStaysInApp(window.history.state))
            router.back();
        else
            router.push(parentOf(pathname));
    };
    return <Button variant="ghost" size="sm" icon="chevronLeft" onClick={back} aria-label="Go back" title="Back to the previous page">Back</Button>;
}
/** A module's head in the sidebar: its colour tile with the icon, its name, and its one-line description. */
function ModuleHead({ entry }) {
    return (<>
      <span className="nav-tile" aria-hidden="true"><Icon name={entry.icon}/></span>
      <span className="nav-text">
        <span className="nav-name">{entry.label}</span>
        {entry.blurb ? <span className="nav-blurb">{entry.blurb}</span> : null}
      </span>
    </>);
}
/** Sidebar links name the brand on screen, as the address does: a click on the page already open adds no Back step,
 *  and a link opened in a new browser tab keeps the brand (lib/address.mjs). */
function useBrandLink() {
    const { brand } = useApp();
    return (to) => linkWithBrand(to, brand);
}
/** Home, drawn like a module so the sidebar reads as one set of places. */
function HomeNav({ entry }) {
    const pathname = usePathname() ?? '/';
    const branded = useBrandLink();
    const active = pathMatches(pathname, entry.to, entry.end);
    const onNavClick = useContext(PageChange);
    return (<Link href={branded(entry.to)} onClick={(e) => onNavClick(e, branded(entry.to))} className={`nav-item nav-parent nav-home ${active ? 'active' : ''}`} data-mod={entry.id} aria-current={active ? 'page' : undefined} title={entry.label}>
      <ModuleHead entry={entry}/>
    </Link>);
}
/**
 * A folded group of a module's pages: named groups (CRO, owner 16 Dec 2026) and "Advanced". It opens by itself while
 * one of its pages is on screen; closed, it shows the sum of its pages' counts. A named group also folds again when
 * another page opens, so moving between groups keeps the sidebar short; Advanced stays as it was left.
 */
function NavGroup({ label, icon, list, item, active, countOf, alert, advanced }) {
    const [open, setOpen] = useState(active);
    useEffect(() => { if (active || !advanced) setOpen(active); }, [active, advanced]);
    const count = list.reduce((n, i) => n + countOf(i), 0);
    return (<li className={`nav-adv${advanced ? '' : ' nav-fold'}`}>
      <button type="button" className={`nav-item nav-adv-toggle ${open ? 'open' : ''}`} aria-expanded={open} onClick={() => setOpen((o) => !o)}
        title={`${label}: ${list.map((i) => i.label).join(', ')}`}>
        <Icon name={icon} size="sm"/>{label}
        {!open && count ? <span className={`count ${alert ? 'alert' : ''}`}>{count}</span> : null}
        <Icon name={open ? 'chevronDown' : 'chevronRight'} size="sm" className="nav-chevron"/>
      </button>
      {open ? <ul className="nav-sub nav-sub-adv">{list.map(item)}</ul> : null}
    </li>);
}
/**
 * A module entry that expands to its everyday pages, its named groups if it has any, and a collapsed "Advanced" group
 * (pages and tabs that are set up once or opened now and then). It opens by itself when one of its pages is open and closes in other
 * modules. A module that is one page with tabs (Shipping, CRO, Ads) opens that page from its own entry too. Each module
 * has its own colour (globals.css, .nav-module[data-mod]); the open module is a tinted panel holding its pages.
 */
function ModuleNav({ entry, can, pagesOff, sections, counts, alert: failed, strip, openNav }) {
    const pathname = usePathname() ?? '/';
    const tab = useQuery()?.get('tab') ?? '';
    const here = moduleOf(pathname) === entry.id;
    const branded = useBrandLink();
    const [open, setOpen] = useState(here);
    useEffect(() => { setOpen(here); }, [here]);
    const { items, groups, advanced } = moduleLists(entry, can, pagesOff, sections);
    const shownHere = (list) => list.some((i) => itemActive(i, pathname, tab));
    const badgeCount = (i) => counts[i.badge] ?? 0;
    const count = [...pagesOf(items), ...groups.flatMap((g) => g.items), ...advanced].reduce((n, i) => n + badgeCount(i), 0);
    const alert = failed && entry.id === 'seo'; // only publishing can fail
    const listId = `nav-${entry.id}`;
    const onNavClick = useContext(PageChange);
    const item = (i) => (<li key={hrefOf(i)}><NavItem to={hrefOf(i)} icon={i.icon} count={badgeCount(i)} alert={alert} active={itemActive(i, pathname, tab)}>{i.label}</NavItem></li>);
    const head = (<>
      <ModuleHead entry={entry}/>
      {!open && count ? <span className={`count ${alert ? 'alert' : ''}`} aria-label={entry.id === 'creative' ? `${count} new ads without tags` : `${count} publishing items need attention`}>{count}</span> : null}
      <Icon name={open ? 'chevronDown' : 'chevronRight'} size="sm" className="nav-chevron"/>
    </>);
    return (<div className={`nav-module${here ? ' here' : ''}${open ? ' open' : ''}`} data-mod={entry.id}>
      {entry.to && !here ? <Link href={branded(entry.to)} onClick={(e) => onNavClick(e, branded(entry.to))} className="nav-item nav-parent" aria-controls={listId} title={entry.label}>{head}</Link>
          : (<button type="button" className={`nav-item nav-parent ${here ? 'parent-active' : ''}`} aria-expanded={strip ? false : open} aria-controls={listId} title={entry.label}
              onClick={strip ? openNav : () => setOpen((o) => !o)}>{head}</button>)}
      {open ? (<ul id={listId} className="nav-sub">
          {items.map((i) => (i.items ? (<NavGroup key={i.id} label={i.label} icon={i.icon} list={i.items} item={item} active={shownHere(i.items)}
              countOf={badgeCount} alert={alert}/>) : item(i)))}
          {groups.map((g) => (<NavGroup key={g.id} label={g.label} icon={g.icon} list={g.items} item={item} active={shownHere(g.items)}
              countOf={badgeCount} alert={alert}/>))}
          {advanced.length ? (<NavGroup label="Advanced" icon="settings" list={advanced} item={item} active={shownHere(advanced)}
              countOf={badgeCount} alert={alert} advanced/>) : null}
        </ul>) : null}
    </div>);
}
/* On a tablet (641-1024px, the same widths as in globals.css) the closed sidebar is a strip of module tiles with no room
 * for a module's pages: tapping the open module's tile there opens the full sidebar instead (owner, 8 Dec 2026). */
const TABLET_QUERY = '(min-width: 641px) and (max-width: 1024px)';
function useTabletWidth() {
    const [tablet, setTablet] = useState(false);
    useEffect(() => {
        const query = matchMedia(TABLET_QUERY);
        const update = () => setTablet(query.matches);
        update();
        query.addEventListener('change', update);
        return () => query.removeEventListener('change', update);
    }, []);
    return tablet;
}
/** Settings replaces the module list with its own pages and a way back. */
function SettingsNav({ items }) {
    const onNavClick = useContext(PageChange);
    const branded = useBrandLink();
    return (<nav aria-label="Settings">
      <Link href={branded('/')} className="nav-item nav-back" onClick={(e) => onNavClick(e, branded('/'))}><Icon name="chevronLeft"/>Back to Flowmerce</Link>
      <div className="nav-label nav-settings-label"><Icon name={SETTINGS.icon} size="sm"/>{SETTINGS.label}</div>
      <ul className="nav-sub flat">
        {items.map((i) => (<li key={i.to}><NavItem to={i.to} icon={i.icon}>{i.label}</NavItem></li>))}
      </ul>
    </nav>);
}
function NavItem({ to, icon, children, count, alert, end, active: forced }) {
    const pathname = usePathname() ?? '/';
    const active = forced ?? pathMatches(pathname, to, end);
    const onNavClick = useContext(PageChange);
    const href = useBrandLink()(to);
    return (<Link href={href} onClick={(e) => onNavClick(e, href)} className={`nav-item ${active ? 'active' : ''}`} aria-current={active ? 'page' : undefined}>
      {icon ? <Icon name={icon}/> : null}
      {children}
      {count ? <span className={`count ${alert ? 'alert' : ''}`}>{count}</span> : null}
    </Link>);
}
function BrandSwitch() {
    const { brand, setBrand, me } = useApp();
    const opts = [{ key: 'all', label: 'All' }, ...me.brands.map((b) => ({ key: b.id, label: b.short }))];
    return (<div className="seg" role="group" aria-label="Brand">
      {opts.map((o) => (<button key={o.key} aria-pressed={brand === o.key} onClick={() => setBrand(o.key)}>
          {o.key !== 'all' ? <span className={`brand-dot ${o.key}`}/> : null}
          {o.label}
        </button>))}
    </div>);
}
function RangePicker() {
    const { range, setRange } = useApp();
    const [custom, setCustom] = useState(false);
    const presets = [['7d', 'Last 7 days'], ['28d', 'Last 28 days'], ['3m', 'Last 3 months'], ['6m', 'Last 6 months'], ['12m', 'Last 12 months']];
    const label = range.preset === 'custom' ? `${fmtDate(range.from, { day: 'numeric', month: 'short' })} – ${fmtDate(range.to, { day: 'numeric', month: 'short' })}` : presets.find((p) => p[0] === range.preset)?.[1] ?? 'Range';
    return (<>
      <Menu trigger={(toggle) => (<Button variant="secondary" size="sm" icon="calendar" onClick={toggle} title={`${range.from} to ${range.to} (Search Console data is final ~3 days after the day)`}>
          <span className="hide-sm">{label}</span>
        </Button>)}>
        {(close) => (<>
            {presets.map(([k, l]) => (<button key={k} className="menu-item" onClick={() => { setRange(presetRange(k)); close(); }}>
                {range.preset === k ? <Icon name="check" size="sm"/> : <span style={{ width: 14 }}/>}{l}
              </button>))}
            <div className="menu-sep"/>
            <button className="menu-item" onClick={() => { setCustom(true); close(); }}><Icon name="calendar" size="sm"/>Custom range…</button>
            <div className="muted xs" style={{ padding: '6px 10px', maxWidth: 220 }}>Ranges end 3 days ago, when Search Console data is final.</div>
          </>)}
      </Menu>
      {custom ? <CustomRange onClose={() => setCustom(false)}/> : null}
    </>);
}
function CustomRange({ onClose }) {
    const { range, setRange } = useApp();
    const [from, setFrom] = useState(range.from);
    const [to, setTo] = useState(range.to);
    const bad = !from || !to || from > to;
    return (<Dialog title="Custom date range" onClose={onClose} footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={bad} onClick={() => { setRange({ from, to, preset: 'custom' }); onClose(); }}>Apply</Button></>}>
      <div className="form-grid">
        <div className="field"><label htmlFor="rf">From</label><input id="rf" type="date" className="input" value={from} max={to} onChange={(e) => setFrom(e.target.value)}/></div>
        <div className="field"><label htmlFor="rt">To</label><input id="rt" type="date" className="input" value={to} min={from} onChange={(e) => setTo(e.target.value)}/></div>
      </div>
      {bad ? <p className="small" style={{ color: 'var(--crit)' }}>The start date must be on or before the end date.</p> : null}
    </Dialog>);
}
function GlobalSearch() {
    const [q, setQ] = useState('');
    const [open, setOpen] = useState(false);
    const [active, setActive] = useState(0);
    const [hits, setHits] = useState([]);
    const nav = useNavigate();
    const box = useRef(null);
    const input = useRef(null);
    useEffect(() => {
        const onKey = (e) => {
            if ((e.key === 'k' && (e.metaKey || e.ctrlKey)) || (e.key === '/' && !e.target.closest('input,textarea,[contenteditable="true"]'))) {
                e.preventDefault();
                input.current?.focus();
            }
        };
        const onDoc = (e) => { if (box.current && !box.current.contains(e.target))
            setOpen(false); };
        document.addEventListener('keydown', onKey);
        document.addEventListener('mousedown', onDoc);
        return () => { document.removeEventListener('keydown', onKey); document.removeEventListener('mousedown', onDoc); };
    }, []);
    useEffect(() => {
        if (q.trim().length < 2) {
            setHits([]);
            return;
        }
        const ctl = new AbortController();
        const t = setTimeout(async () => {
            try {
                const [a, t2] = await Promise.all([
                    api.get(`/articles${qs({ q, limit: 6 })}`, ctl.signal),
                    api.get(`/topics${qs({ q })}`, ctl.signal),
                ]);
                setHits([
                    ...a.rows.map((r) => ({ type: 'Article', id: r.id, title: r.title, sub: r.primary_keyword || r.handle, brand: r.brand_id, to: `/articles/${r.id}` })),
                    ...t2.slice(0, 5).map((r) => ({ type: 'Topic', id: r.id, title: r.title, sub: r.primary_keyword, brand: r.brand_id, to: `/topics?focus=${r.id}` })),
                ]);
                setActive(0);
            }
            catch { /* ignore aborted */ }
        }, 180);
        return () => { clearTimeout(t); ctl.abort(); };
    }, [q]);
    const go = (to) => { setOpen(false); setQ(''); nav(to); };
    return (<div className="search hide-sm" ref={box}>
      <div className="input-icon">
        <Icon name="search"/>
        <input ref={input} className="input sm" placeholder="Search articles and topics" value={q} onChange={(e) => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)} onKeyDown={(e) => {
            if (e.key === 'ArrowDown') {
                e.preventDefault();
                setActive((a) => Math.min(a + 1, hits.length - 1));
            }
            if (e.key === 'ArrowUp') {
                e.preventDefault();
                setActive((a) => Math.max(a - 1, 0));
            }
            if (e.key === 'Enter' && hits[active])
                go(hits[active].to);
            if (e.key === 'Escape') {
                setOpen(false);
                e.target.blur();
            }
        }} aria-label="Search articles and topics" role="combobox" aria-expanded={open && hits.length > 0}/>
        <span className="kbd" style={{ position: 'absolute', right: 8, top: '50%', transform: 'translateY(-50%)' }}>/</span>
      </div>
      {open && q.trim().length >= 2 ? (<div className="search-results" role="listbox">
          {hits.length ? hits.map((h, i) => (<a key={h.type + h.id} className={`search-hit ${i === active ? 'active' : ''}`} href={withBase(h.to)} onClick={(e) => { e.preventDefault(); go(h.to); }} role="option" aria-selected={i === active}>
              <Icon name={h.type === 'Article' ? 'blogs' : 'topics'}/>
              <span style={{ minWidth: 0, flex: 1 }}>
                <span className="ellipsis strong" style={{ display: 'block' }}>{h.title}</span>
                <span className="ellipsis muted small" style={{ display: 'block' }}>{h.type} · {h.sub}</span>
              </span>
              <span className={`brand-dot ${h.brand}`}/>
            </a>)) : <div className="muted small" style={{ padding: 10 }}>No matches for “{q}”.</div>}
        </div>) : null}
    </div>);
}
/**
 * The account area at the bottom of the sidebar.
 * Online workspace (each person signs in): who is signed in and their role, with Change password and Sign out.
 * Local operator mode: there is no account menu, password change or sign-out. It only states the mode and who
 * actions are recorded as; it is not a control.
 */
const initials = (name) => (name.trim().split(/\s+/).map((w) => w[0]).join('').slice(0, 2) || '?').toUpperCase();
function LocalOperatorBadge() {
    const { me } = useApp();
    const [changing, setChanging] = useState(false);
    if (!me.localOperator) {
        const { name, roleLabel } = me.user;
        return (<>
          <Menu up align="left" trigger={(toggle) => (<button type="button" className="user-chip" onClick={toggle} aria-label={`Signed in as ${name}, ${roleLabel}. Account menu`}>
            <span className="avatar">{initials(name)}</span>
            <span style={{ minWidth: 0, flex: 1 }}>
              <span className="strong small ellipsis" style={{ display: 'block' }}>{name}</span>
              <span className="muted xs" style={{ display: 'block' }}>{roleLabel} · online workspace</span>
            </span>
            <Icon name="chevronDown" size="sm"/>
          </button>)}>
            {(close) => (<>
              <div className="muted xs ellipsis" style={{ padding: '6px 10px', maxWidth: 240 }}>{me.user.email}</div>
              <button type="button" className="menu-item" onClick={() => { close(); setChanging(true); }}><Icon name="key"/>Change password</button>
              <a className="menu-item" href={withBase('/auth/logout')}><Icon name="logout"/>Sign out</a>
            </>)}
          </Menu>
          {changing ? <ChangePassword onClose={() => setChanging(false)}/> : null}
        </>);
    }
    return (<div className="user-chip" role="status" style={{ cursor: 'default', background: 'none' }} title={`Local operator mode: no sign-in, this computer only. Actions are recorded as ${me.user.name} (${me.user.email}).`}>
      <span className="avatar"><Icon name="shield" size="sm"/></span>
      <span style={{ minWidth: 0, flex: 1 }}>
        <span className="strong small" style={{ display: 'block' }}>Local operator mode</span>
        <span className="muted xs" style={{ display: 'block' }}>This computer only · no sign-in</span>
      </span>
    </div>);
}
/**
 * A signed-in person chooses their own password, when they want to (owner, 12 Dec 2026: nobody is made to). Their
 * other devices are signed out; this one stays signed in.
 */
function ChangePassword({ onClose }) {
    const toast = useToast();
    const { me, refreshMe } = useApp();
    const needsCurrent = currentPasswordNeeded(me);
    const [f, setF] = useState({ current: '', next: '', again: '' });
    const [show, setShow] = useState(false);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const set = (k) => (e) => { setError(''); setF((v) => ({ ...v, [k]: e.target.value })); };
    const problem = f.next ? passwordProblem(f.next) || (f.again && f.again !== f.next ? 'The two new passwords are not the same.' : '') : '';
    const ready = f.next && f.again && !problem && (!needsCurrent || f.current);
    const save = async (e) => {
        e?.preventDefault();
        if (!ready || busy)
            return;
        setBusy(true);
        try {
            await api.post('/auth/password', { current: f.current, next: f.next });
            toast.ok('Password changed. Your other devices were signed out.');
            await refreshMe();   // the owner key's first password: from now on the current one is asked for
            onClose();
        }
        catch (err) {
            setError(err.message);
        }
        finally {
            setBusy(false);
        }
    };
    const type = show ? 'text' : 'password';
    return (<Dialog title="Change password" sub="Use at least 12 characters. A few unrelated words work well." onClose={onClose} footer={<>
        <Button variant="ghost" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button variant="primary" onClick={save} disabled={!ready} loading={busy}>Change password</Button>
      </>}>
      <form className="col gap-12" onSubmit={save}>
        {error ? <div className="callout crit" role="alert"><Icon name="alert"/>{error}</div> : null}
        <div className="field"><label htmlFor="cp-current">Current password</label>
          <input id="cp-current" data-autofocus className="input" type={type} value={f.current} onChange={set('current')} autoComplete="current-password" maxLength={200}/>
          {needsCurrent ? null : <div className="hint">Signed in with the owner key and never set a password? Leave this empty.</div>}</div>
        <div className="field"><label htmlFor="cp-next">New password</label>
          <input id="cp-next" className="input" type={type} value={f.next} onChange={set('next')} autoComplete="new-password" maxLength={200}/></div>
        <div className="field"><label htmlFor="cp-again">New password again</label>
          <input id="cp-again" className="input" type={type} value={f.again} onChange={set('again')} autoComplete="new-password" maxLength={200}/>
          {problem ? <div className="hint" style={{ color: 'var(--crit)' }}>{problem}</div> : null}</div>
        <label className="row small" style={{ gap: 8, cursor: 'pointer' }}><input type="checkbox" checked={show} onChange={(e) => setShow(e.target.checked)}/>Show passwords</label>
        <button type="submit" hidden/>
      </form>
    </Dialog>);
}
/** Demo only: act as a different role to see who can approve what. Changes permissions in this browser, nothing else. */
const DEMO_ROLES = [['admin', 'Admin', 'Everything, including settings'], ['seo_manager', 'SEO Manager', 'Writes, approves and publishes, runs automation'], ['reviewer', 'Reviewer / Approver', 'Reviews content and authorizes publishing']];
function DemoUserChip() {
    const { me, refreshMe } = useApp();
    const switchRole = async (role, close) => {
        close();
        await api.post('/demo/role', { role });
        await refreshMe();
    };
    return (<Menu up align="left" trigger={(toggle) => (<button type="button" className="user-chip" onClick={toggle} aria-label={`Viewing the demo as ${me.user.roleLabel}. Change role`}>
        <span className="avatar">{me.user.name.split(' ').map((w) => w[0]).join('').slice(0, 2)}</span>
        <span style={{ minWidth: 0, flex: 1 }}>
          <span className="strong small" style={{ display: 'block' }}>{me.user.name}</span>
          <span className="muted xs" style={{ display: 'block' }}>{me.user.roleLabel} · demo role</span>
        </span>
        <Icon name="chevronDown" size="sm"/>
      </button>)}>
      {(close) => (<>
        <div className="muted xs" style={{ padding: '6px 10px', maxWidth: 240 }}>View the demo as another role. Permissions change in this browser only.</div>
        {DEMO_ROLES.map(([k, l, d]) => (<button key={k} className="menu-item" style={{ alignItems: 'flex-start' }} onClick={() => switchRole(k, close)}>
          {me.user.role === k ? <Icon name="check" size="sm"/> : <span style={{ width: 14 }}/>}
          <span><span className="strong" style={{ display: 'block' }}>{l}</span><span className="muted xs">{d}</span></span>
        </button>))}
      </>)}
    </Menu>);
}
const many = (n, one) => `${n} ${one}${n === 1 ? '' : 's'}`;
/** The tagging work of every brand (GET /api/creative/to-tag) as entries of the Tasks list. */
function tagTasks(rows) {
    return (rows ?? []).flatMap((b) => [
        b.ads ? { kind: 'tag', brand: b.brand, action: 'Tag new ads', title: `${many(b.ads, 'new ad')} without tags`, link: '/creative?tab=tags', since: b.adsSince } : null,
        b.products ? { kind: 'tag', brand: b.brand, action: 'Tag products', title: `${many(b.products, 'product')} without tags`, link: '/creative?tab=products' } : null,
        b.syncDue ? { kind: 'tag', brand: b.brand, action: 'Sync products from Shopify', title: b.syncedAt ? `Last done ${timeAgo(b.syncedAt)}` : 'Not done yet', link: '/creative?tab=products' } : null,
    ].filter(Boolean));
}
/** The weekly Creative agent's plan of every brand (same answer): what waits for a decision, and approved work not done.
 *  What waits for a decision opens the board (To make) once that page is on; work to finish stays on This week. */
function planTasks(rows, boardOn) {
    return (rows ?? []).filter((b) => b.plan?.open || b.plan?.todo).map(({ brand, plan }) => ({
        kind: 'tag', brand, action: "This week's creative plan", link: `/creative?tab=${boardOn && plan.open ? 'board&stage=idea' : 'week'}`, since: plan.since,
        title: [plan.open ? `${plan.open} to decide` : null, plan.todo ? `${plan.todo} to finish` : null].filter(Boolean).join(', '),
    }));
}
/**
 * The daily tagging reminder: once a day in each browser, on whichever page is open, while something is left to tag.
 * "Later" hides it until tomorrow; the same work stays in the Tasks list until it is done.
 */
const REMINDED = 'fm.tagReminder';
function TagReminder({ rows }) {
    const { me, setBrand } = useApp();
    const nav = useNavigate();
    const today = new Date().toLocaleDateString('en-CA');
    const [seen, setSeen] = useState(() => { try { return localStorage.getItem(REMINDED); } catch { return null; } });
    const list = tagTasks(rows);
    if (!list.length || seen === today) return null;
    const done = () => { setSeen(today); try { localStorage.setItem(REMINDED, today); } catch { /* storage blocked: hidden until the page is loaded again */ } };
    const open = (t) => { done(); setBrand(t.brand); nav(t.link); };
    return (<section className="tag-reminder" role="status" aria-label="Tagging reminder">
      <div className="strong">Tagging to do today</div>
      <ul>{list.map((t) => (<li key={`${t.brand}-${t.action}`}><button type="button" onClick={() => open(t)}><BrandTag id={t.brand} brands={me.brands}/><span><b>{t.action}</b><span className="muted small">{t.title}</span></span></button></li>))}</ul>
      <div className="row" style={{ justifyContent: 'flex-end' }}>
        <Button size="sm" variant="ghost" onClick={done}>Later</Button>
        <Button size="sm" variant="primary" onClick={() => open(list[0])}>Do it now</Button>
      </div>
    </section>);
}
function TasksDrawer({ tasks, loading, onClose }) {
    const nav = useNavigate();
    const { me, setBrand } = useApp();
    return (<Drawer title={`My tasks · ${tasks.length}`} onClose={onClose}>
      {loading && !tasks.length ? <div style={{ padding: 18 }} className="muted">Loading…</div> : null}
      {!loading && !tasks.length ? (<div className="empty"><Icon name="checkCircle"/><h3>Nothing waiting on you</h3><p>Reviews, publish approvals, returned drafts and tagging for your role ({me.user.roleLabel}) will appear here.</p></div>) : null}
      <div className="alert-list">
        {tasks.map((t, i) => (<a key={i} className="alert-item" href={withBase(t.link)} onClick={(e) => { e.preventDefault(); onClose(); if (t.kind === 'tag') setBrand(t.brand); nav(t.link); }}>
            <Icon name={t.kind === 'tag' ? 'sparkle' : t.kind === 'review' ? 'eye' : t.kind === 'authorize' ? 'shield' : t.kind === 'failed' ? 'alert' : t.kind === 'topic' ? 'topics' : 'edit'}/>
            <span style={{ minWidth: 0, flex: 1 }}>
              <span className="strong small" style={{ display: 'block' }}>{t.action}</span>
              <span className="ellipsis small" style={{ display: 'block' }}>{t.title}</span>
              {t.since ? <span className="muted xs">waiting {timeAgo(t.since).replace(' ago', '')}</span> : null}
            </span>
            <BrandTag id={t.brand} brands={me.brands}/>
          </a>))}
      </div>
    </Drawer>);
}
