'use client';
/**
 * Pick a picture from Dropbox (owner request 2026-12-01). Browse folders or search by name, see previews, choose one and
 * "Use this picture": the server copies it into the brand's Shopify Files (POST /api/dropbox/use) and `onPick(url, alt)`
 * gets the Shopify URL, so the blog never depends on a private Dropbox link. Videos are shown but cannot be used yet.
 * GET /api/dropbox/browse, /api/dropbox/search, /api/dropbox/thumb.
 */
import { useEffect, useState } from 'react';
import { api, qs } from '../lib/api';
import { withBase } from '../lib/base';
import { Dialog } from './overlays';
import { Button } from './ui';
import { Icon } from './Icon';

const thumbUrl = (path, size) => withBase(`/api/dropbox/thumb${qs({ path, size })}`);
const altFromName = (name) => name.replace(/\.[a-z0-9]+$/i, '').replace(/[-_]+/g, ' ').replace(/\s+/g, ' ').trim();
const mb = (n) => (n ? `${(n / 1024 / 1024).toFixed(1)} MB` : '');

export function DropboxPicker({ brand, onPick, onClose, title = 'Choose a picture from Dropbox' }) {
    const [path, setPath] = useState('');
    const [query, setQuery] = useState('');
    const [searched, setSearched] = useState('');
    const [data, setData] = useState(null);
    const [error, setError] = useState(null);
    const [loading, setLoading] = useState(true);
    const [chosen, setChosen] = useState(null);
    const [alt, setAlt] = useState('');
    const [busy, setBusy] = useState(false);
    useEffect(() => {
        const ctl = new AbortController();
        setLoading(true);
        setError(null);
        const url = searched ? `/dropbox/search${qs({ q: searched, path })}` : `/dropbox/browse${qs({ path })}`;
        api.get(url, ctl.signal).then((d) => { setData(d); setLoading(false); }).catch((e) => {
            if (e.name !== 'AbortError') { setError(e.message); setLoading(false); }
        });
        return () => ctl.abort();
    }, [path, searched]);
    const open = (p) => { setSearched(''); setQuery(''); setChosen(null); setPath(p); };
    const choose = (e) => { setChosen(e); setAlt(altFromName(e.name)); };
    const use = async () => {
        setBusy(true);
        setError(null);
        try {
            const r = await api.post('/dropbox/use', { brand, path: chosen.path, alt });
            onPick(r.url, alt || r.alt, r);
            onClose();
        }
        catch (e) {
            setError(e.message);
        }
        finally {
            setBusy(false);
        }
    };
    const root = data?.root ?? '';
    const crumbs = (() => {
        const rel = (data?.path ?? path).slice(root.length).split('/').filter(Boolean);
        return [{ name: root ? root.split('/').pop() : 'Dropbox', path: root }, ...rel.map((n, i) => ({ name: n, path: root + '/' + rel.slice(0, i + 1).join('/') }))];
    })();
    const entries = data?.entries ?? [];
    return (<Dialog wide title={title} onClose={onClose}
      sub="Pictures are copied into the store's Shopify Files when you use them, so the blog never depends on Dropbox."
      footer={<>
        {chosen ? <input className="input dbx-alt" value={alt} onChange={(e) => setAlt(e.target.value)} placeholder="Alt text: what the picture shows" aria-label="Alt text"/> : null}
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" icon="check" loading={busy} disabled={!chosen || chosen.type !== 'image' || busy} onClick={use}>Use this picture</Button>
      </>}>
      <div className="dbx">
        <form className="dbx-bar" onSubmit={(e) => { e.preventDefault(); setChosen(null); setSearched(query.trim()); }}>
          <nav className="dbx-crumbs" aria-label="Folder">
            {crumbs.map((c, i) => (<span key={c.path + i}>
                {i ? <Icon name="chevronRight" size="sm"/> : null}
                <button type="button" className="linkish" onClick={() => open(c.path)} disabled={!searched && i === crumbs.length - 1}>{c.name}</button>
              </span>))}
          </nav>
          <div className="dbx-search">
            <input className="input" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search this folder by name" aria-label="Search Dropbox"/>
            <Button type="submit" icon="search" disabled={query.trim().length < 2}>Search</Button>
            {searched ? <Button variant="ghost" icon="x" onClick={() => { setSearched(''); setQuery(''); }}>Clear</Button> : null}
          </div>
        </form>
        {searched && data?.entries ? <div className="muted small">{entries.length} result{entries.length === 1 ? '' : 's'} for &ldquo;{searched}&rdquo;{entries.length >= 100 ? ' (first 100: search for something more specific)' : ''}</div> : null}
        {error ? <div className="callout warn small" role="alert"><Icon name="alert"/><div>{error}</div></div> : null}
        {loading ? <div className="dbx-grid">{Array.from({ length: 8 }, (_, i) => <div key={i} className="dbx-tile skeleton"/>)}</div> : (<div className="dbx-grid">
            {!entries.length && !error ? <div className="muted small">{searched ? 'Nothing matches.' : 'No folders or pictures here.'}</div> : null}
            {entries.map((e) => e.type === 'folder' ? (<button key={e.path} type="button" className="dbx-tile dbx-folder" onClick={() => open(e.path)} title={e.path}>
                  <Icon name="folder"/><span className="dbx-name">{e.name}</span>
                </button>) : (<button key={e.path} type="button" className={`dbx-tile${chosen?.path === e.path ? ' on' : ''}${e.type === 'video' ? ' dbx-video' : ''}`}
                  onClick={() => choose(e)} title={searched ? e.path : e.name} aria-pressed={chosen?.path === e.path}>
                  <img src={thumbUrl(e.path, 'w256h256')} alt="" loading="lazy" onError={(ev) => { ev.currentTarget.style.visibility = 'hidden'; }}/>
                  {e.type === 'video' ? <span className="dbx-badge"><Icon name="video" size="sm"/>Video</span> : null}
                  <span className="dbx-name">{e.name}</span>
                </button>))}
          </div>)}
        {data?.cut ? <div className="muted xs">This folder has more than 2,000 items; only the first 2,000 are shown. Use search to find the rest.</div> : null}
        {chosen ? (<div className="dbx-chosen">
            <img src={thumbUrl(chosen.path, 'w480h320')} alt=""/>
            <div className="col gap-4" style={{ minWidth: 0 }}>
              <span className="strong small">{chosen.name}</span>
              <span className="muted xs mono" style={{ overflowWrap: 'anywhere' }}>{chosen.path}</span>
              <span className="muted xs">{mb(chosen.size)}</span>
              {chosen.type === 'video' ? <span className="small" style={{ color: 'var(--warn)' }}>Videos cannot go into a blog yet. Choose a picture.</span>
                : <span className="muted xs">Pictures over 15 MB or in phone formats (HEIC) are copied as a 2048-pixel JPEG.</span>}
            </div>
          </div>) : null}
      </div>
    </Dialog>);
}
