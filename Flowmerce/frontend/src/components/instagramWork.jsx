'use client';
/*
 * Instagram work lists (owner, 17 Dec 2026; docs/plans/instagram-calendar.md):
 *
 *   WorkPage   Scripting, Shoot & edit and Verification: the open steps of that kind, soonest first, 15 a page
 *              (owner, 21 Dec 2026; GET /api/instagram/work/<kind>, one request). Each row opens its post (?post=) and
 *              can be marked Done or Skipped there and then. Skipping is allowed: the calendar reminds, it never blocks
 *              (owner, 17 Dec 2026). WorkList draws the card, so the Content board's columns show the same one.
 *   pageFoot   Previous / Next under a list the server pages, with "Page 2 of 4"; null for a single page, so the
 *              card draws no empty footer.
 *   StepRow    one open step as Today and these lists show it, with how many brand-rule warnings its post still has
 *              (plan 2.4: shown on the post, in Verification and as a line in Today). While INSTAGRAM_NEW_LOOK is on
 *              (docs/plans/instagram-look.md, 2.2) it is drawn as LookRow: format icon, title, the post's step dots
 *              and the person as a chip; Done and Skip work the same way in both.
 *   PostRev    goes up when a post changed in its panel and the panel closed: each page then reads its list again
 *              (useReloadAfterPost), keeping its own filters.
 *   PropsList  what to collect for a shoot, folded: the post's own props and its products with their India stock and its
 *              date (owner, 29 Dec 2026; docs/plans/instagram-work-page.md). While INSTAGRAM_WORK_PAGE is on, a row says
 *              its task in plain words, and "Collect the props" has no Done: the shoot takes its place on the day.
 *   IgError    the pages' one way to show a failed read: the missing tables as a notice under Updates with what to
 *              run; anything else as the shared error box.
 * Saves fail loudly with the post's title (toast) and refresh the list; a refused save from an older copy says who
 * changed it first.
 */
import { createContext, useContext, useEffect, useRef, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useChangeable } from '../lib/app';
import { useSearchParams } from '../lib/nav';
import { fmtDay } from '../lib/format';
import { FLAG_LABEL, FLAG_TONE, initials, labelOf, lastPage, personName } from '../lib/instagram';
import { CardActions } from './instagramCardActions';
import { FormatIcon, StepDots, useNewLook } from './instagramLook';
import { Notice } from './notices';
import { useToast } from './overlays';
import { BrandTag, Button, Card, Empty, ErrorState, LoadingBlock, Pill } from './ui';

const WORK = {
    scripting: { title: 'Scripting', empty: 'No script is waiting. Scripts due for posts further ahead show here too.' },
    shoot: { title: 'Shoot & edit', empty: 'Nothing to shoot or edit right now.' },
    verification: { title: 'Verification', empty: 'Nothing waits for a check before posting.' },
};

export const PostRev = createContext(0);

/** Read the page's list again after a post changed in its panel and the panel closed. */
export function useReloadAfterPost(q) {
    const rev = useContext(PostRev);
    const seen = useRef(rev);
    useEffect(() => {
        if (rev === seen.current) return;
        seen.current = rev;
        q.reload();
    }, [rev, q]);
}

/** The address of one page of a work list, as the page and the Content board both ask for it. */
export const workPath = (kind, brand, page = 0) => `/instagram/work/${kind}${qs({ brand, page: page || undefined })}`;

export function WorkPage({ kind, brand }) {
    const [page, setPage] = useState(0);
    const q = useApi(workPath(kind, brand, page));
    useReloadAfterPost(q);
    return <WorkList kind={kind} q={q} page={page} setPage={setPage}/>;
}

/** One work list as a card: its open steps soonest first, a page at a time. */
export function WorkList({ kind, q, page, setPage, onSaved }) {
    const saved = onSaved ?? q.reload;
    if (q.error) return <IgError error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={6}/>;
    const d = q.data;
    return (<Card title={WORK[kind].title} sub={`${d.total} open step${d.total === 1 ? '' : 's'}, soonest first`}
      foot={pageFoot({ page, total: d.total, size: d.page_size, onPage: setPage })}>
      {d.items.length ? (<ul className="col" style={{ listStyle: 'none', padding: 0, margin: 0, gap: 0 }}>
        {d.items.map((it) => <StepRow key={`${it.post_id}:${it.step}`} item={it} page={d} onSaved={saved}/>)}
      </ul>) : <Empty icon="checkCircle" title="All clear">{WORK[kind].empty}</Empty>}
    </Card>);
}

/** Previous / Next under a list the server pages (`size` rows a page, as the server says); null for one page, so a
 * card given it as its foot draws no empty footer. */
export function pageFoot({ page, total, size, onPage }) {
    const last = lastPage(total, size);
    if (!last) return null;
    return (<div className="row" style={{ gap: 8 }}>
      <Button size="sm" variant="ghost" icon="chevronLeft" disabled={page === 0} onClick={() => onPage(page - 1)}>Previous</Button>
      <span className="small muted">Page {page + 1} of {last + 1}</span>
      <Button size="sm" variant="ghost" icon="chevronRight" disabled={page >= last} onClick={() => onPage(page + 1)}>Next</Button>
    </div>);
}

/** One open step: what, for which post, due when, whose; opens the post; Done and Skip there and then. */
export function StepRow({ item, page, onSaved }) {
    const newLook = useNewLook();
    const [, setSp] = useSearchParams();
    const canChange = useChangeable('instagram');
    const toast = useToast();
    const [busy, setBusy] = useState('');
    const open = () => {
        const next = new URLSearchParams(window.location.search);
        next.set('post', item.post_id);
        setSp(next);
    };
    const mark = async (state) => {
        setBusy(state);
        try {
            await api.patch(`/instagram/posts/${item.post_id}/steps/${item.step}`, { state, version: item.version });
            toast.ok(`${item.title.slice(0, 60)}: ${item.step_label} ${state === 'done' ? 'done' : 'skipped'}.`);
            onSaved();
        } catch (e) {
            toast.error(new Error(`${item.title.slice(0, 60)}: ${e.message}`));
            if (e.status === 409) onSaved();
        } finally { setBusy(''); }
    };
    // Done and Skip only for people who may change Instagram (access-on-screen.test.mjs pins this line).
    const buttons = (<>{canChange ? (<span className="row" style={{ gap: 4 }}>
        <Button size="sm" icon="check" loading={busy === 'done'} disabled={!!busy} onClick={() => mark('done')}>Done</Button>
        <Button size="sm" variant="ghost" loading={busy === 'skipped'} disabled={!!busy} onClick={() => mark('skipped')}>Skip</Button>
      </span>) : null}</>);
    const isProps = item.kind === 'props';
    const edits = <CardActions post={{ id: item.post_id, title: item.title, version: item.version }} onSaved={onSaved}/>;
    const Row = newLook ? LookRow : PlainRow;
    return <Row item={item} page={page} open={open} buttons={<>{isProps ? null : buttons}{edits}</>}/>;
}

/** The new look's row: format, title, step and days, the post's step dots, flags, the person, Done / Skip. */
function LookRow({ item, page, open, buttons }) {
    const who = personName(page.people, item.owner_id);
    return (<li className="ig-row">
      <FormatIcon format={item.format} lists={page.lists}/>
      <div className="ig-row-main">
        <button type="button" className="ig-row-title" onClick={open} title="Open the post">{item.title}</button>
        <span className="ig-row-sub"><BrandTag id={item.brand}/><b>{item.task ?? item.step_label}</b> · due {fmtDay(item.due_on)} · posts {fmtDay(item.publish_day)}</span>
        {item.props ? <PropsList props={item.props}/> : null}
      </div>
      <div className="ig-row-tail">
        <StepDots post={item} today={page.today}/>
        {item.flag ? <Pill tone={FLAG_TONE[item.flag]}>{FLAG_LABEL[item.flag]}</Pill> : null}
        {item.warnings ? <Pill tone="warn" title="Open the post to see the warnings">{item.warnings} to check</Pill> : null}
        <span className="ig-person" title={who}><span className="ig-initials" aria-hidden="true">{initials(page.people, item.owner_id) || '?'}</span><span className="ig-person-name">{who}</span></span>
        {buttons}
      </div>
    </li>);
}

/** The row as it was before the new look. */
function PlainRow({ item, page, open, buttons }) {
    return (<li className="row-wrap" style={{ gap: 8, padding: '10px 0', borderTop: '1px solid var(--line-2)' }}>
      <BrandTag id={item.brand}/>
      <b>{item.task ?? item.step_label}</b>
      <button type="button" className="btn ghost sm" style={{ flex: '1 1 220px', justifyContent: 'flex-start', minWidth: 0 }} onClick={open} title="Open the post">
        <span className="lane-text">{item.title}</span>
      </button>
      <span className="muted small">{labelOf(page.lists, 'format', item.format)} · posts {fmtDay(item.publish_day)}</span>
      <span className="small">Due {fmtDay(item.due_on)}</span>
      {item.flag ? <Pill tone={FLAG_TONE[item.flag]}>{FLAG_LABEL[item.flag]}</Pill> : null}
      {item.warnings ? <Pill tone="warn" title="Open the post to see the warnings">{item.warnings} to check</Pill> : null}
      <span className="muted small">{personName(page.people, item.owner_id)}</span>
      {buttons}
      {item.props ? <PropsList props={item.props}/> : null}
    </li>);
}

/** What to collect for one post: its own props, then each product with its India stock. `open` shows it unfolded. */
export function PropsList({ props, open = false }) {
    return (<details className="ig-props" open={open}>
      <summary>Props and stock</summary>
      {props.words ? <p>{props.words}</p> : null}
      {props.products.length ? (<ul>{props.products.map((p, i) => <li key={i}><b>{p.title}</b> <span className="muted">{p.stock}</span></li>)}</ul>) : null}
      {props.words && props.products.length ? null : <p className="muted">{props.words ? 'No products chosen' : props.products.length ? 'No other props written down' : 'No props or products written down'} yet: add them in the post.</p>}
    </details>);
}

/** A failed read: the Instagram tables not set up yet (a notice under Updates, page left empty), or the shared box. */
export function IgError({ error, onRetry, file = 'instagram_calendar.sql' }) {
    if (error?.code === 'schema_missing') {
        return (<>
          <Notice tone="warn" title="Instagram is not set up yet">{error.message}</Notice>
          <Empty icon="calendar" title="Nothing to show yet">The Instagram tables are not in the database. Run {file} in Supabase, then reload.</Empty>
        </>);
    }
    return <ErrorState error={error} onRetry={onRetry}/>;
}
