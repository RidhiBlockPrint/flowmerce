'use client';
/*
 * Instagram > Lists: who usually does each step (owner, 22 Dec 2026: "Build phase B";
 * docs/plans/instagram-content-planner-fixes.md, 3.3).
 *
 *   StepPeople     one person per step for the top bar's store (both stores on All), saved with Save lists. Every new post
 *                  then starts with them: from New post, Fill month and an approved idea. The person can still be changed
 *                  on the post.
 *   GiveOpenSteps  "Give open steps to these people": asks the server how many open steps have nobody
 *                  (POST /api/instagram/lists/open-steps, write false), shows the count, and gives them only on the team's
 *                  yes. Steps with a person, done or skipped steps and archived posts stay as they are.
 *   NoPeopleNote   on Calendar and Content: the team list could not be read, so new posts are made without people (Updates).
 * Someone who left the team is named here until another person is chosen. An empty team list means it could not be read,
 * so nobody is said to have left. The button fails loudly (toast) and nothing is retried on its own.
 */
import { useState } from 'react';
import { api } from '../lib/api';
import { useChangeable } from '../lib/app';
import { STAGE_ORDER, STEP_LABEL, leftSteps, openStepsQuestion, peopleChoices, seriesBrands, withStepPerson, withoutPeople } from '../lib/instagram';
import { BRAND_NAME } from '../lib/instagramCreators';
import { Notice } from './notices';
import { Dialog, useToast } from './overlays';
import { Button, Card, Field } from './ui';

export function StepPeople({ brand, chosen, saved, people, readOnly, onChange }) {
    return (<Card className="span-12" title="Who usually does it" sub="New posts start with these people. You can still change the person on a post.">
      {people.length ? null : <p className="small ig-people-note">The team list could not be read just now, so nobody new can be chosen. Reload the page to try again.</p>}
      <div className="col" style={{ gap: 20 }}>
        {seriesBrands(brand).map((b) => (<section key={b} aria-label={`${BRAND_NAME[b]}: who usually does each step`}>
          {brand === 'all' ? <h3 className="card-title" style={{ marginBottom: 8 }}>{BRAND_NAME[b]}</h3> : null}
          <div className="ig-people">
            {STAGE_ORDER.map((step) => (<Field key={step} label={STEP_LABEL[step]}>
              <select className="input" aria-label={`${BRAND_NAME[b]}: who usually does ${STEP_LABEL[step]}`} disabled={readOnly || !people.length}
                value={chosen[b][step] ?? ''} onChange={(e) => onChange({ ...chosen, [b]: withStepPerson(chosen[b], step, e.target.value) })}>
                <option value="">Nobody yet</option>
                {peopleChoices(people, chosen[b][step]).map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
              </select>
            </Field>))}
          </div>
          <LeftNote steps={leftSteps(chosen[b], people)}/>
          {readOnly || !people.length ? null : <GiveOpenSteps brand={b} chosen={chosen[b]} saved={saved[b]}/>}
        </section>))}
      </div>
    </Card>);
}

function LeftNote({ steps }) {
    if (!steps.length) return null;
    return <p className="small ig-people-note">{steps.map((s) => STEP_LABEL[s]).join(', ')}: this person has left the team and gets no new work. Choose somebody else.</p>;
}

function GiveOpenSteps({ brand, chosen, saved }) {
    const toast = useToast();
    const [asking, setAsking] = useState(null);
    const [busy, setBusy] = useState(false);
    const name = BRAND_NAME[brand];
    const unsaved = STAGE_ORDER.some((s) => chosen[s] !== saved[s]);
    if (!Object.keys(chosen).length && !unsaved) return null;
    const run = async (write) => {
        setBusy(true);
        try {
            const out = await api.post('/instagram/lists/open-steps', { brand, write });
            if (!write) { setAsking(out); return; }
            setAsking(null);
            toast.ok(`${name}: ${out.steps} open ${out.steps === 1 ? 'step' : 'steps'} given.`);
        } catch (e) {
            setAsking(null);
            toast.error(new Error(`Open steps (${name}): ${e.message}`));
        }
        finally { setBusy(false); }
    };
    return (<div className="row-wrap" style={{ gap: 8, marginTop: 10 }}>
      <Button size="sm" loading={busy && !asking} disabled={busy || unsaved} onClick={() => run(false)}>Give open steps to these people</Button>
      {unsaved ? <span className="muted small">Save lists first.</span> : null}
      {asking ? (<Dialog title={`${name}: give open steps`} onClose={() => setAsking(null)}
        footer={<><Button variant="ghost" onClick={() => setAsking(null)}>{asking.steps ? 'Cancel' : 'Close'}</Button>
          {asking.steps ? <Button variant="primary" loading={busy} disabled={busy} onClick={() => run(true)}>Give {asking.steps} {asking.steps === 1 ? 'step' : 'steps'}</Button> : null}</>}>
        <p>{openStepsQuestion(asking)}</p>
      </Dialog>) : null}
    </div>);
}

/** Listed under Updates, for those who can make posts, while the team list cannot be read and somebody is chosen. */
export function NoPeopleNote({ page }) {
    const canChange = useChangeable('instagram');
    if (!canChange || !withoutPeople(page)) return null;
    return <Notice tone="warn" title="New posts are made without people.">The team list could not be read just now. The people chosen on Lists stay; reload the page to try again.</Notice>;
}
