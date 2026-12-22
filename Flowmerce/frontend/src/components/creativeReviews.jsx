'use client';
/* Creative Strategist > Customer words: why people buy, what worries them and how they say it, by product type (step 4,
 * part C, owner 22 Dec 2026; CREATIVE_REVIEWS). One request on open. Reading reviews is free; sorting asks Claude and says its
 * price on the button. No customer's name is here. Errors: a failed step shows the server's reason; what was read or sorted
 * before stays on screen. */
import { useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useApp } from '../lib/app';
import { fmtDate } from '../lib/format';
import { canSort, countLine, readAll, reviewsChangeable, sortLabel, sortedLine } from '../lib/creativeReviews';
import { Button, Card, Empty, ErrorState, LoadingBlock, Paged } from './ui';
import { useToast } from './overlays';

const TYPES_SHOWN = 15;
const NOT_QUOTES = 'Ideas for ads, not quotes: using a customer’s words in an ad needs that customer’s permission.';

export function ReviewsTab({ brand }) {
    const { me } = useApp();
    const toast = useToast();
    const q = useApi(`/creative/reviews${qs({ brand })}`);
    const [busy, setBusy] = useState(null);   // 'read' or the product type being sorted
    const [read, setRead] = useState(0);
    if (q.error) return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={6}/>;
    const d = q.data;
    if (d.demo) return <div className="card"><Empty icon="users" title="No reviews in demo mode">Switch demo mode off to see the store’s own.</Empty></div>;
    if (!d.ready) return <div className="card"><Empty icon="users" title="Customer words are not set up yet">{d.note}</Empty></div>;
    const locked = !reviewsChangeable(me.access?.levels) || Boolean(busy);
    const post = (body) => api.post(`/creative/reviews${qs({ brand })}`, body);
    const step = async (name, work) => {
        setBusy(name);
        try {
            await work();
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(null);
        }
    };
    const readReviews = () => step('read', async () => {
        setRead(0);
        try {
            const kept = await readAll((page) => post({ read: page }), setRead);
            toast.ok(`${kept.toLocaleString('en-US')} reviews read.`);
        }
        finally {
            q.reload();   // also after a failure: the pages before it are kept
        }
    });
    const sort = (type) => step(type, async () => { q.setData(await post({ sort: type })); });
    const readButton = <Button icon="refresh" loading={busy === 'read'} disabled={locked || !d.connected} onClick={readReviews}>{busy === 'read' && read ? `${read.toLocaleString('en-US')} read…` : 'Read reviews'}</Button>;
    const missing = d.connected ? null : `Judge.me is not connected: add ${brand.toUpperCase()}_JUDGEME_TOKEN to the server’s .env file.`;
    if (!d.types.length) return <div className="card"><Empty icon="users" title="No reviews read yet" action={readButton}>{missing ?? 'Reading them from Judge.me is free. Names and emails are not kept.'}</Empty></div>;
    return (<>
      <div className="row-wrap mb-12" style={{ gap: 12, alignItems: 'center' }}>{readButton}<span className="small muted">{missing ?? NOT_QUOTES}</span></div>
      <Paged rows={d.types} size={TYPES_SHOWN} resetKey={brand}>
        {(page) => (<div className="cr-grid">{page.map((t) => (<Card key={t.type} title={t.type} sub={countLine(t)} actions={canSort(t, d.fewest)
              ? <Button size="sm" variant={t.themes ? 'ghost' : 'primary'} icon="sparkle" loading={busy === t.type} disabled={locked} onClick={() => sort(t.type)}>{sortLabel(t, d.mostUsd)}</Button> : null}>
            {t.themes ? (<><Themes w={t.themes}/><p className="small muted mt-12" style={{ marginBottom: 0 }}>{sortedLine(t, fmtDate(t.madeAt))}</p></>)
                : <p className="small muted" style={{ margin: 0 }}>{canSort(t, d.fewest) ? 'Not sorted yet.' : `Too few to sort: ${d.fewest} are needed.`}</p>}</Card>))}</div>)}
      </Paged>
    </>);
}

/** On a brief: the few that fit its product. */
export function CustomerWords({ w }) {
    return (<Card title="What customers say" sub={`${w.type}, from ${w.used.toLocaleString('en-US')} reviews`}>
      <Themes w={w}/><p className="small muted mt-12" style={{ marginBottom: 0 }}>{NOT_QUOTES}</p></Card>);
}

function Themes({ w }) {
    const lists = [['Why people buy', w.reason], ['What worries them', w.worry]].filter(([, l]) => l.length);
    return (<div className="cr-lists">
      {lists.map(([name, l]) => (<div key={name}><span className="cw-label">{name}</span>
          <ul className="cr-list">{l.map((t) => (<li key={t.words}><span>{t.words}</span>
              <b title={`${t.count} reviews say it, ${t.count - t.own} of them imported`}>{t.count}</b></li>))}</ul></div>))}
      {w.phrases.length ? (<div><span className="cw-label">In their words</span>
          <ul className="cr-list">{w.phrases.map((p) => <li key={p}><span>“{p}”</span></li>)}</ul></div>) : null}
    </div>);
}
