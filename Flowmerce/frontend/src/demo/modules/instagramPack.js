/**
 * Demo answers for a post's final pack and its Amazon links (owner, 22 Dec 2026; docs/plans/instagram-content-engine.md,
 * part C), in the shapes the server sends (backend instagram/pack_service.py). Made-up words, products and addresses. The
 * demo "writes" for a few seconds and always answers the same pack; the real checks, limits and rules (and their tests)
 * are the server's. Kept on the demo's Instagram collection, one entry a post.
 */
import { isChecked } from '../../lib/instagramPack.js';
import { DemoError, clone, dayAgo } from '../util.js';

const WRITES_FOR_MS = 4000;
const WRITES = 3;
const BOXES = { caption: 'caption', hashtags: 'hashtags', alt_text: 'alt_text', music: 'audio' };
const WORDS = {
  caption: 'One cloth, three January suppers.\n\nSoup on Tuesday, a birthday on Friday, bread and crumbs on Sunday. A hand block printed cotton tablecloth that stays on the table all week.\n\nThe link is in our bio.',
  hashtags: '#blockprint #tablecloth #tablesetting',
  alt_text: 'A cotton tablecloth with a marigold vine print on a wooden table, set with soup bowls and torn bread. A hand smooths one edge.',
  music: 'Slow acoustic guitar, warm and unhurried, no singing.',
  reply: 'So glad you like it! This is our Marigold Vine Tablecloth, here on Amazon:',
};
const STORE_NAME = { ridhi: 'Ridhi Block Print', cpc: 'Cotton Print Club' };
const DEMO_CUT = 'https://www.dropbox.com/demo/final-cut.mp4';

/** The demo's packs, made on first use: every post at Verification has its final cut and a pack, one with a caption the
 * team wrote itself. */
function all(ig) {
  if (!ig.packs) {
    ig.packs = {};
    ig.amazon = { ridhi: { '': 'https://www.amazon.com/stores/demo' }, cpc: {} };
    ig.posts.filter((p) => p.steps[3].state === 'done' && p.steps[4].state === 'todo').forEach((p, i) => {
      if (i === 0) p.caption = 'Our own words for this one.';
      p.assets = [{ label: 'Final cut', url: DEMO_CUT }];
      p.products = p.products.length ? p.products : [{ id: 'demo-0', title: 'Marigold Vine Tablecloth (demo)' }];
      ig.packs[p.id] = { version: 1, state: 'ready', words: null, writes: 1, error: null, ask: null };
      finish(p, ig.packs[p.id]);
    });
  }
  Object.entries(ig.packs).filter(([, s]) => s.state === 'writing' && Date.now() >= s.ready_at).forEach(([id, s]) => {
    s.writes += 1;
    s.version += 1;
    finish(ig.posts.find((p) => p.id === id), s, ig.scripts?.[id]?.plan?.caption);
  });
  return ig.packs;
}
/** Fill the boxes that are empty or hold Flowmerce's own words, the script's draft caption included. */
function finish(post, s, draft) {
  const words = post.format === 'image' ? { ...WORDS, music: undefined } : WORDS;
  if (!isChecked(post)) Object.entries(boxesOf(post)).forEach(([part, box]) => { if ((!post[box] && !s.words?.[part]) || (post[box] && post[box] === s.words?.[part]) || (box === 'caption' && post[box] === draft)) post[box] = words[part]; });
  Object.assign(s, { state: 'ready', words: clone(words) });
}
const boxesOf = (post) => (post.format === 'story' ? {} : Object.fromEntries(Object.entries(BOXES).filter(([part]) => part !== 'music' || post.format !== 'image')));
const linkOf = (post, label) => post.assets.find((x) => x.label === label)?.url ?? '';

/** What a post's answer carries as `pack`. */
export function packPart(ig, post) {
  const s = all(ig)[post.id] ?? { version: 0, state: 'none', words: null, writes: 0, error: null, ask: null };
  const boxes = boxesOf(post);
  const filmed = post.steps[3].state !== 'todo' || linkOf(post, 'Final cut') || s.words;
  return clone({ available: true, version: s.version, state: s.state, error: s.error, ask: s.ask, words: s.words, boxes, captioned: post.format !== 'story', notes: [],
    beside: Object.entries(boxes).filter(([part, box]) => s.words?.[part] && s.words[part] !== post[box]).map(([part]) => part),
    problems: filmed && post.caption && boxes.caption && !/\bbio\b/i.test(post.caption) && post.steps[5].state !== 'done' ? [{ key: 'bio', part: 'caption', text: 'It does not say that the link is in the bio.' }] : [],
    writes_left: Math.max(0, WRITES - s.writes), write_usd: 0.1, cannot_write: '', cost_usd: s.writes * 0.1,
    footage: linkOf(post, 'Raw footage'), final_cut: linkOf(post, 'Final cut'), credit: [], ...linkParts(ig, post, filmed) });
}
function linkParts(ig, post, filmed) {
  const links = filmed ? linksOf(ig, post) : null;
  return { links, bio: bioPart(ig, post, links), public_reply: links?.main ? 'We have just sent you the link.' : '' };
}
/** The demo's bio links: Ridhi's was set eight days ago to another cloth, nobody noted Cotton Print Club's. */
const bios = (ig) => ig.bio_link ?? { version: 1, value: { ridhi: { url: 'https://www.amazon.com/dp/B000000001', by: 'asha@flowmerce.invalid', set_on: dayAgo(8) } } };
function bioPart(ig, post, links) {
  const saved = bios(ig);
  const last = saved.value[post.brand] ?? null;
  if (!links?.main || post.format === 'story' || last?.url === links.main.url) return null;
  return { version: saved.version, needs: links.main.url, last };
}
function linksOf(ig, post) {
  const pasted = ig.amazon[post.brand];
  const products = post.products.map((p) => ({ id: p.id, title: p.title, url: pasted[p.id] ?? 'https://www.amazon.com/dp/B000000000', pasted: pasted[p.id] ?? null, why: '' }));
  const name = STORE_NAME[post.brand];
  if (products.length) return { main: { url: products[0].url, title: products[0].title }, why: '', products, store_page: pasted[''] ?? null };
  if (pasted['']) return { main: { url: pasted[''], title: `${name} on Amazon` }, why: 'No product is chosen for this post.', products, store_page: pasted[''] };
  return { main: null, why: `No product is chosen for this post. Add the Amazon store page of ${name}: it is used for posts like this one.`, products, store_page: null };
}

function write(ig, post, ask) {
  const s = all(ig)[post.id] ?? { version: 0, words: null, writes: 0 };
  Object.assign(s, { state: 'writing', error: null, ask: ask || null, ready_at: Date.now() + WRITES_FOR_MS, version: s.version + 1 });
  ig.packs[post.id] = s;
}
function saveLink(post, label, url) {
  if (!/^https:\/\/\S+$/.test(url ?? '')) throw new DemoError(400, `The ${label.toLowerCase()} link must start with https://.`, 'bad_request');
  const link = { label, url };
  post.assets = post.assets.some((x) => x.label === label) ? post.assets.map((x) => (x.label === label ? link : x)) : [...post.assets, link];
  post.version += 1;
}
/** Close these steps where they are still open. */
export function closeSteps(post, steps) {
  post.steps.filter((s) => steps.includes(s.step) && s.state === 'todo').forEach((s) => Object.assign(s, { state: 'done', done_on: dayAgo(0) }));
}

const ACTIONS = {
  'bio-changed': (ig, post, body) => {
    const saved = bios(ig);
    if (Number(body.version) !== saved.version) throw new DemoError(409, 'Someone noted a bio link a moment ago: read it, then press again if needed.', 'conflict');
    ig.bio_link = { version: saved.version + 1, value: { ...saved.value, [post.brand]: { url: body.url, by: 'demo@flowmerce.invalid', set_on: dayAgo(0) } } };
  },
  write: (ig, post, body) => {
    if (Number(body.version) !== (all(ig)[post.id]?.version ?? 0)) throw new DemoError(409, 'This pack was changed by someone else a moment ago: reload to see it, then try again.', 'conflict');
    write(ig, post, body.ask);
  },
  footage: (ig, post, body) => saveLink(post, 'Raw footage', body.url),
  'final-cut': (ig, post, body) => {
    saveLink(post, 'Final cut', body.url);
    closeSteps(post, ['idea', 'script', 'shoot', 'editing']);
    if (!all(ig)[post.id] && post.format !== 'story' && !isChecked(post)) write(ig, post, '');
  },
  'amazon-link': (ig, post, body) => {
    all(ig);
    if (body.url && !/^https:\/\/(www\.)?amazon\.com\//.test(body.url)) throw new DemoError(400, 'That is not an Amazon address: it starts with https://www.amazon.com/.', 'bad_request');
    if (body.url) ig.amazon[post.brand][body.product] = body.url; else delete ig.amazon[post.brand][body.product];
  },
};
/** One press on a post's final pack. */
export function pressPack(ig, post, action, body) {
  if (!ACTIONS[action]) throw new DemoError(400, `Unknown final pack action '${action}'.`, 'bad_request');
  ACTIONS[action](ig, post, body);
}
