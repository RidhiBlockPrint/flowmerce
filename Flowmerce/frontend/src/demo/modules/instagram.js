/**
 * Demo answers for Instagram (owner, 17 Dec 2026; docs/plans/instagram-calendar.md), in the shapes the server sends
 * (backend modules/instagram/service.py). Made-up posts, ideas and team names; dates are relative to today so the
 * demo always has something late, due today and due this week. A simplified copy of the server's date rules, enough to
 * show the screens: the real rules (and their tests) are the server's. The collection is created on first use, so an
 * older browser snapshot keeps working without a version bump.
 */
import { DemoError, clone, dayAgo } from '../util.js';
import { closeSteps, packPart, pressPack } from './instagramPack.js';
import { pressScript, scriptPart, scriptsWaiting, writeScript } from './instagramScript.js';
import { briefMark, seedBriefs } from './instagramBrief.js';
import { moveShoots, shootDayPaper, shootDaysPage } from './instagramShootDays.js';

const STEPS = ['idea', 'script', 'shoot', 'editing', 'verification', 'post'];
const STEP_LABEL = { idea: 'Idea', script: 'Script', shoot: 'Shoot', editing: 'Editing', verification: 'Verification', post: 'Post' };
const LEAD = {
  reel: { idea: 14, script: 10, shoot: 7, editing: 4, verification: 2, post: 0 },
  carousel: { idea: 10, script: 7, shoot: 5, editing: 3, verification: 2, post: 0 },
  image: { idea: 7, script: 5, shoot: 4, editing: 2, verification: 1, post: 0 },
  story: { idea: 3, script: 2, shoot: 2, editing: 1, verification: 1, post: 0 },
};
const LISTS = {
  purpose: [['educational', 'Educational', '#2f6fb0'], ['informational', 'Informational', '#5a8f7b'], ['product', 'Product', '#b5652b'],
    ['conversion', 'Conversion', '#b23a48'], ['inspirational', 'Inspirational', '#8a5fb0'], ['community', 'Community', '#c29a2b']],
  pillar: [['craft', 'Craft and process', '#7a5c3e'], ['styling', 'Styling', '#4f7a8a'], ['product_offer', 'Product and offer', '#b5652b'],
    ['education_care', 'Education and care', '#2f6fb0'], ['customers', 'Customers and creators', '#c29a2b']],
  format: [['reel', 'Reel', '#b23a48'], ['carousel', 'Carousel', '#2f6fb0'], ['image', 'Single image', '#5a8f7b'], ['story', 'Story', '#8a5fb0']],
  place: [['dining_table', 'Dining table', '#b5652b'], ['kitchen', 'Kitchen', '#c29a2b'], ['living_room', 'Living room', '#5a8f7b'], ['bedroom', 'Bedroom', '#8a5fb0'],
    ['outdoors', 'Outdoors', '#4f7a8a'], ['workshop', 'Workshop', '#7a5c3e']],
};
const PEOPLE = [
  { id: 'a1111111-1111-4111-8111-111111111111', name: 'Asha (demo)', active: true },
  { id: 'b2222222-2222-4222-8222-222222222222', name: 'Ravi (demo)', active: true },
  { id: 'c3333333-3333-4333-8333-333333333333', name: 'Meera (demo)', active: true },
  { id: 'd4444444-4444-4444-8444-444444444444', name: 'Kabir (demo)', active: false },
];
const WORKING = PEOPLE.filter((p) => p.active);
/** Who usually does each step: one person on Ridhi's Verification has left the team, so Lists asks for another. */
const usualPeople = (ig) => ig.step_people ?? { ridhi: { idea: WORKING[0].id, shoot: WORKING[1].id, verification: PEOPLE[3].id }, cpc: {} };
const onTeam = (chosen) => Object.fromEntries(Object.entries(chosen).filter(([, id]) => WORKING.some((p) => p.id === id)));
const WORK_STEPS = { scripting: ['script'], shoot: ['shoot', 'editing'], verification: ['verification'] };
const ZONES = { ridhi: 'America/New_York', cpc: 'America/Phoenix' };
// [brand, title, format, purpose, pillar, post day from today, steps done, owner index, ai]
const POSTS = [
  ['ridhi', 'Quilt flipped, side A then side B', 'reel', 'product', 'product_offer', 3, 4, 0, false],
  ['cpc', 'How to care for a block-printed quilt', 'carousel', 'educational', 'education_care', 6, 1, 1, false],
  ['ridhi', 'Set the table in 30 seconds', 'reel', 'inspirational', 'styling', 12, 1, 2, false],
  ['cpc', 'One print, five products', 'carousel', 'product', 'product_offer', 1, 5, 0, false],
  ['ridhi', 'Day in the workshop', 'reel', 'informational', 'craft', 20, 0, 1, false],
  ['ridhi', 'Colour pairing: indigo, rust, sage', 'image', 'inspirational', 'styling', -4, 6, 2, true],
];
const IDEAS = [
  ['Vacuum-packed quilt cut open and puffing up', 'reel', 'product', 'This quilt arrived flat.'],
  ['What is hand block printing? in 8 slides', 'carousel', 'educational', ''],
  ['Block-stamp sound: the thud, the lift, the repeat', 'reel', 'inspirational', ''],
  ['Gift guide by recipient: hostess, housewarming', 'carousel', 'conversion', ''],
];

const day = (offset) => dayAgo(-offset);
const addDays = (iso, n) => { const d = new Date(`${iso}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const isSunday = (iso) => new Date(`${iso}T12:00:00Z`).getUTCDay() === 0;
const today = () => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
const uuid = (n) => `d${String(n).padStart(7, '0')}-0000-4000-8000-000000000000`;

function dueDates(postDay, format) {
  const lead = LEAD[format] ?? LEAD.reel;
  return Object.fromEntries(STEPS.map((s) => {
    if (s === 'post') return [s, postDay];
    let d = addDays(postDay, -lead[s]);
    if (isSunday(d)) d = addDays(d, -1);
    return [s, d];
  }));
}

function flag(step, t) {
  if (step.state !== 'todo') return '';
  if (step.due_on < t) return 'late';
  return step.due_on <= addDays(t, 1) ? 'soon' : '';
}

function ensure(db) {
  if (db.instagram) return db.instagram;
  const posts = POSTS.map(([brand, title, format, purpose, pillar, offset, done, owner, ai], i) => {
    const publish_day = day(offset);
    const due = dueDates(publish_day, format);
    return {
      id: uuid(i + 1), brand, title, format, purpose, pillar, publish_day, publish_at: `${publish_day}T15:00:00.000Z`, ai_media: ai,
      ai_label_on: ai, archived: false, version: 1, hook: '', script: '', shot_list: '', voiceover: '', on_screen_text: '', caption: '', cta: '',
      hashtags: '', audio: '', alt_text: '', notes: '', products: [], assets: [], read_warnings: [], instagram_url: '', posted_at: null, place: null, props: '',
      steps: STEPS.map((s, k) => ({ step: s, owner_id: i === 2 ? null : WORKING[(owner + k) % WORKING.length].id, due_on: due[s], due_by_hand: false,
        state: k < done ? 'done' : 'todo', done_on: k < done ? due[s] : null })),
    };
  });
  posts.push(...toFilm(posts[0]));
  posts[0].hashtags = '#blockprint #quilt #handmade #bedding #homedecor #cotton #reversible'; // 7: shows a warning
  seedBriefs(posts);
  const ideas = IDEAS.map(([title, format, purpose, hook], i) => ({
    id: uuid(100 + i), brand: 'both', store_id: null, title, description: '', format, purpose, pillar: '', hooks: hook ? [hook] : [],
    products: [], shoot_needs: '', season: '', source: 'playbook', archived: false, version: 1, updated_at: dayAgo(i),
  }));
  ideas.push(...weekIdeas());
  db.instagram = { posts, ideas, history: [], lists: null, lead_times: null, days_off: [7], lists_version: 0 };
  return db.instagram;
}

// Posts for Shoot days: three in one place within a week, one late, one without a place.
// [brand, title, format, place, shoot day from today, script done]
const TO_FILM = [
  ['ridhi', 'Bread, jam and a striped cloth', 'reel', 'kitchen', 2, true],
  ['cpc', 'Napkins folded three ways', 'carousel', 'kitchen', 5, true],
  ['ridhi', 'Tea towel, first wash', 'reel', 'kitchen', 5, true],
  ['cpc', 'Quilt on a line, one minute of wind', 'reel', 'outdoors', 2, false],
  ['ridhi', 'The block before the ink', 'reel', 'workshop', -2, true],
  ['cpc', 'Morning light on the bed', 'image', '', 2, true],
];
function toFilm(like) {
  return TO_FILM.map(([brand, title, format, place, offset, written], i) => {
    const publish_day = day(offset + 9);
    const due = { ...dueDates(publish_day, format), idea: day(offset - 6), script: day(offset - 1), shoot: day(offset) };
    return { ...clone(like), id: uuid(200 + i), brand, title, format, purpose: 'inspirational', pillar: 'styling', place, publish_day, publish_at: `${publish_day}T15:00:00.000Z`,
      products: [{ id: `demo-film-${i}`, title: ['Marigold Vine Tablecloth (demo)', 'Fern Napkins, set of 4 (demo)', 'Olive Stripe Tea Towel (demo)', 'Indigo Fern Quilt (demo)', 'Rose Bud Tablecloth (demo)', 'Sage Leaf Quilt (demo)'][i] }],
      props: ['A loaf, a jar of jam', 'Six plates', '', 'Clothes line, pegs', 'Block, ink tray', ''][i],
      steps: STEPS.map((s, k) => ({ step: s, owner_id: WORKING[k % WORKING.length].id, due_on: due[s], due_by_hand: false,
        state: s === 'idea' || (s === 'script' && written) ? 'done' : 'todo', done_on: s === 'idea' || (s === 'script' && written) ? due[s] : null })) };
  });
}

// This week's ideas as the content engine writes them (backend instagram/engine_ideas.py). Made-up trends and pages.
const WEEK_IDEAS = [
  ['ridhi', 'One tablecloth, three January suppers', 'reel', 'inspirational', 'The same cloth on a Tuesday soup night, a birthday and a Sunday lunch, cut on the table edge.',
    'A US home cook who hosts small dinners in winter', 'Magazines report smaller suppers at home this winter.', 'Brands open on the finished table, then show it being laid.', 'We never clear the crumbs: the cloth is used, not staged.'],
  ['cpc', 'Napkins you fold wrong on purpose', 'reel', 'educational', 'Hands fold a napkin badly, then show the one fold that hides it.',
    'Someone setting a first table for guests', 'Table setting guides are being read again after the holidays.', '', 'We start with the mistake, not the perfect fold.'],
  ['ridhi', 'The quilt side nobody shows', 'image', 'product', 'A quilt turned back at the corner so both prints show.',
    'A shopper changing one thing in the bedroom', 'Our quilts are what US shoppers searched for most this month.', '', 'The back is the subject.'],
];
function weekIdeas() {
  return WEEK_IDEAS.map(([brand, title, format, purpose, description, who_for, why_now, pattern, difference], i) => ({
    id: uuid(300 + i), brand, store_id: null, title, description, format, purpose, pillar: '', hooks: [], products: [{ id: `demo-${i}`, title: 'Marigold Vine Tablecloth (demo)' }],
    shoot_needs: '', season: '', source: 'Flowmerce', archived: false, version: 1, updated_at: dayAgo(0), engine_state: 'proposed', who_for, why_now, pattern, difference,
    own_figure: i === 2 ? 'Marigold Reversible Quilt: 41 sold in the last 90 days' : '', suggestion: '', proposed_day: day(18 + i), post_id: null,
    ...(i === 1 ? { too_late: true } : {}),
    sources: [...(i === 0 ? [{ kind: 'plan', title: 'Your plan for next month', url: '', site: '' }] : []), { kind: 'trend', title: 'Small suppers are back (demo)', url: 'https://example.com/small-suppers', site: 'example.com' },
      ...(pattern ? [{ kind: 'pattern', title: 'How home brands open a video (demo)', url: 'https://example.org/opening', site: 'example.org' }] : [])],
  }));
}
const bankIdeas = (ig, brand, archived) => ig.ideas.filter((i) => i.archived === archived && (!i.engine_state || i.engine_state === 'passed')
  && (i.brand === 'both' || forBrand(brand)(i)));
const SUGGESTED_WEEK = [['How to', 'carousel', 'educational'], ['Print of the week', 'reel', 'product'], ['At home', 'image', 'inspirational'],
  ['How it is made', 'reel', 'informational'], ['For your table', 'reel', 'conversion'], ['Your homes', 'story', 'community'],
].map(([name, format, purpose], i) => ({ weekday: i + 1, name, format, purpose, pillar: null, time: '10:00' }));
// The month's focus of each store (backend instagram/focus.py): this month and the two after it.
const demoMonths = () => [0, 1, 2].map((n) => { const [y, m] = today().split('-').map(Number); return new Date(Date.UTC(y, m - 1 + n, 1)).toISOString().slice(0, 7); });
const focusOf = (ig, brand, month) => ig.focus?.[`${brand}|${month}`] ?? { brand, month, coming: '', products: [], posts_a_week: null, version: 0, updated_by: null };
const storeNext = (ig, brand) => {
  const months = demoMonths();
  const full = brand === 'cpc';
  return { reading: day(5), days: full ? [] : [day(19), day(20), day(21), day(23), day(26), day(27)], month: months[1], focus: months.map((m) => focusOf(ig, brand, m)),
    why_not: full ? 'Cotton Print Club is planned for the coming weeks (demo). New ideas start when a week has an open day.' : '' };
};
const enginePart = (ig, brand) => ({
  available: true, week: today(), running: false, rewriting: false, studied: true, no_focus: '', ready: true,
  stores: Object.fromEntries(['ridhi', 'cpc'].filter((b) => !brand || brand === 'all' || b === brand).map((b) => [b, storeNext(ig, b)])), finished_at: dayAgo(0), error: null, left_out: 4, notes: [], cannot_read: 'The demo does not read the web.',
  budget: { spent_usd: 2.4, limit_usd: 10, read_usd: 3.05, ideas_usd: 0.4 }, ideas: clone(ig.ideas.filter((i) => i.engine_state === 'proposed' && forBrand(brand)(i))),
  scripts: scriptsWaiting(ig, forBrand(brand)),
});
function findWeekIdea(ig, id, version) {
  const idea = ig.ideas.find((i) => i.id === id);
  if (!idea) throw new DemoError(404, 'No such idea; reload the page.', 'not_found');
  if (Number(version) !== idea.version) throw new DemoError(409, 'This idea was changed by someone else a moment ago: reload to see it, then try again.', 'conflict');
  idea.version += 1;
  return idea;
}

export function seed(db) { ensure(db); }

function frame(ig) {
  const lists = ig.lists ?? Object.fromEntries(Object.entries(LISTS).map(([k, rows]) => [k, rows.map(([key, label, colour]) => ({ key, label, colour }))]));
  return {
    today: today(), team_timezone: 'Asia/Kolkata', brands: { ridhi: { timezone: ZONES.ridhi, storefront: 'ridhiblockprint.com' }, cpc: { timezone: ZONES.cpc, storefront: 'cottonprintclub.com' } },
    lists, lead_times: ig.lead_times ?? clone(LEAD), days_off: ig.days_off, lists_version: ig.lists_version ?? 0, people: PEOPLE,
    week_series: ig.week_series ?? { ridhi: [], cpc: [] }, suggested_week: SUGGESTED_WEEK, step_people: usualPeople(ig),
    steps: STEPS.map((key) => ({ key, label: STEP_LABEL[key] })),
    day_plan: true,
  };
}

// The day plan's two reads (owner, 29 Dec 2026; backend modules/instagram/day_plan.py), in the server's shapes. Made up.
function picturePrompts(p) {
  if (p.format !== 'carousel') return { available: false, why: 'Picture prompts are for carousels.', slides: [] };
  if (!p.products.length) return { available: false, why: "Choose the post's products first: a picture is made only from the real photo of a product we sell.", slides: [] };
  const products = p.products.slice(0, 3).map((x) => ({ title: x.title, photo: `https://example.invalid/demo/${x.id}.jpg` }));
  const slides = [1, 2, 3].map((n) => ({ n, scene: `Demo slide ${n} of ${p.title}.`, products, prompt: `A photograph for slide ${n} of 4 of an Instagram carousel (demo).\n\nSTRICT RULE: only the attached products.`, why: '', note: n === 3 ? 'The Shot list box names Demo Runner, which this picture does not show, so the Shot list is left out of this prompt. Write it a slide ("Slide 1: ...") to use it here.' : '' }));
  slides.push({ n: 4, scene: 'Demo slide 4: four products at once.', products: [], prompt: '', why: 'This slide names 4 products and a picture shows at most 3. Name fewer on the slide, or shoot it.', note: '' });
  return { available: true, why: '', shoot_first: 'Shoot it if you can: a real photo always comes first. Use a prompt only for a picture the team cannot take, in Higgsfield or Google Gemini, with the product photos attached.',
    ai_label: 'A slide made this way is AI-made: tick "AI-made media" on the post, and switch Instagram\'s AI label on when posting.', no_photo: [], slides };
}
const WEEKDAY = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
function bestTime(brand, day) {
  if (!ZONES[brand] || !/^\d{4}-\d{2}-\d{2}$/.test(day ?? '')) throw new DemoError(400, 'Give the post date as YYYY-MM-DD.', 'bad_request');
  return { available: true, time: '08:00', from_hour: 8, to_hour: 10, weekday: WEEKDAY[new Date(`${day}T12:00:00Z`).getUTCDay()], counted: 'store visits', in_window: 310, that_day: 2400, timezone: ZONES[brand], days: 28 };
}

const forBrand = (brand) => (p) => !brand || brand === 'all' || p.brand === brand;
const brief = (p, t) => ({ ...clone(p), steps: p.steps.map((s) => ({ ...s, flag: flag(s, t) })),
  at_risk: !p.archived && p.steps.some((s) => s.step !== 'post' && flag(s, t) === 'late') });
const aiShare = (posts) => {
  const live = posts.filter((p) => !p.archived);
  const ai = live.filter((p) => p.ai_media).length;
  const share = live.length ? ai / live.length : 0;
  return { posts: live.length, ai_posts: ai, share, level: share > 0.1 ? 'red' : share > 0.05 ? 'amber' : '' };
};
const aiByBrand = (posts, brand) => Object.fromEntries(['ridhi', 'cpc'].filter((b) => !brand || brand === 'all' || b === brand)
  .map((b) => [b, aiShare(posts.filter((p) => p.brand === b))]));

// The server's brand-rule warnings, cut down to the two the demo can show without the claims list.
function warningsOf(p) {
  const out = [];
  if ((`${p.hashtags} ${p.caption}`.match(/#\w+/g) ?? []).length > 5) out.push({ key: 'hashtags', text: 'More than 5 hashtags: Instagram allows 5.' });
  if (p.ai_media && !p.ai_label_on) out.push({ key: 'ai_label', text: "AI-made media: switch Instagram's AI label on." });
  return out.filter((w) => !p.read_warnings.includes(w.key));
}

// While a post is at risk: the first date from today that gives its open, automatically dated work steps their time.
function moveTo(p, t) {
  if (p.archived || !p.steps.some((s) => s.step !== 'post' && flag(s, t) === 'late')) return null;
  const open = p.steps.filter((s) => s.step !== 'post' && s.state === 'todo' && !s.due_by_hand).map((s) => s.step);
  for (let i = 0; open.length && i <= 120; i += 1) {
    const d = addDays(t, i);
    const due = dueDates(d, p.format);
    if (open.every((s) => due[s] >= t)) return d > p.publish_day ? d : null;
  }
  return null;
}

function stepItems(ig, brand, steps, until) {
  const t = today();
  return ig.posts.filter((p) => !p.archived && forBrand(brand)(p)).flatMap((p) => p.steps
    .filter((s) => s.state === 'todo' && s.due_on <= until && (!steps || steps.includes(s.step)))
    .map((s) => ({ post_id: p.id, step: s.step, step_label: STEP_LABEL[s.step], owner_id: s.owner_id, due_on: s.due_on, state: s.state,
      flag: flag(s, t), title: p.title, format: p.format, purpose: p.purpose, publish_day: p.publish_day, publish_at: p.publish_at,
      version: p.version, brand: p.brand, warnings: warningsOf(p).length })))
    .sort((a, b) => a.due_on.localeCompare(b.due_on));
}

function findPost(ig, id) {
  const p = ig.posts.find((x) => x.id === id);
  if (!p) throw new DemoError(404, `No post ${id}: it may have been archived; reload the page.`, 'not_found');
  return p;
}

function claim(p, version) {
  if (Number(version) !== p.version) throw new DemoError(409, 'This post was changed by someone else a moment ago: reload to see it, then try again.', 'conflict');
  p.version += 1;
}

function postPage(ig, id) {
  const p = findPost(ig, id);
  const script = scriptPart(ig, p);   // first: a script just written fills the post's boxes
  const pack = packPart(ig, p);
  return { ...frame(ig), script, pack, ...briefMark(p), post: { ...brief(p, today()), move_to: moveTo(p, today()) }, warnings: warningsOf(p),
    history: ig.history.filter((h) => h.entity_id === id).slice(0, 50) };
}

// The Work page (owner, 29 Dec 2026; backend modules/instagram/work_tasks.py and props_stock.py), cut down: general words, props the
// day before the shoot whatever the weekday, made-up stock.
const KINDS = { idea: 'Ideas', script: 'Scripts', props: 'Props', shoot: 'Shoots', editing: 'Editing', verification: 'Checks', post: 'Posting' };
const TASKS = { idea: 'Think it through and review the idea', script: 'Write the script', shoot: 'Shoot it', editing: 'Edit it', verification: 'Check it before it goes out', post: 'Post it on Instagram' };
const DEMO_STOCK = ['14 in India, all sizes together (as of 14 Nov 2026)', 'None in India for 1 of 4 sizes (as of 14 Nov 2026); the other sizes are not in the stock list', 'Not found in India stock'];
const propsOf = (p) => ({ words: p.props ?? '', products: p.products.map((x, i) => ({ title: x.title, stock: DEMO_STOCK[i % DEMO_STOCK.length] })) });
const dayMonth = (d) => new Date(`${d}T12:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });
function workTasks(ig, items, t) {
  const props = (i) => propsOf(findPost(ig, i.post_id));
  const steps = items.map((i) => ({ ...i, kind: i.step, task: TASKS[i.step], ...(i.step === 'shoot' && i.due_on <= t ? { props: props(i) } : {}) }));
  const collect = steps.filter((i) => i.step === 'shoot' && i.due_on > t).map((i) => ({ ...i, kind: 'props', task: `Collect the props for the shoot on ${dayMonth(i.due_on)}`, due_on: addDays(i.due_on, -1), flag: '', props: props(i) }));
  return [...steps, ...collect].sort((a, b) => a.due_on.localeCompare(b.due_on));
}
const countKinds = (tasks) => Object.entries(KINDS).map(([key, label]) => ({ key, label, count: tasks.filter((x) => x.kind === key).length })).filter((k) => k.count);

const note = (ig, id, change, extra) => ig.history.unshift({ entity: 'post', entity_id: id, change, note: extra ?? null, by_user: 'demo@flowmerce.invalid', at: new Date().toISOString() });

export const routes = [
  ['GET', '/instagram/today', ({ query, db }) => {
    const ig = ensure(db);
    const t = today();
    const items = workTasks(ig, stepItems(ig, query.brand, null, addDays(t, 7)).filter((i) => !query.person || i.owner_id === query.person), t);
    const month = ig.posts.filter((p) => forBrand(query.brand)(p) && p.publish_day.startsWith(t.slice(0, 7)));
    const late = items.filter((i) => i.due_on < t);
    return { ...frame(ig), groups: { late, today: items.filter((i) => i.due_on === t), week: items.filter((i) => i.due_on > t) },
      late_total: late.length, kinds: countKinds(items), ai: aiByBrand(month, query.brand) };
  }],
  ['GET', '/instagram/removed', ({ query, db }) => {
    const posts = ensure(db).posts.filter((p) => p.archived && forBrand(query.brand)(p));
    return { posts: clone(posts), total: posts.length, page: 0, page_size: 15 };
  }],
  ['GET', '/instagram/props', ({ query, db }) => {
    const ig = ensure(db);
    const items = stepItems(ig, query.brand, ['shoot'], query.day).filter((i) => i.due_on === query.day);
    return { day: query.day, posts: items.map((i) => ({ post_id: i.post_id, title: i.title, props: propsOf(findPost(ig, i.post_id)) })) };
  }],
  ['GET', '/instagram/calendar', ({ query, db }) => {
    const ig = ensure(db);
    const posts = ig.posts.filter(forBrand(query.brand)).map((p) => brief(p, today()));
    const inMonth = posts.filter((p) => p.publish_day.startsWith(query.month));
    const mix = {};
    inMonth.filter((p) => !p.archived).forEach((p) => { mix[p.purpose] = (mix[p.purpose] ?? 0) + 1; });
    return { ...frame(ig), month: query.month, posts, mix, ai: aiByBrand(inMonth, query.brand) };
  }],
  ['GET', '/instagram/shoot-days', ({ query, db }) => { const ig = ensure(db); return shootDaysPage(ig, frame(ig), forBrand(query.brand), addDays(today(), 27)); }],
  ['GET', '/instagram/shoot-days/:day/print', ({ params, query, db }) => { const ig = ensure(db); return shootDayPaper(ig, frame(ig), forBrand(query.brand), params.day); }],
  ['POST', '/instagram/shoot-days/move', ({ body, db }) => moveShoots(ensure(db), body)],
  ['GET', '/instagram/work/:kind', ({ params, query, db }) => {
    const steps = WORK_STEPS[params.kind];
    if (!steps) throw new DemoError(400, `Unknown work list '${params.kind}'.`, 'bad_request');
    const ig = ensure(db);
    const items = stepItems(ig, query.brand, steps, addDays(today(), 366));
    return { ...frame(ig), kind: params.kind, items: items.slice(0, 50), total: items.length, page: 0 };
  }],
  ['GET', '/instagram/ideas', ({ query, db }) => {
    const ig = ensure(db);
    const ideas = bankIdeas(ig, query.brand, query.archived === '1');
    // The engine's ideas come with the open ones, as on the server's Content answer.
    return { ...frame(ig), ideas: clone(ideas), total: ideas.length, page: 0, ...(query.archived === '1' ? {} : { engine: enginePart(ig, query.brand) }) };
  }],
  ['POST', '/instagram/ideas/:id/approve', ({ params, body, db }) => {
    const ig = ensure(db);
    const idea = findWeekIdea(ig, params.id, body.version);
    const due = dueDates(body.publish_day, idea.format);
    const post = { id: uuid(400 + ig.posts.length), brand: idea.brand, title: idea.title, format: idea.format, purpose: idea.purpose, pillar: '',
      publish_day: body.publish_day, publish_at: `${body.publish_day}T15:00:00.000Z`, ai_media: false, ai_label_on: false, archived: false, version: 1,
      hook: '', script: '', shot_list: '', voiceover: '', on_screen_text: '', caption: '', cta: '', hashtags: '', audio: '', alt_text: '',
      notes: `What happens: ${idea.description}\n\nWhy now: ${idea.why_now}`, products: idea.products, assets: [], read_warnings: [], instagram_url: '', posted_at: null,
      steps: STEPS.map((s) => ({ step: s, owner_id: onTeam(usualPeople(ig)[idea.brand])[s] ?? null, due_on: due[s], due_by_hand: false, state: s === 'idea' ? 'done' : 'todo', done_on: s === 'idea' ? today() : null })) };
    ig.posts.push(post);
    Object.assign(idea, { engine_state: 'approved', post_id: post.id });
    writeScript(ig, post);
    return { post_id: post.id, brand: idea.brand, title: idea.title, publish_day: body.publish_day, no_script: '' };
  }],
  ['POST', '/instagram/ideas/:id/pass', ({ params, body, db }) => {
    const idea = findWeekIdea(ensure(db), params.id, body.version);
    Object.assign(idea, { engine_state: 'passed', archived: true, pass_reason: body.reason ?? '' });
    return { id: idea.id, brand: idea.brand };
  }],
  ['POST', '/instagram/content/write-again', () => { throw new DemoError(409, 'The demo does not write ideas.', 'nothing_needed'); }],
  ['PUT', '/instagram/focus', ({ body, db }) => {
    const ig = ensure(db);
    const was = focusOf(ig, body.brand, body.month);
    if (Number(body.version) !== was.version) throw new DemoError(409, 'Someone saved this focus a moment ago: copy what you typed, reload, then save again.', 'conflict');
    const perWeek = body.posts_a_week === '' || body.posts_a_week === null ? null : Number(body.posts_a_week);
    if (perWeek !== null && !(Number.isInteger(perWeek) && perWeek >= 0 && perWeek <= 7)) throw new DemoError(400, 'Posts to film a week: a whole number from 0 to 7, or empty.', 'bad_request');
    const saved = { ...was, coming: body.coming.trim(), products: body.products, posts_a_week: perWeek, version: was.version + 1, updated_by: 'demo' };
    ig.focus = { ...ig.focus, [`${body.brand}|${body.month}`]: saved };
    return saved;
  }],
  ['GET', '/instagram/posts/:id', ({ params, db }) => postPage(ensure(db), params.id)],
  ['GET', '/instagram/posts/:id/picture-prompts', ({ params, db }) => picturePrompts(findPost(ensure(db), params.id))],
  ['GET', '/instagram/best-time', ({ query }) => bestTime(query.brand, query.day)],
  ['GET', '/instagram/lists', ({ db }) => frame(ensure(db))],
  ['POST', '/instagram/posts', ({ body, db }) => {
    const ig = ensure(db);
    if (ig.posts.some((p) => p.id === body.id)) return postPage(ig, body.id);
    if (!body.title?.trim()) throw new DemoError(400, 'Give the post a title.', 'bad_request');
    const due = dueDates(body.publish_day, body.format);
    ig.posts.push({ id: body.id, brand: body.brand, title: body.title.trim(), format: body.format, purpose: body.purpose, pillar: body.pillar ?? '',
      publish_day: body.publish_day, publish_at: `${body.publish_day}T15:00:00.000Z`, ai_media: false, ai_label_on: false, archived: false,
      version: 1, hook: body.hook ?? '', script: '', shot_list: '', voiceover: '', on_screen_text: '', caption: '', cta: '', hashtags: '',
      audio: '', alt_text: '', notes: '', products: body.products ?? [], assets: [], read_warnings: [], instagram_url: '', posted_at: null,
      steps: STEPS.map((s) => ({ step: s, owner_id: onTeam(usualPeople(ig)[body.brand])[s] ?? null, due_on: due[s], due_by_hand: false, state: 'todo', done_on: null })) });
    note(ig, body.id, { created: body.title });
    return postPage(ig, body.id);
  }],
  ['PATCH', '/instagram/posts/:id', ({ params, body, db }) => {
    const ig = ensure(db);
    const p = findPost(ig, params.id);
    claim(p, body.version);
    const { version, publish_time, ...fields } = body; // eslint-disable-line no-unused-vars
    Object.assign(p, fields);
    if (fields.instagram_url) closeSteps(p, STEPS.filter((s) => s !== 'verification'));
    if (fields.publish_day) {
      p.publish_at = `${fields.publish_day}T15:00:00.000Z`;
      const due = dueDates(fields.publish_day, p.format);
      p.steps.forEach((s) => { if (s.state === 'todo' && !s.due_by_hand) s.due_on = due[s.step]; });
    }
    note(ig, p.id, Object.fromEntries(Object.keys(fields).map((k) => [k, true])));
    return postPage(ig, p.id);
  }],
  ['PATCH', '/instagram/posts/:id/steps/:step', ({ params, body, db }) => {
    const ig = ensure(db);
    const p = findPost(ig, params.id);
    const s = p.steps.find((x) => x.step === params.step);
    claim(p, body.version);
    if (body.state) Object.assign(s, { state: body.state, done_on: body.state === 'done' ? today() : null });
    if ('owner_id' in body) s.owner_id = body.owner_id;
    if (body.due_on) Object.assign(s, { due_on: body.due_on, due_by_hand: true });
    if (body.due_auto) Object.assign(s, { due_on: dueDates(p.publish_day, p.format)[s.step], due_by_hand: false });
    note(ig, p.id, { step: s.step, ...(body.state ? { state: body.state } : {}) });
    return postPage(ig, p.id);
  }],
  ['POST', '/instagram/posts/:id/script/:action', ({ params, body, db }) => {
    const ig = ensure(db);
    pressScript(ig, findPost(ig, params.id), params.action, body);
    return postPage(ig, params.id);
  }],
  ['POST', '/instagram/posts/:id/pack/:action', ({ params, body, db }) => {
    const ig = ensure(db);
    pressPack(ig, findPost(ig, params.id), params.action, body);
    return postPage(ig, params.id);
  }],
  ['POST', '/instagram/posts/:id/send-back', ({ params, body, db }) => {
    const ig = ensure(db);
    const p = findPost(ig, params.id);
    if (!['script', 'editing'].includes(body.to)) throw new DemoError(400, 'A post can be sent back to script or editing only.', 'bad_request');
    claim(p, body.version);
    const from = STEPS.indexOf(body.to);
    const tomorrow = addDays(today(), 1);
    p.steps.forEach((s, i) => {
      if (i >= from && i < 5 && (s.step === body.to || s.state === 'done')) Object.assign(s, { state: 'todo', done_on: null, due_on: s.due_on < tomorrow ? tomorrow : s.due_on });
    });
    note(ig, p.id, { sent_back_to: body.to }, body.note);
    return postPage(ig, p.id);
  }],
  ['POST', '/instagram/ideas', ({ body, db }) => {
    const ig = ensure(db);
    if (!ig.ideas.some((i) => i.id === body.id)) ig.ideas.unshift({ ...body, store_id: null, archived: false, version: 1, updated_at: new Date().toISOString() });
    return { idea: clone(ig.ideas.find((i) => i.id === body.id)), history: [] };
  }],
  ['PATCH', '/instagram/ideas/:id', ({ params, body, db }) => {
    const ig = ensure(db);
    const idea = ig.ideas.find((i) => i.id === params.id);
    if (!idea) throw new DemoError(404, 'No such idea; reload the page.', 'not_found');
    if (Number(body.version) !== idea.version) throw new DemoError(409, 'This idea was changed by someone else a moment ago: reload to see it, then try again.', 'conflict');
    const { version, ...fields } = body; // eslint-disable-line no-unused-vars
    if (fields.archived === false && idea.engine_state === 'passed') fields.engine_state = null;
    Object.assign(idea, fields, { version: idea.version + 1, updated_at: new Date().toISOString() });
    return { idea: clone(idea), history: [] };
  }],
  ['PUT', '/instagram/lists', ({ body, db }) => {
    const ig = ensure(db);
    if (Number(body.lists_version) !== (ig.lists_version ?? 0)) throw new DemoError(409, 'The lists were saved by someone else a moment ago: reload them, then try again.', 'conflict');
    ig.lists_version = (ig.lists_version ?? 0) + 1;
    const current = frame(ig).lists;
    ig.lists = Object.fromEntries(Object.keys(LISTS).map((k) => [k, body[k] ?? current[k]]));
    if (body.lead_times) ig.lead_times = body.lead_times;
    if (body.days_off) ig.days_off = body.days_off;
    if (body.week_series) ig.week_series = body.week_series;
    if (body.step_people) ig.step_people = { ...usualPeople(ig), ...body.step_people };
    return frame(ig);
  }],
  ['POST', '/instagram/lists/open-steps', ({ body, db }) => {
    const ig = ensure(db);
    const chosen = onTeam(usualPeople(ig)[body.brand]);
    if (!Object.keys(chosen).length) throw new DemoError(400, 'Choose who usually does each step and press Save lists first.', 'bad_request');
    const waiting = ig.posts.filter((p) => p.brand === body.brand && !p.archived)
      .flatMap((p) => p.steps.filter((s) => s.state === 'todo' && !s.owner_id).map((s) => ({ post: p.id, s })));
    const mine = waiting.filter(({ s }) => chosen[s.step]);
    if (body.write) mine.forEach(({ s }) => { s.owner_id = chosen[s.step]; });
    return { brand: body.brand, steps: mine.length, posts: new Set(mine.map((m) => m.post)).size, others: waiting.length - mine.length, written: !!body.write };
  }],
];
