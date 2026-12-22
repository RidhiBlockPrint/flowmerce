/**
 * Demo answers for a post's script and shot plan (owner, 22 Dec 2026; docs/plans/instagram-content-engine.md, part B),
 * in the shapes the server sends (backend instagram/script_service.py). Made-up words and products. The demo "writes"
 * for a few seconds and always answers the same Reel; the real checks, limits and rules (and their tests) are the
 * server's. Kept on the demo's Instagram collection, one entry a post.
 */
import { DemoError, clone, dayAgo } from '../util.js';

const WRITES_FOR_MS = 4000;
const REWRITES = 2;
const FIELDS = [['camera', 'Camera angle and distance', 600], ['movement', 'Camera movement', 300], ['action', 'What happens', 800], ['placement', 'How the product is placed', 400],
  ['light', 'Light', 400], ['words', 'On-screen words', 500], ['voice', 'Spoken words', 500], ['sound', 'Sound', 300]];
const BEFORE = [['sizes', 'Products and sizes', 300], ['props', 'Props', 300], ['place', 'Place', 200], ['time_of_day', 'Time of day', 100], ['people', 'Who is needed', 200]];
const asFields = (rows) => rows.map(([key, label, limit]) => ({ key, label, limit }));
const FORM = { row_name: 'Shot', timed: true, captioned: true, rows_at_most: 20, fields: asFields(FIELDS), before: asFields(BEFORE) };
const BOXES = ['hook', 'script', 'shot_list', 'voiceover', 'on_screen_text', 'props'];
const CLOTH = { id: 'demo-0', title: 'Marigold Vine Tablecloth (demo)' };

const SHOTS = [
  [3, 'A bare wooden table. One hand sets down a folded cloth.', 'Phone on a tripod at table height, 2 feet away', 'Still', 'One cloth. Three suppers.', 'One cloth, three January suppers.'],
  [4, 'Two hands shake the cloth open and let it settle.', 'Standing at the end of the table, 5 feet away, tilted down a little', 'Still', '', 'It starts flat and a bit creased. That is fine.'],
  [5, 'Bowls of soup, bread torn by hand, no plates matching.', 'Overhead, 4 feet above the table', 'Slow push in', 'Tuesday: soup', 'Tuesday, soup.'],
  [5, 'The same cloth, candles, a small cake.', 'Overhead, same spot', 'Still', 'Friday: a birthday', 'Friday, a birthday.'],
  [5, 'Crumbs and a ring from a glass. A hand smooths the edge.', 'Table height at the corner, 1 foot away', 'Slide along the edge', 'Sunday: lunch, still here', 'Sunday, lunch. Same cloth, still here.'],
];
function plan() {
  let at = 0;
  const rows = SHOTS.map(([seconds, action, camera, movement, words, voice]) => {
    const row = { from: at, to: at + seconds, action, camera, movement, words, voice, placement: 'Over the whole table, even drop on both sides', light: 'One window on the left, no lamps', sound: 'Room sound', products: [CLOTH] };
    at += seconds;
    return row;
  });
  return { format: 'reel', big_idea: 'One tablecloth carries a whole week of small suppers.', theme: 'Quiet winter light, warm wood, a home that is used.', caption: 'One cloth, three January suppers.\nThe link is in our bio.',
    before: { sizes: 'The tablecloth in the size that fits your table', props: 'Bowls, bread, two candles, a small cake', place: 'Dining room, one window', time_of_day: 'Late morning', people: 'One person films, one pair of hands' },
    length: at, openings: ['One cloth, three January suppers.', 'You do not need a second tablecloth.', 'Watch the crumbs, not the cloth.'], opening: 0, rows };
}
const stored = (changes) => ({ version: 1, state: 'ready', plan: null, error: null, ask: null, earlier: [], rewrites: 0, good_at: null, good_by: null, ready_at: 0, ...changes });

/** The demo's scripts, made on first use: one to read (with a shot to put right) and one to try again. */
function all(ig) {
  if (!ig.scripts) {
    const toRead = plan();
    toRead.rows[4].words = 'Free shipping this week';
    fill(ig.posts[2], toRead);
    ig.scripts = { [ig.posts[2].id]: stored({ plan: toRead }), [ig.posts[4].id]: stored({ state: 'failed', error: 'Claude is busy. Try again in a few minutes.' }) };
  }
  Object.entries(ig.scripts).filter(([, s]) => s.state === 'writing' && Date.now() >= s.ready_at).forEach(([id, s]) => finish(ig.posts.find((p) => p.id === id), s));
  return ig.scripts;
}
function finish(post, s) {
  if (s.plan) { s.earlier.unshift({ at: new Date().toISOString(), by: 'demo@flowmerce.invalid', plan: s.plan }); s.rewrites += 1; }
  Object.assign(s, { state: 'ready', plan: plan(), error: null, good_at: null, good_by: null, version: s.version + 1 });
  fill(post, s.plan);
}
function fill(post, p) {
  const lines = (key) => p.rows.map((r, i) => (r[key] ? `Shot ${i + 1} (${r.from}-${r.to} s): ${r[key]}` : '')).filter(Boolean).join('\n');
  Object.assign(post, { hook: p.openings[p.opening], script: lines('action'), shot_list: lines('camera'), voiceover: lines('voice'), on_screen_text: lines('words'), props: p.before.props, caption: post.caption || p.caption });
}

const problems = (s) => (s.plan?.rows ?? []).flatMap((r, row) => (/free shipping/i.test(`${r.words} ${r.voice}`)
  ? [{ key: 'claim:free_shipping', row, text: 'Free shipping ("free US shipping"): not confirmed.' }] : []));

/** What a post's answer carries as `script`. */
export function scriptPart(ig, post) {
  const s = all(ig)[post.id] ?? stored({ version: 0, state: 'none' });
  return clone({ available: true, version: s.version, state: s.state, error: s.error, ask: s.ask, plan: s.plan, counts: !!s.plan, boxes_are: s.plan ? 'same' : null, boxes: BOXES, problems: problems(s), notes: [],
    earlier: s.earlier, rewrites_left: REWRITES - s.rewrites, next_is_rewrite: !!s.plan || s.earlier.length > 0, typed: s.plan ? [] : BOXES.filter((b) => post[b]), write_usd: 0.22, cannot_write: '',
    good_at: s.good_at, good_by: s.good_by, cost_usd: s.plan ? 0.22 : 0, form: FORM });
}

/** Content's list of the scripts that wait for somebody. */
export function scriptsWaiting(ig, mine) {
  const order = ['failed', 'ready', 'writing'];
  return Object.entries(all(ig)).filter(([, s]) => order.includes(s.state) && !s.good_at).map(([id, s]) => ({ s, p: ig.posts.find((x) => x.id === id) }))
    .filter(({ p }) => p && !p.archived && mine(p)).map(({ s, p }) => ({ post_id: p.id, title: p.title, format: p.format, publish_day: p.publish_day, brand: p.brand, state: s.state }))
    .sort((a, b) => order.indexOf(a.state) - order.indexOf(b.state));
}

/** Start writing a post's script (approving an idea does it too). */
export function writeScript(ig, post, ask = '') {
  const s = all(ig)[post.id] ?? stored({ version: 0 });
  Object.assign(s, { state: 'writing', error: null, ask, ready_at: Date.now() + WRITES_FOR_MS, version: s.version + 1 });
  ig.scripts[post.id] = s;
}

const ACTIONS = {
  save: (ig, post, s, body) => {
    let at = 0;
    const rows = body.plan.rows.map((r) => { const from = at; at += r.to - r.from; return { ...r, from, to: at }; });
    s.plan = { ...body.plan, rows, length: at };
    fill(post, s.plan);
  },
  good: (ig, post, s) => {
    Object.assign(s, { good_at: new Date().toISOString(), good_by: 'demo@flowmerce.invalid' });
    post.steps.filter((x) => ['idea', 'script'].includes(x.step) && x.state === 'todo').forEach((x) => Object.assign(x, { state: 'done', done_on: dayAgo(0) }));
  },
  'use-plan': (ig, post, s) => fill(post, s.plan),
  'put-away': (ig, post, s) => { s.earlier.unshift({ at: new Date().toISOString(), by: 'demo@flowmerce.invalid', plan: s.plan }); Object.assign(s, { state: 'none', plan: null, good_at: null, good_by: null }); },
  'bring-back': (ig, post, s, body) => {
    const back = s.earlier.find((e) => e.at === body.at);
    s.earlier = [...(s.plan ? [{ at: new Date().toISOString(), by: 'demo@flowmerce.invalid', plan: s.plan }] : []), ...s.earlier.filter((e) => e !== back)];
    Object.assign(s, { state: 'ready', plan: back.plan, good_at: null, good_by: null });
    fill(post, s.plan);
  },
};
/** One press on a post's script. */
export function pressScript(ig, post, action, body) {
  const s = all(ig)[post.id];
  if (Number(body.version) !== (s?.version ?? 0)) throw new DemoError(409, 'This script was changed by someone else a moment ago: reload to see it, then try again.', 'conflict');
  if (action === 'write') return writeScript(ig, post, body.ask);
  if (!ACTIONS[action]) throw new DemoError(400, `Unknown script action '${action}'.`, 'bad_request');
  ACTIONS[action](ig, post, s, body);
  s.version += 1;
  return undefined;
}
