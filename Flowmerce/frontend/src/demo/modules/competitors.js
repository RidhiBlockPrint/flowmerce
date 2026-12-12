/**
 * Demo answers for CRO > Competitors and Creative Strategist > Competitor ads (owner, 10 Dec 2026). Every brand name,
 * website and figure here is made up (".invalid" addresses), so nothing can be read as a real competitor's speed.
 * Collections are created on first use, so an older browser snapshot keeps working without a version bump.
 */
import { DemoError, dayAgo, nextId } from '../util.js';

const GROUPS = {
  performance_d2c: 'D2C performance brands', home_textile: 'Home textile & bedding', home_lifestyle: 'Home & lifestyle D2C',
  premium_retail: 'Premium home retailers', block_print: 'Block print & table linen',
};
const OURS = [
  { key: 'ridhi', name: 'Ridhi', website: 'https://ridhi.demo.invalid', lcp: 2300, inp: 160, cls: 0.04 },
  { key: 'cpc', name: 'Cotton Print Club', website: 'https://cpc.demo.invalid', lcp: 2900, inp: 210, cls: 0.08 },
];
// [name, group, kind, competes_with, website, compare_speed, phone LCP ms] — invented brands.
const BRANDS = [
  ['Indigo Table Co', 'block_print', 'direct', 'both', 'https://indigo-table.demo.invalid', true, 2100],
  ['Saffron Linen House', 'block_print', 'direct', 'ridhi', 'https://saffron-linen.demo.invalid', true, 3400],
  ['Woodblock Weavers', 'block_print', 'direct', 'cpc', 'https://woodblock.demo.invalid', true, null],
  ['Quiet Quilt Studio', 'home_textile', 'inspiration', 'both', 'https://quiet-quilt.demo.invalid', true, 4600],
  ['Morning Bedding', 'home_textile', 'inspiration', 'both', '', false, null],
  ['Fern & Table', 'home_lifestyle', 'inspiration', 'both', 'https://fern-table.demo.invalid', false, null],
  ['Brightside Goods', 'performance_d2c', 'inspiration', 'both', '', false, null],
  ['Grand Home Hall', 'premium_retail', 'inspiration', 'both', '', false, null],
];
const AD_SEED = [
  [0, 'table_hosting', 'Set a table your guests will photograph', 'percent_off', 'video', 'table_linen', 48],
  [1, 'craft_story', 'Every print starts with a carved wooden block', 'no_offer', 'video', 'table_linen', 12],
  [3, 'price_and_value', 'Why pay designer prices for a quilt?', 'free_shipping', 'static_image', 'quilts', 75],
  [0, 'mix_and_match', 'Three prints, one table', 'gift_or_bundle', 'carousel', 'table_linen', 33],
  [5, 'aesthetic_mood', 'Slow mornings, soft cotton', 'no_offer', 'static_image', 'bedding', 6],
];
// Our own tagged ads, for the ours-vs-theirs shares.
const OUR_TAGS = [['craft_story', 'table_linen'], ['craft_story', 'quilts'], ['social_proof', 'quilts'], ['gift_idea', 'table_linen'],
  ['product_feature', 'bedding'], ['seasonal_moment', 'table_linen']];
const TAXONOMY = {
  hook_type: ['problem_solution', 'craft_story', 'social_proof', 'offer_discount', 'gift_idea', 'seasonal_moment', 'question', 'before_after',
    'product_feature', 'aesthetic_mood', 'price_and_value', 'table_hosting', 'mix_and_match', 'other'],
  format: ['static_image', 'carousel', 'video', 'other'],
  offer: ['percent_off', 'money_off', 'free_shipping', 'gift_or_bundle', 'buy_one_get_one', 'no_offer', 'other'],
  category: ['bedding', 'quilts', 'table_linen', 'kitchen_linen', 'cushion_covers', 'curtains', 'bath', 'apparel', 'accessories', 'other'],
};
const AD_FIELDS = ['competitor_id', 'ad_link', 'screenshot_path', 'first_seen', 'hook_type', 'hook_text', 'angle', 'proof', 'offer', 'cta',
  'format', 'category', 'landing_page', 'note'];
const PAGE_SIZE = 15;
const WEEKS = 8;

export function seed(db) {
  db.competitors = fresh();
}

function fresh() {
  const list = BRANDS.map(([name, group, kind, competes, website, compare, lcp], i) => ({
    id: `c${i + 1}`, name, playbook_group: group, kind, competes_with: competes, website: website || null, specialty: '',
    compare_speed: compare, active: true, updated_by: 'demo', updated_at: dayAgo(3), demo_lcp: lcp,
  }));
  const ads = { ridhi: [], cpc: [] };
  for (const brand of ['ridhi', 'cpc']) {
    AD_SEED.forEach(([c, hook, text, offer, format, category, days], i) => ads[brand].push({
      id: `a-${brand}-${i}`, competitor_id: list[c].id, ad_link: `https://ads.demo.invalid/${brand}/${i}`, screenshot_path: null,
      first_seen: dayAgo(days), hook_type: hook, hook_text: text, angle: '', proof: '', offer, cta: 'Shop now', format, category,
      landing_page: null, note: '', added_by: 'demo', added_at: `${dayAgo(i)}T10:00:00Z`,
    }));
  }
  return { list, ads };
}

const state = (db) => (db.competitors ??= fresh());
const storeOf = (brand) => {
  if (!['ridhi', 'cpc'].includes(brand)) throw new DemoError(400, `Unknown brand '${brand}'; expected one of cpc, ridhi.`, 'bad_request');
  return brand;
};

/* ------------------------------------------------------------------ CRO > Competitors */
const rate = (v, good, poor) => (v === null ? null : v <= good ? 'good' : v > poor ? 'poor' : 'needs_improvement');
const metric = (v, good, poor) => ({ p75: v, rating: rate(v, good, poor) });

function device(lcp, inp, cls) {
  if (lcp === null) return { status: 'no_data', message: '', period_end: null, lcp: metric(null), inp: metric(null), cls: metric(null) };
  return { status: 'ok', message: '', period_end: dayAgo(2), lcp: metric(lcp, 2500, 4000), inp: metric(inp, 200, 500), cls: metric(cls, 0.1, 0.25) };
}

function site({ key, name, website, ours, kind, competes_with, lcp, inp, cls }) {
  const status = !website ? 'no_website' : lcp === null ? 'no_data' : 'ok';
  const trend = lcp === null ? [] : Array.from({ length: WEEKS }, (_, w) => ({
    period_end: dayAgo(2 + 7 * (WEEKS - 1 - w)), lcp_ms: Math.round(lcp * (1 + 0.04 * Math.sin(w + lcp / 500))),
  }));
  return { key, name, website: website || null, ours, kind, competes_with, status, trend,
    devices: { phone: device(lcp, inp, cls), desktop: device(lcp === null ? null : Math.round(lcp * 0.6), inp === null ? null : Math.round(inp * 0.5), cls) } };
}

function speedView(db, brand) {
  const { list } = state(db);
  const brands = brand === 'all' ? ['ridhi', 'cpc'] : [storeOf(brand)];
  const ours = OURS.filter((o) => brands.includes(o.key)).map((o) => site({ ...o, ours: true }));
  const theirs = list.filter((c) => c.active && c.compare_speed && (c.competes_with === 'both' || brands.includes(c.competes_with)))
    .map((c) => site({ key: c.id, name: c.name, website: c.website, ours: false, kind: c.kind, competes_with: c.competes_with,
      lcp: c.demo_lcp ?? null, inp: c.demo_lcp ? Math.round(c.demo_lcp / 14) : null, cls: c.demo_lcp ? 0.06 : null }));
  return { brand, sites: [...ours, ...theirs], listed: list.length, key_set: true, last_checked: `${dayAgo(2)}T05:10:00Z` };
}

function saveCompetitor(db, id, body) {
  const { list } = state(db);
  const name = String(body.name ?? '').trim();
  if (!name) throw new DemoError(400, 'Give the brand a name.', 'bad_request');
  if (list.some((c) => c.id !== id && c.name.toLowerCase() === name.toLowerCase())) throw new DemoError(400, `${name} is already on the list.`, 'bad_request');
  const site = String(body.website ?? '').trim().toLowerCase().replace(/^https?:\/\//, '').split('/')[0];
  const row = { ...body, name, website: site ? `https://${site}` : null, updated_by: 'demo', updated_at: new Date().toISOString() };
  if (!id) { const made = { id: `c${nextId()}`, ...row }; list.push(made); return made; }
  const i = list.findIndex((c) => c.id === id);
  if (i < 0) throw new DemoError(404, 'That brand is not on the list any more.', 'not_found');
  list[i] = { ...list[i], ...row };
  return list[i];
}

/* ------------------------------------------------------------------ Creative > Competitor ads */
function shares(ours, theirs, field, compared) {
  const count = (rows) => rows.reduce((m, r) => (r[field] ? m.set(r[field], (m.get(r[field]) ?? 0) + 1) : m), new Map());
  const other = count(theirs);
  const mine = compared ? count(ours) : null;
  const n = (m) => [...m.values()].reduce((a, b) => a + b, 0);
  const values = [...new Set([...other.keys(), ...(mine?.keys() ?? [])])]
    .sort((a, b) => ((other.get(b) ?? 0) + (mine?.get(b) ?? 0)) - ((other.get(a) ?? 0) + (mine?.get(a) ?? 0)) || a.localeCompare(b));
  return values.map((v) => ({
    value: v, theirs: other.get(v) ?? 0, theirs_share: n(other) ? Math.round(((other.get(v) ?? 0) / n(other)) * 1000) / 1000 : 0,
    ours: mine ? (mine.get(v) ?? 0) : null, ours_share: mine && n(mine) ? Math.round(((mine.get(v) ?? 0) / n(mine)) * 1000) / 1000 : null,
  }));
}

function adsView(db, query) {
  const brand = storeOf(query.brand || 'ridhi');
  const { list, ads } = state(db);
  const page = Math.max(0, Number(query.page) || 0);
  const named = (a) => ({ ...a, competitor: (({ name, playbook_group, kind }) => ({ name, playbook_group, kind }))(list.find((c) => c.id === a.competitor_id) ?? {}) });
  const rows = [...ads[brand]].sort((a, b) => b.added_at.localeCompare(a.added_at));
  const ours = OUR_TAGS.map(([hook_type, category]) => ({ hook_type, category }));
  return { brand, ads: rows.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE).map(named), total: rows.length, page, page_size: PAGE_SIZE,
    shares: { hook_type: shares(ours, rows, 'hook_type', true), offer: shares(ours, rows, 'offer', false),
      format: shares(ours, rows, 'format', false), category: shares(ours, rows, 'category', true) },
    counts: { ours: ours.length, theirs: rows.length } };
}

function saveAd(db, query, id, body) {
  const brand = storeOf(query.brand || 'ridhi');
  const { ads } = state(db);
  const link = String(body.ad_link ?? '').trim();
  if (!/^https:\/\//.test(link)) throw new DemoError(400, 'Paste the ad’s link, starting with https://.', 'bad_request');
  if (!body.competitor_id) throw new DemoError(400, 'Choose the competitor.', 'bad_request');
  if (ads[brand].some((a) => a.id !== id && a.ad_link === link)) throw new DemoError(400, `This ad (${link}) is already in the log.`, 'bad_request');
  const row = Object.fromEntries(AD_FIELDS.map((k) => [k, body[k] === '' ? null : body[k] ?? null]));
  if (!id) { const made = { id: `a${nextId()}`, ...row, added_by: 'demo', added_at: new Date().toISOString() }; ads[brand].push(made); return made; }
  const i = ads[brand].findIndex((a) => a.id === id);
  if (i < 0) throw new DemoError(404, 'That ad is not in the log any more.', 'not_found');
  ads[brand][i] = { ...ads[brand][i], ...row };
  return ads[brand][i];
}

export const routes = [
  ['GET', '/cro/competitors', ({ query, db }) => speedView(db, query.brand || 'ridhi')],
  ['GET', '/cro/competitors/list', ({ db }) => ({ competitors: state(db).list, groups: GROUPS })],
  ['POST', '/cro/competitors', ({ body, db }) => saveCompetitor(db, null, body)],
  ['PATCH', '/cro/competitors/:id', ({ params, body, db }) => saveCompetitor(db, params.id, body)],
  ['GET', '/creative/taxonomy', () => TAXONOMY],
  ['GET', '/creative/competitor-ads', ({ query, db }) => adsView(db, query)],
  ['GET', '/creative/competitor-ads/competitors', ({ query, db }) => {
    const brand = storeOf(query.brand || 'ridhi');
    return { brand, competitors: state(db).list.filter((c) => c.active && (c.competes_with === 'both' || c.competes_with === brand))
      .map(({ id, name, playbook_group, kind }) => ({ id, name, playbook_group, kind })) };
  }],
  ['POST', '/creative/competitor-ads/screenshot', () => {
    throw new DemoError(400, 'The demo keeps no pictures: log the ad without a screenshot.', 'bad_request');
  }],
  ['POST', '/creative/competitor-ads', ({ query, body, db }) => saveAd(db, query, null, body)],
  ['PATCH', '/creative/competitor-ads/:id', ({ query, params, body, db }) => saveAd(db, query, params.id, body)],
];
