/**
 * Demo answers for Instagram > Creators and Collaborations (owner, 17 Dec 2026; docs/plans/instagram-creators.md), in
 * the shapes the server sends (backend modules/instagram/creator_service.py and collab_service.py). Made-up creators
 * with made-up handles; dates are relative to today. A simplified copy of the server's rules (score, red flags, what
 * is due next), enough to show the screens: the real rules and their tests are the server's. Registered before
 * instagram.js so Today can add its Creators group to that module's answer. Created on first use, so an older
 * browser snapshot keeps working without a version bump.
 */
import { DemoError, clone, dayAgo } from '../util.js';
import { routes as postRoutes } from './instagram.js';
import { codeSales, roundGiftsOf } from './instagramGiftResults.js';
import { addressLinkOf } from './instagramGifts.js';

const GATES = [['public_account', 'Public account'], ['us_audience', 'Mostly US audience'], ['no_fake_growth', 'No bought followers'], ['recent_post', 'Posted in the last 30 days']];
const CRITERIA = [['look_fit', 'Look fits our prints', 25], ['audience_fit', 'Audience fits', 20], ['engagement', 'Real engagement', 20], ['reels', 'Reels that get seen', 15],
  ['content', 'Content quality', 10], ['disclosure', 'Discloses gifts', 5], ['not_oversponsored', 'Not over-sponsored', 5]];
const FLAGS = [['follower_jump', 'Sudden follower jump'], ['generic_comments', 'Generic comments'], ['wrong_country', 'Audience mostly outside the US']];
const STAGES = [['shortlisted', 'Shortlisted'], ['warming_up', 'Warming up'], ['contacted', 'Contacted'], ['follow_up_1', 'Follow-up 1'], ['follow_up_2', 'Follow-up 2'],
  ['agreed', 'Agreed'], ['declined', 'Declined'], ['no_reply', 'No reply'], ['print_chosen', 'Print chosen'], ['gift_sent', 'Gift sent'], ['arrival_checked', 'Arrival checked'],
  ['reminder_1', 'Reminder 1'], ['reminder_2', 'Reminder 2'], ['posted', 'Posted'], ['not_posted', 'Not posted'], ['reshared', 'Reshared'], ['rights_asked', 'Rights asked'],
  ['rights_given', 'Rights given'], ['rights_refused', 'Rights refused'], ['closed', 'Closed']];
const GROUPS = { reaching: ['shortlisted', 'warming_up', 'contacted', 'follow_up_1', 'follow_up_2'], agreed: ['agreed', 'print_chosen'],
  gifted: ['gift_sent', 'arrival_checked', 'reminder_1', 'reminder_2'], posted: ['posted', 'reshared', 'rights_asked', 'rights_given', 'rights_refused'],
  closed: ['declined', 'no_reply', 'not_posted', 'closed'] };
const LISTS = {
  niche: [['home_decor', 'Home decor'], ['hosting', 'Hosting and tablescapes'], ['interiors', 'Interiors'], ['slow_living', 'Slow living']],
  found_via: [['hashtag', 'Hashtag'], ['tagged_us', 'Tagged us'], ['competitor', 'Works with a similar brand'], ['customer', 'Our customer']],
  channel: [['email', 'Email'], ['dm', 'Instagram DM']],
};
const TIMINGS = { warm_up_days: 7, follow_up_1_days: 4, follow_up_2_days: 7, arrival_check_days: 7, content_due_days: 28, reminder_gap_days: 7, recheck_days: 90, code_window_days: 60 };
const THRESHOLDS = { engagement_min: 0.002, engagement_min_followers: 50000, views_min: 0.02, numbers_max_age_days: 30, sponsored_max: 50 };
const TEMPLATES = {
  first_message: 'Hi {name}, we loved {post you liked}. We make hand block-printed home textiles at {brand}, and we would love to send you {product} as a gift, with no obligation to post. Would you like one?',
  follow_up: 'Hi {name}, just checking you saw our note about {product}. No pressure at all.',
  agreement: 'Thank you, {name}! We send you {product} as a gift. Posting is optional. If you post, please disclose it (#gifted) and switch on the Paid partnership label. Your honest opinion matters. May we reshare with credit? Ads only through your partnership-ad code, at no fee.',
  brief: 'Brief for {name}\nWhat we send: {product}, a gift. Posting is optional.\nDisclose it (#gifted), Paid partnership label on. Honest opinion. Reshare with credit. Partnership-ad code, no fee.',
  arrival_check: 'Hi {name}, has {product} arrived safely?',
};
// [handle, name, brands, followers, likes, comments, reel views, sponsored %, ratings, decision, gates all pass]
const CREATORS = [
  ['linen.and.light', 'Maya (demo)', 'both', 24000, 610, 42, 3800, 10, [5, 4, 4, 3, 4, 5, 5], 'proceed', true],
  ['tablescape.tales', 'Jo (demo)', 'ridhi', 61000, 90, 8, 900, 60, [4, 3, 1, 1, 3, 2, 1], 'conditional', false],
  ['slow.sunday.home', '', 'cpc', 8200, 400, 31, 1500, 0, [], 'found', false],
];

const today = () => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
const addDays = (iso, n) => { const d = new Date(`${iso}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const uuid = (n) => `e${String(n).padStart(7, '0')}-0000-4000-8000-000000000000`;
const handler = (method, path) => postRoutes.find(([m, p]) => m === method && p === path)[2];

function ensure(db) {
  if (db.instagramCreators) return db.instagramCreators;
  const creators = CREATORS.map(([handle, name, brands, followers, likes, comments, views, sponsored, ratings, decision, pass], i) => ({
    id: uuid(i + 1), handle, display_name: name, region: '', brands, niche_tags: ['home_decor'], found_via: 'hashtag', contact_channel: 'dm', contact_email: '',
    follows_us: i === 0, is_customer: false, owner_id: null, notes: '', past_partners: '', decision, decision_note: '', recheck_on: decision === 'proceed' ? addDays(today(), 80) : '',
    gates: Object.fromEntries(GATES.map(([k], j) => [k, pass ? 'pass' : j === 1 ? 'unknown' : 'pass'])),
    ratings: Object.fromEntries(ratings.map((r, j) => [CRITERIA[j][0], r])), red_flag_ticks: [], do_not_work: false, do_not_work_reason: null,
    followers, median_likes: likes, median_comments: comments, median_reel_views: views, sponsored_share: sponsored, audience_us_share: 70,
    numbers_read_at: dayAgo(i * 20), archived: false, version: 1, updated_at: dayAgo(i),
  }));
  const collabs = [
    { id: uuid(101), creator_id: creators[0].id, brand: 'ridhi', round: 1, stages: { shortlisted: { on: dayAgo(40) }, contacted: { on: dayAgo(35) }, agreed: { on: dayAgo(30) }, gift_sent: { on: dayAgo(25) }, arrival_checked: { on: dayAgo(18) }, posted: { on: dayAgo(5) } },
      discount_code: 'MAYA15', gift_cost_cents: 2450, products: [{ id: 'indigo-quilt', title: 'Indigo Paisley Quilt' }], posted_url: 'https://www.instagram.com/p/DEMO1/' },
    { id: uuid(102), creator_id: creators[0].id, brand: 'cpc', round: 1, stages: { shortlisted: { on: dayAgo(12) }, contacted: { on: dayAgo(5) } } },
    { id: uuid(103), creator_id: creators[1].id, brand: 'ridhi', round: 1, stages: { shortlisted: { on: dayAgo(20) }, agreed: { on: dayAgo(15) }, gift_sent: { on: dayAgo(12) } }, products: [] },
  ].map((r) => ({ owner_id: null, channel: 'dm', products: [], discount_code: null, gift_cost_cents: null, content_due_on: null, posted_url: null, posted_format: null, content_file_url: null,
    disclosure_ok: false, partnership_label_ok: false, ad_code_received: false, not_posted_reason: null, reshare_post_id: null, rights_until: null, close_outcome: null,
    notes: null, archived: false, version: 1, updated_at: dayAgo(1), ...r }));
  db.instagramCreators = { creators, collabs, history: [], version: 0, weights: Object.fromEntries(CRITERIA.map(([k, , w]) => [k, w])),
    thresholds: { ...THRESHOLDS }, timings: { ...TIMINGS }, templates: { ...TEMPLATES }, lists: null };
  return db.instagramCreators;
}

export function seed(db) { ensure(db); }

function frame(db) {
  const cw = ensure(db);
  const base = handler('GET', '/instagram/lists')({ db });
  const lists = cw.lists ?? Object.fromEntries(Object.entries(LISTS).map(([k, rows]) => [k, rows.map(([key, label]) => ({ key, label, colour: null }))]));
  return { ...base, lists: { ...base.lists, ...lists }, weights: cw.weights, thresholds: cw.thresholds, timings: cw.timings, templates: cw.templates,
    creator_lists_version: cw.version, gates: GATES.map(([key, label]) => ({ key, label })), criteria: CRITERIA.map(([key, label]) => ({ key, label })),
    flags: FLAGS.map(([key, label]) => ({ key, label })), stages: STAGES.map(([key, label]) => ({ key, label })), groups: Object.keys(GROUPS) };
}

function creatorView(c, f) {
  const rated = Object.entries(c.ratings ?? {}).filter(([, r]) => r !== '' && r !== null);
  const score = rated.length ? Math.round(rated.reduce((n, [k, r]) => n + (r / 5) * f.weights[k], 0)) : null;
  const engagement = c.followers ? (c.median_likes + c.median_comments) / c.followers : null;
  const views = c.followers ? c.median_reel_views / c.followers : null;
  const warnings = [];
  if (engagement !== null && c.followers >= f.thresholds.engagement_min_followers && engagement < f.thresholds.engagement_min) warnings.push({ key: 'low_engagement', text: 'Engagement is low for the follower count.' });
  if (views !== null && views < f.thresholds.views_min) warnings.push({ key: 'low_views', text: 'Reels are seen by few followers.' });
  if (c.sponsored_share > f.thresholds.sponsored_max) warnings.push({ key: 'over_sponsored', text: 'More than half the posts are sponsored.' });
  for (const k of c.red_flag_ticks ?? []) warnings.push({ key: k, text: FLAGS.find(([f2]) => f2 === k)?.[1] ?? k });
  const states = GATES.map(([k]) => c.gates?.[k] ?? 'unknown');
  const allowed = states.includes('fail') ? ['found', 'drop'] : states.includes('unknown') ? ['found', 'conditional', 'drop'] : ['found', 'proceed', 'conditional', 'drop'];
  return { ...clone(c), score, engagement, views, warnings, allowed };
}

function stageOf(stages) {
  const dated = STAGES.map(([k]) => k).filter((k) => stages[k]?.on);
  return dated.length ? dated.sort((a, b) => stages[a].on.localeCompare(stages[b].on) || STAGES.findIndex(([k]) => k === a) - STAGES.findIndex(([k]) => k === b)).pop() : 'shortlisted';
}

function collabView(r, cw, f) {
  const c = cw.creators.find((x) => x.id === r.creator_id);
  const sent = r.stages.gift_sent?.on;
  const due = r.content_due_on || (sent ? addDays(sent, f.timings.content_due_days) : null);
  const next = [];
  const done = (k) => r.stages[k];
  if (done('contacted') && !['agreed', 'declined', 'no_reply', 'gift_sent'].some(done) && !done('follow_up_1')) next.push({ kind: 'follow_up_1', label: 'Follow up with', due_on: addDays(done('contacted').on, f.timings.follow_up_1_days) });
  if (sent && !done('arrival_checked') && !done('posted')) next.push({ kind: 'arrival_checked', label: 'Did the gift arrive? Ask', due_on: addDays(sent, f.timings.arrival_check_days) });
  if (due && !done('posted') && !done('not_posted')) next.push({ kind: 'content_due', label: 'Content due from', due_on: due });
  return { ...clone(r), stage: stageOf(r.stages), handle: c?.handle ?? null, creator: c ? { handle: c.handle, display_name: c.display_name, do_not_work: c.do_not_work } : null,
    content_due: due, content_due_by_hand: !!r.content_due_on, next };
}

function codeOf(r, f) {
  if (!r.discount_code) return null;
  const sent = r.stages.gift_sent?.on;
  if (!sent) return null;
  return { ...codeSales(r), currency: 'USD', available: true,
    window: [sent, addDays(sent, f.timings.code_window_days - 1)] };
}

// A short copy of the server's round_steps.py: the six steps, the next press and the likeliest others.
const LINE = [['shortlisted', 'Shortlisted'], ['contacted', 'Contacted'], ['agreed', 'Agreed'], ['gift_sent', 'Gift sent'], ['posted', 'Posted'], ['closed', 'Closed']];
const PLACE = { warming_up: 'shortlisted', follow_up_1: 'contacted', follow_up_2: 'contacted', print_chosen: 'agreed', arrival_checked: 'gift_sent', reminder_1: 'gift_sent', reminder_2: 'gift_sent',
  reshared: 'posted', rights_asked: 'posted', rights_given: 'posted', rights_refused: 'posted' };
const ENDED = { declined: 'agreed', no_reply: 'agreed', not_posted: 'posted' };

function stepsOf(view) {
  const on = { today: true };
  const press = (key, label, more = {}) => ({ key, label, opens: null, message: null, saves: { stages: { [key]: on } }, ...more });
  const close = (outcome, label) => ({ key: `close_${outcome}`, label, opens: null, saves: { close_outcome: outcome } });
  const yes = (label) => press('agreed', label, { saves: { stages: { agreed: on, declined: null, no_reply: null } } });
  const posted = (label) => press('posted', label, { opens: 'link', saves: { stages: { posted: on, not_posted: null } } });
  const now = PLACE[view.stage] ?? view.stage;
  const at = LINE.findIndex(([k]) => k === (ENDED[now] ?? now));
  const followUp = press('follow_up_1', 'I followed up', { message: 'follow_up' });
  const lateFor = (kind) => view.next.some((n) => n.kind === kind && n.due_on <= today());
  const choices = {
    shortlisted: [press('contacted', 'I messaged them', { message: 'first_message' }), press('agreed', 'They already said yes', { saves: { stages: { contacted: on, agreed: on } } })],
    contacted: lateFor('follow_up_1') ? [followUp, yes('They said yes'), press('declined', 'They said no')] : [yes('They said yes'), press('declined', 'They said no')],
    agreed: [{ key: 'send_gift', label: 'Send the gift', opens: 'gift', message: 'agreement', saves: null }, press('gift_sent', 'Already sent another way')],
    gift_sent: [...(lateFor('arrival_checked') ? [press('arrival_checked', 'The gift arrived', { message: 'arrival_check' })] : []), posted('They posted'), press('not_posted', 'They will not post')],
    posted: [close('repeat', 'Close, work together again'), close('one_off', 'Close as one-off')],
    not_posted: [close('one_off', 'Close as one-off'), posted('They posted after all')],
    declined: [yes('They said yes after all')], no_reply: [yes('They said yes after all')], closed: [],
  }[now];
  const path = LINE.map(([key, label], i) => {
    const day = view.stages[i === at ? now : key]?.on ?? null;
    return { key, label: i === at && ENDED[now] ? STAGES.find(([k]) => k === now)[1] : label, on: day, state: i === at ? 'current' : i > at ? 'later' : day ? 'done' : 'skipped' };
  });
  return { path, main: choices[0] ?? null, others: choices.slice(1) };
}

const historyOf = (cw, id) => cw.history.filter((h) => h.entity_id === id);
const note = (cw, entity, id, change) => cw.history.unshift({ entity, entity_id: id, change, note: null, by_user: 'demo@flowmerce.invalid', at: new Date().toISOString() });
const forBrand = (brand) => (x) => !brand || brand === 'all' || x.brand === brand || x.brands === brand || x.brands === 'both';

function creatorPage(db, id) {
  const cw = ensure(db);
  const f = frame(db);
  const c = cw.creators.find((x) => x.id === id);
  if (!c) throw new DemoError(404, 'No such creator: it may have been forgotten; reload the page.', 'not_found');
  return { ...f, creator: creatorView(c, f), rounds: cw.collabs.filter((r) => r.creator_id === id).map((r) => collabView(r, cw, f)), history: historyOf(cw, id) };
}

function collabPage(db, id) {
  const cw = ensure(db);
  const f = frame(db);
  const r = cw.collabs.find((x) => x.id === id);
  if (!r) throw new DemoError(404, 'No such gift round; reload the page.', 'not_found');
  const view = collabView(r, cw, f);
  return { ...f, collab: { ...view, code: codeOf(r, f), steps: stepsOf(view) }, address_link: addressLinkOf(db, id), gifts: roundGiftsOf(db, r), history: historyOf(cw, id) };
}

function claim(record, version, who) {
  if (Number(version) !== record.version) throw new DemoError(409, `${who} was changed by someone else a moment ago: reload to see it, then try again.`, 'conflict');
  record.version += 1;
  record.updated_at = new Date().toISOString();
}

function results(cw, f, brand, days) {
  const first = addDays(f.today, -(days - 1));
  const mine = cw.collabs.map((r) => collabView(r, cw, f)).filter((r) => forBrand(brand)(r) && r.stages.gift_sent?.on >= first);
  const figures = (rows) => ({ gifts: rows.length, posts: rows.filter((r) => r.stages.posted).length,
    code_orders: rows.reduce((n, r) => n + (codeOf(r, f)?.orders ?? 0), 0), net: { USD: rows.reduce((n, r) => n + (codeOf(r, f)?.net_cents ?? 0), 0) },
    cost_cents: rows.reduce((n, r) => n + (r.gift_cost_cents ?? 0), 0), costed_posts: rows.filter((r) => r.gift_cost_cents !== null && r.stages.posted).length,
    costed_rounds: rows.filter((r) => r.gift_cost_cents !== null).length });
  const brands = (brand && brand !== 'all' ? [brand] : ['ridhi', 'cpc']);
  const byCreator = [...new Set(mine.map((r) => r.creator_id))].map((id) => {
    const rows = mine.filter((r) => r.creator_id === id);
    const fig = figures(rows);
    const c = cw.creators.find((x) => x.id === id);
    const engagement = c?.followers && c.median_likes !== null && c.median_comments !== null ? (c.median_likes + c.median_comments) / c.followers : null;
    return { creator_id: id, handle: rows[0].handle, label: id ? null : 'Removed creator', rounds: rows.length, posts: fig.posts, code_orders: fig.code_orders, net: fig.net,
      rights_given: rows.filter((r) => r.stages.rights_given).length, engagement };
  }).sort((a, b) => (b.code_orders - a.code_orders) || (b.posts - a.posts) || ((b.engagement ?? -1) - (a.engagement ?? -1)));
  return { days, first, last: f.today, sales_available: true, brands: Object.fromEntries(brands.map((b) => [b, figures(mine.filter((r) => r.brand === b))])), creators: byCreator };
}

/** Weekly outreach, as collab_service.outreach_weeks_page answers it (outreach_weeks.py has the real rules). */
function outreachWeeks(cw, brand) {
  const now = today();
  const monday = addDays(now, -((new Date(`${now}T12:00:00Z`).getUTCDay() + 6) % 7));
  const starts = Array.from({ length: 8 }, (_, i) => addDays(monday, -7 * i));
  const empty = (first, last) => ({ first, last, outreach: 0, outreach_new: 0, outreach_returning: 0, agreed: 0, gifts: 0, posted: 0 });
  const withConversion = (w) => ({ ...w, conversion: w.outreach ? w.agreed / w.outreach : null });
  const brands = brand && brand !== 'all' ? [brand] : ['ridhi', 'cpc'];
  return { today: now, read_all: true, brands: Object.fromEntries(brands.map((b) => {
    const weeks = starts.map((s) => empty(s, addDays(s, 6)));
    for (const r of cw.collabs.filter((x) => x.brand === b)) {
      for (const [figure, stage] of [['outreach', 'contacted'], ['agreed', 'agreed'], ['gifts', 'gift_sent'], ['posted', 'posted']]) {
        const w = weeks.find((x) => r.stages[stage]?.on >= x.first && r.stages[stage]?.on <= x.last);
        if (!w) continue;
        w[figure] += 1;
        if (figure === 'outreach') w[r.round > 1 ? 'outreach_returning' : 'outreach_new'] += 1;
      }
    }
    const total = empty(starts[7], weeks[0].last);
    for (const w of weeks) for (const k of Object.keys(total)) if (typeof total[k] === 'number') total[k] += w[k];
    return [b, { weeks: weeks.map(withConversion), total: withConversion(total) }];
  })) };
}

function reminders(db, brand) {
  const cw = ensure(db);
  const f = frame(db);
  const t = f.today;
  const items = cw.collabs.filter((r) => !r.archived && forBrand(brand)(r)).flatMap((r) => {
    const v = collabView(r, cw, f);
    return v.next.map((n) => ({ ...n, collab_id: r.id, creator_id: r.creator_id, handle: v.handle, brand: r.brand, owner_id: r.owner_id }));
  }).filter((x) => x.due_on <= addDays(t, 7));
  return { late: items.filter((x) => x.due_on < t), today: items.filter((x) => x.due_on === t), week: items.filter((x) => x.due_on > t) };
}

const BOOLS = ['follows_us', 'is_customer', 'archived', 'disclosure_ok', 'partnership_label_ok', 'ad_code_received'];

export const routes = [
  ['GET', '/instagram/today', (ctx) => ({ ...handler('GET', '/instagram/today')(ctx), creators: reminders(ctx.db, ctx.query.brand) })],
  ['GET', '/instagram/creator-work/creators', ({ query, db }) => {
    const cw = ensure(db);
    const f = frame(db);
    const find = (query.q ?? '').toLowerCase().replace(/^@/, '');
    const rows = cw.creators.filter((c) => c.archived === (query.archived === '1') && forBrand(query.brand)(c) && c.handle.includes(find)
      && (!query.decision || (query.decision === 'do_not_work' ? c.do_not_work : c.decision === query.decision && !c.do_not_work)));
    return { ...f, creators: rows.map((c) => creatorView(c, f)), total: rows.length, page: 0 };
  }],
  ['GET', '/instagram/creator-work/creators/:id', ({ params, db }) => creatorPage(db, params.id)],
  ['POST', '/instagram/creator-work/creators', ({ body, db }) => {
    const cw = ensure(db);
    const handle = String(body.handle ?? '').trim().replace(/^@/, '').toLowerCase();
    if (!/^[a-z0-9._]{1,30}$/.test(handle)) throw new DemoError(400, "Give the creator's Instagram handle (letters, digits, dots, underscores).", 'bad_request');
    const same = cw.creators.find((c) => c.handle === handle);
    if (same && same.id !== body.id) throw new DemoError(400, `@${handle} is already on the list: open them there.`, 'bad_request');
    if (!same) {
      cw.creators.unshift({ ...clone(cw.creators[2]), id: body.id, handle, display_name: body.display_name ?? '', brands: body.brands ?? 'both', found_via: body.found_via || null,
        followers: null, median_likes: null, median_comments: null, median_reel_views: null, sponsored_share: null, numbers_read_at: null, ratings: {}, gates: {},
        decision: 'found', recheck_on: '', version: 1 });
      note(cw, 'creator', body.id, { created: true });
    }
    return creatorPage(db, body.id);
  }],
  ['PATCH', '/instagram/creator-work/creators/:id', ({ params, body, db }) => {
    const cw = ensure(db);
    const c = cw.creators.find((x) => x.id === params.id);
    if (!c) throw new DemoError(404, 'No such creator; reload the page.', 'not_found');
    claim(c, body.version, `@${c.handle}`);
    const { version, ...fields } = body; // eslint-disable-line no-unused-vars
    for (const k of ['followers', 'median_likes', 'median_comments', 'median_reel_views', 'sponsored_share', 'audience_us_share']) {
      if (k in fields) { fields[k] = fields[k] === '' ? null : Number(String(fields[k]).replace(/,/g, '')); fields.numbers_read_at = today(); }
    }
    if (fields.do_not_work) Object.assign(fields, { display_name: '', contact_email: '', notes: '', followers: null, decision: 'drop' });
    Object.assign(c, fields);
    BOOLS.forEach((k) => { if (k in fields) c[k] = !!fields[k]; });
    note(cw, 'creator', c.id, Object.fromEntries(Object.keys(body).filter((k) => k !== 'version').map((k) => [k, true])));
    return creatorPage(db, c.id);
  }],
  ['POST', '/instagram/creator-work/creators/:id/forget', ({ params, body, db }) => {
    const cw = ensure(db);
    const c = cw.creators.find((x) => x.id === params.id);
    if (String(body.handle ?? '').replace(/^@/, '').toLowerCase() !== c?.handle) throw new DemoError(400, `Type the handle @${c?.handle} to confirm Forget.`, 'bad_request');
    cw.creators = cw.creators.filter((x) => x.id !== c.id);
    cw.collabs.filter((r) => r.creator_id === c.id).forEach((r) => Object.assign(r, { creator_id: null, notes: null, posted_url: null, content_file_url: null, discount_code: null, channel: null }));
    cw.history = cw.history.filter((h) => h.entity_id !== c.id);
    return { forgotten: c.id, rounds_kept: 0 };
  }],
  ['GET', '/instagram/creator-work/collabs', ({ query, db }) => {
    const cw = ensure(db);
    const f = frame(db);
    const stages = query.group ? GROUPS[query.group] : Object.entries(GROUPS).filter(([g]) => g !== 'closed').flatMap(([, s]) => s);
    const rows = cw.collabs.map((r) => collabView(r, cw, f)).filter((r) => !r.archived && forBrand(query.brand)(r) && stages.includes(r.stage));
    return { ...f, collabs: rows, total: rows.length, page: 0, group: query.group ?? '', results: results(cw, f, query.brand, Number(query.period) || 90) };
  }],
  // Before the one-round address, as on the server (api.py), so "weeks" is never read as a round id.
  ['GET', '/instagram/creator-work/collabs/weeks', ({ query, db }) => outreachWeeks(ensure(db), query.brand)],
  ['GET', '/instagram/creator-work/collabs/:id', ({ params, db }) => collabPage(db, params.id)],
  ['POST', '/instagram/creator-work/collabs', ({ body, db }) => {
    const cw = ensure(db);
    if (!cw.collabs.some((r) => r.id === body.id)) {
      const round = cw.collabs.filter((r) => r.creator_id === body.creator_id && r.brand === body.brand).length + 1;
      cw.collabs.push({ ...clone(cw.collabs[1]), id: body.id, creator_id: body.creator_id, brand: body.brand, round, stages: { shortlisted: { on: today() } }, version: 1 });
      note(cw, 'collab', body.id, { created: round });
    }
    return collabPage(db, body.id);
  }],
  ['PATCH', '/instagram/creator-work/collabs/:id', ({ params, body, db }) => {
    const cw = ensure(db);
    const r = cw.collabs.find((x) => x.id === params.id);
    if (!r) throw new DemoError(404, 'No such gift round; reload the page.', 'not_found');
    claim(r, body.version, 'This gift round');
    const { version, stages, gift_cost, ...fields } = body; // eslint-disable-line no-unused-vars
    if (stages) for (const [k, v] of Object.entries(stages)) { if (v === null) delete r.stages[k]; else r.stages[k] = v.today ? { on: today() } : v; }
    if (fields.posted_url && !r.stages.posted && !('posted' in (stages ?? {}))) r.stages.posted = { on: today() };
    if (fields.close_outcome && !r.stages.closed && !('closed' in (stages ?? {}))) r.stages.closed = { on: today() };
    if (gift_cost !== undefined) r.gift_cost_cents = gift_cost === '' ? null : Math.round(Number(gift_cost) * 100);
    Object.assign(r, fields);
    note(cw, 'collab', r.id, stages ? { stages: Object.keys(stages) } : Object.fromEntries(Object.keys(fields).map((k) => [k, true])));
    return collabPage(db, r.id);
  }],
  ['POST', '/instagram/creator-work/collabs/:id/reshare', ({ params, body, db }) => {
    const cw = ensure(db);
    const r = cw.collabs.find((x) => x.id === params.id);
    const handle = cw.creators.find((c) => c.id === r.creator_id)?.handle;
    handler('POST', '/instagram/posts')({ db, body: { id: body.post_id, brand: r.brand, title: `Reshare @${handle}'s post`, format: body.format || 'reel', purpose: 'community', publish_day: body.publish_day } });
    r.reshare_post_id = body.post_id;
    r.version += 1;
    note(cw, 'collab', r.id, { reshare: true });
    return collabPage(db, r.id);
  }],
  ['GET', '/instagram/creator-work/lists', ({ db }) => ({ ...frame(db), template_warnings: Object.fromEntries(Object.keys(TEMPLATES).map((k) => [k, []])) })],
  ['PUT', '/instagram/creator-work/lists', ({ body, db }) => {
    const cw = ensure(db);
    if (Number(body.creator_lists_version) !== cw.version) throw new DemoError(409, 'The creator lists were saved by someone a moment ago: reload, then try again.', 'conflict');
    if (body.weights && Object.values(body.weights).reduce((n, w) => n + w, 0) !== 100) throw new DemoError(400, 'The weights must add up to 100.', 'bad_request');
    cw.version += 1;
    const current = frame(db).lists;
    cw.lists = Object.fromEntries(Object.keys(LISTS).map((k) => [k, body[k] ?? current[k]]));
    for (const k of ['weights', 'thresholds', 'timings', 'templates']) if (body[k]) cw[k] = { ...cw[k], ...body[k] };
    return { ...frame(db), template_warnings: Object.fromEntries(Object.keys(TEMPLATES).map((k) => [k, []])) };
  }],
];
