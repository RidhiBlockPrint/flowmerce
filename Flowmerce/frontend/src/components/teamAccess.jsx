'use client';
import { useState } from 'react';
import { api, useApi } from '../lib/api';
import { generatePassword } from '../lib/passwords.mjs';
import { levelsSummary, personChanges, signInAddress, startingAccess, TEAM_WORDING } from '../lib/team.mjs';
import { Button, Card, ErrorState, LoadingBlock, PageHead, Pill } from './ui';
import { ConfirmDialog, Dialog, useToast } from './overlays';
import { Icon } from './Icon';
import { Seg } from './cro';

/**
 * Settings → Team for the online workspace, on Flowmerce's own sign-in table (owner, 11 and 12 Dec 2026; ADR 0014):
 * roles with a level per section (Hidden / View only / Full), and the people of the workspace with their role,
 * stores and on/off switch.
 * Adding a person gives them their own sign-in and a generated password, shown once.
 *
 * One request when the page opens: GET /api/users/team (backend seo/team.py). The server checks every rule (only
 * owners and admins, nobody changes their own access, one admin always remains, a role in use is kept); this page
 * only asks and explains. Every save says whether it worked.
 */
const LEVELS = [{ key: 'hidden', label: 'Hidden' }, { key: 'view', label: 'View only' }, { key: 'full', label: 'Full' }];
const ADMIN = 'admin';

export function OnlineTeam() {
    const q = useApi('/users/team', { remember: false });
    const [dialog, setDialog] = useState(null);   // { kind: 'role' | 'removeRole' | 'person' | 'reset' | 'off' | 'delete', role?, person? }
    const close = () => setDialog(null);
    const t = q.data;
    return (<>
      <PageHead title="Team" sub="Who can sign in, and what each person can see and change." actions={<>
          <Button icon="plus" disabled={!t} onClick={() => setDialog({ kind: 'role' })}>New role</Button>
          <Button variant="primary" icon="plus" disabled={!t} onClick={() => setDialog({ kind: 'person' })}>Add person</Button>
        </>}/>
      <ErrorState error={q.error} onRetry={q.reload}/>
      {!t ? (q.error ? null : <LoadingBlock rows={6}/>) : (<div className="col gap-16">
        <PeopleCard t={t} onOpen={setDialog} onChanged={q.reload}/>
        <RolesCard t={t} onOpen={setDialog}/>
      </div>)}

      {dialog?.kind === 'role' ? <RoleDialog t={t} role={dialog.role} onClose={close} onDone={q.reload}/> : null}
      {dialog?.kind === 'removeRole' ? <RemoveRole role={dialog.role} onClose={close} onDone={q.reload}/> : null}
      {dialog?.kind === 'person' ? <PersonDialog t={t} person={dialog.person} onClose={close} onDone={q.reload}/> : null}
      {dialog?.kind === 'reset' ? <ResetPassword person={dialog.person} onClose={close}/> : null}
      {dialog?.kind === 'off' ? <SwitchOff person={dialog.person} onClose={close} onDone={q.reload}/> : null}
      {dialog?.kind === 'delete' ? <DeletePerson person={dialog.person} onClose={close} onDone={q.reload}/> : null}
    </>);
}

/* ------------------------------------------------------------------ people */

function PeopleCard({ t, onOpen, onChanged }) {
    const toast = useToast();
    const [busy, setBusy] = useState(null);
    const switchOn = async (p) => {
        setBusy(p.id);
        try {
            await api.patch(`/users/team/people/${p.id}`, { active: true });
            toast.ok(`${p.name} can sign in again.`);
            onChanged();
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(null);
        }
    };
    return (<Card flush title="People" sub={TEAM_WORDING.peopleSub}>
      <div className="table-wrap">
        <table className="t">
          <thead><tr><th>Person, role and status</th><th className="hide-sm">Stores</th><th aria-label="Actions"/></tr></thead>
          <tbody>
            {t.people.map((p) => (<tr key={p.id}>
                <td className="title-cell">
                  <span className="ttl">{p.name}{p.you ? <span className="faint"> (you)</span> : null}</span>
                  {/* Role and status sit under the name, so the table fits a phone (390 px) without scrolling sideways. */}
                  <div className="row" style={{ gap: 6, marginTop: 4 }}>
                    <span className="pill outline">{p.accessLabel}</span>
                    {p.active ? <Pill tone="ok" dot>Active</Pill> : <Pill dot>Switched off</Pill>}
                  </div>
                </td>
                <td className="hide-sm small">{storesLabel(p, t.stores)}</td>
                <td>{p.access === 'owner' ? <span className="faint small">{TEAM_WORDING.ownerCell}</span> : (
                  <div className="row" style={{ justifyContent: 'flex-end', flexWrap: 'wrap', gap: 4 }}>
                    <Button variant="ghost" size="sm" icon="edit" aria-label={`Edit ${p.name}`} onClick={() => onOpen({ kind: 'person', person: p })}><span className="hide-sm">Edit</span></Button>
                    {p.you ? null : (<>
                      <Button variant="ghost" size="sm" icon="key" aria-label={`Reset password for ${p.name}`} onClick={() => onOpen({ kind: 'reset', person: p })}><span className="hide-sm">Reset password</span></Button>
                      {p.active
                        ? <Button variant="ghost" size="sm" icon="lock" aria-label={`Switch off ${p.name}`} onClick={() => onOpen({ kind: 'off', person: p })}><span className="hide-sm">Switch off</span></Button>
                        : <Button variant="ghost" size="sm" icon="checkCircle" loading={busy === p.id} aria-label={`Switch on ${p.name}`} onClick={() => switchOn(p)}><span className="hide-sm">Switch on</span></Button>}
                      <Button variant="ghost" size="sm" icon="xCircle" aria-label={`Delete ${p.name}`} onClick={() => onOpen({ kind: 'delete', person: p })}><span className="hide-sm">Delete</span></Button>
                    </>)}
                  </div>)}</td>
              </tr>))}
          </tbody>
        </table>
      </div>
    </Card>);
}

function storesLabel(p, stores) {
    if (p.allStores)
        return 'All stores';
    const codes = stores.filter((s) => p.storeIds.includes(s.id)).map((s) => s.code);
    return codes.length ? codes.join(', ') : <span className="faint">None</span>;
}

function PersonDialog({ t, person, onClose, onDone }) {
    const toast = useToast();
    const adding = !person;
    const self = !!person?.you;
    const [f, setF] = useState(() => ({
        name: person?.name ?? '', email: '', access: startingAccess(person),
        allStores: person ? person.allStores : true, storeIds: person?.storeIds ?? [],
    }));
    const [busy, setBusy] = useState(false);
    const [made, setMade] = useState(null);
    const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
    const toggleStore = (id) => set('storeIds', f.storeIds.includes(id) ? f.storeIds.filter((s) => s !== id) : [...f.storeIds, id]);
    const stores = f.allStores ? 'all' : f.storeIds;
    const ready = f.name.trim() && (!adding || /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(f.email.trim())) && (f.allStores || f.storeIds.length) && (!adding || f.access);
    const save = async (e) => {
        e?.preventDefault();
        if (!ready || busy)
            return;
        setBusy(true);
        try {
            if (adding) {
                const password = generatePassword();
                const r = await api.post('/users/team/people', { name: f.name.trim(), email: f.email.trim().toLowerCase(), access: f.access, stores, password });
                setMade({ email: r.email, password });
            }
            else {
                await api.patch(`/users/team/people/${person.id}`, personChanges(person, f));
                toast.ok(`${f.name.trim()} saved. It applies at their next click.`);
                onClose();
            }
            onDone();
        }
        catch (err) {
            toast.error(err);
        }
        finally {
            setBusy(false);
        }
    };
    if (made)
        return (<Dialog title={`${f.name.trim()} can now sign in`} onClose={onClose} footer={<Button variant="primary" onClick={onClose}>Done</Button>}>
          <Handover email={made.email} password={made.password}/>
        </Dialog>);
    const access = t.roles.find((r) => r.id === f.access);
    return (<Dialog title={adding ? 'Add a person' : `Edit ${person.name}`} sub={adding ? 'They get their own sign-in. You pass the password on yourself.' : undefined}
      onClose={onClose} footer={<>
        <Button variant="ghost" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button variant="primary" onClick={save} disabled={!ready} loading={busy}>{adding ? 'Add person' : 'Save'}</Button>
      </>}>
      <form className="col gap-12" onSubmit={save}>
        <div className="field"><label htmlFor="tp-name">Name</label><input id="tp-name" data-autofocus className="input" value={f.name} onChange={(e) => set('name', e.target.value)} maxLength={120} autoComplete="off"/></div>
        {adding ? (<div className="field"><label htmlFor="tp-email">Email</label>
          <input id="tp-email" className="input" type="email" value={f.email} onChange={(e) => set('email', e.target.value)} maxLength={200} autoComplete="off" autoCapitalize="none" spellCheck={false}/>
          <div className="hint">What they type to sign in. No email is sent to it.</div></div>) : null}
        <div className="field"><label htmlFor="tp-role">Role</label>
          <select id="tp-role" className="select" value={f.access} disabled={self} onChange={(e) => set('access', e.target.value)}>
            {f.access ? null : <option value="">Choose a role</option>}
            {t.roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            <option value={ADMIN}>Admin</option>
          </select>
          <div className="hint">{self ? 'You cannot change your own role. Ask another owner or admin.'
            : access ? levelsSummary(access.levels, t.sections)
            : f.access === ADMIN ? 'Everything, including this Team page.'
            : adding ? 'Choose what they may open.' : 'No role yet: they keep what they have until you choose one.'}</div></div>
        <fieldset className="field" style={{ border: 0, padding: 0, margin: 0 }}>
          <legend className="label">Stores</legend>
          <label className="row" style={{ gap: 8 }}><input type="checkbox" checked={f.allStores} onChange={(e) => set('allStores', e.target.checked)}/>All stores, and any added later</label>
          {f.allStores ? null : t.stores.map((s) => (<label key={s.id} className="row" style={{ gap: 8 }}>
              <input type="checkbox" checked={f.storeIds.includes(s.id)} onChange={() => toggleStore(s.id)}/>{s.name}</label>))}
        </fieldset>
        <button type="submit" hidden/>
      </form>
    </Dialog>);
}

function SwitchOff({ person, onClose, onDone }) {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const confirm = async () => {
        setBusy(true);
        try {
            await api.patch(`/users/team/people/${person.id}`, { active: false });
            toast.ok(`${person.name} is switched off and signed out.`);
            onDone();
            onClose();
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(false);
        }
    };
    return (<ConfirmDialog title={`Switch off ${person.name}?`} confirmLabel="Switch off" danger busy={busy} onClose={onClose} onConfirm={confirm}>
      <p style={{ margin: 0 }}>{person.name} is signed out of Flowmerce at their next click and cannot sign in until you switch them on again. Their past work and history stay.</p>
    </ConfirmDialog>);
}

function DeletePerson({ person, onClose, onDone }) {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const confirm = async () => {
        setBusy(true);
        try {
            await api.del(`/users/team/people/${person.id}`);
            toast.ok(`${person.name} is deleted and signed out.`);
            onDone();
            onClose();
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(false);
        }
    };
    return (<ConfirmDialog title={`Delete ${person.name}?`} confirmLabel="Delete person" danger busy={busy} onClose={onClose} onConfirm={confirm}>
      <p style={{ margin: 0 }}>{TEAM_WORDING.deleteNote}</p>
    </ConfirmDialog>);
}

function ResetPassword({ person, onClose }) {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const [made, setMade] = useState(null);
    const reset = async () => {
        setBusy(true);
        const password = generatePassword();
        try {
            const r = await api.post(`/users/team/people/${person.id}/password`, { password });
            setMade({ email: r.email, password });
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(false);
        }
    };
    if (made)
        return (<Dialog title={`New password for ${person.name}`} onClose={onClose} footer={<Button variant="primary" onClick={onClose}>Done</Button>}>
          <Handover email={made.email} password={made.password}/>
        </Dialog>);
    return (<ConfirmDialog title={`Reset ${person.name}'s password?`} confirmLabel="Reset password" busy={busy} onClose={onClose} onConfirm={reset}>
      <p style={{ margin: 0 }}>{TEAM_WORDING.resetNote}</p>
    </ConfirmDialog>);
}

/* ------------------------------------------------------------------ roles */

function RolesCard({ t, onOpen }) {
    return (<Card flush title="Roles" sub="A role sets each section to Hidden, View only or Full. Changing a role changes it for everyone who has it.">
      <div className="table-wrap">
        <table className="t">
          <thead><tr><th>Role</th><th>Can open</th><th className="hide-sm">People</th><th aria-label="Actions"/></tr></thead>
          <tbody>
            {t.roles.map((r) => (<tr key={r.id}>
                <td className="title-cell"><span className="ttl">{r.name}</span></td>
                <td className="small">{levelsSummary(r.levels, t.sections)}</td>
                <td className="hide-sm small">{r.people}</td>
                <td><div className="row" style={{ justifyContent: 'flex-end', flexWrap: 'wrap', gap: 4 }}>
                  <Button variant="ghost" size="sm" icon="edit" aria-label={`Edit the role ${r.name}`} onClick={() => onOpen({ kind: 'role', role: r })}>Edit</Button>
                  <Button variant="ghost" size="sm" icon="xCircle" aria-label={`Delete the role ${r.name}`} disabled={r.people > 0}
                    title={r.people > 0 ? 'Give its people another role first.' : undefined} onClick={() => onOpen({ kind: 'removeRole', role: r })}>Delete</Button>
                </div></td>
              </tr>))}
            {!t.roles.length ? <tr><td colSpan={4} className="muted small">No roles yet. Make one with New role, then give it to people.</td></tr> : null}
          </tbody>
        </table>
      </div>
    </Card>);
}

/** "Full: Ads · View only: Shipping", in menu order; "Nothing" when every section is hidden. */
function RoleDialog({ t, role, onClose, onDone }) {
    const toast = useToast();
    const [name, setName] = useState(role?.name ?? '');
    const [levels, setLevels] = useState(() => Object.fromEntries(t.sections.map((s) => [s.key, role?.levels[s.key] ?? 'hidden'])));
    const [busy, setBusy] = useState(false);
    const ready = name.trim().length > 0 && name.trim().length <= 60;
    const save = async (e) => {
        e?.preventDefault();
        if (!ready || busy)
            return;
        setBusy(true);
        try {
            if (role)
                await api.patch(`/users/team/roles/${role.id}`, { name: name.trim(), levels });
            else
                await api.post('/users/team/roles', { name: name.trim(), levels });
            toast.ok(role ? `${name.trim()} saved. Its people get it at their next click.` : `${name.trim()} made. Give it to people from Edit.`);
            onDone();
            onClose();
        }
        catch (err) {
            toast.error(err);
        }
        finally {
            setBusy(false);
        }
    };
    return (<Dialog title={role ? `Edit ${role.name}` : 'New role'} sub="Hidden: not in their menu. View only: they can look but not change. Full: they can work in it."
      onClose={onClose} footer={<>
        <Button variant="ghost" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button variant="primary" onClick={save} disabled={!ready} loading={busy}>{role ? 'Save' : 'Make role'}</Button>
      </>}>
      <form className="col gap-12" onSubmit={save}>
        <div className="field"><label htmlFor="tr-name">Name</label>
          <input id="tr-name" data-autofocus className="input" value={name} onChange={(e) => setName(e.target.value)} maxLength={60} autoComplete="off" placeholder="Meta Ads team"/></div>
        {t.sections.map((s) => (<div key={s.key} className="row" style={{ justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
            <span>{s.label}</span>
            <Seg label={`${s.label} level`} options={LEVELS} value={levels[s.key]} onChange={(v) => setLevels((x) => ({ ...x, [s.key]: v }))}/>
          </div>))}
        {role?.people ? <p className="muted small" style={{ margin: 0 }}>{role.people === 1 ? '1 person has' : `${role.people} people have`} this role.</p> : null}
        <button type="submit" hidden/>
      </form>
    </Dialog>);
}

function RemoveRole({ role, onClose, onDone }) {
    const toast = useToast();
    const [busy, setBusy] = useState(false);
    const confirm = async () => {
        setBusy(true);
        try {
            await api.del(`/users/team/roles/${role.id}`);
            toast.ok(`${role.name} deleted.`);
            onDone();
            onClose();
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(false);
        }
    };
    return (<ConfirmDialog title={`Delete the role ${role.name}?`} confirmLabel="Delete role" danger busy={busy} onClose={onClose} onConfirm={confirm}>
      <p style={{ margin: 0 }}>Nobody has this role, so nobody's access changes.</p>
    </ConfirmDialog>);
}

/* ------------------------------------------------------------------ handing over a sign-in */

/** The sign-in details to pass on. The password is shown here once and cannot be looked up later. */
export function Handover({ email, password }) {
    const toast = useToast();
    const address = typeof window === 'undefined' ? '' : signInAddress(window.location.origin, process.env.NEXT_PUBLIC_BASE_PATH);
    const text = `Flowmerce sign-in\n${address}\nEmail: ${email}\nPassword: ${password}`;
    const copy = async () => {
        try {
            await navigator.clipboard.writeText(text);
            toast.ok('Sign-in details copied.');
        }
        catch {
            toast.error(new Error('Could not copy. Select the details and copy them by hand.'));
        }
    };
    return (<div className="col gap-12">
      <div className="callout warn" role="note">
        <Icon name="key"/>
        <div><b>Pass these on now.</b> The password is shown only this once. If it is lost, reset it from the Team page.</div>
      </div>
      <dl className="kv">
        <div style={{ display: 'contents' }}><dt>Sign-in page</dt><dd className="mono small">{address}</dd></div>
        <div style={{ display: 'contents' }}><dt>Email</dt><dd className="mono small">{email}</dd></div>
        <div style={{ display: 'contents' }}><dt>Password</dt><dd className="mono strong" data-testid="handover-password">{password}</dd></div>
      </dl>
      <div><Button icon="copy" onClick={copy}>Copy sign-in details</Button></div>
      <p className="muted small" style={{ margin: 0 }}>{TEAM_WORDING.handoverNote}</p>
    </div>);
}
