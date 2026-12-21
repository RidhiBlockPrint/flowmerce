'use client';
/*
 * Instagram: how a post will look to a follower (owner, 21 Dec 2026; docs/plans/instagram-look.md, phase C). Shown
 * beside the fields on the full post while INSTAGRAM_NEW_LOOK is on, and under them on a phone.
 *
 *   PostPreview  a phone-shaped card drawn from the words on screen, typed or saved, so it changes as the team types.
 *                Feed pictures and carousels are 4:5, Reels 9:16, in the pillar's Lists colour, with the hook and
 *                on-screen text on the frame; under it the caption cut where a follower sees "… more", the hashtags
 *                and the pinned comment. A Story shows its frames instead, one numbered page at a time.
 *
 * Visual only: nothing is read or saved and no picture is fetched (Flowmerce keeps none). An empty field says what is
 * missing ("No hook yet") rather than leaving a blank frame. Colours come from the theme and the team's own pillar
 * colours, never from Instagram's.
 */
import { useState } from 'react';
import { STORY_FORMAT, storyFramesToSend } from '../lib/instagram';
import { BRAND_NAME } from '../lib/instagramCreators';
import { captionShown, frameShape, pillarColour, storyPageAt } from '../lib/instagramLook';
import { FormatIcon } from './instagramLook';
import { Button } from './ui';

/** `draft` is the full post's shared draft (instagramPost.jsx postDraft), so typed words show before they are saved. */
export function PostPreview({ page, draft }) {
    const brand = page.post.brand;
    const colour = pillarColour(page.lists, draft.pillar);
    const story = draft.format === STORY_FORMAT;
    return (<section className="ig-phone" aria-label="Preview: how followers will see this post" style={colour ? { '--ig-pillar': colour } : undefined}>
      <div className="ig-phone-head">
        <span className="ig-phone-avatar" aria-hidden="true"><span className={`brand-dot ${brand}`}/></span>
        <b className="ig-phone-name">{BRAND_NAME[brand] ?? brand}</b>
        <FormatIcon format={draft.format} lists={page.lists}/>
      </div>
      {story ? <StoryPages frames={storyFramesToSend(draft.story_frames)}/> : <FeedFrame draft={draft}/>}
      {story ? null : <UnderPost draft={draft}/>}
      <p className="ig-phone-note">Words only: the picture or video is not shown here.</p>
    </section>);
}

/** The picture's place, with the hook and the on-screen text on it. */
function FeedFrame({ draft }) {
    const hook = draft.hook.trim();
    const onScreen = draft.on_screen_text.trim();
    return (<div className={`ig-phone-frame ${frameShape(draft.format)}`}>
      {hook ? <p className="ig-phone-hook">{hook}</p> : <p className="ig-phone-empty">No hook yet</p>}
      {onScreen ? <p className="ig-phone-text">{onScreen}</p> : null}
    </div>);
}

/** Under the post: the caption as first seen (with "more" to read it all), the hashtags, the pinned comment. */
function UnderPost({ draft }) {
    const [open, setOpen] = useState(false);
    const caption = captionShown(draft.caption);
    const tags = draft.hashtags.trim();
    const pinned = draft.pinned_comment.trim();
    return (<div className="ig-phone-under">
      {caption.text ? (<p className="ig-phone-caption">
        {open || !caption.cut ? draft.caption.trim() : `${caption.text}…`}
        {caption.cut ? <> <button type="button" className="ig-phone-more" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'less' : 'more'}</button></> : null}
      </p>) : <p className="ig-phone-empty">No caption yet</p>}
      {tags ? <p className="ig-phone-tags">{tags}</p> : null}
      {pinned ? <p className="ig-phone-pinned"><b>Pinned comment</b> {pinned}</p> : null}
    </div>);
}

/** A Story's frames as numbered pages, the bars at the top showing how far through they are. */
function StoryPages({ frames }) {
    const [asked, setAsked] = useState(0);
    if (!frames.length) return <div className="ig-phone-frame tall"><p className="ig-phone-empty">No story frames yet</p></div>;
    const at = storyPageAt(asked, frames.length);
    const frame = frames[at];
    return (<div className="col" style={{ gap: 6 }}>
      <div className="ig-phone-frame tall">
        <span className="ig-story-bars" aria-hidden="true">{frames.map((_, n) => <i key={n} className={n <= at ? 'seen' : undefined}/>)}</span>
        {frame.text ? <p className="ig-phone-text">{frame.text}</p> : null}
        {frame.sticker ? <span className="ig-phone-sticker">{frame.sticker}</span> : null}
        {frame.asset ? <span className="ig-phone-asset">Picture: {frame.asset}</span> : null}
      </div>
      <div className="ig-story-nav">
        <Button size="sm" variant="ghost" iconOnly icon="chevronLeft" aria-label="Previous frame" disabled={at === 0} onClick={() => setAsked(at - 1)}/>
        <span className="small" aria-live="polite">Frame {at + 1} of {frames.length}</span>
        <Button size="sm" variant="ghost" iconOnly icon="chevronRight" aria-label="Next frame" disabled={at === frames.length - 1} onClick={() => setAsked(at + 1)}/>
      </div>
    </div>);
}
