'use client';
/* Made by on Creative > Ad tags (owner, 14 Dec 2026): one maker per ad, picked from Settings → Team only (no typed
 * names), so My creatives can show each editor and designer their own ads. Saved by PUT /api/creative/makers (backend
 * creative/makers.py), which refuses a person not in the team or switched off. Errors: a failed save shows a toast
 * and changes nothing on screen. */
import { useState } from 'react';
import { api, qs } from '../lib/api';
import { useApp } from '../lib/app';
import { IS_DEMO } from '../demo';
import { fmtInt } from '../lib/format';
import { Button } from './ui';
import { useToast } from './overlays';

const MAX_AT_ONCE = 200;   // the server's limit for one save (backend makers.MAX_ADS)

/** Whether this person signs in (so "My ads" and Settings → Team mean something). */
export function useSignedIn() {
    const { me } = useApp();
    return !me.localOperator && !IS_DEMO && !!me.access;
}

/** Made by for one ad, picked from Settings → Team. `onSaved` gets { adId: person id or null } once the server saved. */
export function MadeByCell({ brand, adId, people, madeBy, onSaved, disabled }) {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const save = async (value) => {
        setBusy(true);
        try {
            const r = await api.put(`/creative/makers${qs({ brand })}`, { adIds: [adId], madeBy: value || null });
            onSaved({ [adId]: r.madeBy });
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(false);
        }
    };
    const current = madeBy ?? '';
    const gone = current && !people.some((p) => p.id === current);
    return (<select className="select sm" style={{ width: 'auto', maxWidth: 150 }} aria-label="Made by" value={current} disabled={disabled || busy}
        onClick={(e) => e.stopPropagation()} onChange={(e) => save(e.target.value)}>
      <option value="">Not set</option>
      {gone ? <option value={current}>Former team member</option> : null}
      {people.filter((p) => !p.deleted || p.id === current).map((p) => <option key={p.id} value={p.id} disabled={!p.active}>{p.name}{p.deleted ? ' (deleted)' : p.active ? '' : ' (switched off)'}</option>)}
    </select>);
}

/** Set one maker on every ad shown (or clear it): one save for all of them; `onSaved` as for MadeByCell. */
export function MadeByAll({ brand, adIds, people, onSaved, disabled }) {
    const toast = useToast();
    const [who, setWho] = useState('');
    const [busy, setBusy] = useState(false);
    const count = Math.min(adIds.length, MAX_AT_ONCE);
    const save = async () => {
        if (!window.confirm(`Set Made by to ${people.find((p) => p.id === who)?.name ?? 'Not set'} on ${count} ads shown?`)) return;
        setBusy(true);
        try {
            const r = await api.put(`/creative/makers${qs({ brand })}`, { adIds: adIds.slice(0, MAX_AT_ONCE), madeBy: who || null });
            toast.ok(`Made by saved on ${fmtInt(r.adIds.length)} ads.`);
            onSaved(Object.fromEntries(r.adIds.map((id) => [id, r.madeBy])));
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(false);
        }
    };
    return (<span className="row" style={{ gap: 6 }}>
      <select className="select sm" style={{ width: 'auto' }} aria-label="Made by for the ads shown" value={who} disabled={disabled} onChange={(e) => setWho(e.target.value)}>
        <option value="">Not set</option>
        {people.filter((p) => p.active).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select>
      <Button size="sm" disabled={disabled || !count} loading={busy} onClick={save}>Set on {fmtInt(count)} shown</Button>
    </span>);
}
