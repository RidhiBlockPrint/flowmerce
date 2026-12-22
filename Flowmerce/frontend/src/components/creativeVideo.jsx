'use client';
/* Creative Strategist · Video hooks: the share of people each video ad keeps through each quarter, and which videos the
 * editors should make next. One request, and one more when an ad is opened; every figure and choice comes from the server (backend creative/watch.py),
 * worked out from Meta's numbers without Claude. What the new scenes show is the editors' decision. */
import { Fragment, useId, useMemo, useState } from 'react';
import { qs, useApi } from '../lib/api';
import { fmtDate, fmtDay, fmtInt } from '../lib/format';
import { fmtMoney } from '../lib/shipping';
import { Icon } from './Icon';
import { Button, Card, Empty, ErrorState, LoadingBlock, Pill, Skeleton } from './ui';
import { useToast } from './overlays';
import { Pager, tagLabel, Thumb, usePaged, VerdictPill } from './creativeTags';

const PARTS = [['p1', '0–25%', 'opening'], ['p2', '25–50%', 'second quarter'], ['p3', '50–75%', 'middle'], ['p4', '75–95%', 'ending']];
const LABEL = Object.fromEntries(PARTS.map(([k, l]) => [k, l]));
const WORD = Object.fromEntries(PARTS.map(([k, , w]) => [k, w]));
const pct = (v) => (v === null || v === undefined ? '—' : `${Math.round(v)}%`);
const roas = (v) => (v === null || v === undefined ? '—' : `${v}x`);
const list = (keys) => keys.map((k) => `${WORD[k]} (${LABEL[k]})`).join(', ').replace(/, ([^,]*)$/, ' and $1');
const short = (name) => (/^\s*CR\s*\d+/i.test(name) ? name.split('|').slice(0, 2).join('|').trim() : name);

/** A name that opens and closes the ad's details below it. */
function AdName({ v, open, toggle, className = '', children }) {
    return <button type="button" className={`cv-name ${className}`} aria-expanded={open} title={v.name} onClick={toggle}><Icon name={open ? 'chevronDown' : 'chevronRight'} size="sm"/> {children}</button>;
}

const STATUS = { ACTIVE: 'Running', PAUSED: 'Paused', ADSET_PAUSED: 'Off: its ad set is paused', CAMPAIGN_PAUSED: 'Off: its campaign is paused', WITH_ISSUES: 'Has a problem in Meta' };
const words = (s) => { const t = String(s || '').replace(/^OUTCOME_/, '').replace(/_/g, ' ').toLowerCase(); return t ? t[0].toUpperCase() + t.slice(1) : '—'; };
const status = (s) => STATUS[s] ?? words(s);
const web = (u) => (/^https?:\/\//i.test(u || '') ? u : null);

/** The ad, its campaign and its links: read from the server only when it is opened. */
function AdDetails({ brand, range, v }) {
    const q = useApi(`/creative/ad-details${qs({ brand, ad: v.adId, from: range.from, to: range.to })}`);
    const d = q.data;
    const m = (n) => fmtMoney(n, d.currency || 'USD');
    const sold = (f) => `${m(f.spend)} spent, ${m(f.value)} of sales (ROAS ${roas(f.roas)}), ${fmtInt(f.purchases)} ${f.purchases === 1 ? 'order' : 'orders'}`;
    const budget = () => {
        if (d.campaign?.dailyBudget) return `${m(d.campaign.dailyBudget)} a day, for the whole campaign`;
        return d.adSet?.dailyBudget ? `${m(d.adSet.dailyBudget)} a day, for this ad set` : 'No daily budget set';
    };
    return (<div className="cv-details">
      <div className="row-wrap" style={{ gap: 8 }}>
        {v.postUrl ? <a className="btn sm primary" href={v.postUrl} target="_blank" rel="noreferrer">Open the ad <Icon name="external" size="sm"/></a> : <span className="small muted">Meta gave no link for this ad.</span>}
        {web(d?.linkUrl) ? <a className="btn sm" href={web(d.linkUrl)} target="_blank" rel="noreferrer">Open the page it links to <Icon name="external" size="sm"/></a> : null}
      </div>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !d ? <Skeleton h={120}/> : (<dl className="kv">
        {d.campaign ? (<><dt>Campaign</dt><dd><b>{d.campaign.name}</b></dd>
          <dt>Campaign status</dt><dd>{status(d.campaign.status)} · goal: {words(d.campaign.objective)}</dd>
          <dt>Campaign result</dt><dd>{sold(d.campaign.figures)}, from {fmtInt(d.campaign.ads)} {d.campaign.ads === 1 ? 'ad' : 'ads'}</dd></>) : null}
        {d.adSet ? <><dt>Ad set</dt><dd>{d.adSet.name} · {status(d.adSet.status)}</dd></> : null}
        <dt>Budget</dt><dd>{budget()}</dd>
        <dt>This ad</dt><dd>{v.name} · {status(d.status)}{d.createdAt ? ` · made ${fmtDate(d.createdAt)}` : ''}</dd>
        <dt>Ad result</dt><dd>{sold(d.figures)}</dd>
        {d.headline ? <><dt>Headline</dt><dd>{d.headline}</dd></> : null}
        {d.primaryText ? <><dt>Ad text</dt><dd className="cv-copy">{d.primaryText}</dd></> : null}
        <dt>Dates</dt><dd>{fmtDay(d.from)} to {fmtDay(d.to)}</dd>
      </dl>)}
    </div>);
}

/** A small "i" that opens what a column means. The browser's own popover: the table cannot cut it off, and a click
 * elsewhere, Escape or scrolling closes it. */
function Info({ about, children }) {
    const id = useId();
    const place = (e) => {
        if (e.newState !== 'open') return;
        const box = e.currentTarget;
        const at = document.querySelector(`[popovertarget="${id}"]`).getBoundingClientRect();
        box.style.left = `${Math.max(12, Math.min(at.left - 130, document.documentElement.clientWidth - 292))}px`;
        box.style.top = `${at.bottom + 8}px`;
        window.addEventListener('scroll', () => box.hidePopover(), { once: true, capture: true });
    };
    return (<><button type="button" className="cv-info" popoverTarget={id} aria-label={`What ${about} means`}><Icon name="info" size="sm"/></button>
      <div id={id} popover="auto" className="cv-info-box" onBeforeToggle={place}><b>{about}</b>{children}</div></>);
}

/** What one part's column says, with this store's own usual share as the example. */
function PartInfo({ k, label, word, usual }) {
    const n = usual === null || usual === undefined ? null : Math.round(usual);
    const from = k === 'p1' ? 'start the video' : `are still there at ${label.split('–')[0]}%`;
    const to = label.split('–')[1];
    return (<Info about={`${label}: the ${word}`}>
      <p>Of the people who {from}, how many keep watching until {to}.</p>
      {n === null ? null : <p>Usual here is {n}%: of 100 such people, {n} stay and {100 - n} leave in this part.</p>}
      <p><span className="cv-part strong">Green</span> is clearly better than this store&rsquo;s other videos, <span className="cv-part weak">red</span> clearly worse.</p>
    </Info>);
}

function Part({ value }) {
    if (!value) return <span className="faint" title="Fewer than 100 people reached this part">—</span>;
    return <span className={`cv-part ${value.level}`} title={`${value.level.charAt(0).toUpperCase()}${value.level.slice(1)} for this store`}>{pct(value.share)}</span>;
}

/** One suggestion as the lines an editor works from; also what Copy puts on the clipboard. */
function steps(s, v, model) {
    const out = [];
    if (s.kind === 'fix') {
        out.push(`Make a new ${WORD[s.part]} (${LABEL[s.part]}): only ${pct(v.parts[s.part].share)} stay through it.`);
        if (model) out.push(`Look at ${short(model.name)}: it keeps ${pct(model.parts[s.part].share)} there and sells (ROAS ${roas(model.roas)}).`);
        if (s.then.length) out.push(`Then look at the ${list(s.then)}, also weak.`);
        out.push(s.keep.length ? `Keep the ${list(s.keep)}: strong already.` : 'Keep the product, offer and link.');
    }
    else {
        out.push('Use the same build with another product, colour or first line.');
        out.push(`Keep the ${list(s.keep)}: strong already.`);
    }
    if (v.event) out.push(`Its words name ${v.event}: change them if that is over.`);
    return out;
}

const title = (s, v) => (s.kind === 'fix' ? `New ${WORD[s.part]} for ${short(v.name)}` : `More like ${short(v.name)}`);

function Next({ n, s, v, model, m, save, details }) {
    const [open, setOpen] = useState(null);
    const toggle = (id) => () => setOpen(open === id ? null : id);
    const lines = steps(s, v, model);
    return (<li className="cv-next">
      <span className="cc-concept-n">{n}</span>
      <Thumb src={v.thumbnailUrl} alt=""/>
      <div className="cv-next-text">
        <AdName v={v} open={open === v.adId} toggle={toggle(v.adId)}><b>{title(s, v)}</b></AdName>
        <div className="small muted" title={v.name}>ROAS {roas(v.roas)} · {m(v.value)} of sales</div>
        <ul className="small">{lines.map((t) => <li key={t}>{t}{model && t.startsWith('Look at ') ? <> <AdName v={model} open={open === model.adId} toggle={toggle(model.adId)}><u>See this ad</u></AdName></> : null}</li>)}</ul>
        {open ? details(open === v.adId ? v : model) : null}
      </div>
      {save({ title: title(s, v), hook: '', angle: lines[0], message: lines.slice(1).join(' '), evidence: [`${v.name}: ROAS ${roas(v.roas)}; people who stay ${PARTS.filter(([k]) => v.parts[k]).map(([k, l]) => `${l} ${pct(v.parts[k].share)}`).join(', ')}`], origin: 'human' })}
    </li>);
}

const SHOW = [['', 'All', () => true], ['sell', 'Sells, has a weak part', (v) => v.gap && ['winner', 'average'].includes(v.verdict)],
    ...PARTS.map(([k, l]) => [k, `Strong ${l}`, (v) => v.parts[k]?.level === 'strong'])];

export function VideoTab({ brand, range, save }) {
    const q = useApi(`/creative/video-hooks${qs({ brand, from: range.from, to: range.to })}`);
    const toast = useToast();
    const [show, setShow] = useState('');
    const [search, setSearch] = useState('');
    const [open, setOpen] = useState(null);
    const all = q.data?.videos;
    const rows = useMemo(() => {
        const test = SHOW.find(([k]) => k === show)[2];
        const found = (all ?? []).filter((v) => test(v) && (!search || v.name.toLowerCase().includes(search.toLowerCase())));
        return WORD[show] ? found.sort((a, b) => b.parts[show].share - a.parts[show].share) : found;
    }, [all, show, search]);
    const pg = usePaged(rows);
    if (q.error) return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={8}/>;
    const d = q.data;
    if (!all.length) return <Empty icon="analytics" title="No video to judge yet">No video ad in this period has enough spend and views.</Empty>;
    const m = (v) => fmtMoney(v, d.currency || 'USD');
    const byId = Object.fromEntries(all.map((v) => [v.adId, v]));
    const details = (v) => <AdDetails key={v.adId} brand={brand} range={range} v={v}/>;
    const copy = async () => {
        const ad = (v) => [v.name, v.postUrl].filter(Boolean).join('\n');
        const text = d.next.map((s, i) => `${i + 1}. ${title(s, byId[s.adId])}\nAd: ${ad(byId[s.adId])}\n${s.learnFrom ? `Learn from: ${ad(byId[s.learnFrom])}\n` : ''}${steps(s, byId[s.adId], byId[s.learnFrom]).map((t) => `- ${t}`).join('\n')}`).join('\n\n');
        try {
            await navigator.clipboard.writeText(text);
            toast.ok('Copied for the editors.');
        }
        catch {
            toast.error('Could not copy; select the text instead.');
        }
    };
    return (<>
      <Card flush className="mb-16" title="Make these next" sub="Running videos that sell, where a better part reaches the most buyers. The biggest chance is first."
        actions={d.next.length ? <Button size="sm" icon="link" onClick={copy}>Copy for editors</Button> : null}>
        {d.next.length ? <ol className="cv-list">{d.next.map((s, i) => <Next key={s.adId} n={i + 1} s={s} v={byId[s.adId]} model={byId[s.learnFrom]} m={m} save={save} details={details}/>)}</ol>
            : <Empty icon="check" title="Nothing to suggest">No running video that sells has a clearly weak part in this period.</Empty>}
      </Card>
      {d.groups.length ? (<Card flush className="mb-16" title="What goes with a strong part" sub="The tags whose videos keep people best. At least 3 ads each, so a hint and not a proof.">
          <ul className="cv-groups">{PARTS.filter(([k]) => d.groups.some((g) => g.part === k)).map(([k, l]) => (<li key={k}><b>{l}</b>
              {d.groups.filter((g) => g.part === k).map((g) => <span key={g.tag}>{g.tag === 'hook_type' ? 'Hook' : 'Visual'}: {tagLabel(g.value)} <b>{pct(g.share)}</b> <span className="muted">({fmtInt(g.ads)} ads, usual {pct(d.usual[k])})</span></span>)}</li>))}</ul>
        </Card>) : null}
      <div className="toolbar">
        <div className="seg sm" role="group" aria-label="Which videos" style={{ flexWrap: 'wrap', maxWidth: '100%' }}>
          {SHOW.map(([k, l, test]) => <button key={k} type="button" aria-pressed={show === k} onClick={() => setShow(k)}>{l} · {fmtInt(all.filter(test).length)}</button>)}
        </div>
        <input className="input sm" style={{ width: 220 }} placeholder="Search name or CR number" aria-label="Search videos" value={search} onChange={(e) => setSearch(e.target.value)}/>
      </div>
      <div className="card flush"><div className="table-wrap"><table className="t compact cv-table">
        <thead><tr><th>Video ad</th><th className="r">Hook rate<Info about="Hook rate"><p>Of 100 times the ad was shown, how often somebody watched the first quarter of the video. It says whether the opening stops people. The Briefs use the same figure.</p></Info></th>
          {PARTS.map(([k, l, w]) => <th key={k} className="r">{l}<PartInfo k={k} label={l} word={w} usual={d.usual[k]}/></th>)}
          <th className="r">Spend<Info about="Spend"><p>What the ad cost on Meta in the chosen dates.</p></Info></th>
          <th className="r">ROAS<Info about="ROAS"><p>Sales for each 1 spent, as Meta counts them. 2x means 100 spent brought 200 of sales.</p></Info></th>
          <th>Verdict<Info about="Verdict"><p><b>Winner</b> reaches the winning ROAS on Ads &gt; Rules with at least 10 purchases. <b>Average</b> earns its money back but does not win yet. <b>Loser</b> does not earn its money back.</p><p><b>Amazon</b> or <b>Etsy</b>: the ad sells there and Meta misses those sales, so check them there.</p></Info></th></tr></thead>
        <tbody>
          <tr className="cv-usual"><td><b>Usual for this store</b><Info about="Usual for this store"><p>The middle of all this store&rsquo;s video ads in the chosen dates: half do better, half do worse. Compare each ad below with it.</p></Info></td><td/>{PARTS.map(([k]) => <td key={k} className="r"><b>{pct(d.usual[k])}</b></td>)}<td/><td/><td/></tr>
          {pg.items.map((v) => (<Fragment key={v.adId}><tr>
              <td className="title-cell"><AdName v={v} className="ttl" open={open === v.adId} toggle={() => setOpen(open === v.adId ? null : v.adId)}>{v.name}</AdName><span className="sub">{v.running ? 'Running' : 'Not running now'}{v.gap ? ` · loses most in ${LABEL[v.gap.part]}` : ''}</span></td>
              <td className="r">{pct(v.hookRate)}</td>
              {PARTS.map(([k]) => <td key={k} className="r"><Part value={v.parts[k]}/></td>)}
              <td className="r">{m(v.spend)}</td><td className="r"><b>{roas(v.roas)}</b></td>
              <td>{v.marketplace ? <Pill tone="warn" title={`Sells on ${v.marketplace}: Meta misses sales made there`}>{v.marketplace}</Pill> : <VerdictPill verdict={v.verdict}/>}</td>
            </tr>{open === v.adId ? <tr className="cv-open"><td colSpan={9}>{details(v)}</td></tr> : null}</Fragment>))}
        </tbody>
      </table></div>
      {!rows.length ? <Empty icon="search" title="No videos match">Change the filter or the search.</Empty> : null}
      <Pager pg={pg} noun="videos"/>
      </div>
      <p className="small muted mt-12">{fmtDay(d.from)} to {fmtDay(d.to)}. Each part shows how many of the people there at its start were still watching at its end.
        {' '}<span className="cv-part strong">Strong</span> and <span className="cv-part weak">weak</span> compare with this store&rsquo;s other videos. Meta does not tell Flowmerce how long a video is, and a short one keeps people more easily. Watching longer does not always mean more sales, so only ads that sell are suggested.</p>
    </>);
}
