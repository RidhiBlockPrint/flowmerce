'use client';
/* CRO > Customer interest (owner, 14 Dec 2026: "pata lage customer ka interest kisme hai"; docs/plans/cro-customer-interest.md):
 * what shoppers look at, want, buy and search for, the last four whole weeks against the four before. Since 1 Jan 2027
 * (owner: easy for anyone) one list at a time, in tabs: push these, few see them but they sell, looked at but not bought,
 * searched for but we don't sell, and all figures by category, tablecloth shape, edge, colour and print. A line is a bar
 * that opens to its figures. One request when the page opens: /api/cro/interest (modules/cro/interest.py), read once a
 * week and stored, so no outside call; the tabs ask for nothing. The words come from lib/croInterest.js. Large, plain
 * type (owner: 15 px or more). Nothing here saves, so nothing fails loudly: a failed read shows the shared error box. */
import { useState } from 'react';
import { qs, useApi } from '../lib/api';
import { fmtInt } from '../lib/format';
import { INTEREST_CARDS, INTEREST_TAGS, barWords, bars, beforeOf, cardItems, evidence, gapEvidence, interestTabs, per1000Text, periodsText, printNote, pushNote, salesText, shareWas, waitingText } from '../lib/croInterest';
import { CroEmpty, CroGate, Seg } from './cro';
import { Icon } from './Icon';
import { Notice } from './notices';
import { InfoMark } from './croOverview';
import { Card } from './ui';

const NOTE_TITLE = { switch: 'Customer interest read.', weeks: 'Still reading weeks.', ga4: 'GA4 not read.', gsc: 'Search Console not read.' };
const BIG = { h2: { fontSize: 21, fontWeight: 650, margin: 0 }, lead: { fontSize: 16, lineHeight: 1.5, margin: '6px 0 0', color: 'var(--ink-2)' },
    body: { fontSize: 15, lineHeight: 1.55 }, note: { fontSize: 15, lineHeight: 1.5, color: 'var(--muted)' } };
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
    const [view, setView] = useState('push');
    return (<CroGate query={q}>
      {(d) => {
          const tabs = interestTabs(d);
          const card = d.complete ? INTEREST_CARDS.find((x) => x.key === view) : null;
          return (<>
            {Object.entries(d.notes ?? {}).map(([k, msg]) => <Notice key={k} tone="info" title={NOTE_TITLE[k] ?? 'Not shown.'}>{msg}</Notice>)}
            <Overview d={d}/>
            {tabs.length > 1 ? <div className="plan-tabs"><Seg label="Show" options={tabs} value={view} onChange={setView}/></div> : null}
            {card ? <InterestCard key={card.key} card={card} items={cardItems(d.cards, card.key)} rate={d.totals?.per_1000}/> : d.weeks_stored ? <Figures d={d}/> : null}
          </>);
      }}
    </CroGate>);
}

/** What the page compares and the store's own figures, or why there is nothing yet. */
function Overview({ d }) {
    const waiting = waitingText(d);
    if (!d.weeks_stored) return <CroEmpty icon="inbox" title="Nothing read yet">{waiting}</CroEmpty>;
    const t = d.totals || {};
    const tiles = [
        { key: 'views', label: 'Product views', value: fmtInt(t.views), ...beforeOf(d, t.views, t.views_before) },
        { key: 'units', label: 'Pieces sold', value: fmtInt(t.units), ...beforeOf(d, t.units, t.units_before) },
        { key: 'rate', label: 'Sold per 1,000 views', value: per1000Text(t.per_1000), text: 'Whole store' },
    ];
    return (<Card>
      <h2 style={BIG.h2}>What our shoppers want <InfoMark text="Read every Thursday from GA4 (US visitors), our orders (every country) and Google search. In the lists, Views and Sold are the group's part of all views and of all pieces sold, with the four weeks before in brackets."/></h2>
      <p style={BIG.lead}>{periodsText(d.recent)}{d.complete ? ', next to the 4 weeks before' : ` (${d.recent?.weeks ?? 0} of 4 weeks read)`}</p>
      {waiting ? <p style={{ ...BIG.body, margin: '12px 0 0', padding: '10px 14px', background: 'var(--warn-soft)', borderRadius: 8 }}>{waiting}</p> : null}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 12, marginTop: 16 }}>
        {tiles.map((x) => (<div key={x.key} style={ITEM}>
          <div style={{ fontSize: 15, color: 'var(--ink-2)' }}>{x.label}</div>
          <div style={{ fontSize: 26, fontWeight: 650, margin: '4px 0' }}>{x.value}</div>
          <div style={BIG.note}>{x.change ? <b style={{ color: x.change.up === null ? 'var(--ink-2)' : x.change.up ? 'var(--ok)' : 'var(--crit)' }}>{x.change.text}</b> : null}{x.change ? ' · ' : ''}{x.text}</div>
        </div>))}
      </div>
    </Card>);
}

/** One list: what to do, then a line for each group (or search). A group's line is a bar that opens to its figures. */
function InterestCard({ card, items, rate }) {
    const words = barWords(card.key);
    const drawn = card.key === 'gaps' ? [] : bars(card.key, items, rate);
    return (<Card>
      <h2 style={BIG.h2}>{card.title} <InfoMark text={card.lead}/></h2>
      <p style={BIG.lead}>{items.length ? card.todo : 'Nothing here this time.'}</p>
      {drawn.length ? <div className="int-key" aria-hidden="true"><span><i/>{words.now}</span><span><b/>{words.mark}</span></div> : null}
      {card.key === 'gaps' ? items.map((x) => (<div key={x.words} className="int-gap"><b>&ldquo;{x.example}&rdquo;</b><span>{gapEvidence(x)}</span></div>))
          : items.map((x, i) => (<details key={`${x.dimension}-${x.name}`} className="plan-row int-row">
            <summary>
              <span className="plan-text"><b>{x.name}</b><span>{x.dimension}{card.key === 'push' ? pushNote(x) : ''}</span></span>
              <span className="int-bar" role="img" aria-label={`${words.now}: ${drawn[i].text}${drawn[i].markText ? `. ${words.mark}: ${drawn[i].markText}` : ''}`}>
                <i style={{ width: `${drawn[i].width}%` }}/>{drawn[i].mark === null ? null : <b style={{ left: `${drawn[i].mark}%` }}/>}</span>
              <span className="plan-end"><b>{drawn[i].text}</b></span>
              <Icon name="chevronDown" size="sm" className="plan-chev"/>
            </summary>
            <div className="plan-body"><p>{evidence(x)}</p></div>
          </details>))}
    </Card>);
}

/** The figures behind the cards, one way of looking at the products at a time. */
function Figures({ d }) {
    const [key, setKey] = useState('category');
    const dim = d.dimensions.find((x) => x.key === key) || d.dimensions[0];
    if (!dim) return null;
    return (<Card>
      <h2 style={BIG.h2}>All the figures <InfoMark text="Each group's part of all views and of all pieces sold, now and in the four weeks before. A group gets a verdict only with 200 views or more in the four weeks. Groups come from the words in each product's name, so a product can count for two colours."/></h2>
      <p style={BIG.lead}>Whole store: {salesText(d.totals?.net_cents, d.currency)} before discounts</p>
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
