'use client';
/*
 * Instagram > Calendar > Feed (owner, 21 Dec 2026; docs/plans/instagram-look.md, 2.3), while INSTAGRAM_NEW_LOOK is on:
 * the month's feed posts as a profile grid, three across, newest first, each tile in its pillar's colour from Lists
 * (the team's own colour; none = neutral) with the format icon, the title and the day. It shows two Reels in a row, a
 * pillar missing for weeks, or a gap, before the posts go out. Stories are left out (they are not on the profile).
 * Beside the grid (under it on a phone), each pillar's count this month, 0 included, and how often two posts in a row
 * share a format. A tile opens its post. Nothing is read or saved here:
 * the tiles come from the calendar's own month answer.
 */
import { fmtDay } from '../lib/format';
import { labelOf } from '../lib/instagram';
import { backToBack, feedTiles, pillarColour, pillarCounts } from '../lib/instagramLook';
import { FormatIcon } from './instagramLook';
import { Empty } from './ui';

export function FeedView({ posts, month, lists, onOpen }) {
    const tiles = feedTiles(posts, month);
    if (!tiles.length) return <Empty icon="image" title="No feed posts this month">Stories are not on the profile, so they are left out here.</Empty>;
    const repeats = backToBack(tiles);
    return (<div className="ig-feed-wrap">
      <ol className="ig-feed" aria-label="This month's feed, newest first">
        {tiles.map((p) => <FeedTile key={p.id} post={p} lists={lists} onOpen={onOpen}/>)}
      </ol>
      <aside className="ig-feed-side small">
        <b>{tiles.length} feed post{tiles.length === 1 ? '' : 's'} this month</b>
        <ul className="ig-feed-key">{pillarCounts(tiles, lists).map((pillar) => (
          <li key={pillar.key} className={pillar.count ? '' : 'muted'}>
            <i className="ig-swatch" style={pillar.colour ? { '--ig-pillar': pillar.colour } : undefined} aria-hidden="true"/>
            <span>{pillar.label}</span><b>{pillar.count}</b>
          </li>))}
        </ul>
        <span className={repeats ? '' : 'muted'}>{repeats ? `The same format twice in a row: ${repeats} time${repeats === 1 ? '' : 's'}.` : 'No format twice in a row.'}</span>
      </aside>
    </div>);
}

function FeedTile({ post, lists, onOpen }) {
    const colour = pillarColour(lists, post.pillar);
    const pillar = post.pillar ? labelOf(lists, 'pillar', post.pillar) : 'No pillar';
    const says = `${post.title} · ${labelOf(lists, 'format', post.format)} · ${pillar} · ${fmtDay(post.publish_day)}${post.at_risk ? ' · late' : ''}`;
    return (<li>
      <button type="button" className="ig-tile" style={colour ? { '--ig-pillar': colour } : undefined} onClick={() => onOpen(post.id)} title={says} aria-label={says}>
        <span className="ig-tile-top"><FormatIcon format={post.format} lists={lists}/>{post.at_risk ? <b className="ig-late small">Late</b> : null}</span>
        <span className="ig-tile-title">{post.title}</span>
        <span className="ig-tile-day">{fmtDay(post.publish_day)}</span>
      </button>
    </li>);
}
