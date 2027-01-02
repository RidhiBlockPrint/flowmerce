'use client';
/* Creative Strategist > Google (owner, 31 Dec 2026; CREATIVE_GOOGLE; docs/plans/creative-next-ads.md, part 5): the lines
 * of the Google ads: which are worth replacing, which sell best, and every line beside the others of its ad; pictures and
 * videos below, without advice. One request on open (/api/creative/google). The server does the judging
 * (creative/google_page.py). "Write new lines" asks Claude for one ad's weak lines (costs money, one POST, google_words.py)
 * and shows them under each line to copy. Nothing here changes anything at Google.
 * Errors: a page that cannot be read says so with Retry; what is still missing is said in the page's own words; a
 * picture Google no longer serves shows as "No picture"; lines that could not be written or copied say why, and nothing is lost. */
import { useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { fmtDay, fmtInt } from '../lib/format';
import { fmtMoney } from '../lib/shipping';
import { Icon } from './Icon';
import { useToast } from './overlays';
import { Button, Card, Empty, ErrorState, LoadingBlock, Paged, Pill } from './ui';

const ROWS = 15;   // a page (owner, 2 Dec 2026)
const CHANNEL = { pmax: 'Performance Max', search: 'Search', display: 'Display', shopping: 'Shopping' };
const VERDICT = { less: ['warn', 'Sells less'], hardly: ['warn', 'Hardly shown'], best: ['ok', 'Sells best'] };
const WORTH_REPLACING = ['less', 'hardly'];

/** Google splits a purchase over the ads that led to it, so parts of one are shown. */
export const purchases = (n) => (n === null ? '—' : String(Math.round(n * 10) / 10));
/** Why a line stands out, in one sentence. */
export function reason(line) {
    const others = `other ${line.kind.toLowerCase()}s`;
    if (line.verdict === 'hardly') return `${fmtInt(line.views)} views: Google shows the ${others} of this ad far more.`;
    return `${purchases(line.purchases)} purchases from ${fmtInt(line.clicks)} clicks. The ${others} bring about ${Math.round(line.expected)} from as many.`;
}
/** The lines of every ad with one of these verdicts, the most costly first. */
export const standingOut = (ads, verdicts) => ads.flatMap((ad) => ad.lines.filter((l) => verdicts.includes(l.verdict)).map((l) => ({ ...l, ad: ad.name, key: `${ad.id}-${l.kind}-${l.id}` })))
    .sort((a, b) => b.cost - a.cost);

/** The chosen ad's pictures and videos, and those of ads without words, which cannot be chosen: these name their ad. */
export const mediaOf = (d, ad) => d.media.map((m) => ({ ...m, elsewhere: !d.ads.some((a) => a.id === m.ad) })).filter((m) => m.elsewhere || m.ad === ad?.id);

/** The ads with weak lines that have no new line to copy yet. */
export const toWrite = (ads) => ads.map((a) => ({ id: a.id, name: a.name, lines: a.lines.filter((l) => l.needsWords).length })).filter((a) => a.lines);
/** What one press costs, and what is used of the week's limit it shares with the briefs and ad texts. */
export const costLine = (w) => `Claude writes them: about $0.10 an ad. This week $${w.weekUsd.toFixed(2)} of $${w.limitUsd.toFixed(2)} is used.`;

export function GoogleTab({ brand }) {
    const q = useApi(`/creative/google${qs({ brand })}`);
    const [chosen, setChosen] = useState(null);
    const [written, setWritten] = useState(null);   // the page as the last press answered it
    if (q.error) return <ErrorState error={q.error} onRetry={q.reload}/>;
    if (!q.data) return <LoadingBlock rows={6}/>;
    const d = written ?? q.data;
    if (d.demo) return <div className="card"><Empty icon="search" title="No Google ads in demo mode">Switch demo mode off to see the brand’s own.</Empty></div>;
    if (d.note) return <div className="card"><Empty icon="search" title="No Google lines to show">{d.note}</Empty></div>;
    const ad = d.ads.find((a) => a.id === chosen) ?? d.ads[0];
    const money = (v) => (v === null ? '—' : fmtMoney(v, d.currency));
    return (<>
      <p className="small muted mb-12">Google’s own figures, {fmtDay(d.from)} to {fmtDay(d.to)}, for the ads that were on at the last read. One view shows several lines at once, so compare lines with each other and never add them up.</p>
      {ad ? (<>
        <div className="cr-grid mb-16">
          <Standouts title="Worth replacing" lines={standingOut(d.ads, WORTH_REPLACING)} none="No line is clearly weaker than the others of its ad."
            sub="Write a new line in its place in Google Ads. Give a line added lately a few weeks first."
            foot={<WriteLines brand={brand} d={d} onWritten={setWritten}/>}/>
          <Standouts title="Sells best" lines={standingOut(d.ads, ['best'])} none="No line clearly sells more than the others of its ad."
            sub="Write new lines like these. Check that an offer named in one still runs."/>
        </div>
        <AdChoice ads={d.ads} chosen={ad.id} onChoose={setChosen}/>
        <Lines ad={ad} money={money}/>
      </>) : null}
      <Media media={mediaOf(d, ad)} resetKey={ad?.id} money={money}/>
    </>);
}

function Standouts({ title, sub, lines, none, foot = null }) {
    return (<Card title={title} sub={sub}>
      {lines.length ? (<Paged rows={lines} size={ROWS} resetKey={title}>
        {(page) => (<ul className="cr-list" style={{ margin: 0, gap: 12 }}>{page.map((l) => (<li key={l.key}>
          <span><b style={{ whiteSpace: 'normal' }}>{l.words}</b><br/><span className="muted">{l.kind} in {l.ad}. {reason(l)}</span>{l.choices?.length ? <Choices choices={l.choices}/> : null}</span></li>))}</ul>)}
      </Paged>) : <p className="small muted" style={{ margin: 0 }}>{none}</p>}
      {foot}
    </Card>);
}

/** Claude's new lines for one weak line. One with a problem says why and cannot be copied. */
function Choices({ choices }) {
    const toast = useToast();
    const copy = async (words) => {
        try { await navigator.clipboard.writeText(words); toast.ok('Line copied. Paste it in Google Ads in place of the old one.'); }
        catch { toast.error('Could not copy; select the text instead.'); }
    };
    return (<span style={{ display: 'grid', gap: 6, marginTop: 6 }}>{choices.map((c) => (<span key={c.words} className="row-wrap" style={{ gap: 8 }}>
      <span style={{ flex: '1 1 180px', whiteSpace: 'normal' }}>New: {c.words}{c.problems.length ? <><br/><span className="muted">Not to use: {c.problems.join(' ')}</span></> : null}</span>
      {c.problems.length ? null : <Button size="sm" icon="copy" aria-label={`Copy: ${c.words}`} onClick={() => copy(c.words)}>Copy</Button>}</span>))}</span>);
}

function WriteLines({ brand, d, onWritten }) {
    const toast = useToast();
    const [busy, setBusy] = useState(null);
    const ads = toWrite(d.ads);
    if (!ads.length) return null;
    if (!d.writing.ready) return <p className="small muted mt-8">Claude cannot write new lines yet: ANTHROPIC_API_KEY is not set on the server.</p>;
    const write = async (ad) => {
        setBusy(ad.id);
        try {
            onWritten(await api.post(`/creative/google/${encodeURIComponent(ad.id)}/words${qs({ brand })}`));
            toast.ok(`New lines for ${ad.name}: read each one before you copy it.`);
        }
        catch (e) { toast.error(e); }
        finally { setBusy(null); }
    };
    return (<div className="mt-8">
      <div className="row-wrap" style={{ gap: 8 }}>{ads.map((ad) => (<Button key={ad.id} size="sm" icon="sparkle" loading={busy === ad.id} disabled={!!busy} onClick={() => write(ad)}>
        Write new lines for {ad.name} ({ad.lines})</Button>))}</div>
      <p className="small muted" style={{ margin: '6px 0 0' }}>{costLine(d.writing)}</p>
    </div>);
}

function AdChoice({ ads, chosen, onChoose }) {
    return (<div className="seg sm mb-12" role="group" aria-label="Ad" style={{ flexWrap: 'wrap', maxWidth: '100%' }}>
      {ads.map((a) => <button key={a.id} type="button" aria-pressed={a.id === chosen} onClick={() => onChoose(a.id)}>{a.name}</button>)}
    </div>);
}

function Lines({ ad, money }) {
    const strength = ad.strength ? `, rated ${ad.strength.toLowerCase().replaceAll('_', ' ')} by Google` : '';
    const sub = `${CHANNEL[ad.channel] ?? ad.channel}${strength}. Campaign: ${ad.campaign}.${ad.salesKnown ? '' : ' Google does not say which line of this kind of ad sold.'}`;
    return (<Card title={`Every line of ${ad.name}`} sub={sub} flush className="mb-16">
      <Paged rows={ad.lines} size={ROWS} resetKey={ad.id}>
        {(page) => (<div className="table-wrap"><table className="t compact sticky-first">
          <thead><tr><th>Line</th><th>Kind</th><th className="num">Views</th><th className="num">Clicks</th><th className="num">Cost</th>
            {ad.salesKnown ? <><th className="num">Purchases</th><th className="num">Sales</th></> : null}</tr></thead>
          <tbody>{page.map((l) => (<tr key={`${l.kind}-${l.id}`}>
            <td style={{ minWidth: 190 }}><div style={{ overflowWrap: 'anywhere' }}>{l.words}</div><Marks line={l}/></td>
            <td style={{ whiteSpace: 'nowrap' }}>{l.kind}</td><td className="num">{fmtInt(l.views)}</td><td className="num">{fmtInt(l.clicks)}</td><td className="num">{money(l.cost)}</td>
            {ad.salesKnown ? <><td className="num">{purchases(l.purchases)}</td><td className="num">{money(l.sales)}</td></> : null}</tr>))}</tbody>
        </table></div>)}
      </Paged>
    </Card>);
}

function Marks({ line }) {
    const [tone, word] = VERDICT[line.verdict] ?? [];
    if (!word && !line.byGoogle) return null;
    return (<div className="row-wrap" style={{ gap: 6, marginTop: 4 }}>
      {word ? <Pill tone={tone}>{word}</Pill> : null}{line.byGoogle ? <Pill title="Google added this line to the ad by itself">Added by Google</Pill> : null}</div>);
}

function Media({ media, resetKey, money }) {
    if (!media.length) return null;
    return (<Card title="Pictures and videos" sub="The most shown first. Listed only: Google shows too few of most to judge them.">
      <Paged rows={media} size={ROWS} resetKey={resetKey}>
        {(page) => (<ul className="cf-clips">{page.map((m) => (<li key={m.id}>
          <Shown m={m}/>
          <span>{m.video ? 'Video' : `Picture, ${m.size}`}{m.elsewhere ? ` in ${m.adName}` : ''}{m.byGoogle ? <><br/><span className="muted">Added by Google</span></> : null}<br/>
            <span className="muted">{fmtInt(m.views)} views, {money(m.cost)}{m.purchases === null ? '' : `, ${purchases(m.purchases)} purchases`}</span></span>
          {m.url ? <a href={m.url} target="_blank" rel="noopener noreferrer">{m.video ? 'Watch on YouTube' : 'Open the picture'}</a> : <span/>}</li>))}</ul>)}
      </Paged>
    </Card>);
}

function Shown({ m }) {
    const [gone, setGone] = useState(false);
    if (m.video || !m.url || gone) return <span className="cv-nopic"><Icon name={m.video ? 'video' : 'image'}/>{m.video ? null : 'No picture'}</span>;
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={m.url} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setGone(true)}/>;
}
