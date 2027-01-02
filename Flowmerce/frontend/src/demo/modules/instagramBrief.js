/**
 * Demo answers for a Reel's Edit brief (owner, 22 Dec 2026; docs/plans/instagram-edit-brief.md), in the shapes the
 * server sends (backend modules/instagram/brief.py). Made-up clips; no video, Google or Claude is involved. A brief asked
 * for is "being written" at the first look and ready at the next one.
 */
import { DemoError, clone, daysAgo } from '../util.js';

const FOLDER = /^https:\/\/www\.dropbox\.com\/scl\/fo\//;
const CLIPS = [['IMG_2001.mov', 41], ['IMG_2002.mov', 88], ['IMG_2003.mov', 23], ['IMG_2004.mov', 130], ['IMG_2005.mov', 64], ['IMG_2006.mov', 57]]
  .map(([name, mb], i) => ({ id: `id:demo${i}`, name, size: mb * 1024 ** 2, hash: `demo-hash-${i}` }));
const REAL = { 90: { 15: 16, 20: 18.7, 21: 21.3, 30: 29.3 }, 100: { 15: 14.4, 20: 19.2, 21: 21.6, 30: 28.8 }, 120: { 15: 16, 20: 20, 21: 22, 30: 30 } };
const OPTIONS = {
  lengths: [15, 20, 21, 30].flatMap((seconds) => [90, 100, 120].map((bpm) => ({ seconds, bpm, real_seconds: REAL[bpm][seconds] }))),
  start: { seconds: 21, bpm: 100 }, note_max: 500,   // the day plan's Reel (owner, 30 Dec 2026)
};
const MOMENT = (text, drop = false) => ({ text, beat: true, drop });
const ROWS = {
  idea: 'Quiet craft, one knock, silence, then colour.', seconds: 19.2, frames: 576, bpm: 100,
  settings: ['Before cutting, look up to 6 frames either side of every action in bold. The times come from an AI and can be a few frames off: move the cut so the action is exactly there.', '1 beat = 18 frames = 0.60 s; 1 bar = 4 beats; 8 bars.', '1080 x 1920 (9:16), 30 frames a second. Fill the frame, crop the centre.', 'Hard cuts only. No fades, spins, flashes, filters or speed changes.'],
  shots: [
    { n: 1, reel: '0-89', time: '0.00-3.00 s', clip: 'IMG_2001.mov', frames: '18-107', see: 'A carved block turns to the light.', moments: [MOMENT('The carved face is fully visible at reel frame 18 (clip frame 36)')] },
    { n: 2, reel: '90-215', time: '3.00-7.20 s', clip: 'IMG_2003.mov', frames: '10-135', see: 'The block is dipped, then set down.', moments: [MOMENT('The block touches the colour at reel frame 108 (clip frame 28)')] },
    { n: 3, reel: '216-287', time: '7.20-9.60 s', clip: 'IMG_2004.mov', frames: '0-71', see: 'The block lifts off the cloth. Zoom to 130%.', moments: [MOMENT('The print is uncovered at reel frame 216 (clip frame 0)', true)] },
    { n: 4, reel: '288-359', time: '9.60-12.00 s', clip: 'Plain card', frames: '-', see: 'Flat cream #F6EFE3, words only.', moments: [] },
    { n: 5, reel: '360-575', time: '12.00-19.20 s', clip: 'IMG_2006.mov', frames: '149-364', see: 'The finished cloth on a table by a window.', moments: [] },
  ],
  words: [{ reel: '0-89', lines: ['A day', 'in the workshop'], place: 'Lower third' }, { reel: '288-359', lines: ['Every print', 'starts with a block.'], place: 'Centre of the card' }],
  style: ['Georgia Bold, size 70 (78 on a card), dark brown #423021 on a cream box #F6EFE3, centred.', 'Do not add or change any words. They come from the post.'],
  music: {
    look_for: 'Warm plucked strings and hand drums. Best at 100 beats a minute.', search_words: ['acoustic percussion', 'warm folk strings'],
    drops: ["Main drop: frame 216 (7.20 s). Put the track's own drop exactly here.", 'Silence: frames 198 to 215. Cut the music out completely, even if the track plays on.', 'Second drop: frame 360 (12.00 s).'],
    notes: ["Instagram's own royalty-free Sound Collection, or a track the company has a licence for. A person chooses it: Flowmerce has not heard any music."],
    bars: ['Strings alone', 'A soft drum joins', 'Builds, then stops', 'The drop: everything together', 'Thins out behind the card', 'Second drop', 'Steady', 'Ends on the last beat']
      .map((music, i) => ({ bar: i + 1, reel: `${i * 72}-${i * 72 + 71}`, music })),
  },
  leave_out: ['IMG_2002.mov, 1.0 to 2.5 s: face'], spare: ['IMG_2005.mov from clip frame 30: Folded cloths in a stack'],
  to_check: ['Whether the third clip shows the same cloth as the first two.'],
  checks: ['The action on the main drop happens exactly when the music comes in. Watch it three times with sound.', 'No face, phone screen or readable paper can be seen, and nobody who may be a child.', 'The music is cleared for a business account.'],
};

/** Nothing of its own: the posts (demo/modules/instagram.js) call seedBriefs while they are made. */
export function seed() {}

/** Words and a folder for the demo's reels, and one brief already written. */
export function seedBriefs(posts) {
  const [, , table, , workshop] = posts;
  for (const p of [table, workshop]) {
    p.hook = p.title;
    p.assets = [{ label: 'Raw clips (demo)', url: 'https://www.dropbox.com/scl/fo/demo/clips' }];
  }
  workshop.briefs = [ready({ id: 'e1111111-1111-4111-8111-111111111111', version: 1, asked_by: 'Asha (demo)', asked_at: daysAgo(1), change: '' })];
}

/** What a post's own answer says about its brief; nothing for a post that is not a Reel. */
export function briefMark(p) {
  if (p.format !== 'reel') return {};
  const newest = p.briefs?.[0];
  return { edit_brief: newest ? { version: newest.version, state: newest.state } : {} };
}

function ready(v) { return { ...v, state: 'ready', step: '', error: null, finished_at: v.finished_at ?? new Date().toISOString() }; }
const textOf = (p, v) => `# Edit brief: ${p.title}\n\nVersion ${v.version} (demo)\n\n${ROWS.shots.map((s) => `${s.n}. ${s.clip} ${s.frames}: ${s.see}`).join('\n')}\n`;
const forHiggsfield = (p) => `Edit the attached clips into one Instagram Reel: "${p.title}" (demo).\n\nRules\n- Use only the attached clips and the attached music.\n`;
const inFull = (p, v) => ({ ...clone(v), rows: clone(ROWS), text: textOf(p, v), higgsfield: forHiggsfield(p), usd: 0.42, rewrites_left: 4 - v.version });

function findPost(db, id) {
  const p = db.instagram?.posts.find((x) => x.id === id);
  if (!p) throw new DemoError(404, 'No such post; reload the page.', 'not_found');
  p.briefs ??= [];
  return p;
}
function findBrief(db, id) {
  for (const p of db.instagram?.posts ?? []) {
    const v = p.briefs?.find((x) => x.id === id);
    if (v) return [p, v];
  }
  throw new DemoError(404, 'No such finished brief; reload the page.', 'not_found');
}
function folders(p) {
  return p.assets.flatMap((x, n) => (FOLDER.test(x.url) ? [{ n, label: x.label }] : []));
}
function missing(p) {
  const out = [];
  if (!folders(p).length) out.push('a Dropbox folder with the raw clips, under Footage and edit links');
  if (![p.hook, p.voiceover, p.on_screen_text].some((x) => x?.trim())) out.push('the hook, voiceover or on-screen words');
  return out;
}
function moveOn(p) {
  const [v] = p.briefs;
  if (v?.state === 'queued') Object.assign(v, { state: 'running', step: 'watching the clips' });
  else if (v?.state === 'running') p.briefs[0] = ready(v);
}
function add(p, body, change) {
  if (!p.briefs.some((v) => v.id === body.id)) {
    p.briefs.unshift({ id: body.id, version: p.briefs.length + 1, state: 'queued', step: '', asked_by: 'demo@flowmerce.invalid', asked_at: new Date().toISOString(), finished_at: null, change, error: null });
  }
  return { id: body.id };
}

export const routes = [
  ['GET', '/instagram/posts/:id/edit-brief', ({ params, db }) => {
    const p = findPost(db, params.id);
    moveOn(p);
    const done = p.briefs.find((v) => v.state === 'ready');
    return { missing: missing(p), folders: folders(p), versions: clone(p.briefs), brief: done ? inFull(p, done) : null, outdated: false, options: OPTIONS,
      limits: { clips: [3, 40], minutes: 10, gigabytes: 3 }, usd: { most: 1.63, rewrite_most: 0.8 } };
  }],
  ['GET', '/instagram/posts/:id/edit-brief/clips', () => ({ clips: clone(CLIPS) })],
  ['POST', '/instagram/posts/:id/edit-brief', ({ params, body, db }) => {
    if (body.confirmed !== true) throw new DemoError(400, 'Confirm that everyone in these clips is an adult who agreed to be filmed.', 'bad_request');
    return add(findPost(db, params.id), body, '');
  }],
  ['GET', '/instagram/edit-briefs/:id', ({ params, db }) => inFull(...findBrief(db, params.id))],
  ['POST', '/instagram/edit-briefs/:id/change', ({ params, body, db }) => add(findBrief(db, params.id)[0], body, body.change || `Make it about ${body.seconds} seconds.`)],
  ['POST', '/instagram/edit-briefs/:id/again', ({ params }) => ({ id: params.id })],
];
