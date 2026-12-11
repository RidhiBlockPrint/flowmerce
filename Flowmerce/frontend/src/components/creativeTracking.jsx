'use client';
/* Creative Strategist · Concepts: what became of each saved idea. Idea -> Brief -> Ad live -> Result. A person links
 * the Meta ads made from an idea; the rest is worked out by the server (backend creative/tracking.py), also after every
 * change, so the page never adds figures up itself. */
import { useEffect, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { fmtDay, fmtInt } from '../lib/format';
import { fmtMoney } from '../lib/shipping';
import { Button, Empty, ErrorState, LoadingBlock, Pill } from './ui';
import { Dialog, useToast } from './overlays';
import { Thumb, VerdictPill } from './creativeTags';

const roas = (v) => (v === null || v === undefined ? '—' : `${v}x`);
const MAX_ADS = 20;

export const STAGE_FILTERS = [
    ['', 'All', (c) => c.stage !== 'dropped'],
    ['to_brief', 'Needs a brief', (c) => c.stage === 'to_brief'],
    ['to_make', 'Ad to make', (c) => c.stage === 'to_make'],
    ['live', 'Ad live', (c) => c.stage === 'live'],
    ['result', 'Result in', (c) => c.stage === 'result'],
    ['dropped', 'Dropped', (c) => c.stage === 'dropped'],
];

/** "12 ideas, 5 with an ad: 2 winners, 1 loser." */
export function trackingLine(concepts) {
    const kept = concepts.filter((c) => c.stage !== 'dropped');
    const made = kept.filter((c) => c.result);
    const n = (verdict) => made.filter((c) => c.result.verdict === verdict).length;
    const parts = [['winner', 'winner', 'winners'], ['average', 'average', 'average'], ['loser', 'loser', 'losers'], ['unclear', 'unclear', 'unclear'], ['insufficient_data', 'without enough data yet', 'without enough data yet']]
        .filter(([k]) => n(k)).map(([k, one, many]) => `${fmtInt(n(k))} ${n(k) === 1 ? one : many}`);
    return `${fmtInt(kept.length)} ${kept.length === 1 ? 'idea' : 'ideas'}, ${made.length ? fmtInt(made.length) : 'none'} with an ad${parts.length ? `: ${parts.join(', ')}` : ''}.`;
}

/** The four steps of an idea, with the ones that are behind it marked. */
export function Steps({ concept }) {
    const done = { idea: true, brief: concept.briefed, live: Boolean(concept.result), result: concept.stage === 'result' };
    return (<ol className="ct-steps" aria-label="Progress">
      {[['idea', 'Idea'], ['brief', 'Brief'], ['live', 'Ad live'], ['result', 'Result']].map(([k, l]) => (
        <li key={k} className={done[k] ? 'done' : undefined}><span aria-hidden="true">{done[k] ? '✓' : ''}</span>{l}<span className="sr-only">{done[k] ? ': done' : ': not yet'}</span></li>))}
    </ol>);
}

/** The result of an idea and the ads behind it. */
export function Result({ concept, currency, minSpend, busy, onUnlink }) {
    const r = concept.result;
    const [open, setOpen] = useState(false);
    if (!r) return null;
    const m = (v) => fmtMoney(v, currency || 'USD');
    return (<div className="ct-result">
      <div className="row-wrap" style={{ gap: 10, alignItems: 'center' }}>
        {r.verdict === 'unclear' ? <Pill tone="warn" dot>Check {r.marketplace}</Pill> : <VerdictPill verdict={r.verdict}/>}
        <span><b>{m(r.spend)}</b> spent</span><span><b>{fmtInt(r.purchases)}</b> {r.purchases === 1 ? 'sale' : 'sales'}</span><span>ROAS <b>{roas(r.roas)}</b></span>
        <Button size="sm" variant="ghost" icon={open ? 'arrowUp' : 'arrowDown'} aria-expanded={open} onClick={() => setOpen(!open)}>{concept.ads.length === 1 ? '1 ad' : `${fmtInt(concept.ads.length)} ads`}</Button>
      </div>
      <div className="small muted">
        {r.verdict === 'unclear' ? `This ad sells on ${r.marketplace} and Meta misses sales made there: check the sales on ${r.marketplace} before you judge it.`
            : r.verdict === 'insufficient_data' ? `${r.firstDay ? `Shown since ${fmtDay(r.firstDay)}.` : 'Not shown yet.'} The result comes after about ${m(minSpend)} of spend.`
            : `Since ${fmtDay(r.firstDay)}, by Meta’s count.`}
      </div>
      {open ? <ul className="ct-ads">{concept.ads.map((a) => (<li key={a.adId}>
          <Thumb src={a.thumbnailUrl} alt=""/><span className="new-ad-name" title={a.name}>{a.name || `Ad ${a.adId}`}</span>
          <span className="small nowrap">{m(a.spend)} · {roas(a.roas)}</span>
          <Button size="sm" variant="ghost" icon="x" aria-label={`Remove ${a.name} from this idea`} title="Remove from this idea (nothing changes in Meta)" disabled={Boolean(busy)} onClick={() => onUnlink(a)}/>
        </li>))}</ul> : null}
    </div>);
}

/** Choose the Meta ads that were made from an idea. The list is asked for only when this opens. */
export function LinkAds({ brand, concept, onLink, onClose }) {
    const [search, setSearch] = useState('');
    const [q, setQ] = useState('');
    const [chosen, setChosen] = useState([]);
    const [saving, setSaving] = useState(false);
    const toast = useToast();
    useEffect(() => {
        const t = setTimeout(() => setQ(search.trim()), 350);
        return () => clearTimeout(t);
    }, [search]);
    const list = useApi(`/creative/concepts/${concept.id}/ads${qs({ brand, q })}`, { remember: false });
    const left = MAX_ADS - concept.ads.length;
    const toggle = (id) => setChosen((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id]));
    const save = async () => {
        setSaving(true);
        try {
            onLink(await api.patch(`/creative/concepts/${concept.id}/tracking${qs({ brand })}`, { link: chosen }), chosen.length);
        }
        catch (e) {
            toast.error(e);
            setSaving(false);
        }
    };
    const ads = list.data?.ads ?? [];
    return (<Dialog title="Which ads were made from this idea?" sub={concept.title} onClose={onClose} footer={<>
        <span className="small muted" style={{ marginRight: 'auto' }}>{chosen.length ? `${fmtInt(chosen.length)} chosen` : 'Choose one or more: the same ad can be in several ad sets.'}</span>
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" icon="link" loading={saving} disabled={!chosen.length || chosen.length > left} onClick={save}>Link</Button>
      </>}>
      <input className="input" data-autofocus="" placeholder="Search by name or CR number, like CR420" aria-label="Search ads" value={search} onChange={(e) => setSearch(e.target.value)}/>
      {list.error ? <ErrorState error={list.error} onRetry={list.reload}/>
            : !list.data ? <LoadingBlock rows={5}/>
            : !ads.length ? <Empty icon="search" title="No ads found">{q ? 'Try the CR number or fewer words. A new ad appears after the next read of Meta, about every hour.' : 'A new ad appears after the next read of Meta, about every hour.'}</Empty>
            : (<>
                <div className="ct-choices" aria-busy={list.loading}>
                  {ads.map((a) => (<label key={a.adId} className="new-ad" title={a.name}>
                      <input type="checkbox" checked={chosen.includes(a.adId)} onChange={() => toggle(a.adId)}/>
                      <Thumb src={a.thumbnailUrl} alt=""/><span className="new-ad-name">{a.name}</span>
                      <span className="small muted nowrap">{a.createdAt ? fmtDay(String(a.createdAt).slice(0, 10)) : ''}{a.after ? '' : ' · older than the idea'}</span>
                    </label>))}
                </div>
                <p className="small muted mt-12">{list.data.total > ads.length ? `The ${fmtInt(ads.length)} likeliest of ${fmtInt(list.data.total)} ads. Search to find another.` : `${fmtInt(list.data.total)} ${list.data.total === 1 ? 'ad' : 'ads'}.`} Ads made after the idea come first.</p>
              </>)}
    </Dialog>);
}
