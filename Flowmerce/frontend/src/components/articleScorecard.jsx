'use client';
/**
 * One published article's scorecard (owner, managers' meeting 10 Dec 2026): what it earns (GA4 visits, Search Console
 * clicks and position, sales) and what it is made of (pictures, products, links out and in, words). Opened from the
 * Article scorecard list; it asks the server only when opened (GET /articles/{id}/scorecard, services/scorecard.py),
 * for the top bar's dates. Escape or the cross closes it.
 */
import { useApi, qs } from '../lib/api';
import { useApp } from '../lib/app';
import { useNavigate } from '../lib/nav';
import { fmtDate, fmtInt, fmtPos } from '../lib/format';
import { PICTURE_HELP, PICTURE_LABEL, inlineKinds, salesNote, salesText } from '../lib/scorecard';
import { Button, Card, ErrorState, LoadingBlock } from './ui';
import { Drawer } from './overlays';

export function ArticleScorecard({ id, title, onClose }) {
    const { range } = useApp();
    const q = useApi(`/articles/${id}/scorecard${qs({ from: range.from, to: range.to })}`);
    return (<Drawer title={<span className="sc-head"><span className="muted xs">Article scorecard</span><span className="sc-title" title={title}>{title}</span></span>} onClose={onClose}>
      <div className="sc-body col">
        {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !q.data ? <LoadingBlock rows={6}/> : <Scorecard d={q.data}/>}
      </div>
    </Drawer>);
}

function Scorecard({ d }) {
    const nav = useNavigate();
    const a = d.article;
    const m = a.madeOf;
    const note = salesNote(d.salesOn, d.ordersMeasured);
    return (<>
      <Card title="What it earns" sub={`${fmtDate(d.range.from)} – ${fmtDate(d.range.to)}`}>
        <div className="kpis">
          <div className="kpi"><div className="kpi-label">GA4 visits</div><div className="kpi-value">{fmtInt(a.sessions)}</div></div>
          <div className="kpi"><div className="kpi-label">Search clicks</div><div className="kpi-value">{fmtInt(a.clicks)}</div></div>
          <div className="kpi"><div className="kpi-label">Search position</div><div className="kpi-value">{fmtPos(a.position)}</div></div>
          <div className="kpi"><div className="kpi-label">Sales</div><div className="kpi-value">{salesText(a, d.salesOn)}</div></div>
        </div>
        {note ? <div className="muted xs mt-8">{note}</div> : null}
      </Card>
      <Card title="What it is made of">
        <dl className="sc-facts">
          <dt>Featured picture</dt>
          <dd className="sc-picture">
            {m.featuredUrl ? <img src={m.featuredUrl} alt="" loading="lazy"/> : null}
            <span title={m.featured === 'not_recorded' ? PICTURE_HELP : undefined}>{PICTURE_LABEL[m.featured]}</span>
          </dd>
          <dt>Pictures in the text</dt>
          <dd>{inlineKinds(m.inline).join(' · ') || 'None'}</dd>
          <dt>Products featured</dt>
          <dd>{m.products.length ? <ul className="sc-list">{m.products.map((p) => <li key={p.handle}>{p.url ? <a href={p.url} target="_blank" rel="noreferrer">{p.title}</a> : p.title}</li>)}</ul> : 'None'}</dd>
          <dt>Links out</dt>
          <dd>{fmtInt(m.linksTo.length)} to articles · {fmtInt(m.productLinks)} to products · {fmtInt(m.otherPages)} other store pages · {fmtInt(m.outsideLinks)} outside</dd>
          {m.linksTo.length ? <><dt className="sc-sub">Articles it links to</dt><dd><ArticleLinks items={m.linksTo} nav={nav}/></dd></> : null}
          <dt>Links in</dt>
          <dd>{m.linkedFrom.length ? <ArticleLinks items={m.linkedFrom} nav={nav}/> : 'No other article links here'}</dd>
          <dt>Words · headings</dt>
          <dd>{fmtInt(m.words)} words · {fmtInt(m.headings)} headings</dd>
          <dt>Published</dt>
          <dd>{a.published_at ? fmtDate(a.published_at) : '—'}</dd>
        </dl>
      </Card>
      <div className="row"><Button icon="edit" onClick={() => nav(`/articles/${a.id}`)}>Open article</Button></div>
    </>);
}

function ArticleLinks({ items, nav }) {
    return (<ul className="sc-list">{items.map((x) => <li key={x.path ?? x.id}>
        {x.id ? <button className="link-btn" onClick={() => nav(`/articles/${x.id}`)}>{x.title}</button> : <span title={x.path}>{x.title}</span>}
      </li>)}</ul>);
}
