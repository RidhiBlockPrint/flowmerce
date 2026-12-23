'use client';
/* Creative Strategist > what happens in an ad's video (step 4, part A, owner 22 Dec 2026; CREATIVE_VIDEO_DETAILS): choose
 * its finished file in Dropbox, let Google watch it once (paid, only when a person presses Read), check the notes. Opened
 * from a Winners card; the shot list also stands on a brief. Reads nothing until the box is open, and asks again every few
 * seconds only while Google is watching. Errors: a refused step shows the server's reason and changes nothing. */
import { useEffect, useState } from 'react';
import { api, qs, useApi } from '../lib/api';
import { useApp } from '../lib/app';
import { clock, LOOK_AGAIN_SECONDS, readCost, span, videoChangeable } from '../lib/creativeVideoDetails';
import { Icon } from './Icon';
import { Button, Empty, ErrorState, Field, LoadingBlock, Pill } from './ui';
import { Dialog, useToast } from './overlays';
import { withBase } from '../lib/base';

/** What happens in the video, shot by shot. */
export function ShotList({ details }) {
    const facts = [['Opening', details.opening], ['Voice', details.voice], ['Music', details.music], ['Ending', details.ending]].filter(([, v]) => v);
    return (<div className="col" style={{ gap: 14 }}>
      <dl className="cb-facts">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      <ol className="cv-shots">{details.shots.map((s) => (<li key={`${s.from}-${s.to}-${s.seen}`}>
          <b>{span(s.from, s.to)}</b>
          <div><span>{s.seen}</span>
            {s.text ? <span className="small"><b>On screen:</b> &ldquo;{s.text}&rdquo;</span> : null}
            {s.said ? <span className="small"><b>Said:</b> &ldquo;{s.said}&rdquo;</span> : null}</div></li>))}</ol>
    </div>);
}

export function CheckedPill({ by, checked = Boolean(by) }) {
    return <Pill tone={checked ? 'ok' : 'warn'} title={by ? `By ${by}` : undefined}>{checked ? 'Checked by a person' : 'Google’s notes, not checked'}</Pill>;
}

function FilePicture({ path, name }) {
    const [gone, setGone] = useState(false);
    // eslint-disable-next-line @next/next/no-img-element
    return gone ? <span className="cv-nopic"><Icon name="video"/></span> : <img src={withBase(`/api/creative/video/thumb${qs({ path })}`)} alt={`First picture of ${name}`} loading="lazy" onError={() => setGone(true)}/>;
}

/** The Dropbox videos that may be this ad's; the one chosen is kept for the ad and its copies. */
function ChooseFile({ brand, adId, suggested, locked, onChoose }) {
    const [typed, setTyped] = useState('');
    const [words, setWords] = useState('');
    const q = useApi(suggested && !words ? null : `/creative/video/files${qs({ brand, ad: adId, q: words })}`, { remember: false });
    const files = words || !suggested ? q.data?.files : suggested;
    return (<div className="col" style={{ gap: 12 }}>
      <form onSubmit={(e) => { e.preventDefault(); setWords(typed.trim()); }} className="cv-search">
        <Field label="Search Dropbox by file name"><input className="input" value={typed} maxLength={200} onChange={(e) => setTyped(e.target.value)}/></Field>
        <Button type="submit" icon="search" disabled={typed.trim().length === 1}>Search</Button>
      </form>
      {q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : !files || (q.loading && words) ? <LoadingBlock rows={3}/> : files.length ? (<ul className="cv-files">{files.map((f) => (<li key={f.path}>
          <FilePicture path={f.path} name={f.name}/>
          <span><b>{f.name}</b><span className="small muted">{f.folder}</span></span>
          <Button size="sm" disabled={locked} onClick={() => onChoose(f.path)}>This is it</Button></li>))}</ul>)
          : <Empty icon="video" title="No video found">{words ? 'Try another part of the file name.' : 'No Dropbox video has this ad’s code in its name. Search for it above.'}</Empty>}
    </div>);
}

export function VideoNotes({ brand, ad, onClose, onChanged }) {
    const { me } = useApp();
    const q = useApi(`/creative/video${qs({ brand, ad: ad.adId })}`, { remember: false });
    const toast = useToast();
    const [busy, setBusy] = useState(null);
    const [choosing, setChoosing] = useState(false);
    const v = q.data;
    const { reload } = q;
    const watching = v?.state === 'reading';
    useEffect(() => {
        if (!watching) return undefined;
        const timer = setInterval(reload, LOOK_AGAIN_SECONDS * 1000);
        return () => clearInterval(timer);
    }, [watching, reload]);
    const send = async (step) => {
        setBusy(Object.keys(step)[0]);
        try {
            q.setData(await api.post(`/creative/video${qs({ brand })}`, { ad: ad.adId, seen: v.seen, ...step }));
            setChoosing(false);
            onChanged();
        }
        catch (e) {
            toast.error(e);
        }
        finally {
            setBusy(null);
        }
    };
    const mayChange = videoChangeable(me.access?.levels);
    const locked = !mayChange || Boolean(busy) || watching;
    const close = () => { onChanged(); onClose(); };   // the card shows what was learnt meanwhile
    if (!v) return <Dialog title="What happens in the video" sub={ad.name} onClose={onClose} wide>{q.error ? <ErrorState error={q.error} onRetry={q.reload}/> : <LoadingBlock rows={5}/>}</Dialog>;
    const cost = readCost(v.budget);
    const picking = choosing || !v.file;
    const readable = v.budget.connected && cost.fits;
    return (<Dialog title="What happens in the video" sub={ad.name} onClose={close} wide>
      <div className="col" style={{ gap: 16 }}>
        {v.file ? (<div className="cv-file"><FilePicture key={v.file.path} path={v.file.path} name={v.file.name}/>
            <span><b>{v.file.name}</b><span className="small muted">{v.file.seconds ? `${clock(v.file.seconds)} long` : 'Length not known yet'}</span></span>
            <Button size="sm" variant="ghost" disabled={locked} onClick={() => setChoosing(!choosing)}>{choosing ? 'Keep this file' : 'Choose another file'}</Button></div>) : null}
        {picking && !mayChange ? <Empty icon="video" title="No video chosen yet">Somebody with full Creative access chooses the file.</Empty> : null}
        {picking && mayChange ? <ChooseFile brand={brand} adId={ad.adId} suggested={v.files} locked={locked} onChoose={(file) => send({ file })}/> : null}
        {!picking && watching ? <p className="callout info" role="status">Google is watching the video. This takes a minute or two; you can close this box.</p> : null}
        {!picking && !watching ? (<>
            {v.state === 'failed' ? <p className="callout warn" role="status">{v.error}</p> : null}
            {v.details ? <><div className="row-wrap" style={{ gap: 8 }}><CheckedPill by={v.checkedBy}/>
                {v.checkedBy || v.state !== 'ready' ? null : <Button size="sm" variant="primary" icon="check" loading={busy === 'check'} disabled={locked} onClick={() => send({ check: true })}>I compared it with the video: correct</Button>}</div>
              <ShotList details={v.details}/></> : null}
            <div className="row-wrap" style={{ gap: 10 }}>
              <Button size="sm" variant={v.details ? 'ghost' : 'primary'} icon="eye" loading={busy === 'read'} disabled={locked || !readable} onClick={() => send({ read: true })}>{v.details || v.state === 'failed' ? 'Read again' : 'Read this video'}</Button>
              <span className="small muted">{v.budget.connected ? `Google watches it. ${cost.line}` : 'Google Gemini is not connected on this server.'}</span></div>
          </>) : null}
      </div>
    </Dialog>);
}
