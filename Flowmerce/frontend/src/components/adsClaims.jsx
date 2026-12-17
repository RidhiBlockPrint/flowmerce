'use client';
/* Ads > Rules · Claims our ads may make (the offer and claims guard, owner 17 Dec 2026; docs/plans/ads-claims-guard.md).
 * One row per claim in the owner's notes, ticked per brand when the owner confirms it is true. Creative's briefs, the
 * Creative agent, Ads > Checks and Today use the same list: words with a claim that is not ticked cannot be approved,
 * and a live ad that says one is a fix. A delivery-date promise cannot be ticked here. Shown only while ADS_CLAIMS_GUARD
 * is on (the Rules answer then carries `claims`). No request of its own when the page opens: the list comes with Rules.
 * Errors: a save that fails says why (and which file to run before ads_claims.sql); the ticks stay as they were. */
import { useEffect, useState } from 'react';
import { api, qs } from '../lib/api';
import { useChangeable } from '../lib/app';
import { fmtDate } from '../lib/format';
import { useToast } from './overlays';
import { Button, Card, Pill } from './ui';

export function ClaimsCard({ brand, claims, onSaved }) {
    const [draft, setDraft] = useState({});   // {key: true/false} not saved yet
    const [saving, setSaving] = useState(false);
    const canChange = useChangeable('ads') && claims.ready;
    const toast = useToast();
    useEffect(() => { setDraft({}); }, [brand]);
    const changes = Object.fromEntries(Object.entries(draft).filter(([k, v]) => claims.items.find((i) => i.key === k)?.confirmed !== v));
    const save = async () => {
        setSaving(true);
        try {
            await api.patch(`/ads/rules/claims${qs({ brand })}`, changes);
            toast.ok('Claims saved. Briefs, ideas and Checks now use them.');
            setDraft({});
            onSaved();
        } catch (e) {
            toast.error(e);
        } finally {
            setSaving(false);
        }
    };
    const n = Object.keys(changes).length;
    return (<Card title="Claims our ads may make" sub="Tick a claim only when it is true for this brand. Words with an unticked claim cannot be approved, and live ads that say one are listed on Checks."
      actions={canChange ? <Button size="sm" variant="primary" icon="check" loading={saving} disabled={!n} onClick={save}>Save{n ? ` ${n}` : ''}</Button> : null}
      foot={claims.updated_at ? <span className="muted small">Last changed {fmtDate(claims.updated_at)} by {claims.updated_by ?? 'the team'}.</span> : null}>
      {!claims.ready ? <div className="callout warn mb-12"><span className="small">{claims.state === 'missing'
          ? 'The claims cannot be saved yet: run new-database-sql/ads_claims.sql in Supabase, then reload.'
          : 'The claims could not be read just now: reload the page in a minute.'} Until then no claim below counts as confirmed.</span></div> : null}
      <div className="small muted mb-8">Always allowed: {claims.always_allowed.join('; ')}.</div>
      <div className="col" style={{ gap: 8 }}>
        {claims.items.map((c) => {
            const on = draft[c.key] ?? c.confirmed;
            return (<label key={c.key} className="row small" style={{ gap: 8, alignItems: 'flex-start', cursor: c.confirmable && canChange ? 'pointer' : 'default' }}>
              <input type="checkbox" checked={c.confirmable && on} disabled={!c.confirmable || !canChange || saving}
                onChange={(e) => setDraft({ ...draft, [c.key]: e.target.checked })}/>
              <span style={{ flex: 1 }}>{c.label}{c.why_locked ? <span className="muted"> · {c.why_locked}</span> : null}</span>
              {c.confirmable ? <Pill tone={on ? 'ok' : 'warn'}>{on ? 'Confirmed' : 'Not confirmed'}</Pill> : <Pill tone="crit">Never</Pill>}
            </label>);
        })}
      </div>
    </Card>);
}
