'use client';
/* CRO > Customer interest (owner, 14 Dec 2026: "pata lage customer ka interest kisme hai"; docs/plans/cro-customer-interest.md):
 * what shoppers look at, want, buy and search for, the last four whole weeks against the four before. First what to do
 * (four cards: push these, few see them but they sell, looked at but not bought, searched for but we don't sell), then
 * the figures by category, tablecloth shape, edge, colour and print. One request when the page opens:
 * /api/cro/interest (modules/cro/interest.py), read once a week and stored, so no outside call. The words come from
 * lib/croInterest.js. Large, plain type (owner: 15 px or more). On a phone the cards stack and the table scrolls
 * sideways inside its card. */
import { useState } from 'react';
import { qs, useApi } from '../lib/api';
import { fmtInt } from '../lib/format';
import { INTEREST_CARDS, INTEREST_TAGS, cardItems, evidence, gapEvidence, per1000Text, periodsText, printNote, salesText, shareWas, waitingText } from '../lib/croInterest';
import { CroEmpty, CroGate } from './cro';
import { Notice } from './notices';
import { InfoMark } from './croOverview';
import { Card } from './ui';

const NOTE_TITLE = { switch: 'Customer interest read.', weeks: 'Still reading weeks.', ga4: 'GA4 not read.', gsc: 'Search Console not read.' };
const BIG = { h2: { fontSize: 21, fontWeight: 650, margin: 0 }, lead: { fontSize: 16, lineHeight: 1.5, margin: '6px 0 0', color: 'var(--ink-2)' },
    body: { fontSize: 15, lineHeight: 1.55 }, note: { fontSize: 15, lineHeight: 1.5, color: 'var(--muted)' } };
const LIST = { listStyle: 'none', margin: '14px 0 0', padding: 0, display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(max(min(100%, 300px), calc(33.3% - 7px)), 1fr))', gap: 10 }; // at most 3 a row: 6 lines make two full rows, 2 lines fill the row
const ITEM = { border: '1px solid var(--line)', borderRadius: 12, padding: '12px 14px' };
const TH = { fontSize: 15, textAlign: 'right', padding: '8px 10px', whiteSpace: 'nowrap', color: 'var(--ink-2)' };
const TD = { fontSize: 15, textAlign: 'right', padding: '8px 10px', whiteSpace: 'nowrap' };
const CHOICE = { fontSize: 15, height: 36, padding: '0 14px', borderRadius: 999, borderWidth: 1, borderStyle: 'solid', borderColor: 'var(--line)', background: 'var(--surface)', color: 'var(--ink)', cursor: 'pointer' };
const CHOSEN = { background: 'var(--accent-soft)', borderColor: 'var(--accent)', fontWeight: 600 };

/** The shared Pill's look at a readable size (the shared one is 11.5 px). */
function Tag({ tone = 'neutral', children }) {
    return <span className={`pill ${tone}`} style={{ fontSize: 15, height: 26, padding: '0 11px' }}>{children}</span>;
}

/** CRO > Customer interest: one request, when opened. */
export function CustomerInterest({ brand }) {
    const q = useApi(`/cro/interest${qs({ brand })}`);
    return (<CroGate query={q}>
      {(d) => (<>
        {Object.entries(d.notes ?? {}).map(([k, msg]) => <Notice key={k} tone="info" title={NOTE_TITLE[k] ?? 'Not shown.'}>{msg}</Notice>)}
        <Overview d={d}/>
        {/* One card under the other, each as tall as its own lines (laid out side by side inside it), so no card is
            stretched to its neighbour's height and no space is left empty. */}
        {d.complete ? (<div style={{ display: 'grid', gap: 16 }}>
          {INTEREST_CARDS.map((c) => <InterestCard key={c.key} card={c} items={cardItems(d.cards, c.key)}/>)}
        </div>) : null}
        {d.weeks_stored ? <Figures d={d}/> : null}
      </>)}
    </CroGate>);
}

/** What the page compares and the store's own figures, or why there is nothing yet. */
function Overview({ d }) {
    const waiting = waitingText(d);
    if (!d.weeks_stored) return <CroEmpty icon="inbox" title="Nothing read yet">{waiting}</CroEmpty>;
    const t = d.totals || {};
    const tiles = [
        { key: 'views', label: 'Product views', value: fmtInt(t.views), meaning: `Before: ${fmtInt(t.views_before)}.` },
        { key: 'units', label: 'Pieces sold', value: fmtInt(t.units), meaning: `Before: ${fmtInt(t.units_before)}. Sales ${salesText(t.net_cents, d.currency)} before discounts.` },
        { key: 'rate', label: 'Sold per 1,000 views', value: per1000Text(t.per_1000), meaning: 'Whole store' },
    ];
    return (<Card>
      <h2 style={BIG.h2}>What our shoppers want <InfoMark text="Read every Thursday from GA4 (US visitors), our orders (every country) and Google search. On the cards, Views and Sold are the group's part of all views and of all pieces sold, with the four weeks before in brackets."/></h2>
      <p style={BIG.lead}>Last 4 weeks, {periodsText(d.recent, d.before)}</p>
      {waiting ? <p style={{ ...BIG.body, margin: '12px 0 0', padding: '10px 14px', background: 'var(--warn-soft)', borderRadius: 8 }}>{waiting}</p> : null}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 12, marginTop: 16 }}>
        {tiles.map((x) => (<div key={x.key} style={ITEM}>
          <div style={{ fontSize: 15, color: 'var(--ink-2)' }}>{x.label}</div>
          <div style={{ fontSize: 26, fontWeight: 650, margin: '4px 0' }}>{x.value}</div>
          <div style={BIG.note}>{x.meaning}</div>
        </div>))}
      </div>
    </Card>);
}

/** One of the four cards: what it means, its groups (or searches) with the proof, and what to do. */
function InterestCard({ card, items }) {
    return (<Card>
      <h2 style={BIG.h2}>{card.title}</h2>
      <p style={BIG.lead}>{card.lead}</p>
      {items.length ? (<ol style={LIST}>{items.map((x) => (card.key === 'gaps'
          ? (<li key={x.words} style={ITEM}>
            <b style={{ fontSize: 17 }}>&ldquo;{x.example}&rdquo;</b>
            <p style={{ ...BIG.body, margin: '4px 0 0', color: 'var(--ink-2)' }}>{gapEvidence(x)}</p>
          </li>)
          : (<li key={`${x.dimension}-${x.name}`} style={ITEM}>
            <div className="row" style={{ gap: 8, flexWrap: 'wrap', alignItems: 'baseline' }}>
              <b style={{ fontSize: 17 }}>{x.name}</b><span style={BIG.note}>{x.dimension}</span>
            </div>
            <p style={{ ...BIG.body, margin: '4px 0 0', color: 'var(--ink-2)' }}>{evidence(x)}</p>
          </li>)))}
      </ol>) : <p style={{ ...BIG.body, margin: '14px 0 0' }}>Nothing here this time.</p>}
      {items.length ? <p style={{ ...BIG.body, margin: '14px 0 0', padding: '10px 14px', background: 'var(--surface-2, var(--warn-soft))', borderRadius: 8 }}><b>What to do:</b> {card.todo}</p> : null}
    </Card>);
}

/** The figures behind the cards, one way of looking at the products at a time. */
function Figures({ d }) {
    const [key, setKey] = useState('category');
    const dim = d.dimensions.find((x) => x.key === key) || d.dimensions[0];
    if (!dim) return null;
    return (<Card>
      <h2 style={BIG.h2}>All the figures <InfoMark text="Each group's part of all views and of all pieces sold, now and in the four weeks before. A group gets a verdict only with 200 views or more in the four weeks. Groups come from the words in each product's name, so a product can count for two colours."/></h2>
      {/* Wraps onto a second line on a phone, so all five stay in sight (the shared switch scrolls sideways). */}
      <div role="group" aria-label="Group by" style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 14 }}>
        {d.dimensions.map((x) => (<button key={x.key} type="button" aria-pressed={x.key === dim.key} onClick={() => setKey(x.key)} style={{ ...CHOICE, ...(x.key === dim.key ? CHOSEN : null) }}>{x.label}</button>))}
      </div>
      {dim.key === 'print' && d.print_known !== null ? <p style={{ ...BIG.note, margin: '10px 0 0' }}>{printNote(d.print_known)}</p> : null}
      {dim.rows.length ? (<div style={{ overflowX: 'auto', marginTop: 12 }}>
        <table style={{ borderCollapse: 'collapse', width: '100%', minWidth: 760 }}>
          <thead><tr style={{ borderBottom: '1px solid var(--line)' }}>
            <th style={{ ...TH, textAlign: 'left' }}>{dim.label}</th>
            <th style={TH}>Views</th><th style={TH}>Part of views</th><th style={TH}>Pieces sold</th><th style={TH}>Part of sales</th>
            <th style={TH}>Per 1,000 views</th><th style={TH}>Sales before discounts</th>
          </tr></thead>
          <tbody>{dim.rows.map((r) => (<tr key={r.name} style={{ borderBottom: '1px solid var(--line)' }}>
            <td style={{ ...TD, textAlign: 'left' }}>
              <div className="row" style={{ gap: 8, alignItems: 'center' }}><span>{r.name}</span>{r.tag ? <Tag tone={INTEREST_TAGS[r.tag].tone}>{INTEREST_TAGS[r.tag].label}</Tag> : null}</div>
            </td>
            <td style={TD}>{fmtInt(r.views)}</td>
            <td style={TD}>{shareWas(r.share, r.share_before)}</td>
            <td style={TD}>{fmtInt(r.units)}</td>
            <td style={TD}>{shareWas(r.unit_share, r.unit_share_before)}</td>
            <td style={TD}>{per1000Text(r.per_1000)}</td>
            <td style={TD}>{salesText(r.net_cents, d.currency)}</td>
          </tr>))}</tbody>
        </table>
      </div>) : <p style={{ ...BIG.body, margin: '14px 0 0' }}>No product falls in this view yet.</p>}
    </Card>);
}
