'use client';
/* Ads > Rules · Rules for specific ads (owner, 17 Dec 2026; docs/plans/ads-ad-rules.md). A rule is for one ad, an ad
 * set, a campaign or a product line, and holds its own numbers (they replace the brand's for those ads: verdicts,
 * ABO → CBO, CBO budgets), its own conditions with an action (cards on Today and Checks), or both. Rules can be added,
 * changed, switched off and on, and deleted; each change is in the audit log. Shown only while ADS_AD_RULES is on (the
 * Rules answer then carries `ad_rules`). No request of its own when the page opens: the list comes with Rules; the
 * campaigns, ad sets and ads to pick from are read only when the form opens.
 * Errors: a save, switch or delete that fails says why (before ads_ad_rules.sql is run it names the file) and the form
 * keeps what was typed; rules that cannot be read say so, and nothing can be saved until they can. */
import { useEffect, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { RULE_GROUPS } from '../lib/ads';
import { useChangeable } from '../lib/app';
import { fmtDate } from '../lib/format';
import { ConfirmDialog, Drawer, useToast } from './overlays';
import { Button, Card, Field, Paged, Pill } from './ui';

const RULE_LABEL = Object.fromEntries(RULE_GROUPS.flatMap((g) => g.fields.map((f) => [f.key, f.label + (f.unit ? ` (${f.unit})` : '')])));

export function AdRulesCard({ brand, card, onSaved }) {
    const [editing, setEditing] = useState(null);   // null, 'new' or a rule
    const [deleting, setDeleting] = useState(null);
    const [busy, setBusy] = useState(null);         // the id of the rule being switched or deleted
    const canChange = useChangeable('ads') && card.ready;
    const toast = useToast();
    useEffect(() => { setEditing(null); setDeleting(null); }, [brand]);
    const send = async (rule, body, done) => {
        setBusy(rule.id);
        try {
            await api.patch(`/ads/rules/ad-rules/${rule.id}${qs({ brand })}`, body);
            toast.ok(done);
            onSaved();
        } catch (e) {
            toast.error(e);
        } finally {
            setBusy(null);
        }
    };
    const remove = async () => {
        setBusy(deleting.id);
        try {
            await api.del(`/ads/rules/ad-rules/${deleting.id}${qs({ brand })}`);
            toast.ok(`“${deleting.name}” deleted. Those ads use the brand rules again.`);
            setDeleting(null);
            onSaved();
        } catch (e) {
            toast.error(e);
        } finally {
            setBusy(null);
        }
    };
    return (<Card title="Rules for specific ads" sub="Own numbers or conditions for one ad, an ad set, a campaign or a product line. The most specific rule wins; everything else follows the brand rules above."
      actions={canChange ? <Button size="sm" variant="primary" icon="plus" onClick={() => setEditing('new')}>Add rule</Button> : null}>
      {!card.ready ? <div className="callout warn mb-12"><span className="small">{card.state === 'missing'
          ? 'Rules cannot be saved yet: run new-database-sql/ads_ad_rules.sql in Supabase, then reload.'
          : 'The rules could not be read just now: reload the page in a minute.'} Until then every ad follows the brand rules.</span></div> : null}
      {card.ready && !card.rules.length ? <div className="muted small">No rules yet: every ad follows the brand rules.</div> : null}
      <Paged rows={card.rules} resetKey={brand}>
        {(rows) => (<div className="col" style={{ gap: 12 }}>
          {rows.map((r) => (<div key={r.id} className="col" style={{ gap: 4, paddingBottom: 10, borderBottom: '1px solid var(--line)' }}>
            <div className="row" style={{ gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              <span style={{ fontWeight: 650, flex: 1, minWidth: 160 }}>{r.name}</span>
              <Pill tone={r.enabled ? 'ok' : 'neutral'}>{r.enabled ? 'On' : 'Off'}</Pill>
              {canChange ? <>
                <Button size="sm" variant="ghost" onClick={() => setEditing(r)}>Edit</Button>
                <Button size="sm" variant="ghost" loading={busy === r.id} onClick={() => send(r, { ...asBody(r), enabled: !r.enabled }, r.enabled ? `“${r.name}” switched off.` : `“${r.name}” switched on.`)}>{r.enabled ? 'Switch off' : 'Switch on'}</Button>
                <Button size="sm" variant="ghost" onClick={() => setDeleting(r)}>Delete</Button>
              </> : null}
            </div>
            <div className="small muted">{scopeWords(r, card)}</div>
            {Object.keys(r.numbers).length ? <div className="small">{Object.entries(r.numbers).map(([k, v]) => `${RULE_LABEL[k] ?? k}: ${v}`).join(' · ')}</div> : null}
            {r.conditions.length ? <div className="small">When {r.conditions.map((c) => conditionWords(c, card)).join(' and ')} → {card.actions.find((a) => a.key === r.action)?.label ?? 'nothing'}{r.note ? `. ${r.note}` : ''}</div> : null}
            {r.updated_at ? <div className="small muted">Changed {fmtDate(r.updated_at)} by {r.updated_by ?? 'the team'}.</div> : null}
          </div>))}
        </div>)}
      </Paged>
      {editing ? <RuleForm brand={brand} card={card} rule={editing === 'new' ? null : editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); onSaved(); }}/> : null}
      {deleting ? <ConfirmDialog title={`Delete “${deleting.name}”?`} confirmLabel="Delete rule" danger busy={busy === deleting.id}
        onConfirm={remove} onClose={() => setDeleting(null)}>
        <p className="small">Those ads go back to the brand rules. The audit log keeps what the rule was.</p>
      </ConfirmDialog> : null}
    </Card>);
}

function asBody(r) {
    return { name: r.name, scope_kind: r.scope_kind, scope_id: r.scope_id, scope_label: r.scope_label, numbers: r.numbers, conditions: r.conditions, action: r.action, note: r.note, enabled: r.enabled };
}

function scopeWords(r, card) {
    const kind = card.scopes.find((s) => s.key === r.scope_kind)?.label ?? r.scope_kind;
    const which = r.scope_kind === 'line' ? card.lines.find((l) => l.key === r.scope_id)?.label : r.scope_label;
    return `${kind}: ${which || r.scope_id}`;
}

function conditionWords(c, card) {
    const m = card.measures.find((x) => x.key === c.measure)?.label ?? c.measure;
    const w = c.window ? ` ${card.windows.find((x) => x.key === c.window)?.label ?? c.window}` : '';
    return `${m}${w} ${c.op} ${c.value}`;
}

/* The add / change form, in a drawer. The whole rule is sent; the server checks it (limits, clashes) and its message
 * is shown as a toast, with the form kept. */
function RuleForm({ brand, card, rule, onClose, onSaved }) {
    const [f, setF] = useState(() => rule ? { ...asBody(rule), numbers: Object.entries(rule.numbers), note: rule.note ?? '' }
        : { name: '', scope_kind: 'ad', scope_id: '', scope_label: '', numbers: [], conditions: [], action: '', note: '', enabled: true });
    const [saving, setSaving] = useState(false);
    const toast = useToast();
    const choices = useApi(f.scope_kind === 'line' ? null : `/ads/rules/ad-choices${qs({ brand })}`);
    const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
    const allowed = [...card.ad_numbers, ...(['campaign', 'line'].includes(f.scope_kind) ? card.campaign_numbers : [])];
    const options = f.scope_kind === 'line' ? card.lines.map((l) => ({ id: l.key, label: l.label })) : (choices.data?.[f.scope_kind] ?? []);
    const save = async () => {
        setSaving(true);
        const body = {
            ...f,
            numbers: Object.fromEntries(f.numbers.map(([k, v]) => [k, Number(v)])),
            conditions: f.conditions.map((c) => ({ ...c, value: Number(c.value) })),
            action: f.conditions.length ? f.action || null : null,
            note: f.note.trim() || null,
        };
        try {
            if (rule) await api.patch(`/ads/rules/ad-rules/${rule.id}${qs({ brand })}`, body);
            else await api.post(`/ads/rules/ad-rules${qs({ brand })}`, body);
            toast.ok(`“${body.name}” saved. Every Ads tab now uses it.`);
            onSaved();
        } catch (e) {
            toast.error(e);
        } finally {
            setSaving(false);
        }
    };
    // A blank box is never saved as 0 ("spend above $0" would stop every ad): Save waits for it.
    const unfinished = f.numbers.some(([k, v]) => !k || v === '') || f.conditions.some((c) => c.value === '') || (f.conditions.length > 0 && !f.action);
    const condition = (i, changes) => setF((x) => ({ ...x, conditions: x.conditions.map((c, n) => n === i ? { ...c, ...changes } : c) }));
    return (<Drawer title={rule ? `Change “${rule.name}”` : 'Add a rule for specific ads'} onClose={onClose}>
      <div className="col" style={{ gap: 14 }}>
        <Field label="Name"><input className="input" maxLength={80} value={f.name} onChange={(e) => set('name', e.target.value)}/></Field>
        <div className="grid cols-2" style={{ gap: 12 }}>
          <Field label="For">
            <select className="select" value={f.scope_kind} onChange={(e) => setF((x) => ({ ...x, scope_kind: e.target.value, scope_id: '', scope_label: '' }))}>
              {card.scopes.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
            </select>
          </Field>
          <Field label="Which" hint={choices.loading ? 'Reading the ads…' : choices.error ? 'The ads could not be read: close and open the form again.' : ''}>
            <select className="select" value={f.scope_id} onChange={(e) => { const o = options.find((x) => x.id === e.target.value); setF((x) => ({ ...x, scope_id: e.target.value, scope_label: o?.label ?? '' })); }}>
              <option value="">Choose…</option>
              {f.scope_id && !options.some((o) => o.id === f.scope_id) ? <option value={f.scope_id}>{f.scope_label || f.scope_id}</option> : null}
              {options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
            </select>
          </Field>
        </div>

        <div className="col" style={{ gap: 8 }}>
          <div style={{ fontWeight: 650 }}>Own numbers</div>
          <div className="small muted">These replace the brand rules for these ads only.{['ad', 'ad_set'].includes(f.scope_kind) ? ' Budget and CBO size numbers need a campaign or product line rule.' : ''}</div>
          {f.numbers.map(([k, v], i) => (<div key={i} className="row" style={{ gap: 8 }}>
            <select className="select" aria-label="Number" style={{ flex: 2 }} value={k} onChange={(e) => set('numbers', f.numbers.map((p, n) => n === i ? [e.target.value, p[1]] : p))}>
              <option value="">Choose…</option>
              {allowed.map((key) => <option key={key} value={key} disabled={key !== k && f.numbers.some(([x]) => x === key)}>{RULE_LABEL[key] ?? key}</option>)}
            </select>
            <input className="input" aria-label="Value" type="number" step="any" min="0" style={{ flex: 1 }} value={v} onChange={(e) => set('numbers', f.numbers.map((p, n) => n === i ? [p[0], e.target.value] : p))}/>
            <Button size="sm" variant="ghost" iconOnly icon="close" aria-label="Remove number" onClick={() => set('numbers', f.numbers.filter((_, n) => n !== i))}/>
          </div>))}
          <div><Button size="sm" icon="plus" onClick={() => set('numbers', [...f.numbers, ['', '']])}>Add a number</Button></div>
        </div>

        <div className="col" style={{ gap: 8 }}>
          <div style={{ fontWeight: 650 }}>Conditions</div>
          <div className="small muted">When all of them hold for an ad, it gets a card on Today and Checks. Flowmerce never changes Meta.</div>
          {f.conditions.map((c, i) => {
              const m = card.measures.find((x) => x.key === c.measure);
              return (<div key={i} className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
                <select className="select" aria-label="Measure" style={{ flex: '2 1 130px', width: 'auto' }} value={c.measure} onChange={(e) => { const nm = card.measures.find((x) => x.key === e.target.value); condition(i, { measure: e.target.value, window: nm?.windows[0] ?? null }); }}>
                  {card.measures.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}
                </select>
                {m?.windows.length ? <select className="select" aria-label="Over" style={{ flex: '2 1 130px', width: 'auto' }} value={c.window ?? ''} onChange={(e) => condition(i, { window: e.target.value })}>
                  {m.windows.map((w) => <option key={w} value={w}>{card.windows.find((x) => x.key === w)?.label}</option>)}
                </select> : null}
                <select className="select" aria-label="Above or below" style={{ flex: '1 1 90px', width: 'auto' }} value={c.op} onChange={(e) => condition(i, { op: e.target.value })}>
                  <option value="above">above</option><option value="below">below</option>
                </select>
                <input className="input" aria-label="Value" type="number" step="any" min="0" style={{ flex: '1 1 80px', width: 'auto' }} value={c.value} onChange={(e) => condition(i, { value: e.target.value })}/>
                <Button size="sm" variant="ghost" iconOnly icon="close" aria-label="Remove condition" onClick={() => set('conditions', f.conditions.filter((_, n) => n !== i))}/>
              </div>);
          })}
          {f.conditions.length < 3 ? <div><Button size="sm" icon="plus" onClick={() => set('conditions', [...f.conditions, { measure: 'spend', window: '3d', op: 'above', value: '' }])}>Add a condition</Button></div> : null}
          {f.conditions.length ? <Field label="Then">
            <select className="select" value={f.action ?? ''} onChange={(e) => set('action', e.target.value)}>
              <option value="">Choose…</option>
              {card.actions.map((a) => <option key={a.key} value={a.key}>{a.label}</option>)}
            </select>
          </Field> : null}
        </div>

        <Field label="Note" hint="Shown on the card, e.g. who to tell."><input className="input" maxLength={300} value={f.note} onChange={(e) => set('note', e.target.value)}/></Field>
        <label className="row small" style={{ gap: 8 }}><input type="checkbox" checked={f.enabled} onChange={(e) => set('enabled', e.target.checked)}/> Switched on</label>
        <div className="row" style={{ gap: 8, justifyContent: 'flex-end' }}>
          {unfinished ? <span className="small muted" style={{ marginRight: 'auto' }}>Fill in every number and condition, or remove it.</span> : null}
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant="primary" icon="check" loading={saving} disabled={!f.name.trim() || !f.scope_id || unfinished} onClick={save}>Save rule</Button>
        </div>
      </div>
    </Drawer>);
}
