/**
 * Demo module: Ads (Meta Ads + Google Ads). Everything here is synthetic: invented campaigns, ads, search terms and
 * daily figures, sized like a real account so the screens can be judged. No real ad account, name or number is in
 * this file, because the demo data ships inside the web app's public files.
 * It answers the /api/ads/... calls the Python module will answer later (docs/plans/ads-module.md), with the same
 * response shapes. Only used when NEXT_PUBLIC_FLOWMERCE_DATA_SOURCE=demo.
 *
 * Daily figures are not stored: every figure is a fixed function of (ad or campaign, calendar day), so the same day
 * always shows the same numbers and the browser snapshot stays small. Money is in US dollars. Ridhi's Meta account is
 * billed in rupees; its figures are converted with the rate on the Rules tab, so changing the rate moves them.
 *
 * Collection `db.ads` holds only what a person can change:
 *   rules:   { ridhi|cpc: { fx_rate, fx_from, goal_daily_sales, bulk_order_min, ...thresholds } }
 *   status:  { ridhi|cpc: { [actionId]: 'done' | 'skipped' } }   (an action with no entry is open)
 *   history: [{ id, brand, action_id, title, status, by, at }]   newest first
 */
import { DemoError, hoursAgo } from '../util.js';

const DAY = 864e5;
// About 13 months of sample days (7 Dec 2026), as the CRO demo: the Overview's Month strip shows 12 months and the first
// needs the month before it. With 90 days it showed only 3 months.
const HISTORY_DAYS = 400;
const BASE_FX = 88;
const PLATFORMS = ['all', 'meta', 'google'];

const ACCOUNTS = {
  ridhi: { meta: { name: 'Demo Ridhi (Meta)', currency: 'INR', timezone: 'Asia/Kolkata' }, google: { name: 'Demo Ridhi (Google Ads)', currency: 'USD', timezone: 'Asia/Kolkata' } },
  cpc: { meta: { name: 'Demo CPC (Meta)', currency: 'USD', timezone: 'America/Chicago' }, google: { name: 'Demo CPC (Google Ads)', currency: 'USD', timezone: 'America/Chicago' } },
};

export const DEFAULT_RULES = {
  fx_rate: BASE_FX, goal_daily_sales: 20000, bulk_order_min: 1500,
  target_roas: 2.2, target_mer: 2.5, mer_floor: 2.2, break_even_mer: 3.0, // break-even: owner, 11 Dec 2026
  gate_green_3d: 2.2, gate_green_7d: 2.0, gate_red: 1.8,
  budget_up_7d: 2.2, budget_up_3d: 1.8, budget_down_7d: 1.6, budget_down_3d: 1.4, budget_step_pct: 20,
  test_spend: 110, proven_spend: 220, stop_roas: 1.5, scale_roas: 2.2, scale_3d_roas: 1.8, scale_min_purchases: 5,
  graduate_min_purchases: 3, cbo_min_ads: 4, cbo_max_ads: 8, move_cbo_purchases: 8, move_cbo_roas: 1.9, max_offer_pct: 70,
  segment_spend_x: 1.5, segment_weak_pct: 50, // Audiences (team feedback, 12 Dec 2026)
  scale_set_min_ads: 3, fresh_ad_days: 30, page_load_min_clicks: 30, page_load_min_pct: 70, // Checks (point 7, 12 Dec 2026)
  // The media buyer's sheet (owner, 9 Dec 2026): judging a test, copy tests and audience tests (cards on Today).
  win_roas: 2.2, extend_roas: 1.8, extend_days: 2,
  copy_winner_purchases: 20, copy_test_days: 3, copy_min_purchases: 5,
  audience_min_purchases: 30, audience_min_roas: 2.2, audience_daily_budget: 50, audience_test_days: 5, audience_win_pct: 15,
  audience_test_purchases: 10, audience_max_running: 2,
};
const RULE_LIMITS = { segment_spend_x: [0.5, 10], segment_weak_pct: [1, 100], scale_set_min_ads: [1, 50], fresh_ad_days: [7, 180],
  page_load_min_clicks: [10, 1000], page_load_min_pct: [1, 100], fx_rate: [1, 500], goal_daily_sales: [100, 1e7], bulk_order_min: [50, 1e6], budget_step_pct: [1, 50], cbo_min_ads: [1, 50], cbo_max_ads: [1, 50], max_offer_pct: [0, 100],
  extend_days: [1, 14], copy_winner_purchases: [1, 1000], copy_test_days: [1, 30], copy_min_purchases: [1, 100], audience_min_purchases: [1, 1000],
  audience_daily_budget: [1, 10000], audience_test_days: [1, 30], audience_win_pct: [1, 200], audience_test_purchases: [1, 100], audience_max_running: [1, 10] };
// "Needs a fair test" (metrics.is_starved, owner 9 Dec 2026). The sample ads have no ad text, so the
// "Old sale text" cards only appear on real data.
const STARVED_DAYS = 3;
const FAIR_TEST_DAYS = 3;
const MOST_FAIR_TEST_CARDS = 10;

const LINES = { quilt: 'Quilt', rectangle: 'Rectangle tablecloth', round: 'Round tablecloth', stripe: 'Stripe tablecloth', skirt: 'Tree skirt', all: 'All products' };
const HOOKS = {
  quilt: ['Cloud-Soft Unboxing', 'Hotel Bed at Home', 'Cold Night Fix', 'Bedroom Makeover', 'Stylist Fold Trick', 'Five Reasons', 'Hand Block Story', 'Price Reveal'],
  rectangle: ['Dinner Party Hack', 'Did You Redecorate', 'Fall Table in 30 Seconds', 'Price Shock', 'Print Close-Up', 'Before and After', 'Hosting Season', 'Styled Table Static'],
  round: ['Will It Fit My Table', 'Round Table Problem', 'Drop Length Guide', 'Three Prints', 'Holiday Table for Six'],
  stripe: ['Scallop Edge Stop-Scroll', 'Sunday Brunch', 'Custom Size', 'Indoor to Outdoor', 'No Hidden Charges', 'Farmhouse Table'],
  skirt: ['Tree Skirt Reveal', 'Gift Idea', 'Heirloom Christmas', 'Under the Tree'],
  all: ['Bestsellers Catalog', 'Come Back Offer'],
};

/** Campaigns: [key, platform, type, product line, name, daily budget (USD), number of ads, typical ROAS]. */
const CAMPAIGNS = {
  ridhi: [
    ['cbo_quilt', 'meta', 'cbo', 'quilt', 'CBO | Sales | Demo Quilt | #4', 1100, 7, 1.65],
    ['cbo_table', 'meta', 'cbo', 'rectangle', 'CBO | Sales | Demo Tablecloth | #1', 420, 8, 2.1],
    ['cbo_stripe', 'meta', 'cbo', 'stripe', 'CBO | Sales | Demo Stripe Tablecloth | #5', 260, 5, 2.9],
    ['abo_table', 'meta', 'abo', 'rectangle', 'ABO | Demo Tablecloth Testing', 390, 14, 2.0],
    ['abo_quilt', 'meta', 'abo', 'quilt', 'ABO | Demo Quilt Testing', 280, 8, 2.6],
    ['abo_stripe', 'meta', 'abo', 'stripe', 'ABO | Demo Stripe Testing', 175, 8, 2.3],
    ['abo_round', 'meta', 'abo', 'round', 'ABO | Demo Round Tablecloth', 125, 5, 2.2],
    ['catalog', 'meta', 'catalog', 'all', 'Demo Catalog | All products', 160, 1, 1.3],
    ['retarget', 'meta', 'retargeting', 'all', 'Demo Retargeting', 40, 2, 1.6],
    ['g_pmax_table', 'google', 'pmax', 'rectangle', 'Demo PMax | Tablecloths', 35, 0, 2.1],
    ['g_pmax_round', 'google', 'pmax', 'round', 'Demo PMax | Round tablecloths', 29, 0, 1.8],
    ['g_pmax_quilt', 'google', 'pmax', 'quilt', 'Demo PMax | Quilts', 16, 0, 3.4],
    ['g_brand', 'google', 'search', 'all', 'Demo Brand | Search', 14, 0, 28],
    ['g_display', 'google', 'display', 'all', 'Demo Display | Seasonal sale', 12, 0, 0.4],
    ['g_shopping', 'google', 'shopping', 'rectangle', 'Demo Shopping | Rectangle', 0, 0, 0],
  ],
  cpc: [
    ['cbo_table', 'meta', 'cbo', 'rectangle', '#2 CBO | Demo Tablecloth | USA', 520, 7, 1.6],
    ['cbo_round', 'meta', 'cbo', 'round', '#4 CBO | Demo Round Tablecloth | USA', 250, 6, 1.9],
    ['cbo_quilt', 'meta', 'cbo', 'quilt', '#5 CBO | Demo Quilts | USA', 140, 4, 1.3],
    ['abo_quilt', 'meta', 'abo', 'quilt', 'ABO | Demo Quilt Test', 160, 8, 1.8],
    ['abo_table', 'meta', 'abo', 'rectangle', 'ABO | Demo Tablecloth Test', 160, 8, 1.7],
    ['abo_skirt', 'meta', 'abo', 'skirt', 'ABO | Demo Tree Skirt | Audience Test', 72, 4, 2.4],
    ['catalog', 'meta', 'catalog', 'all', '#3 Demo Catalog | Remarketing', 70, 1, 2.2],
    ['g_pmax_all', 'google', 'pmax', 'all', 'Demo PMax | All products', 40, 0, 2.4],
    ['g_brand', 'google', 'search', 'all', 'Demo Brand | Search', 8, 0, 22],
    ['g_search', 'google', 'search', 'rectangle', 'Demo Search | Block print tablecloth', 15, 0, 1.2],
  ],
};
const TYPE_LABEL = { cbo: 'CBO', abo: 'ABO', catalog: 'Catalog', retargeting: 'Retargeting', pmax: 'Performance Max', search: 'Search', display: 'Display', shopping: 'Shopping' };
const SEED = { ridhi: 31, cpc: 57 };
const STORE = { ridhi: { organic: 620, aov: 112, cvr: 0.016, bulkAgo: 4, bulk: 6200 }, cpc: { organic: 330, aov: 96, cvr: 0.014, bulkAgo: 9, bulk: 2400 } };

/* ------------------------------------------------------------------ dates and fixed "random" numbers */
const dayNum = (iso) => Math.round(Date.parse(`${iso}T00:00:00Z`) / DAY);
const isoOf = (n) => new Date(n * DAY).toISOString().slice(0, 10);
const todayNum = () => Math.floor(Date.now() / DAY);
/** A fixed number in [0, 1) for a set of whole numbers: the same inputs always give the same answer. */
function fixed(a, b = 0, c = 0) {
  let h = (Math.imul(a + 374761393, 668265263) ^ Math.imul(b + 1274126177, 2246822519) ^ Math.imul(c + 362437, 3266489917)) >>> 0;
  h = Math.imul(h ^ (h >>> 15), 2246822519) >>> 0;
  h = Math.imul(h ^ (h >>> 13), 3266489917) >>> 0;
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}
const round2 = (v) => Math.round(v * 100) / 100;
const ratio = (a, b) => (b > 0 ? round2(a / b) : null);
const pctOf = (a, b) => (b > 0 ? Math.round((a / b) * 1000) / 10 : null);

/* ------------------------------------------------------------------ the account: campaigns and ads (built once per brand) */
const built = {};
function account(brand) {
  if (built[brand]) return built[brand];
  const seed = SEED[brand];
  const now = todayNum();
  const campaigns = CAMPAIGNS[brand].map(([key, platform, type, line, name, budget, nAds, quality], ci) => ({
    key, id: `demo-${brand}-${key}`, platform, type, line, name, budget, quality, ci,
    status: budget > 0 ? 'ACTIVE' : 'PAUSED', is_brand: key === 'g_brand',
    // One CBO per brand had its budget changed yesterday, so its budget call is "hold for 72 hours".
    budget_changed_days_ago: key === 'cbo_table' || key === 'cbo_round' ? 1 : null, nAds,
  }));
  const ads = [];
  let n = 0;
  const addAd = (c, k, over = {}) => {
    const u = (j) => fixed(seed, c.ci * 100 + k, j);
    const hooks = HOOKS[c.line];
    const hook = over.hook ?? hooks[(k + c.ci) % hooks.length];
    const idx = n++;
    const code = over.code ?? `DM${100 + idx}`;
    const video = c.type !== 'catalog' && u(1) < 0.72;
    const testing = c.type === 'abo';
    const launchedAgo = over.launchedAgo ?? (testing ? 2 + Math.floor(u(2) * 44) : 18 + Math.floor(u(2) * 66));
    const roll = u(3);
    const status = over.status ?? (c.type === 'catalog' ? 'ACTIVE' : roll < 0.66 ? 'ACTIVE' : roll < 0.84 ? 'PAUSED' : 'ADSET_PAUSED');
    const dud = testing && u(4) < 0.18;
    const strength = dud ? 0 : 0.66 + u(5) * 1.1;
    const hook3 = 0.13 + u(10) * 0.38;
    ads.push({
      idx, id: `99${String(seed).padStart(2, '0')}${String(1000000 + idx * 7919).slice(-7)}`, code, hook, campaign: c,
      post_id: over.post_id ?? `post-${brand}-${idx}`, copy_of: over.copy_of ?? null,
      name: `${code} | ${hook} | ${LINES[c.line]}`, format: video ? 'video' : 'image', status,
      launchDay: now - launchedAgo, endDay: status === 'ACTIVE' ? Infinity : now - 1 - Math.floor(u(6) * 6),
      weight: over.weight ?? (k === 0 ? 2.6 + u(7) * 1.6 : 0.35 + u(7) * 1.1),
      q: c.quality * strength * (over.lift ?? 1), fatigue: launchedAgo > 45 && u(8) < 0.5 ? 0.72 : 1,
      ctr: 0.021 + u(9) * 0.036, cpm: 42 + u(11) * 46, lpvRate: 0.9 + u(12) * 0.07, atcRate: 0.06 + u(13) * 0.15, icRate: 0.27 + u(14) * 0.1,
      aov: 92 + u(15) * 34, hook3, p25: hook3 * (0.35 + u(16) * 0.4), r50: 0.42 + u(17) * 0.2, r75: 0.5 + u(18) * 0.17, r95: 0.55 + u(19) * 0.18,
      watch: 4 + Math.round(u(20) * 5), length: 15 + Math.round(u(21) * 15), dailySpend: over.dailySpend,
      adset: c.type === 'cbo' ? `${c.name.split('|').pop().trim()}-${1 + (k % 2)}` : c.type === 'abo' ? `V${60 + idx} | ${hook}` : `${TYPE_LABEL[c.type]} ad set`,
    });
  };
  // Testing (ABO) campaigns first, so the scaling (CBO) campaigns can hold copies of their best ads.
  for (const c of campaigns.filter((x) => x.platform === 'meta' && x.type !== 'cbo')) for (let k = 0; k < c.nAds; k++) addAd(c, k);
  for (const c of campaigns.filter((x) => x.type === 'cbo')) {
    const source = ads.filter((a) => a.campaign.type === 'abo' && a.campaign.line === c.line).sort((a, b) => b.q - a.q);
    for (let k = 0; k < c.nAds; k++) {
      // The second-best and fourth-best test ads were already copied in; the best one was not (that is the "gap").
      const from = k >= 1 && k <= 2 ? source[k * 2 - 1] : null;
      addAd(c, k, from ? { code: from.code, hook: from.hook, post_id: from.post_id, copy_of: from.id, lift: 0.85 } : {});
    }
  }
  for (const c of campaigns.filter((x) => x.platform === 'meta')) {
    const mine = ads.filter((a) => a.campaign === c);
    const total = mine.reduce((s, a) => s + a.weight, 0);
    for (const a of mine) a.dailySpend = c.type === 'abo' ? c.budget / mine.length * (0.6 + fixed(seed, a.idx, 30) * 0.8) : c.budget * a.weight / total;
  }
  // One test ad left running for a month on $2 a day, after the budgets above are shared out, so Ads > Today shows a
  // Stalled tests card (owner, 11 Dec 2026).
  const test = campaigns.find((x) => x.platform === 'meta' && x.type === 'abo' && x.status === 'ACTIVE');
  if (test) addAd(test, test.nAds, { launchedAgo: 30, status: 'ACTIVE', dailySpend: 2 });
  built[brand] = { brand, seed, campaigns, ads, cache: new Map() };
  return built[brand];
}

const ZERO = { spend: 0, impressions: 0, vimp: 0, clicks: 0, lpv: 0, atc: 0, ic: 0, purchases: 0, value: 0, v3: 0, p25: 0, p50: 0, p75: 0, p95: 0 };
const add = (t, r) => { for (const k of Object.keys(ZERO)) t[k] += r[k] ?? 0; return t; };

/** One Meta ad on one day (US dollars at the base rate). */
function adDay(acc, ad, d) {
  if (d < ad.launchDay || d > ad.endDay || d >= todayNum()) return null;
  const key = `a${ad.idx}:${d}`;
  if (acc.cache.has(key)) return acc.cache.get(key);
  const u = (j) => fixed(acc.seed * 131 + ad.idx, d, j);
  const spend = ad.dailySpend * (0.72 + u(1) * 0.56);
  const impressions = Math.round(spend / ad.cpm * 1000);
  const clicks = Math.round(impressions * ad.ctr * (0.85 + u(2) * 0.3));
  const lpv = Math.round(clicks * ad.lpvRate);
  const atc = Math.round(lpv * ad.atcRate * (0.7 + u(3) * 0.6));
  const recent = todayNum() - d <= 10 ? ad.fatigue : 1;
  const purchases = Math.min(atc, Math.floor(spend * ad.q * recent / ad.aov + u(4)));
  const video = ad.format === 'video';
  const v3 = video ? Math.round(impressions * ad.hook3) : 0;
  const p25 = video ? Math.round(impressions * ad.p25) : 0;
  const p50 = Math.round(p25 * ad.r50);
  const p75 = Math.round(p50 * ad.r75);
  const row = { spend, impressions, vimp: video ? impressions : 0, clicks, lpv, atc, ic: Math.max(purchases, Math.round(atc * ad.icRate)), purchases, value: purchases * ad.aov * (0.85 + u(5) * 0.3), v3, p25, p50, p75, p95: Math.round(p75 * ad.r95) };
  acc.cache.set(key, row);
  return row;
}
const sumAd = (acc, ad, from, to) => { const t = { ...ZERO }; for (let d = Math.max(from, ad.launchDay); d <= to; d++) { const r = adDay(acc, ad, d); if (r) add(t, r); } return t; };

/** One Google campaign on one day. */
function googleDay(acc, c, d) {
  if (c.budget <= 0 || d >= todayNum()) return null;
  const u = (j) => fixed(acc.seed * 977 + c.ci, d, j);
  const spend = c.budget * (0.6 + u(1) * 0.7);
  const cpc = c.type === 'search' ? 0.38 + u(2) * 0.3 : 0.55 + u(2) * 0.5;
  const clicks = Math.max(1, Math.round(spend / cpc));
  const aov = 96 + u(3) * 40;
  const purchases = Math.floor(spend * c.quality / aov + u(4));
  return { ...ZERO, spend, impressions: Math.round(clicks / (c.type === 'search' ? 0.42 : c.type === 'display' ? 0.09 : 0.028)), clicks, purchases, value: purchases * aov * (0.85 + u(5) * 0.3) };
}
const sumGoogle = (acc, c, from, to) => { const t = { ...ZERO }; for (let d = from; d <= to; d++) { const r = googleDay(acc, c, d); if (r) add(t, r); } return t; };

/** A platform's totals for a span of days, in reporting dollars (Ridhi's Meta figures follow the rupee rate). */
function platformTotals(acc, platform, from, to, fx) {
  const t = { ...ZERO };
  if (platform === 'meta') {
    for (const ad of acc.ads) add(t, sumAd(acc, ad, from, to));
    t.spend *= fx; t.value *= fx;
  } else for (const c of acc.campaigns.filter((x) => x.platform === 'google')) add(t, sumGoogle(acc, c, from, to));
  return t;
}

/** The store's own sales for one day (what Shopify reports), with the bulk order kept apart. */
function storeDay(acc, d, rules) {
  if (d >= todayNum()) return null;
  const key = `s:${d}`;
  let base = acc.cache.get(key);
  if (!base) {
    const meta = platformTotals(acc, 'meta', d, d, 1);
    const google = platformTotals(acc, 'google', d, d, 1);
    const s = STORE[acc.brand];
    const u = (j) => fixed(acc.seed * 53, d, j);
    const sales = meta.value * (0.95 + u(1) * 0.2) + google.value * 0.62 + s.organic * (0.6 + u(2) * 0.8);
    const orders = Math.max(1, Math.round(sales / (s.aov * (0.92 + u(3) * 0.16))));
    base = { sales, orders, sessions: Math.round(orders / (s.cvr * (0.85 + u(4) * 0.3))), bulk: todayNum() - d === s.bulkAgo ? s.bulk : 0 };
    acc.cache.set(key, base);
  }
  const bulk = base.bulk >= rules.bulk_order_min ? base.bulk : 0;
  return { sales: base.sales + base.bulk, sales_ex_bulk: base.sales + base.bulk - bulk, orders: base.orders + (base.bulk ? 1 : 0), bulk_orders: bulk ? 1 : 0, bulk_amount: bulk, sessions: base.sessions };
}
function storeTotals(acc, from, to, rules) {
  const t = { sales: 0, sales_ex_bulk: 0, orders: 0, bulk_orders: 0, bulk_amount: 0, sessions: 0 };
  for (let d = from; d <= to; d++) { const r = storeDay(acc, d, rules); if (r) for (const k of Object.keys(t)) t[k] += r[k]; }
  return t;
}

/* ------------------------------------------------------------------ request context and small builders */
function ctx(query, db) {
  const brand = query.brand;
  if (!ACCOUNTS[brand]) throw new DemoError(400, "brand must be 'ridhi' or 'cpc'. Ads shows one brand at a time.", 'bad_request');
  const platform = PLATFORMS.includes(query.platform) ? query.platform : 'all';
  const ok = (v) => /^\d{4}-\d{2}-\d{2}$/.test(v ?? '');
  const last = todayNum() - 1;
  const to = ok(query.to) ? Math.min(dayNum(query.to), last) : last;
  const from = ok(query.from) ? Math.min(dayNum(query.from), to) : to - 6;
  if (to - from > 366) throw new DemoError(400, 'Pick at most 366 days.', 'bad_request');
  const days = to - from + 1;
  // The same comparisons as the Python module: previous period (default), previous year (same dates or same
  // weekdays), custom (?cfrom= first day, same length) or none. The demo keeps about 13 months of days.
  let compare = COMPARES.includes(query.compare) ? query.compare : 'previous';
  if (compare === 'custom' && !ok(query.cfrom)) compare = 'previous';
  if (compare === 'custom' && dayNum(query.cfrom) >= from) throw new DemoError(400, 'The comparison must start before the chosen days.', 'bad_request');
  const prevFrom = compare === 'previous_year' ? dayNum(yearBack(isoOf(from))) : compare === 'previous_year_dow' ? from - 364
    : compare === 'custom' ? dayNum(query.cfrom) : from - days;
  const rules = db.ads.rules[brand];
  return { brand, platform, from, to, days, compare, prevFrom, prevTo: prevFrom + days - 1, rules, acc: account(brand), fx: brand === 'ridhi' ? BASE_FX / rules.fx_rate : 1 };
}
const COMPARES = ['previous', 'previous_year', 'previous_year_dow', 'custom', 'none'];
/** The same date a year earlier (29 February becomes the 28th). */
const yearBack = (iso) => (iso.slice(5) === '02-29' ? `${Number(iso.slice(0, 4)) - 1}-02-28` : `${Number(iso.slice(0, 4)) - 1}${iso.slice(4)}`);
const COMPARE_LABEL = { previous_year: 'same dates last year', previous_year_dow: 'last year, same weekdays' };
const info = (c) => ({ brand: c.brand, platform: c.platform, from: isoOf(c.from), to: isoOf(c.to), days: c.days,
  compare: c.compare === 'none' ? null : { key: c.compare, from: isoOf(c.prevFrom), to: isoOf(c.prevTo),
    label: COMPARE_LABEL[c.compare] ?? (c.compare === 'custom' ? `${isoOf(c.prevFrom)} – ${isoOf(c.prevTo)}` : c.days === 1 ? 'the day before' : `previous ${c.days} days`) } });
const block = (value, base) => ({ value: value === null ? null : round2(value), baseline_value: base === null || base === undefined ? null : round2(base),
  change_pct: base === null || base === undefined || !base || value === null ? null : Math.round((value / base - 1) * 1000) / 10 });
const div = (a, b) => (b > 0 ? a / b : null);
const spendOf = (c, from, to, platform = c.platform) => ['meta', 'google'].filter((p) => platform === 'all' || platform === p).map((p) => platformTotals(c.acc, p, from, to, c.fx));

/** MER without bulk orders for the n days ending on `to`. */
function merFor(c, n, to = c.to) {
  const spend = platformTotals(c.acc, 'meta', to - n + 1, to, c.fx).spend + platformTotals(c.acc, 'google', to - n + 1, to, 1).spend;
  return div(storeTotals(c.acc, to - n + 1, to, c.rules).sales_ex_bulk, spend);
}
function gateOf(c) {
  const r = c.rules;
  const m3 = merFor(c, 3), m7 = merFor(c, 7);
  const state = m3 >= r.gate_green_3d && m7 >= r.gate_green_7d ? 'green' : Math.min(m3, m7) < r.gate_red ? 'red' : 'amber';
  const avgSpend = (platformTotals(c.acc, 'meta', c.to - 6, c.to, c.fx).spend + platformTotals(c.acc, 'google', c.to - 6, c.to, 1).spend) / 7;
  const factor = state === 'green' ? 1 + r.budget_step_pct / 100 : state === 'red' ? 1 - r.budget_step_pct * 0.75 / 100 : 1;
  return { state, mer_3d: round2(m3), mer_7d: round2(m7), avg_daily_spend_7d: Math.round(avgSpend), recommended_daily_spend: Math.round(avgSpend * factor / 10) * 10,
    advice: state === 'green' ? `Raise total spend by up to ${r.budget_step_pct}% over the next 72 hours.` : state === 'red' ? 'Cut total spend by 10 to 20% and fix from inside the campaigns.' : 'Hold total spend and move budget to the better campaigns.' };
}
const dayColour = (mer, r) => (mer === null ? null : mer >= r.gate_green_3d ? 'green' : mer >= r.gate_red ? 'amber' : 'red');

/* ------------------------------------------------------------------ Meta ads: figures, verdicts and weakest step */
function adFigures(c, ad) {
  const s = (from, to) => { const t = sumAd(c.acc, ad, from, to); t.spend *= c.fx; t.value *= c.fx; return t; };
  const cur = s(c.from, c.to), d7 = s(c.to - 6, c.to), d3 = s(c.to - 2, c.to), d14 = s(c.to - 13, c.to), life = s(ad.launchDay, c.to), prev = s(c.prevFrom, c.prevTo);
  return { cur, d7, d3, d14, life, prev };
}
/** The rule set from the Rules tab, applied to one ad. Returns [verdict, the reason in words]. */
function verdictOf(ad, f, r) {
  const roas = (t) => div(t.value, t.spend) ?? 0;
  const money = (v) => `$${Math.round(v)}`;
  if (f.life.spend < r.test_spend) return ['testing', `In test: ${money(f.life.spend)} of ${money(r.test_spend)} spent.`];
  if (f.life.purchases === 0) return ['stop', `No purchase after ${money(f.life.spend)} (test limit ${money(r.test_spend)}).`];
  if (f.life.spend < r.proven_spend) return ['continue', `${f.life.purchases} purchase${f.life.purchases === 1 ? '' : 's'} at ${money(f.life.spend)}: continue to ${money(r.proven_spend)}.`];
  if (f.d7.spend >= r.test_spend && roas(f.d7) < r.stop_roas) return ['stop', `7-day ROAS ${roas(f.d7).toFixed(2)} on ${money(f.d7.spend)} (stop below ${r.stop_roas}).`];
  if (roas(f.life) < r.stop_roas) return ['stop', `Lifetime ROAS ${roas(f.life).toFixed(2)} on ${money(f.life.spend)} (stop below ${r.stop_roas}).`];
  if (roas(f.d7) >= r.scale_roas && f.d7.purchases >= r.scale_min_purchases && roas(f.d3) >= r.scale_3d_roas)
    return ['scale', `7-day ROAS ${roas(f.d7).toFixed(2)} with ${f.d7.purchases} purchases, 3-day ${roas(f.d3).toFixed(2)}.`];
  if (ad.campaign.type === 'abo' && roas(f.life) >= r.scale_roas && f.life.purchases >= r.graduate_min_purchases)
    return ['graduate', `Lifetime ROAS ${roas(f.life).toFixed(2)} with ${f.life.purchases} purchases: ready for the scaling campaign.`];
  if (roas(f.d7) < r.scale_roas && f.d7.spend > 0) return ['iterate', `7-day ROAS ${roas(f.d7).toFixed(2)} is between ${r.stop_roas} and ${r.scale_roas}.`];
  return ['hold', `Lifetime ROAS ${roas(f.life).toFixed(2)}; nothing to change.`];
}
/**
 * Where an ad loses people first. The limits are placeholders for the screens (docs/plans/ads-module.md lists them as
 * still to be agreed): hook under 20% of impressions, CTR under 2.5%, add to cart under 9% of page views, purchases
 * under 8% of carts. Needs at least 300 impressions.
 */
function weakest(ad, t) {
  if (t.impressions < 300) return { key: 'early', label: 'Too early' };
  if (ad.format === 'video' && t.v3 / t.vimp < 0.2) return { key: 'hook', label: 'Hook' };
  if (t.clicks / t.impressions < 0.025) return { key: 'click', label: ad.format === 'video' ? 'Call to action' : 'Image' };
  if (t.lpv >= 20 && t.atc / t.lpv < 0.09) return { key: 'landing', label: 'Landing page' };
  if (t.atc >= 10 && t.purchases / t.atc < 0.08) return { key: 'checkout', label: 'Checkout' };
  return { key: 'none', label: 'None' };
}
function adRow(c, ad) {
  const f = adFigures(c, ad);
  const [verdict, reason] = verdictOf(ad, f, c.rules);
  const t = f.cur;
  return {
    id: ad.id, code: ad.code, name: ad.name, hook: ad.hook, format: ad.format, status: ad.status, post_id: ad.post_id,
    campaign_id: ad.campaign.id, campaign: ad.campaign.name, campaign_type: ad.campaign.type, product_line: ad.campaign.line, ad_set: ad.adset,
    launched: isoOf(ad.launchDay), days_live: c.to - ad.launchDay + 1, is_new: c.to - ad.launchDay < 7,
    verdict, reason, weakest: weakest(ad, f.d14.impressions > t.impressions ? f.d14 : t),
    spend: round2(t.spend), purchases: t.purchases, value: round2(t.value), roas: ratio(t.value, t.spend), cpa: ratio(t.spend, t.purchases),
    prev_roas: ratio(f.prev.value, f.prev.spend), roas_3d: ratio(f.d3.value, f.d3.spend), roas_7d: ratio(f.d7.value, f.d7.spend), roas_14d: ratio(f.d14.value, f.d14.spend),
    spend_7d: round2(f.d7.spend), purchases_7d: f.d7.purchases,
    lifetime: { spend: round2(f.life.spend), purchases: f.life.purchases, roas: ratio(f.life.value, f.life.spend) },
    impressions: t.impressions, ctr: pctOf(t.clicks, t.impressions), cpm: ratio(t.spend * 1000, t.impressions), lpv: t.lpv, atc: t.atc,
    atc_rate: pctOf(t.atc, t.lpv), purchase_rate: pctOf(t.purchases, t.atc),
    video: ad.format === 'video' ? { hook_rate: pctOf(t.v3, t.vimp), hook_25: pctOf(t.p25, t.vimp), to_50: pctOf(t.p50, t.p25), to_75: pctOf(t.p75, t.p50), to_95: pctOf(t.p95, t.p75), avg_watch_s: ad.watch, length_s: ad.length } : null,
  };
}
const metaAds = (c) => c.acc.ads.map((ad) => adRow(c, ad));

/* ------------------------------------------------------------------ campaigns */
function budgetCall(camp, roas7, roas3, r) {
  if (camp.type !== 'cbo') return null;
  const step = r.budget_step_pct;
  if (camp.budget_changed_days_ago !== null && camp.budget_changed_days_ago < 3) return { key: 'hold', label: 'Hold', why: 'The budget changed in the last 72 hours.', new_budget: null };
  if (roas7 >= r.budget_up_7d && roas3 >= r.budget_up_3d)
    return { key: 'increase', label: `Raise ${step}%`, why: `7-day ROAS ${roas7.toFixed(2)} and 3-day ${roas3.toFixed(2)} are both above the raise line.`, new_budget: Math.round(camp.budget * (1 + step / 100)) };
  if (roas7 < r.budget_down_7d || roas3 < r.budget_down_3d)
    return { key: 'decrease', label: `Lower ${step}%`, why: `7-day ROAS ${roas7.toFixed(2)}, 3-day ${roas3.toFixed(2)}: below the lower line.`, new_budget: Math.round(camp.budget * (1 - step / 100)) };
  return { key: 'hold', label: 'Hold', why: `7-day ROAS ${roas7.toFixed(2)} is between ${r.budget_down_7d} and ${r.budget_up_7d}.`, new_budget: null };
}
function campaignRows(c) {
  const ads = c.platform === 'google' ? [] : metaAds(c);
  const rows = [];
  for (const camp of c.acc.campaigns) {
    if (c.platform !== 'all' && camp.platform !== c.platform) continue;
    const row = { id: camp.id, platform: camp.platform, name: camp.name, type: camp.type, type_label: TYPE_LABEL[camp.type], product_line: camp.line, status: camp.status,
      is_brand: camp.is_brand, daily_budget: camp.type === 'abo' ? null : camp.budget * (camp.platform === 'meta' ? c.fx : 1) };
    if (camp.platform === 'meta') {
      const mine = ads.filter((a) => a.campaign_id === camp.id);
      const own = c.acc.ads.filter((a) => a.campaign === camp);
      const span = (from, to) => { const t = { ...ZERO }; for (const a of own) add(t, sumAd(c.acc, a, from, to)); t.spend *= c.fx; t.value *= c.fx; return t; };
      const cur = span(c.from, c.to), prev = span(c.prevFrom, c.prevTo), d7 = span(c.to - 6, c.to), d3 = span(c.to - 2, c.to);
      const delivering = own.filter((a) => sumAd(c.acc, a, c.to - 2, c.to).spend > 0);
      const top = [...mine].sort((a, b) => b.spend_7d - a.spend_7d)[0];
      const groups = [...new Set(mine.map((a) => a.ad_set))].map((name) => {
        const g = mine.filter((a) => a.ad_set === name);
        const gSpan = (from, to) => { const t = { ...ZERO }; for (const a of own.filter((x) => x.adset === name)) add(t, sumAd(c.acc, a, from, to)); t.spend *= c.fx; t.value *= c.fx; return t; };
        const g3 = gSpan(c.to - 2, c.to);
        return { ...figures(gSpan(c.from, c.to), gSpan(c.prevFrom, c.prevTo), c), roas_3d: ratio(g3.value, g3.spend), name, kind: 'ad_set', ads: g.length, active_ads: g.filter((a) => a.status === 'ACTIVE').length };
      }).sort((a, b) => b.spend - a.spend);
      Object.assign(row, figures(cur, prev, c), { roas_3d: ratio(d3.value, d3.spend), roas_7d: ratio(d7.value, d7.spend), frequency: round2(1.1 + fixed(c.acc.seed, camp.ci, 9) * 0.9),
        groups, ads: mine.length, active_ads: mine.filter((a) => a.status === 'ACTIVE').length,
        health: camp.type === 'cbo' ? { delivering_ads: delivering.length, min_ads: c.rules.cbo_min_ads, max_ads: c.rules.cbo_max_ads,
          top_ad: top ? top.code : null, top_ad_share: top && d7.spend ? Math.round(top.spend_7d / d7.spend * 100) : null,
          call: budgetCall(camp, div(d7.value, d7.spend) ?? 0, div(d3.value, d3.spend) ?? 0, c.rules) } : null });
    } else {
      const cur = sumGoogle(c.acc, camp, c.from, c.to), prev = sumGoogle(c.acc, camp, c.prevFrom, c.prevTo), d3 = sumGoogle(c.acc, camp, c.to - 2, c.to), d7 = sumGoogle(c.acc, camp, c.to - 6, c.to);
      Object.assign(row, googleFigures(cur, prev, c), { roas_3d: ratio(d3.value, d3.spend), roas_7d: ratio(d7.value, d7.spend), frequency: null, groups: [], ads: null, active_ads: null, health: null });
    }
    rows.push(row);
  }
  return rows.sort((a, b) => b.spend - a.spend);
}
/** A campaign's or ad set's figures, as the backend's metrics.row_figures (team feedback, 12 Dec 2026); Google has no funnel steps. */
function rowFigures(t) {
  const out = { spend: round2(t.spend), value: round2(t.value), purchases: t.purchases, roas: ratio(t.value, t.spend), cpa: ratio(t.spend, t.purchases), aov: ratio(t.value, t.purchases),
    impressions: t.impressions, cpm: ratio(t.spend * 1000, t.impressions), clicks: t.clicks, ctr: pctOf(t.clicks, t.impressions), cpc: ratio(t.spend, t.clicks), hook_rate: pctOf(t.v3 ?? 0, t.vimp ?? 0) };
  return { ...out, lpv: t.lpv, atc: t.atc, ic: t.ic, atc_rate: pctOf(t.atc, t.lpv), ic_rate: pctOf(t.ic, t.atc), checkout_buy_rate: pctOf(t.purchases, t.ic), cost_per_atc: ratio(t.spend, t.atc) };
}
const NO_FUNNEL = { lpv: null, atc: null, ic: null, atc_rate: null, ic_rate: null, checkout_buy_rate: null, cost_per_atc: null };
const figuresWithoutFunnel = (t) => ({ ...rowFigures(t), ...NO_FUNNEL });
const figures = (cur, prev, c) => ({ ...rowFigures(cur), prev: c.compare === 'none' ? null : rowFigures(prev) });
const googleFigures = (cur, prev, c) => ({ ...figuresWithoutFunnel(cur), prev: c.compare === 'none' ? null : figuresWithoutFunnel(prev) });

/* ------------------------------------------------------------------ ABO to CBO gap */
function gapPairs(c) {
  const ads = metaAds({ ...c, from: c.to - 6, prevFrom: c.to - 13, prevTo: c.to - 7 });
  const pairs = [];
  for (const test of c.acc.campaigns.filter((x) => x.type === 'abo')) {
    const scale = c.acc.campaigns.find((x) => x.type === 'cbo' && x.line === test.line);
    const inScale = new Set(scale ? ads.filter((a) => a.campaign_id === scale.id).map((a) => a.post_id) : []);
    // Only ads still running in testing are judged (owner, 12 Dec 2026; as ads/service.py).
    const rows = ads.filter((a) => a.campaign_id === test.id && a.status === 'ACTIVE' && a.lifetime.spend > 0).map((a) => {
      const already = inScale.has(a.post_id);
      // Ready for CBO: lifetime purchases and ROAS since the ad started (team feedback, 12 Dec 2026), not the 7-day verdict.
      const lt = a.lifetime;
      const proven = lt.purchases >= c.rules.move_cbo_purchases && (lt.roas ?? 0) > c.rules.move_cbo_roas;
      const verdict = !scale ? (proven ? 'watch' : a.verdict === 'stop' ? 'stop' : 'early') : already ? 'already' : proven ? 'add' : a.verdict === 'stop' ? 'stop'
        : (lt.roas ?? 0) > c.rules.move_cbo_roas && lt.purchases >= 1 ? 'watch' : 'early';
      const why = already ? `Already running in ${scale.name}.`
        : proven ? `Lifetime ROAS ${lt.roas.toFixed(2)} with ${lt.purchases} purchases on $${Math.round(lt.spend)}.` : a.reason;
      return { id: a.id, code: a.code, name: a.name, status: a.status, post_id: a.post_id, verdict, why,
        spend: a.lifetime.spend, purchases: a.lifetime.purchases, roas: a.lifetime.roas, cpa: ratio(a.lifetime.spend, a.lifetime.purchases), ctr: a.ctr, roas_7d: a.roas_7d };
    });
    const order = { add: 0, watch: 1, already: 2, stop: 3, early: 4 };
    rows.sort((x, y) => order[x.verdict] - order[y.verdict] || (y.roas ?? 0) - (x.roas ?? 0));
    pairs.push({ test_campaign: test.name, scale_campaign: scale?.name ?? null, scale_campaign_id: scale?.id ?? null, product_line: test.line, missing: rows.filter((r) => r.verdict === 'add').length, rows,
      note: scale ? null : 'This product has no scaling campaign: proven ads stay in the testing campaign.' });
  }
  return pairs;
}

/** The pause and budget lines of one scaling campaign's changes (as service._move_steps). */
const moveSteps = (m) => [
  ...(m.pause.length ? [`First pause ${m.pause.map((a) => a.name).join(', ')}: the campaign may deliver ${m.max_ads} ads at most.`] : []),
  ...(m.budget ? [`Then raise its daily budget by at most ${m.budget.pct}%: $${Math.round(m.budget.now).toLocaleString('en-US')} to $${Math.round(m.budget.to).toLocaleString('en-US')}.`] : []),
];
/** What each scaling campaign must change to take its winners (as service._cbo_moves and metrics.cbo_move): its weakest
 * delivering ads paused first when the winners would take it past its most ads, then one budget step. Every scaling
 * campaign is looked at, so one already past its most ads is named with nothing to add. */
function cboMoves(c, pairs) {
  const recent = { ...c, from: c.to - 6, prevFrom: c.to - 13, prevTo: c.to - 7, days: 7, platform: 'meta' };
  const ads = metaAds(recent);
  const camps = campaignRows(recent);
  const out = [];
  for (const camp of camps.filter((x) => x.type === 'cbo')) {
    const add = pairs.filter((p) => p.scale_campaign_id === camp.id)
      .flatMap((p) => p.rows.filter((r) => r.verdict === 'add').map((r) => ({ ...r, test_campaign: p.test_campaign })));
    // Delivering: running now and spent in the last 3 days (a 3-day ROAS exists only with 3-day spend).
    const delivering = ads.filter((a) => a.campaign_id === camp.id && a.status === 'ACTIVE' && a.roas_3d !== null)
      .map((a) => ({ id: a.id, name: a.name, roas_7d: a.roas_7d, spend_7d: a.spend_7d }));
    const most = c.rules.cbo_max_ads;
    const over = Math.max(0, delivering.length + add.length - most);
    const pause = [...delivering].sort((x, y) => (x.roas_7d ?? 0) - (y.roas_7d ?? 0) || y.spend_7d - x.spend_7d || x.name.localeCompare(y.name)).slice(0, over);
    const step = c.rules.budget_step_pct;
    const budget = add.length && camp.daily_budget != null ? { now: camp.daily_budget, to: round2(camp.daily_budget * (1 + step / 100)), pct: step } : null;
    if (add.length || pause.length) out.push({ campaign: camp.name, product_line: camp.product_line, add, pause, delivering: delivering.length, max_ads: most, budget });
  }
  return out.sort((x, y) => y.add.length - x.add.length || y.pause.length - x.pause.length);
}

/* ------------------------------------------------------------------ rule-based suggestions */
function actionList(c, db) {
  const recent = { ...c, from: c.to - 6, prevFrom: c.to - 13, prevTo: c.to - 7, days: 7, platform: 'meta' };
  const out = [];
  const push = (a) => out.push({ platform: 'meta', confidence: 'Medium', daily_impact: 0, ...a, status: db.ads.status[c.brand][a.id] ?? 'open' });
  const camps = campaignRows(recent);
  for (const camp of camps.filter((x) => x.health?.call && x.health.call.key !== 'hold')) {
    const call = camp.health.call;
    push({ id: `budget:${camp.id}:${call.key}`, group: 'budget', title: camp.name, where: 'Campaign budget', current: `$${Math.round(camp.daily_budget)}/day`, proposed: `$${call.new_budget}/day`,
      evidence: call.why, confidence: 'High', daily_impact: call.new_budget - Math.round(camp.daily_budget) });
  }
  const ads = metaAds(recent);
  for (const a of ads.filter((x) => x.verdict === 'stop' && x.status === 'ACTIVE' && x.campaign_type !== 'catalog').sort((x, y) => y.spend_7d - x.spend_7d).slice(0, 6))
    push({ id: `stop:${a.id}`, group: 'stop', title: a.name, where: `${a.campaign} › ${a.ad_set}`, current: 'Active', proposed: 'Paused', evidence: a.reason,
      confidence: a.lifetime.purchases === 0 ? 'High' : 'Medium', daily_impact: a.campaign_type === 'abo' ? -Math.round(a.spend_7d / 7) : 0 });
  for (const m of cboMoves(c, gapPairs(c))) for (const r of m.add.slice(0, 2))
    push({ id: `add:${r.id}`, group: 'refresh', title: `Add ${r.code} to ${m.campaign}`, where: `${m.campaign} (new ad from post ${r.post_id})`, current: `Only in ${r.test_campaign}`,
      proposed: 'Running in the scaling campaign; keep the test ad running', evidence: [r.why, ...moveSteps(m)].join(' '), confidence: 'Medium', tab: 'gap' });
  for (const a of ads.filter((x) => x.verdict === 'iterate' && x.status === 'ACTIVE' && !['none', 'early'].includes(x.weakest.key)).sort((x, y) => y.spend_7d - x.spend_7d).slice(0, 3))
    push({ id: `iterate:${a.id}`, group: 'iterate', title: a.name, where: `${a.campaign} › ${a.ad_set}`, current: `7-day ROAS ${a.roas_7d?.toFixed(2) ?? 'n/a'}`, proposed: `New version that fixes the ${a.weakest.label.toLowerCase()}`,
      evidence: `${a.reason} Weakest step: ${a.weakest.label}.` });
  const test = c.rules.test_spend;
  const starved = ads.filter((x) => x.campaign_type === 'abo' && x.status === 'ACTIVE' && x.days_live >= STARVED_DAYS && x.lifetime.spend < test);
  for (const a of starved.sort((x, y) => x.days_live - y.days_live).slice(0, MOST_FAIR_TEST_CARDS))
    push({ id: `test:${a.id}`, group: 'test', title: a.name, where: `${a.campaign} › ${a.ad_set}`, current: `$${Math.round(a.lifetime.spend)} of $${Math.round(test)} after ${a.days_live} days`,
      proposed: `New ad set: $${Math.round(test)} over ${FAIR_TEST_DAYS} days`, evidence: 'A new version is judged only after its test spend; it has not had it.',
      daily_impact: Math.round(test / FAIR_TEST_DAYS) });
  const order = { offer: 0, stop: 1, test: 2, refresh: 3, budget: 4, iterate: 5 };
  return out.sort((a, b) => order[a.group] - order[b.group]).map((a, i) => ({ n: i + 1, ...a }));
}

/* ------------------------------------------------------------------ Google: keywords, search terms, products */
const SEARCH = {
  ridhi: { keywords: [['demo ridhi', 'BROAD', true], ['demo ridhi tablecloth', 'PHRASE', true], ['block print tablecloth', 'BROAD', false], ['round cotton tablecloth', 'PHRASE', false], ['hand block quilt', 'BROAD', false], ['scallop tablecloth', 'EXACT', false]],
    terms: [['demo ridhi', true], ['demo ridhi block print', true], ['demo ridi', true], ['block print tablecloth 60 x 90', false], ['round tablecloth 70 inch cotton', false], ['indian quilt queen', false], ['scalloped stripe tablecloth', false], ['cotton tablecloth rectangle washable', false]],
    products: ['Demo Round Tablecloth | Blush 70 in', 'Demo Round Tablecloth | Garnet 120 in', 'Demo Rectangle Tablecloth | Indigo 60 x 102', 'Demo Quilt | Sage Queen', 'Demo Pillow Cover | Rust 18 in', 'Demo Table Runner | Ochre 72 in'] },
  cpc: { keywords: [['demo cotton print club', 'BROAD', true], ['demo cpc tablecloth', 'PHRASE', true], ['block print tablecloth', 'BROAD', false], ['cotton quilt king', 'PHRASE', false]],
    terms: [['demo cotton print club', true], ['demo cotton print', true], ['block print tablecloth round', false], ['cotton quilt king size', false], ['tree skirt block print', false]],
    products: ['Demo Round Tablecloth | Jade 60 in', 'Demo Rectangle Tablecloth | Mocha 60 x 84', 'Demo Quilt | Indigo King', 'Demo Tree Skirt | Red 48 in'] },
};
function googleDetail(c) {
  const camps = c.acc.campaigns.filter((x) => x.platform === 'google');
  const total = (pick) => { const t = { ...ZERO }; for (const camp of camps.filter(pick)) add(t, sumGoogle(c.acc, camp, c.from, c.to)); return t; };
  const split = (t, list, salt, map) => {
    const w = list.map((_, i) => 0.3 + fixed(c.acc.seed, salt, i) * (i === 0 ? 4 : 1.2));
    const sum = w.reduce((a, b) => a + b, 0);
    return list.map((item, i) => {
      const share = w[i] / sum;
      const purchases = Math.round(t.purchases * share), spend = t.spend * share, value = t.value * share;
      return { ...map(item), spend: round2(spend), clicks: Math.round(t.clicks * share), impressions: Math.round(t.impressions * share), purchases, value: round2(purchases ? value : 0), roas: purchases ? ratio(value, spend) : 0 };
    }).sort((a, b) => b.spend - a.spend);
  };
  const s = SEARCH[c.brand];
  const brand = total((x) => x.is_brand), generic = total((x) => x.type === 'search' && !x.is_brand), shop = total((x) => x.type === 'pmax' || x.type === 'shopping');
  const kw = (list, t, salt) => split(t, list, salt, ([text, match]) => ({ text, match_type: match, is_brand: list === s.keywords.filter((k) => k[2]) }));
  const brandKw = s.keywords.filter((k) => k[2]), otherKw = s.keywords.filter((k) => !k[2]);
  const brandTerms = s.terms.filter((k) => k[1]), otherTerms = s.terms.filter((k) => !k[1]);
  return {
    keywords: [...kw(brandKw, brand, 1).map((r) => ({ ...r, is_brand: true })), ...kw(otherKw, generic, 2).map((r) => ({ ...r, is_brand: false }))].sort((a, b) => b.spend - a.spend),
    terms: [...split(brand, brandTerms, 3, ([term]) => ({ term, is_brand: true })), ...split(generic, otherTerms, 4, ([term]) => ({ term, is_brand: false }))].sort((a, b) => b.spend - a.spend),
    products: split(shop, s.products, 5, (title) => ({ title })),
    brand_share: { spend: round2(brand.spend), value: round2(brand.value), total_value: round2(total(() => true).value), total_spend: round2(total(() => true).spend) },
  };
}

/* ------------------------------------------------------------------ seed and routes */
export function seed(db) {
  const from = isoOf(todayNum() - 60);
  db.ads = {
    rules: { ridhi: { ...DEFAULT_RULES, fx_from: from }, cpc: { ...DEFAULT_RULES, fx_from: from, goal_daily_sales: 8000 } },
    status: { ridhi: {}, cpc: {} },
    offer: { ridhi: { live_offer: null, updated_by: null, updated_at: null }, cpc: { live_offer: null, updated_by: null, updated_at: null } },
    history: [],
    today: { ridhi: {}, cpc: {} }, // Ads > Today's marks: { card id: { status, reason, look_again, on } }
  };
}

// The claims guard's list (ads/claims_guard.py CLAIMS, same keys and labels), for Rules' claims card.
const DEMO_CLAIMS = [
  { key: 'hand_quilted', label: 'Hand-quilted or hand-stitched', confirmable: true },
  { key: 'customer_count', label: 'A customer count ("10,000 happy customers")', confirmable: true },
  { key: 'free_shipping', label: 'Free shipping ("free US shipping")', confirmable: true },
  { key: 'no_customs', label: 'No customs fees or duties', confirmable: true },
  { key: 'discount_46_45', label: '46% or 45% off a product', confirmable: true },
  { key: 'reviews', label: 'Reviews, star ratings or customer quotes', confirmable: true },
  { key: 'date_promise', label: 'An order-by date or a delivery promise ("arrives before Christmas")', confirmable: false,
    why_locked: 'No delivery date is set from the shipping times yet (owner, 9 Dec 2026).' },
];
const DEMO_ALWAYS_ALLOWED = ['100% cotton', 'hand block printed in Jaipur', 'machine washable',
  'quilts only: pre-washed, reversible, vacuum-packed', 'every print is made to order and sent'];

function demoClaims(db, brand) {
  const saved = db.ads.claims?.[brand] ?? { marks: {}, updated_by: null, updated_at: null };
  return {
    ready: true, state: 'ready', always_allowed: DEMO_ALWAYS_ALLOWED, updated_by: saved.updated_by, updated_at: saved.updated_at,
    items: DEMO_CLAIMS.map((c) => ({ ...c, why_locked: c.why_locked ?? null, confirmed: Boolean(c.confirmable && saved.marks[c.key]) })),
  };
}

// Rules for specific ads (owner, 17 Dec 2026; ADS_AD_RULES): the demo shows the card switched on and keeps the rules,
// with the Python module's choices and main checks. It does not apply them to the demo's verdicts.
const AD_RULE_NUMBERS = ['test_spend', 'proven_spend', 'stop_roas', 'scale_roas', 'scale_3d_roas', 'scale_min_purchases', 'graduate_min_purchases',
  'win_roas', 'extend_roas', 'extend_days', 'move_cbo_purchases', 'move_cbo_roas', 'page_load_min_clicks', 'page_load_min_pct', 'max_offer_pct'];
const CAMPAIGN_RULE_NUMBERS = ['budget_up_7d', 'budget_up_3d', 'budget_down_7d', 'budget_down_3d', 'budget_step_pct', 'cbo_min_ads', 'cbo_max_ads'];
const RULE_MEASURES = [['spend', 'Spend', ['3d', '7d', 'life']], ['purchases', 'Purchases', ['3d', '7d', 'life']], ['roas', 'ROAS', ['3d', '7d', 'life']],
  ['cpa', 'Cost per purchase', ['3d', '7d', 'life']], ['ctr', 'CTR %', ['3d', '7d']], ['cpc', 'Cost per click', ['3d', '7d']],
  ['hook_rate', 'Hook rate %', ['3d', '7d']], ['days_live', 'Days live', []]];
const RULE_ACTIONS = [['stop', 'Stop the ad'], ['lower', 'Lower the budget'], ['raise', 'Raise the budget'], ['fix', 'Fix the ad'], ['look', 'Look at the ad']];
const RULE_LINES = [['quilt', 'Quilt'], ['skirt', 'Tree skirt'], ['round', 'Round tablecloth'], ['stripe', 'Stripe tablecloth'], ['runner', 'Table runner'],
  ['pillow', 'Pillow cover'], ['rectangle', 'Rectangle tablecloth'], ['all', 'All products']];
function demoAdRules(db, brand) {
  return {
    ready: true, state: 'ready', rules: db.ads.adRules?.[brand] ?? [],
    scopes: [['ad', 'Ad'], ['ad_set', 'Ad set'], ['campaign', 'Campaign'], ['line', 'Product line']].map(([key, label]) => ({ key, label })),
    ad_numbers: AD_RULE_NUMBERS, campaign_numbers: CAMPAIGN_RULE_NUMBERS,
    measures: RULE_MEASURES.map(([key, label, windows]) => ({ key, label, windows })),
    windows: [['3d', 'last 3 days'], ['7d', 'last 7 days'], ['life', 'since it started']].map(([key, label]) => ({ key, label })),
    actions: RULE_ACTIONS.map(([key, label]) => ({ key, label })), lines: RULE_LINES.map(([key, label]) => ({ key, label })),
  };
}
function demoCheckedRule(body, others) {
  const bad = (m) => { throw new DemoError(400, m, 'bad_request'); };
  const name = String(body?.name ?? '').trim();
  if (!name) bad('Give the rule a name.');
  if (!['ad', 'ad_set', 'campaign', 'line'].includes(body.scope_kind)) bad('Choose what the rule is for: an ad, an ad set, a campaign or a product line.');
  if (!String(body.scope_id ?? '').trim()) bad('Choose which ads the rule is for.');
  const allowed = [...AD_RULE_NUMBERS, ...(['campaign', 'line'].includes(body.scope_kind) ? CAMPAIGN_RULE_NUMBERS : [])];
  const numbers = {};
  for (const [k, v] of Object.entries(body.numbers ?? {})) {
    if (!allowed.includes(k)) bad(CAMPAIGN_RULE_NUMBERS.includes(k) ? 'Budget and CBO size numbers judge a whole campaign: give them to a campaign or a product line rule.' : `${k} cannot be set for specific ads; change it on the brand rules.`);
    if (typeof v !== 'number' || !(v > 0)) bad(`${k} must be a number above 0.`);
    numbers[k] = v;
  }
  const conditions = body.conditions ?? [];
  if (conditions.length > 3) bad('A rule holds at most 3 conditions.');
  if (conditions.some((x) => !(typeof x.value === 'number' && x.value >= 0))) bad('Give each condition a number of 0 or more.');
  if (conditions.length && !RULE_ACTIONS.some(([k]) => k === body.action)) bad('Choose what to do when the conditions hold.');
  if (!Object.keys(numbers).length && !conditions.length) bad('Give the rule at least one number or one condition.');
  const enabled = body.enabled !== false;
  for (const o of others) {
    const both = Object.keys(numbers).filter((k) => k in o.numbers);
    if (enabled && o.enabled && o.scope_kind === body.scope_kind && o.scope_id === body.scope_id && both.length)
      bad(`“${o.name}” already sets ${both.join(', ')} for these ads: change that rule, switch it off, or leave those numbers out of this one.`);
  }
  return { name, scope_kind: body.scope_kind, scope_id: body.scope_id, scope_label: body.scope_label || null, numbers, conditions,
    action: conditions.length ? body.action : null, note: body.note || null, enabled, updated_by: 'Demo user', updated_at: new Date().toISOString() };
}

const GLOSSARY = [
  ['MER', 'Store sales divided by all ad spend (Meta and Google together). The store-level answer to "are the ads paying?".'],
  ['ROAS', 'Sales an ad platform claims, divided by what was spent on that platform. Two platforms can both claim the same order.'],
  ['CPA', 'Spend divided by purchases: the cost of one order.'],
  ['AOV', 'Store sales divided by orders (bulk orders left out).'],
  ['CTR', 'Of the people who saw the ad, the share who clicked through to the website.'],
  ['Hook rate', 'Of the times a video was shown, the share watched for at least 3 seconds. Low means the first frame does not stop the scroll.'],
  ['25% to 95%', 'Of the viewers at one point of a video, the share who reach the next. A sharp fall shows where the video loses people.'],
  ['Add-to-cart rate', 'Of the people whose page loaded, the share who added to cart. Low with a good CTR points at the page or the offer, not the ad.'],
  ['CBO / ABO', 'CBO: one budget for the campaign, shared by its ads (used for scaling). ABO: a budget per ad set (used for testing).'],
  ['Scaling gate', 'Red, amber or green from the 3-day and 7-day MER without bulk orders. It says whether total spend may go up.'],
  ['Bulk order', 'One unusually large order. Left out of the "excl. bulk" figures so a single order does not hide a weak day.'],
];

/** Impressions and clicks and what they cost, as the server's overview delivery() gives them. */
const delivery = (t) => ({ impressions: Math.round(t.impressions), clicks: Math.round(t.clicks), ctr: pctOf(t.clicks, t.impressions),
  cpm: ratio(t.spend * 1000, t.impressions), cpc: ratio(t.spend, t.clicks) });

// The Overview's "What it means" lines: the same rules as ads/metrics.py platform_lines (owner, 17 Dec 2026).
const WATCH_CHANGE_PCT = 10;
const changePct = (now, before) => (now === null || now === undefined || !before ? null : Math.round((now / before - 1) * 1000) / 10);
export function platformLines(rows) {
  const live = rows.filter((r) => (r.spend ?? 0) > 0);
  if (live.length < 2) return [];
  const name = (r) => PLATFORM_NAME[r.platform];
  const [best, other] = [...live].sort((a, b) => (b.roas ?? 0) - (a.roas ?? 0));
  const lines = [(best.roas ?? 0) === (other.roas ?? 0) ? `Both return the same per $1 (${(best.roas ?? 0).toFixed(2)}).`
    : `${name(best)} returns more per $1 (${best.roas.toFixed(2)} against ${(other.roas ?? 0).toFixed(2)})${best.share_of_spend === null ? '' : ` on ${Math.round(best.share_of_spend)}% of the spend`}.`];
  const top = live.reduce((a, b) => ((b.purchases ?? 0) > (a.purchases ?? 0) ? b : a));
  const total = live.reduce((s, r) => s + (r.purchases ?? 0), 0);
  const change = changePct(top.cpa, top.prev_cpa);
  lines.push(!total ? 'No platform claims a purchase in these days.'
    : change === null || Math.round(change) === 0 ? `${name(top)} brings ${Math.round((top.purchases / total) * 100)}% of purchases, at $${(top.cpa ?? 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} each.`
      : `${name(top)} brings ${Math.round((top.purchases / total) * 100)}% of purchases; its cost per purchase ${change < 0 ? 'fell' : 'rose'} ${Math.abs(change).toFixed(0)}%.`);
  const moves = live.flatMap((r) => {
    const roas = changePct(r.roas, r.prev_roas), cpa = changePct(r.cpa, r.prev_cpa);
    return [roas !== null && -roas >= WATCH_CHANGE_PCT ? [-roas, `Watch ${name(r)}: its ROAS fell ${(-roas).toFixed(0)}%.`] : null,
      cpa !== null && cpa >= WATCH_CHANGE_PCT ? [cpa, `Watch ${name(r)}: its cost per purchase rose ${cpa.toFixed(0)}%.`] : null].filter(Boolean);
  });
  return moves.length ? [...lines, moves.reduce((a, b) => (b[0] > a[0] ? b : a))[1]] : lines;
}
const PLATFORM_NAME = { meta: 'Meta', google: 'Google' };

export const routes = [
  ['GET', '/ads/settings', ({ query, db }) => {
    const c = ctx(query, db);
    return { brand: c.brand, reporting_currency: 'USD', today: isoOf(todayNum()), data_from: isoOf(todayNum() - HISTORY_DAYS),
      product_lines: [...new Set(c.acc.campaigns.map((x) => x.line))].map((key) => ({ key, label: LINES[key] })),
      accounts: ['meta', 'google'].map((p) => ({ platform: p, ...ACCOUNTS[c.brand][p], status: 'ok', last_read_at: hoursAgo(0.6),
        token_days_left: p === 'meta' ? 57 : null, token_expired: false, converted_at: ACCOUNTS[c.brand][p].currency === 'INR' ? c.rules.fx_rate : null })) };
  }],
  ['GET', '/ads/overview', ({ query, db }) => {
    const c = ctx(query, db);
    const side = (from, to) => {
      const parts = spendOf(c, from, to), allSpend = spendOf(c, from, to, 'all');
      const store = storeTotals(c.acc, from, to, c.rules);
      const spend = parts.reduce((s, t) => s + t.spend, 0), value = parts.reduce((s, t) => s + t.value, 0), purchases = parts.reduce((s, t) => s + t.purchases, 0);
      const total = allSpend.reduce((s, t) => s + t.spend, 0);
      return { spend, value, purchases, roas: div(value, spend), cpa: div(spend, purchases), total_spend: total, sales: store.sales, sales_ex_bulk: store.sales_ex_bulk, orders: store.orders,
        mer: div(store.sales, total), mer_ex_bulk: div(store.sales_ex_bulk, total), cost_per_order: div(total, store.orders), aov: div(store.sales_ex_bulk, store.orders - store.bulk_orders), bulk_orders: store.bulk_orders, bulk_amount: store.bulk_amount };
    };
    const cur = side(c.from, c.to);
    const prev = c.compare === 'none' ? null : side(c.prevFrom, c.prevTo);
    // With both platforms chosen there is no single ROAS: platform sales are never added together (see `platforms`).
    const own = c.platform === 'all' ? [] : ['roas', 'value', 'purchases', 'cpa'];
    const metrics = Object.fromEntries(['spend', 'total_spend', 'sales', 'sales_ex_bulk', 'mer', 'mer_ex_bulk', 'orders', 'aov', 'cost_per_order', ...own].map((k) => [k, block(cur[k], prev ? prev[k] : null)]));
    const trendFrom = Math.min(c.from, c.to - 13);
    const trend = [];
    for (let d = Math.max(trendFrom, c.to - 59); d <= c.to; d++) {
      const meta = platformTotals(c.acc, 'meta', d, d, c.fx), google = platformTotals(c.acc, 'google', d, d, 1), store = storeDay(c.acc, d, c.rules);
      const mer = div(store.sales_ex_bulk, meta.spend + google.spend);
      trend.push({ date: isoOf(d), meta_spend: round2(meta.spend), google_spend: round2(google.spend), spend: round2(meta.spend + google.spend), sales: round2(store.sales), sales_ex_bulk: round2(store.sales_ex_bulk),
        mer: ratio(store.sales, meta.spend + google.spend), mer_ex_bulk: mer === null ? null : round2(mer), meta_roas: ratio(meta.value, meta.spend), google_roas: ratio(google.value, google.spend),
        purchases: meta.purchases + google.purchases, orders: store.orders, colour: dayColour(mer, c.rules), in_range: d >= c.from });
    }
    const platforms = ['meta', 'google'].map((p) => {
      const t = platformTotals(c.acc, p, c.from, c.to, p === 'meta' ? c.fx : 1), b = prev ? platformTotals(c.acc, p, c.prevFrom, c.prevTo, p === 'meta' ? c.fx : 1) : null;
      return { platform: p, account: ACCOUNTS[c.brand][p].name, spend: round2(t.spend), purchases: t.purchases, value: round2(t.value), roas: ratio(t.value, t.spend), cpa: ratio(t.spend, t.purchases),
        prev_roas: b ? ratio(b.value, b.spend) : null, prev_spend: b ? round2(b.spend) : null, prev_purchases: b ? b.purchases : null, prev_cpa: b ? ratio(b.spend, b.purchases) : null,
        share_of_spend: pctOf(t.spend, cur.total_spend), ...delivery(t) };
    });
    const both = platformTotals(c.acc, 'meta', c.from, c.to, c.fx);
    add(both, platformTotals(c.acc, 'google', c.from, c.to, 1));
    const week = side(c.to - 6, c.to);
    const gate = gateOf(c);
    const goal = c.rules.goal_daily_sales;
    return { ...info(c), metrics, gate, platforms, ad_total: delivery(both), platform_lines: platformLines(platforms), trend, meta_saved_to: isoOf(c.to),
      goal: { daily_sales_goal: goal, avg_sales_7d: Math.round(week.sales_ex_bulk / 7), avg_spend_7d: Math.round(week.total_spend / 7), mer_7d: gate.mer_7d,
        pct_of_goal: Math.round(week.sales_ex_bulk / 7 / goal * 100), gap: Math.max(0, Math.round(goal - week.sales_ex_bulk / 7)), spend_needed: gate.mer_7d ? Math.round(goal / gate.mer_7d) : null },
      bulk: { min_order: c.rules.bulk_order_min, orders: cur.bulk_orders, amount: round2(cur.bulk_amount) },
      targets: { roas: c.rules.target_roas, mer: c.rules.target_mer, mer_floor: c.rules.mer_floor },
      gate_lines: { green: c.rules.gate_green_3d, red: c.rules.gate_red },
      notes: ['Platform sales are what Meta and Google each claim. They are never added together: the total is the store\'s own sales.',
        c.brand === 'ridhi' ? `Meta is billed in rupees and shown in dollars at Rs ${c.rules.fx_rate} = $1 (Rules tab).` : null].filter(Boolean) };
  }],
  // The Overview strip by week or month: one row a day from `from` to `to`, as in the overview's trend (sample data starts
  // HISTORY_DAYS ago, so older days are left out).
  ['GET', '/ads/days', ({ query, db }) => {
    const c = ctx({ ...query, compare: 'none' }, db);
    const trend = [];
    for (let d = Math.max(c.from, todayNum() - HISTORY_DAYS); d <= c.to; d++) {
      const meta = platformTotals(c.acc, 'meta', d, d, c.fx), google = platformTotals(c.acc, 'google', d, d, 1), store = storeDay(c.acc, d, c.rules);
      const mer = div(store.sales_ex_bulk, meta.spend + google.spend);
      trend.push({ date: isoOf(d), meta_spend: round2(meta.spend), google_spend: round2(google.spend), spend: round2(meta.spend + google.spend), sales: round2(store.sales), sales_ex_bulk: round2(store.sales_ex_bulk),
        mer: ratio(store.sales, meta.spend + google.spend), mer_ex_bulk: mer === null ? null : round2(mer), orders: store.orders, colour: dayColour(mer, c.rules), in_range: true });
    }
    return { ...info(c), trend, gate_lines: { green: c.rules.gate_green_3d, red: c.rules.gate_red } };
  }],
  // Both brands' days added up (ads/service.py company_days).
  ['GET', '/ads/company-days', ({ query, db }) => {
    const daysOf = routes.find((r) => r[1] === '/ads/days')[2];
    const added = new Map();
    let one = null;
    for (const brand of ['ridhi', 'cpc']) {
      one = daysOf({ query: { ...query, brand, platform: 'all' }, db });
      for (const r of one.trend) {
        const t = added.get(r.date) ?? { date: r.date, spend: 0, sales_ex_bulk: 0, orders: 0 };
        t.spend += r.spend; t.sales_ex_bulk += r.sales_ex_bulk; t.orders += r.orders;
        added.set(r.date, t);
      }
    }
    const trend = [...added.values()].sort((a, b) => (a.date < b.date ? -1 : 1)).map((t) => {
      const m = div(t.sales_ex_bulk, t.spend);
      return { ...t, spend: round2(t.spend), sales_ex_bulk: round2(t.sales_ex_bulk), mer_ex_bulk: m === null ? null : round2(m) };
    });
    return { from: one.from, to: one.to, trend };
  }],
  ['GET', '/ads/campaigns', ({ query, db }) => {
    const c = ctx(query, db);
    return { ...info(c), targets: { roas: c.rules.target_roas }, campaigns: campaignRows(c) };
  }],
  ['GET', '/ads/creatives', ({ query, db }) => {
    const c = ctx({ ...query, platform: 'meta' }, db);
    const ads = metaAds(c).sort((a, b) => b.spend - a.spend);
    const counts = {};
    for (const a of ads) counts[a.verdict] = (counts[a.verdict] ?? 0) + 1;
    const bench = [...ads].filter((a) => a.lifetime.spend >= c.rules.proven_spend && a.lifetime.roas >= c.rules.scale_roas && a.lifetime.purchases >= c.rules.graduate_min_purchases)
      .sort((a, b) => b.lifetime.roas - a.lifetime.roas).slice(0, 10).map((a) => a.id);
    const acct = platformTotals(c.acc, 'meta', c.from, c.to, c.fx);
    return { ...info(c), ads, counts, winners: bench, targets: { roas: c.rules.target_roas, test_spend: c.rules.test_spend, proven_spend: c.rules.proven_spend },
      account: { roas: ratio(acct.value, acct.spend), ctr: pctOf(acct.clicks, acct.impressions), atc_rate: pctOf(acct.atc, acct.lpv), hook_rate: pctOf(acct.v3, acct.vimp), cpa: ratio(acct.spend, acct.purchases) } };
  }],
  ['GET', '/ads/funnel', ({ query, db }) => {
    const c = ctx(query, db);
    const steps = (t, b, list) => list.map(([key, label], i) => {
      const before = i ? list[i - 1][0] : null;
      return { key, label, value: t[key], previous: b ? b[key] : null, change_pct: b && b[key] ? Math.round((t[key] / b[key] - 1) * 1000) / 10 : null,
        rate: before ? pctOf(t[key], t[before]) : null, previous_rate: before && b ? pctOf(b[key], b[before]) : null };
    });
    const prev = (p) => (c.compare === 'none' ? null : platformTotals(c.acc, p, c.prevFrom, c.prevTo, p === 'meta' ? c.fx : 1));
    const store = storeTotals(c.acc, c.from, c.to, c.rules), storePrev = c.compare === 'none' ? null : storeTotals(c.acc, c.prevFrom, c.prevTo, c.rules);
    return { ...info(c),
      meta: c.platform === 'google' ? null : { steps: steps(platformTotals(c.acc, 'meta', c.from, c.to, c.fx), prev('meta'),
        [['impressions', 'Impressions'], ['clicks', 'Outbound clicks'], ['lpv', 'Landing page views'], ['atc', 'Adds to cart'], ['ic', 'Checkouts initiated'], ['purchases', 'Purchases']]) },
      google: c.platform === 'meta' ? null : { steps: steps(platformTotals(c.acc, 'google', c.from, c.to, 1), prev('google'), [['impressions', 'Impressions'], ['clicks', 'Clicks'], ['purchases', 'Purchases']]),
        note: 'Google reports clicks and purchases only; it has no page-view or cart steps.' },
      store: { sessions: block(store.sessions, storePrev?.sessions ?? null), orders: block(store.orders, storePrev?.orders ?? null),
        conversion_rate: block(pctOf(store.orders, store.sessions), storePrev ? pctOf(storePrev.orders, storePrev.sessions) : null),
        aov: block(div(store.sales_ex_bulk, store.orders - store.bulk_orders), storePrev ? div(storePrev.sales_ex_bulk, storePrev.orders - storePrev.bulk_orders) : null) } };
  }],
  // Diagnosis: a fixed, invented example of the shape modules/ads/service.py diagnosis() answers (the rules run in
  // Python only; the preview shows what a week with a cart-to-checkout leak and a tired ad looks like).
  ['GET', '/ads/diagnosis', ({ query, db }) => dxAnswer(query, db)],
  // The same days' store figures that fit the advice (modules/ads/store_fit.py); invented, like the leaks above.
  ['GET', '/ads/diagnosis/store', ({ query, db }) => {
    const d = dxAnswer(query, db);
    return { brand: d.brand, from: d.from, to: d.to, missing: [], setup: { ad_sets: 31, advantage: 27 },
      sale: { code_share: 64.0, code_share_before: 31.5, top_code: 'DEMO20', top_code_share: 42.0, aov_with_code: 108.4, aov_without_code: 126.9 },
      fits: {
        F1: { facts: ['No free-shipping amount is set for this store.', 'Average order $117.30 ($119 before), half of orders under $84.',
          'Express pay is already used for Shopify Pay 68%, Apple Pay 14%.'],
        actions: ['Set free shipping at $135 (about 15% above the $117.30 average order) and show the amount left in the cart.', 'Show shipping cost early; do not surprise people in the cart.'] },
        B2: { facts: ['27 of 31 active ad sets already use Advantage+ audience.'],
          actions: ['Audiences are already Advantage+, so widening further adds little: launch new creative angles (gifting, room makeover, the craft) to reach new people.',
            'Exclude people who bought in the last 30 days from prospecting; cap retargeting budget.'] },
      },
      lines: {} };
  }],
  ['PATCH', '/ads/diagnosis/:id', ({ params, query, body, db }) => {
    if (!['open', 'done', 'skipped'].includes(body.status)) throw new DemoError(400, "status must be 'open', 'done' or 'skipped'.", 'bad_request');
    const d = dxAnswer(query, db);
    const f = d.findings.find((x) => x.id === params.id);
    if (!f) throw new DemoError(404, 'That finding no longer applies.', 'not_found');
    if (body.status === 'open') delete db.ads.status[d.brand][f.id];
    else db.ads.status[d.brand][f.id] = body.status;
    db.ads.history.unshift({ id: db.ads.history.length + 1, brand: d.brand, action_id: f.id, title: `${f.title}: ${f.entity.name}`, group: 'diagnosis', status: body.status, by: 'Demo user', at: new Date().toISOString() });
    return { ...f, status: body.status };
  }],
  ['GET', '/ads/gap', ({ query, db }) => {
    const c = ctx({ ...query, platform: 'meta', from: undefined, to: undefined }, db);
    const pairs = gapPairs(c);
    return { brand: c.brand, as_of: isoOf(c.to), pairs, moves: cboMoves(c, pairs), missing: pairs.reduce((s, p) => s + p.missing, 0),
      rule: { roas: c.rules.move_cbo_roas, purchases: c.rules.move_cbo_purchases, max_ads: c.rules.cbo_max_ads },
      note: 'Ads are matched by their post, not by their code, because a code can be reused for a different product.' };
  }],
  // Ads > Checks (team feedback, 12 Dec 2026): sample set-up mistakes on the demo's own live ads, one of each kind,
  // so the page can be seen. The real checks are in ads/setup_checks.py.
  ['GET', '/ads/checks', ({ query, db }) => checksAnswer(ctx({ ...query, platform: 'meta', from: undefined, to: undefined }, db), db)],
  // Mark fixed / Not fixed and Read again now (owner, 17 Dec 2026; ads/check_fix_service.py). The demo has no Meta reads:
  // a marked problem waits until Read again, which here always finds it still there.
  ['POST', '/ads/checks/fixed', ({ query, body, db }) => {
    const c = ctx({ ...query, platform: 'meta', from: undefined, to: undefined }, db);
    const all = checksAnswer(c, db);
    const p = [...all.problems, ...all.marked].find((x) => x.id === body.id);
    if (!p) throw new DemoError(404, 'That problem is no longer on Checks: reload the page.', 'not_found');
    todayMarks(db, c.brand)[`setup:${p.id}`] = body.fixed === false ? undefined
      : { status: 'done', on: isoOf(todayNum()), by: 'Demo user', at: new Date().toISOString() };
    return { id: p.id, name: p.name, state: body.fixed === false ? 'open' : 'marked' };
  }],
  ['POST', '/ads/checks/read-again', ({ query, body, db }) => {
    const c = ctx({ ...query, platform: 'meta', from: undefined, to: undefined }, db);
    const all = checksAnswer(c, db);
    const ps = [...all.problems, ...all.marked].filter((x) => x.ad_id === body.ad_id && REREAD_CHECKS.includes(x.check));
    if (!ps.length) throw new DemoError(404, 'That ad has nothing Read again can check now: reload the page.', 'not_found');
    ps.forEach((p) => { todayMarks(db, c.brand)[`setup:${p.id}`] = undefined; });
    return { ad_id: body.ad_id, name: ps[0].name, still: ps, cleared: 0 };
  }],
  ['GET', '/ads/audiences', ({ query, db }) => audiencesAnswer(ctx({ ...query, platform: 'meta', from: undefined, to: undefined }, db))],
  // Ads > Today (owner, 11 Dec 2026; docs/plans/ads-today.md): the same rules' cards in one ranked list, with Done,
  // Dismiss (with a reason) and Look again (with a day). The demo has no Diagnosis or Google cards.
  ['GET', '/ads/today', ({ query, db }) => todayAnswer(ctx({ ...query, from: undefined, to: undefined }, db), db)],
  ['POST', '/ads/today/mark', ({ query, body, db }) => {
    const c = ctx({ ...query, from: undefined, to: undefined }, db);
    const t = todayAnswer(c, db);
    if (!TODAY_MARKS.includes(body.status)) throw new DemoError(400, "status must be 'done', 'dismissed', 'later' or 'open'.", 'bad_request');
    const card = [...t.cards, ...t.later, ...t.marked].find((x) => x.id === body.id);
    if (!card) throw new DemoError(404, 'That card is no longer on Today: reload the page.', 'not_found');
    const reason = String(body.reason ?? '').replace(/\s+/g, ' ').trim();
    if (body.status === 'dismissed' && (reason.length < 3 || reason.length > 300)) throw new DemoError(400, 'Say why in 3 to 300 characters, so the team knows why it was dismissed.', 'bad_request');
    const ahead = /^\d{4}-\d{2}-\d{2}$/.test(body.look_again ?? '') ? dayNum(body.look_again) - todayNum() : NaN;
    if (body.status === 'later' && !(ahead >= 1 && ahead <= 60)) throw new DemoError(400, 'Pick a day to look again from tomorrow to 60 days ahead.', 'bad_request');
    const extras = body.status === 'dismissed' ? { reason } : body.status === 'later' ? { look_again: body.look_again } : {};
    todayMarks(db, c.brand)[card.id] = body.status === 'open' ? undefined : { status: body.status, on: isoOf(todayNum()), ...extras };
    db.ads.history.unshift({ id: db.ads.history.length + 1, brand: c.brand, action_id: card.id, title: card.title, group: card.group,
      status: body.status === 'done' || body.status === 'open' ? body.status : 'skipped', by: 'Demo user', at: new Date().toISOString(), ...extras });
    return { ...card, state: body.status, ...extras };
  }],
  ['GET', '/ads/rules', ({ query, db }) => {
    const c = ctx(query, db);
    return { brand: c.brand, rules: c.rules, defaults: DEFAULT_RULES, meta_currency: ACCOUNTS[c.brand].meta.currency, glossary: GLOSSARY.map(([term, meaning]) => ({ term, meaning })),
      offer: db.ads.offer?.[c.brand] ?? { live_offer: null, updated_by: null, updated_at: null }, // a demo saved before 11 Dec 2026 has no offer
      claims: demoClaims(db, c.brand), ad_rules: demoAdRules(db, c.brand) };
  }],
  ['GET', '/ads/rules/ad-choices', ({ query, db }) => {
    const c = ctx({ ...query, platform: 'meta' }, db);
    const ads = metaAds(c);
    const named = (pairs) => [...new Map(pairs).entries()].map(([id, label]) => ({ id, label })).sort((a, b) => a.label.localeCompare(b.label));
    return { campaign: named(ads.map((a) => [a.campaign_id, a.campaign])), ad_set: named(ads.map((a) => [a.ad_set, `${a.ad_set} · ${a.campaign}`])),
      ad: named(ads.map((a) => [a.id, `${a.name} · ${a.ad_set}`])) };
  }],
  ['POST', '/ads/rules/ad-rules', ({ query, body, db }) => {
    const c = ctx(query, db);
    const list = db.ads.adRules?.[c.brand] ?? [];
    const rule = { id: `demo-rule-${Date.now()}`, ...demoCheckedRule(body, list) };
    db.ads.adRules = { ...(db.ads.adRules ?? {}), [c.brand]: [...list, rule] };
    return { rule };
  }],
  ['PATCH', '/ads/rules/ad-rules/:id', ({ params, query, body, db }) => {
    const c = ctx(query, db);
    const list = db.ads.adRules?.[c.brand] ?? [];
    if (!list.some((r) => r.id === params.id)) throw new DemoError(400, 'This rule was deleted meanwhile: reload the page.', 'bad_request');
    const rule = { id: params.id, ...demoCheckedRule(body, list.filter((r) => r.id !== params.id)) };
    db.ads.adRules = { ...db.ads.adRules, [c.brand]: list.map((r) => r.id === params.id ? rule : r) };
    return { rule };
  }],
  ['DELETE', '/ads/rules/ad-rules/:id', ({ params, query, db }) => {
    const c = ctx(query, db);
    const list = db.ads.adRules?.[c.brand] ?? [];
    const rule = list.find((r) => r.id === params.id);
    if (!rule) throw new DemoError(400, 'This rule was already deleted: reload the page.', 'bad_request');
    db.ads.adRules = { ...db.ads.adRules, [c.brand]: list.filter((r) => r.id !== params.id) };
    return { rule };
  }],
  // The claims guard (17 Dec 2026): the demo shows it switched on, as the Python module does with ADS_CLAIMS_GUARD=on.
  ['PATCH', '/ads/rules/claims', ({ query, body, db }) => {
    const c = ctx(query, db);
    if (!body || typeof body !== 'object' || Array.isArray(body) || !Object.keys(body).length) throw new DemoError(400, 'Send the claims to change as {claim: true or false}.', 'bad_request');
    const marks = { ...(db.ads.claims?.[c.brand]?.marks ?? {}) };
    for (const [k, v] of Object.entries(body)) {
      const claim = DEMO_CLAIMS.find((x) => x.key === k);
      if (!claim) throw new DemoError(400, `Unknown claim '${k}': reload the page.`, 'bad_request');
      if (!claim.confirmable) throw new DemoError(400, `${claim.label} cannot be confirmed here. ${claim.why_locked}`, 'bad_request');
      if (typeof v !== 'boolean') throw new DemoError(400, `Send true or false for ${claim.label}.`, 'bad_request');
      if (v) marks[k] = true; else delete marks[k];
    }
    db.ads.claims ??= {};
    db.ads.claims[c.brand] = { marks, updated_by: 'Demo user', updated_at: new Date().toISOString() };
    return demoClaims(db, c.brand);
  }],
  ['PATCH', '/ads/rules', ({ query, body, db }) => {
    const c = ctx(query, db);
    const next = { ...c.rules };
    for (const [k, v] of Object.entries(body ?? {})) {
      if (!(k in DEFAULT_RULES)) throw new DemoError(400, `Unknown setting: ${k}.`, 'bad_request');
      const [lo, hi] = RULE_LIMITS[k] ?? [0.1, 100000];
      if (typeof v !== 'number' || !Number.isFinite(v) || v < lo || v > hi) throw new DemoError(400, `${k} must be a number between ${lo} and ${hi}.`, 'bad_request');
      next[k] = v;
    }
    if (next.cbo_min_ads > next.cbo_max_ads) throw new DemoError(400, 'The smallest number of ads in a CBO cannot be above the largest.', 'bad_request');
    if (next.extend_roas > next.win_roas) throw new DemoError(400, "'More days: ROAS at least' cannot be above 'Win: ROAS at least'.", 'bad_request');
    // As metrics.ORDERED_RULES (tester review, 18 Dec 2026).
    for (const [low, high, words] of [['gate_red', 'gate_green_3d', "'Red: MER below' cannot be above 'Green: 3-day MER at least'."],
        ['gate_red', 'gate_green_7d', "'Red: MER below' cannot be above 'Green: 7-day MER at least'."],
        ['budget_down_7d', 'budget_up_7d', "'Lower: 7-day ROAS below' cannot be above 'Raise: 7-day ROAS at least'."],
        ['budget_down_3d', 'budget_up_3d', "'Lower: 3-day ROAS below' cannot be above 'Raise: 3-day ROAS at least'."],
        ['stop_roas', 'scale_roas', "'Stop: ROAS below' cannot be above 'Scale or proven: ROAS at least'."]])
        if (next[low] > next[high]) throw new DemoError(400, words, 'bad_request');
    const extended = next.test_spend + next.test_spend * next.extend_days / 3;
    if (extended >= next.proven_spend) throw new DemoError(400, `The test spend plus ${next.extend_days} more days ($${Math.round(extended).toLocaleString('en-US')}) must stay under the proven spend ($${next.proven_spend}): give fewer days or raise the proven spend.`, 'bad_request');
    if (next.fx_rate !== c.rules.fx_rate) next.fx_from = isoOf(todayNum());
    db.ads.rules[c.brand] = next;
    return { brand: c.brand, rules: next };
  }],
  // The live offer, which Creative's version briefs write into new versions (on Rules since 11 Dec 2026).
  ['PATCH', '/ads/rules/offer', ({ query, body, db }) => {
    const c = ctx(query, db);
    if (!body || typeof body !== 'object' || Object.keys(body).join() !== 'live_offer') throw new DemoError(400, 'Send the live offer as {live_offer: text}.', 'bad_request');
    const text = String(body.live_offer ?? '').trim();
    if (text.length > 200) throw new DemoError(400, 'The live offer is longer than 200 characters.', 'bad_request');
    db.ads.offer ??= {};
    db.ads.offer[c.brand] = { live_offer: text || null, updated_by: 'Demo user', updated_at: new Date().toISOString() };
    return db.ads.offer[c.brand];
  }],
  // Both brands together (the company view on the Overview when the top bar says All): the same shape as the Python
  // module's GET /api/ads/company, built from each brand's own overview answer.
  ['GET', '/ads/company', ({ query, db }) => {
    const overviewOf = routes.find((r) => r[1] === '/ads/overview')[2];
    const parts = ['ridhi', 'cpc'].map((brand) => ({ brand, o: overviewOf({ query: { ...query, brand, platform: 'all' }, db }) }));
    const sum = (key, side) => parts.reduce((s, p) => s + (p.o.metrics[key][side] ?? 0), 0);
    const pair = (key) => [sum(key, 'value'), parts.every((p) => p.o.metrics[key].baseline_value === null) ? null : sum(key, 'baseline_value')];
    const [spend, spendB] = pair('total_spend'), [sales, salesB] = pair('sales'), [ex, exB] = pair('sales_ex_bulk'), [orders, ordersB] = pair('orders');
    const days = new Map();
    for (const { brand, o } of parts) for (const r of o.trend) {
      const t = days.get(r.date) ?? { date: r.date, spend: 0, sales_ex_bulk: 0 };
      t.spend += r.spend; t.sales_ex_bulk += r.sales_ex_bulk;
      t[`${brand}_spend`] = r.spend; t[`${brand}_sales_ex_bulk`] = r.sales_ex_bulk; t[`${brand}_mer_ex_bulk`] = r.mer_ex_bulk;
      days.set(r.date, t);
    }
    const LABEL = { ridhi: 'Demo Ridhi', cpc: 'Demo CPC' };
    const first = parts[0].o;
    return { from: first.from, to: first.to, days: first.days, compare: first.compare,
      metrics: { spend: block(spend, spendB), sales: block(sales, salesB), sales_ex_bulk: block(ex, exB), orders: block(orders, ordersB),
        mer_ex_bulk: block(div(ex, spend), spendB ? div(exB, spendB) : null), cost_per_order: block(div(spend, orders), ordersB ? div(spendB, ordersB) : null) },
      brands: parts.map(({ brand, o }) => ({ brand, label: LABEL[brand], ready: true, gate: o.gate, targets: o.targets, gate_lines: o.gate_lines,
        metrics: { total_spend: o.metrics.total_spend, sales_ex_bulk: o.metrics.sales_ex_bulk, mer_ex_bulk: o.metrics.mer_ex_bulk, orders: o.metrics.orders },
        share_of_spend: pctOf(o.metrics.total_spend.value, spend), platforms: o.platforms, goal: o.goal, meta_saved_to: o.meta_saved_to, google_saved_to: null })),
      // Each platform's spend over both brands (spend can be added; claimed sales and ROAS stay per brand).
      platforms: ['meta', 'google'].map((platform) => {
        const v = parts.reduce((n, p) => n + (p.o.platforms.find((x) => x.platform === platform)?.spend ?? 0), 0);
        return { platform, spend: round2(v), share_of_spend: pctOf(v, spend) };
      }).filter((p) => p.spend > 0),
      trend: [...days.values()].sort((a, b) => (a.date < b.date ? -1 : 1)).map((t) => ({ ...t, spend: round2(t.spend), sales_ex_bulk: round2(t.sales_ex_bulk),
        mer_ex_bulk: t.spend ? round2(t.sales_ex_bulk / t.spend) : null })),
      notes: ['Both brands together: ad spend is Meta and Google for both brands; store sales are both stores’ own orders (bulk orders left out of ROAS). Platform-claimed sales are never added together.',
        'Each brand keeps its own spend call, rules and goal: open a brand to act on it.'] };
  }],
];

/* ------------------------------------------------------------------ Diagnosis sample (invented figures) */
const DX_ACTIONS = {
  F1: ['Show shipping cost early; set a free-shipping threshold just above the average order.', 'Offer Shop Pay / Apple Pay / Google Pay buttons in the cart.'],
  C4: ['Refresh: same concept with a new first frame, format or copy.', 'Retire the ad after two refreshes that do not bring the rate back.'],
  B1: ['Broaden targeting (Advantage+ audience) so Meta can find cheaper impressions.', 'Move budget to the campaigns and placements with the lowest CPM for their ROAS.', 'If MER still holds, accept it for the season; otherwise lower spend 10 to 20%.'],
  E1: ['Show reviews and the delivery date next to the add-to-cart button.', 'Make sizes and variants obvious; add a sticky add-to-cart button on mobile.', 'Check the page matches the ad (same product, same price).'],
  B3: ['Consolidate: fewer, bigger ad sets (or move the ads into one CBO campaign).', 'Give the best ad sets enough budget for ~50 purchases a week (CPA x 50 / 7 a day).', 'Avoid big edits (budget jumps over 20%, new audiences) that restart learning.'],
  B2: ['Broaden the audience (Advantage+ audience, wider ages, more countries) or add lookalikes.', 'Launch new creative angles, not only new versions of the same ad.', 'Exclude people who bought in the last 30 days from prospecting; cap retargeting budget.'],
  C1: ['New opening: product in motion, a pattern break or a bold text hook in frame 1.', 'Keep the rest of the video; test 2 to 3 new hooks on it.'],
};
const DX_SAMPLE = [
  ['F1', 'checkout', 'Carts are not turning into checkouts', 'People add to cart but do not start checkout: shipping cost or delivery time shown in the cart, a minimum order, or no express payment.', 'Website',
    { id: 'account', name: 'Whole account', level: 'account' }, 'act', 8180, ['Cart to checkout 32.4% vs 40.0% (its own earlier days), -19%.', 'Worth about $8,180 in this window at the baseline rate.']],
  ['B1', 'auction', 'Paying more to be seen', 'Cost per 1,000 impressions rose while the ad and the site did not change much: auction pressure (season, competitors) or an audience that is too narrow.', 'Media buyer',
    { id: 'account', name: 'Whole account', level: 'account' }, 'act', 5230, ['CPM $50 vs $42 on its own earlier days, +18%.', 'ROAS 1.67 (target 2.2).']],
  ['E1', 'page', 'Landing page does not persuade', 'Visitors arrive (click-through is fine) but few add to cart: a landing or product page problem (photos, price, sizes, reviews, speed, variant choice).', 'Website',
    { id: 'demo-ad-12', name: 'TC12 | Round tablecloth | Room reveal', level: 'ad' }, 'act', 1460, ['Page to add to cart 6.1% vs 11.8% (its own earlier days), -48%.', 'Worth about $1,460 in this window at the baseline rate.']],
  ['C4', 'ad', 'The ad is tiring', 'Click-through rate fell against the ad’s own past: the audience has seen it too often.', 'Creative',
    { id: 'demo-ad-4', name: 'Q4 | Quilt | Founder story', level: 'ad' }, 'act', 940, ['Click-through rate 1.12% vs 1.71% (its own earlier days), -35%.', 'Worth about $940 in this window at the baseline rate.']],
  ['B3', 'auction', 'Ad sets stuck in learning', 'Meta marks these ad sets learning limited: they do not reach the ~50 purchases a week Meta needs to optimise, so delivery stays unstable and expensive.', 'Media buyer',
    { id: 'account', name: 'Whole account', level: 'account' }, 'act', null, ['9 of 31 active ad sets are learning limited; they spent $3,940 in 7 days (27% of ad set spend).', 'Largest: Quilt testing | Broad ($1,210); Runner | Interests ($880); Stripe | LAL 1% ($640).']],
  ['B2', 'auction', 'The same people see the ads too often', 'Frequency is high: the audience has seen the ads many times this week, so it is saturated. Costs rise and clicks fall because Meta runs out of new people to show.', 'Media buyer',
    { id: 'account', name: 'Whole account', level: 'account' }, 'act', null, ['Frequency 3.4 in 7 days: each person reached saw the ads 3.4 times (limit 3 for prospecting).', 'The week before: 2.7.', 'CPM $50 vs $42 the week before.']],
  ['C1', 'ad', 'The first 3 seconds do not stop people', 'Few people watch past 3 seconds: the opening frame does not grab attention.', 'Creative',
    { id: 'demo-ad-31', name: 'R31 | Runner | Table flat lay', level: 'ad' }, 'watch', null, ['Hook rate 16.2% vs 20.0% (the reference line), -19%.']],
];
function dxAnswer(query, db) {
  const brand = query.brand;
  if (!ACCOUNTS[brand]) throw new DemoError(400, "brand must be 'ridhi' or 'cpc'. Ads shows one brand at a time.", 'bad_request');
  const days = Number(query.days ?? 7);
  if (![7, 14, 28].includes(days)) throw new DemoError(400, 'days must be one of 7, 14, 28.', 'bad_request');
  const to = todayNum() - 3, from = to - days + 1;
  const status = db.ads.status[brand] ?? {};
  const findings = DX_SAMPLE.map(([code, step, title, cause, owner, entity, severity, money, evidence]) => {
    const id = `dx:${code}:${entity.id}`;
    return { id, code, step, title, cause, owner, entity, severity, money_at_stake: money, evidence, actions: DX_ACTIONS[code],
      where: entity.level === 'ad' ? { campaign: 'CBO | Sales | Demo scaling', format: 'video', product_line: 'all' } : {}, status: status[id] ?? 'open' };
  });
  const open = findings.filter((f) => f.status === 'open');
  const act = open.filter((f) => f.severity === 'act');
  const tile = (key, label, value, baseline, state) => ({ key, label, value, baseline, state, source: 'own', change_pct: baseline ? Math.round((value / baseline - 1) * 1000) / 10 : null });
  return {
    brand, platform: 'meta', from: isoOf(from), to: isoOf(to), days, compare: null,
    baseline: { from: isoOf(from - 28), to: isoOf(from - 1), days: 28 }, thin_baseline: false,
    delivery: { from: isoOf(to - 6), to: isoOf(to), frequency: 3.4, frequency_base: 2.7, reach: 61200, ad_sets: 31, learning_limited: 9, learning: 17, learned: 5 },
    health: [tile('cpm', 'Cost per 1,000 impressions', 50.2, 42.5, 'red'), tile('hook', 'Hook rate', 0.27, 0.28, 'green'),
      tile('ctr', 'Click-through rate', 0.0409, 0.0402, 'green'), tile('page_load', 'Click to page view', 0.863, 0.87, 'green'),
      tile('atc_rate', 'Page to add to cart', 0.124, 0.127, 'green'), tile('checkout_rate', 'Cart to checkout', 0.324, 0.40, 'red'),
      tile('purchase_rate', 'Checkout to purchase', 0.503, 0.51, 'green'), tile('aov', 'Average order value', 117.3, 119.0, 'green')],
    why: { roas: 1.67, baseline_roas: 2.34, change_pct: -28.6, split: true, drivers: [
      { key: 'checkout_rate', label: 'Cart to checkout', value: 0.324, baseline: 0.40, change_pct: -19, effect_pct: -19.0, share_pct: 58, pushes: 'down' },
      { key: 'cpm', label: 'Auction cost (CPM)', value: 50.2, baseline: 42.5, change_pct: 18.1, effect_pct: -15.3, share_pct: 38, pushes: 'down' },
      { key: 'atc_rate', label: 'Page to add to cart', value: 0.124, baseline: 0.127, change_pct: -2.4, effect_pct: -2.4, share_pct: 3, pushes: 'down' },
      { key: 'ctr', label: 'Click-through rate', value: 0.0409, baseline: 0.0402, change_pct: 1.7, effect_pct: 1.7, share_pct: -2, pushes: 'up' },
      { key: 'aov', label: 'Average order value', value: 117.3, baseline: 119.0, change_pct: -1.4, effect_pct: -1.4, share_pct: 1.5, pushes: 'down' },
      { key: 'purchase_rate', label: 'Checkout to purchase', value: 0.503, baseline: 0.51, change_pct: -1.4, effect_pct: -1.4, share_pct: 1, pushes: 'down' },
      { key: 'page_load', label: 'Click to page view', value: 0.863, baseline: 0.87, change_pct: -0.8, effect_pct: -0.8, share_pct: 0.5, pushes: 'down' }] },
    account: { spend: 20868, value: 34850, roas: 1.67, target_roas: db.ads.rules[brand]?.target_roas ?? 2.2 },
    counts: { act: act.length, watch: open.length - act.length, total: findings.length },
    top_money: Math.max(0, ...act.map((f) => f.money_at_stake ?? 0)),
    findings,
    notes: ['Sample figures in the preview copy. On real data each step is judged against its own 28 days before the window.',
      'Money at stake: the revenue the window would have had with only that step back at its normal. Findings overlap, so they are not added up.',
      'The window ends 3 days before today, so Meta has had time to attribute the purchases.'],
    read_only: 'Flowmerce does not change anything in Meta or Google. Make the change in the ad account, then mark it done here.',
  };
}

/* ------------------------------------------------------------------ Ads > Today */
const TODAY_MARKS = ['done', 'dismissed', 'later', 'open'];
const TODAY_GROUPS = { stop: 'Stop', budget: 'Budget', idle: 'Not spending', offer: 'Old sale text', result: 'Test result', refresh: 'Scale a winner',
  test: 'Fair test', stalled: 'Stalled tests', iterate: 'New version', grow: 'Next test', diagnosis: 'Diagnosis', google: 'Google',
  setup: 'Set-up check', audience: 'Placement or audience' };
// A test ad still under its test spend after this many full days is stalled (owner, 11 Dec 2026; as ads/today.py).
const STALLED_DAYS = 14;
// Retargeting and bottom-of-funnel ad sets spend little by nature and are never stalled (owner, 11 Dec 2026).
const RETARGETING_NAME = /retarget|remarket|\bbofu?\b/i;
const isStalled = (a) => a.status === 'ACTIVE' && a.campaign_type !== 'catalog' && a.verdict === 'testing' && a.days_live >= STALLED_DAYS
  && !RETARGETING_NAME.test(`${a.campaign} ${a.ad_set}`);
/** One Stalled tests card per ad set: the ABO ads with a purchase at the winner's ROAS get a fair test, the rest are turned off. */
function stalledCards(ads, r) {
  const sets = new Map();
  for (const a of ads.filter(isStalled)) sets.set(a.ad_set, [...(sets.get(a.ad_set) ?? []), a]);
  return [...sets.values()].map((list) => stalledCard(list, r));
}
function stalledCard(list, r) {
  const ads = [...list].sort((x, y) => y.lifetime.spend - x.lifetime.spend);
  const worth = (a) => a.campaign_type === 'abo' && a.lifetime.purchases >= 1 && (a.lifetime.roas ?? 0) >= r.win_roas;
  const retest = ads.filter(worth), off = ads.filter((a) => !worth(a));
  const test = Math.round(r.test_spend), days = ads.map((a) => a.days_live).sort((x, y) => x - y);
  const count = (n, thing) => `${n} ${thing}${n === 1 ? '' : 's'}`;
  const line = (a) => `${a.name} ($${Math.round(a.lifetime.spend)}, ${a.lifetime.purchases ? `${count(a.lifetime.purchases, 'purchase')}, ROAS ${(a.lifetime.roas ?? 0).toFixed(2)}` : 'no purchase'})`;
  const plan = [off.length ? `turn off ${off.length}` : '', retest.length ? `re-test ${retest.length}` : ''].filter(Boolean).join(', ');
  const money = Math.round(ads.reduce((sum, a) => sum + (a.spend_7d || 0), 0) / 7);
  const why = ads[0].campaign_type === 'cbo' ? `In a CBO Meta chooses which ads get the money; after ${STALLED_DAYS}+ full days it has not given these their $${test} test spend.`
    : `After ${STALLED_DAYS}+ full days none has had its $${test} test spend.`;
  return { id: `stalled:${ads[0].ad_set}`, group: 'stalled', title: ads[0].ad_set, where: ads[0].campaign,
    current: `${count(ads.length, 'test ad')} under $${test} after ${days[0] === days.at(-1) ? days[0] : `${days[0]} to ${days.at(-1)}`} full days`,
    proposed: plan[0].toUpperCase() + plan.slice(1),
    evidence: [why, retest.length ? `Re-test in a new ad set, $${test} over ${FAIR_TEST_DAYS} days: ${retest.map(line).join('; ')}.` : '',
      off.length ? `Turn off: ${off.map(line).join('; ')}.` : ''].filter(Boolean).join(' '),
    confidence: 'High', money_per_day: money, money_label: money ? `$${money}/day spent on them` : '', platform: 'meta' };
}
const TODAY_ORDER = Object.keys(TODAY_GROUPS);
const MARK_HOLDS_DAYS = 7;
const todayMarks = (db, brand) => ((db.ads.today ??= { ridhi: {}, cpc: {} })[brand] ??= {});
/** A card's state from its mark: a Done or Dismiss holds 7 days, a Look again until its day (as ads/today.py). */
function markState(mark, today) {
  if (!mark) return 'open';
  if (mark.status === 'later') return mark.look_again && dayNum(mark.look_again) > today ? 'later' : 'open';
  return today - dayNum(mark.on) < MARK_HOLDS_DAYS ? mark.status : 'open';
}
/** An Actions suggestion as a Today card, with the money per day it is about. */
function todayCard(a) {
  const money = Math.abs(Math.round(a.daily_impact || 0));
  const label = a.group === 'stop' ? (money ? `$${money}/day spent on it` : '') : a.group === 'budget' ? `${a.daily_impact > 0 ? '+' : '−'}$${money}/day`
    : a.group === 'test' ? `$${money}/day for the test` : '';
  return { id: a.id, group: a.group, title: a.title, where: a.where, current: a.current, proposed: a.proposed, evidence: a.evidence,
    confidence: a.confidence, money_per_day: a.group === 'test' ? 0 : money, money_label: label, platform: 'meta', ...(a.tab ? { tab: a.tab } : {}) };
}
/* ------------------------------------------------------------------ Audiences (team feedback, 12 Dec 2026, point 5) */
// The demo has no Meta age, placement or state figures, so each product line's own 30 days are spread over sample
// segments and states (share of spend, ROAS against the line: 0 = no sale). The flags, related lines and remakes
// follow ads/audiences.py.
const AGE_SAMPLE = [['65+|female', 0.34, 1.25], ['55-64|female', 0.24, 1.1], ['45-54|female', 0.14, 0.9], ['35-44|female', 0.08, 0.6],
  ['65+|male', 0.06, 0.4], ['25-34|female', 0.06, 0], ['55-64|male', 0.04, 0.5], ['18-24|female', 0.04, 0]];
const PLACE_SAMPLE = [['instagram|feed|iphone', 0.3, 1.2], ['facebook|feed|iphone', 0.25, 1.15], ['instagram|instagram_stories|iphone', 0.12, 0.9],
  ['facebook|facebook_reels|iphone', 0.1, 0.8], ['facebook|feed|ipad', 0.08, 0.35], ['facebook|feed|desktop', 0.07, 1],
  ['audience_network|an_classic|android_smartphone', 0.08, 0]];
const STATE_SAMPLE = [['Florida', 0.14], ['California', 0.13], ['Texas', 0.11], ['New York', 0.08], ['North Carolina', 0.06], ['Georgia', 0.05], ['Virginia', 0.05]];
const RELATED = [['rectangle', 'round', 'stripe', 'runner'], ['quilt', 'pillow']];
const AUD_WORDS = { facebook: 'Facebook', instagram: 'Instagram', audience_network: 'Audience Network', feed: 'Feed', instagram_stories: 'Stories',
  facebook_reels: 'Reels', an_classic: 'Native and banner', iphone: 'iPhone', ipad: 'iPad', desktop: 'Desktop', android_smartphone: 'Android phone', female: 'Women', male: 'Men' };
const AUD_DO = { age_gender: 'Lower its bid with a value rule. A strict age or gender limit needs Advantage+ audience turned off.',
  placement: 'Exclude this placement for the account, or lower its bid with a value rule.',
  position: 'Exclude this placement for the account, or lower its bid with a value rule.',
  device: 'Exclude this device for the account, or lower its bid with a value rule.' };
// Whole account (point 6, as audiences.py): tablets together, placements without the device, then Today's cards.
const DEVICE_GROUP = { iphone: 'phone', android_smartphone: 'phone', ipod: 'phone', ipad: 'tablet', android_tablet: 'tablet', desktop: 'desktop' };
const DEVICE_LABEL = { phone: 'Phones', tablet: 'Tablets', desktop: 'Desktop', other: 'Other devices' };
const ACCOUNT_LISTS = [['device', 'Device ads are seen on'], ['position', 'Where ads show'], ['placement', 'Where ads show, by device'], ['age_gender', 'Who buys: age and gender']];
// As audiences.SEGMENT_WORD and GRID_GENDERS (owner, 18 Dec 2026).
const SEGMENT_WORD = { device: 'Device', position: 'Placement', placement: 'Placement and device', age_gender: 'Age group' };
const GRID_GENDERS = ['female', 'male'];
const CARD_LISTS = ['device', 'position', 'age_gender'];
const audMoney = (v) => `$${Math.round(v).toLocaleString('en-US')}`;
const AUD_SPLITS = [['age_gender', 'Who buys: age and gender', AGE_SAMPLE], ['placement', 'Where ads show, by device', PLACE_SAMPLE]];
const relatedLines = (line) => (RELATED.find((g) => g.includes(line)) ?? [line]).filter((x) => x !== line);
const segLabel = (split, seg) => {
  const p = seg.split('|');
  if (split === 'device') return DEVICE_LABEL[seg] ?? seg;
  return split === 'age_gender' ? `${AUD_WORDS[p[1]]} ${p[0]}` : p.map((w) => AUD_WORDS[w] ?? w).join(' · ');
};
/** As audiences.can_change: a row Meta could not name (unknown, other devices) is shown but never flagged. */
const canChange = (split, seg) => (split === 'device' ? seg !== 'other' : !seg.split('|').includes('unknown'));
/** As audiences.flag: judged from segment_spend_x × the line's cost per purchase; no sale, or ROAS under segment_weak_pct %. */
function segFlag(split, s, line, r, against = 'line') {
  if (!(line.purchases > 0)) return null;
  const cost = line.spend / line.purchases;
  if (s.spend < r.segment_spend_x * cost) return null;
  const words = { line: 'this product line', account: 'all products' }[against] ?? against;
  if (!(s.purchases > 0)) return { kind: 'no_sale', why: `No sale on ${audMoney(s.spend)}: ${(s.spend / cost).toFixed(1)}× the cost per purchase of ${words} (${audMoney(cost)}).`, do: AUD_DO[split] };
  if (s.roas < (line.value / line.spend) * r.segment_weak_pct / 100) return { kind: 'weak', why: `ROAS ${s.roas.toFixed(2)} against ${(line.value / line.spend).toFixed(2)} for ${words}.`, do: AUD_DO[split] };
  return null;
}
/** As audiences.grid_tone: a row's colour against its list (line: spend, purchases, value). */
function segTone(split, s, line, r) {
  if (!canChange(split, s.segment) || !(line.purchases > 0) || s.spend < r.segment_spend_x * line.spend / line.purchases) return 'unjudged';
  const f = segFlag(split, s, line, r);
  if (f) return f.kind;
  return s.roas >= line.value / line.spend ? 'above' : 'below';
}
/** As audiences.age_grid: oldest first, a women's and a men's box each; unknown ages and genders as one share. */
function ageGrid(segments, line, r) {
  const inGrid = (seg) => { const [age, g] = seg.split('|'); return age !== 'unknown' && GRID_GENDERS.includes(g); };
  const ages = [...new Set(segments.filter((x) => inGrid(x.segment)).map((x) => x.segment.split('|')[0]))].sort().reverse();
  const share = (spend) => (line.spend ? Math.round(1000 * spend / line.spend) / 10 : 0);
  const cell = (seg) => {
    const x = segments.find((y) => y.segment === seg);
    return x && x.spend > 0 ? { spend: x.spend, purchases: x.purchases, roas: x.roas, share_pct: share(x.spend), tone: segTone('age_gender', x, line, r) } : null;
  };
  const other = segments.filter((x) => !inGrid(x.segment)).reduce((t, x) => t + x.spend, 0);
  return { rows: ages.map((age) => ({ age, cells: GRID_GENDERS.map((g) => cell(`${age}|${g}`)) })), other_share_pct: share(other) };
}
/** One list as audiences.split_view: each row's flag and colour, the list's totals, the grid for age and gender. */
function audView(split, label, segments, line, r, against) {
  const rows = segments.map((x) => ({ ...x, tone: segTone(split, x, line, r), flag: canChange(split, x.segment) ? segFlag(split, x, line, r, against) : null }));
  return { split, label, segment_word: SEGMENT_WORD[split], spend: round2(line.spend), purchases: line.purchases, roas: ratio(line.value, line.spend),
    segments: rows, more: 0, ...(split === 'age_gender' ? { grid: ageGrid(segments, line, r) } : {}) };
}
/** As audiences.highlights: best age group, best placement, biggest waste, then best device or top buyer state. */
function audHighlights(who, lookAt, states) {
  const by = Object.fromEntries(who.map((v) => [v.split, v]));
  const best = (key, title, v) => {
    const rows = (v?.segments ?? []).filter((x) => x.tone === 'above' || x.tone === 'below');
    const flagged = (v?.segments ?? []).some((x) => x.tone === 'no_sale' || x.tone === 'weak');
    if (!rows.length) return { key, title, name: null, reason: flagged ? 'all_flagged' : 'unjudged' };
    const b = rows.reduce((m, x) => (x.roas > m.roas || (x.roas === m.roas && x.spend > m.spend) ? x : m));
    return { key, title, name: b.label, roas: b.roas, share_pct: b.share_pct };
  };
  const w = lookAt.find((x) => x.flag.kind === 'no_sale') ?? lookAt[0];
  const waste = w ? { key: 'waste', title: 'Biggest waste', name: w.label, spend: w.spend, roas: w.roas, kind: w.flag.kind } : { key: 'waste', title: 'Biggest waste', name: null };
  const top = states?.[0];
  const fourth = states === undefined ? best('best_device', 'Best device', by.device)
    : top ? { key: 'top_state', title: 'Top buyer state', name: top.state, share_pct: top.share_pct, sales: top.sales } : { key: 'top_state', title: 'Top buyer state', name: null };
  return [best('best_age', 'Best age group', by.age_gender), best('best_placement', 'Best placement', by.position ?? by.placement), waste, fourth];
}
function audiencesAnswer(c) {
  const to = c.to - 3;
  const ads = metaAds({ ...c, from: to - 29, to, prevFrom: to - 59, prevTo: to - 30 });
  const proven = (a) => a.lifetime.spend >= c.rules.proven_spend && a.lifetime.roas >= c.rules.scale_roas && a.lifetime.purchases >= c.rules.graduate_min_purchases;
  const pick = (a) => ({ id: a.id, name: a.name, code: a.code, line: LINES[a.product_line], post_id: a.post_id, spend: a.lifetime.spend, purchases: a.lifetime.purchases, roas: a.lifetime.roas });
  const lines = [];
  for (const [key, label] of Object.entries(LINES)) {
    if (key === 'all') continue;
    const own = ads.filter((a) => a.product_line === key);
    const line = { spend: own.reduce((s, a) => s + a.spend, 0), purchases: own.reduce((s, a) => s + a.purchases, 0), value: own.reduce((s, a) => s + a.value, 0) };
    const who = line.spend > 0 ? AUD_SPLITS.map(([split, splitLabel, sample]) => {
      const segments = sample.map(([segment, share, lift]) => {
        const spend = round2(line.spend * share);
        const value = round2(line.value * share * lift);
        return { segment, label: segLabel(split, segment), spend, purchases: Math.round(line.purchases * share * lift), roas: ratio(value, spend) ?? 0, share_pct: Math.round(share * 1000) / 10 };
      });
      return audView(split, splitLabel, segments, line, c.rules, 'line');
    }) : [];
    const used = new Set(own.map((a) => a.post_id));
    const best = new Map();
    for (const a of ads.filter((x) => relatedLines(key).includes(x.product_line) && proven(x) && !used.has(x.post_id))) {
      if (!best.has(a.post_id) || a.lifetime.roas > best.get(a.post_id).lifetime.roas) best.set(a.post_id, a);
    }
    const winners = [...best.values()].sort((x, y) => y.lifetime.roas - x.lifetime.roas || x.name.localeCompare(y.name)).slice(0, 3).map(pick);
    const live = own.filter((a) => a.status === 'ACTIVE' && a.lifetime.purchases >= c.rules.graduate_min_purchases).sort((x, y) => y.lifetime.roas - x.lifetime.roas);
    const states = line.purchases ? STATE_SAMPLE.map(([state, share]) => ({ state, items: Math.max(1, Math.round(line.purchases * share * 1.2)), share_pct: Math.round(share * 1000) / 10, sales: round2(line.value * share) })) : [];
    if (!who.length && !states.length && !winners.length) continue;
    const lookAt = who.flatMap((v) => v.segments.filter((s) => s.flag).map((s) => ({ ...s, split: v.split, split_label: v.label }))).sort((x, y) => y.spend - x.spend).slice(0, 15);
    lines.push({ key, label, who, states, look_at: lookAt, highlights: audHighlights(who, lookAt, states),
      remake: { related: relatedLines(key).map((k) => ({ key: k, label: LINES[k] ?? k })), winners, control: live.length ? pick(live[0]) : null } });
  }
  const unnamed = ads.filter((a) => a.product_line === 'all').reduce((s, a) => s + a.spend, 0);
  return { window: { from: isoOf(to - 29), to: isoOf(to) }, no_line_spend: round2(unnamed), account: wholeAccount(ads, c.rules), lines, notes: [], rule: { spend_x: c.rules.segment_spend_x, weak_pct: c.rules.segment_weak_pct } };
}

/** The whole account's four lists (as audiences.whole_account): the sample shares over every campaign's 30 days. */
function wholeAccount(ads, r) {
  const all = { spend: ads.reduce((s, a) => s + a.spend, 0), purchases: ads.reduce((s, a) => s + a.purchases, 0), value: ads.reduce((s, a) => s + a.value, 0) };
  if (!(all.spend > 0)) return { who: [], look_at: [], highlights: [], cards: [] };
  const sums = { device: {}, position: {}, placement: {}, age_gender: {} };
  const add = (split, seg, share, lift) => {
    const t = sums[split][seg] ?? (sums[split][seg] = { spend: 0, purchases: 0, value: 0 });
    t.spend += all.spend * share; t.purchases += all.purchases * share * lift; t.value += all.value * share * lift;
  };
  for (const [seg, share, lift] of AGE_SAMPLE) add('age_gender', seg, share, lift);
  for (const [seg, share, lift] of PLACE_SAMPLE) {
    const p = seg.split('|');
    add('placement', seg, share, lift);
    add('position', p.slice(0, 2).join('|'), share, lift);
    add('device', DEVICE_GROUP[p[2]] ?? 'other', share, lift);
  }
  const who = ACCOUNT_LISTS.map(([split, label]) => {
    const segments = Object.entries(sums[split]).sort((x, y) => y[1].spend - x[1].spend).slice(0, 15).map(([segment, t]) => (
      { segment, label: segLabel(split, segment), spend: round2(t.spend), purchases: Math.round(t.purchases), roas: ratio(t.value, t.spend) ?? 0, share_pct: Math.round(1000 * t.spend / all.spend) / 10 }));
    return audView(split, label, segments, all, r, 'account');
  });
  const flagged = (views) => views.flatMap((v) => v.segments.filter((s) => s.flag).map((s) => ({ ...s, split: v.split, split_label: v.label, account_roas: v.roas })))
    .sort((x, y) => y.spend - x.spend).slice(0, 15);
  const lookAt = flagged(who);
  return { who, look_at: lookAt, highlights: audHighlights(who, lookAt), cards: flagged(who.filter((v) => CARD_LISTS.includes(v.split))) };
}

/** Today's "Placement or audience" cards (as today.audience_cards): money at stake per day over the 30 days. */
function audienceCards(c) {
  const to = c.to - 3;
  const account = wholeAccount(metaAds({ ...c, from: to - 29, to, prevFrom: to - 59, prevTo: to - 30 }), c.rules);
  return account.cards.map((s) => {
    const atStake = s.flag.kind === 'weak' && s.account_roas ? s.spend * Math.max(0, 1 - s.roas / s.account_roas) : s.spend;
    const money = Math.round(atStake / 30);
    return { id: `audience:${s.split}:${s.segment}`, group: 'audience', title: s.label, where: `All products · ${s.split_label}`,
      current: s.flag.why, proposed: s.flag.do, evidence: `Meta's own estimate for ${isoOf(to - 29)} to ${isoOf(to)}; see Ads › Audiences, All products.`,
      confidence: 'Medium', money_per_day: money, money_label: money ? `about $${money.toLocaleString('en-US')}/day at stake` : '', platform: 'meta', tab: 'audiences' };
  });
}

// The checks a read of one ad can settle (ads/check_fixes.py REREAD_CHECKS).
const REREAD_CHECKS = ['claim', 'offer', 'page', 'vertical'];

function checksAnswer(c, db) {
  const recent = { ...c, from: c.to - 6, prevFrom: c.to - 13, prevTo: c.to - 7, days: 7, platform: 'meta' };
  const live = metaAds(recent).filter((a) => a.status === 'ACTIVE' && a.campaign_type !== 'catalog').sort((x, y) => y.spend_7d - x.spend_7d);
  const where = (a) => `${a.campaign} › ${a.ad_set}`;
  const shop = c.brand === 'cpc' ? 'https://cottonprintclub.com' : 'https://ridhihome.com';
  const sample = [
    { check: 'page', severity: 'fix', problem: 'The ad is for a square tablecloth but opens Blue Floral Tablecloth (rectangle).',
      fix: 'Point the ad at a square tablecloth page.', link: `${shop}/products/blue-floral-tablecloth` },
    { check: 'offer', severity: 'fix', problem: 'Names the code BFS40, which is not a live code in the store.', fix: 'Use a live code, or remove the code from the ad.' },
    { check: 'page', severity: 'look', problem: 'Opens the home page, not a product or collection page.', fix: 'Point the ad at the page of the product it shows.', link: `${shop}/` },
    { check: 'vertical', severity: 'fix', problem: 'No vertical (9:16) version: its image is square.',
      fix: 'Add a 9:16 version for Stories and Reels; without one Meta crops this one to fit.' },
    { check: 'page_load', severity: 'look', problem: 'Only 41 of 64 clicks to the site in 7 days reached the page (64%; the team looks under 70%).',
      fix: 'Open the ad\'s link on a phone: a slow, broken or redirected page loses the click.' },
  ];
  const problems = sample.slice(0, live.length).map((p, i) => ({ id: `${p.check}:${live[i].id}:0`, level: 'ad', ad_id: live[i].id,
    name: live[i].name, where: where(live[i]), spend_7d: live[i].spend_7d, ...p }));
  const abo = live.find((a) => a.campaign_type === 'abo');
  if (abo) problems.push({ id: `budget:${abo.ad_set}`, check: 'budget', level: 'ad_set', name: abo.ad_set, where: abo.campaign,
    spend_7d: abo.spend_7d, severity: 'fix', problem: 'New ad set at $35/day; new ad sets start at $20/day at most.', fix: 'Lower its daily budget to $20.' });
  // Point 7 (team feedback, 12 Dec 2026): a planned ad, a scaling ad set and campaign, and a product line, as in setup_checks.py.
  const cbo = live.find((a) => a.campaign_type === 'cbo');
  if (live.length) problems.push({ id: 'page:planned-1:0', level: 'ad', ad_id: 'planned-1', name: 'CR412 | New print | Hook test', planned: true,
    where: where(live[0]), spend_7d: 0, check: 'page', severity: 'fix', problem: 'The ad is for quilt but opens Indigo Table Runner (runner).',
    fix: 'Point the ad at a quilt page.', link: `${shop}/products/indigo-table-runner` });
  if (cbo) problems.push(
    { id: `few_ads:${cbo.ad_set}`, check: 'few_ads', level: 'ad_set', name: cbo.ad_set, where: cbo.campaign, spend_7d: cbo.spend_7d, severity: 'fix',
      problem: `2 live ads in a scaling ad set; the team runs at least ${c.rules.scale_set_min_ads}.`, fix: 'Add 1 more proven ad to it.' },
    { id: `mix:${cbo.campaign}`, check: 'mix', level: 'campaign', name: cbo.campaign, where: 'Campaign', spend_7d: cbo.spend_7d, severity: 'fix',
      problem: 'All 2 live ads are still images.', fix: 'Add videos: Meta then shows each person the kind they respond to.' },
    { id: 'fresh:runner', check: 'fresh', level: 'line', name: 'Runner', where: 'Product line', spend_7d: cbo.spend_7d, severity: 'fix',
      problem: `No new ad in ${c.rules.fresh_ad_days + 4} days; the newest was made on ${new Date(`${isoOf(c.to - c.rules.fresh_ad_days - 4)}T00:00:00Z`)
        .toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })}.`,
      fix: `Launch new ads for it; the team adds new ones at least every ${c.rules.fresh_ad_days} days.` });
  const wrong = new Set(problems.map((p) => p.ad_id));
  const rank = { fix: 0, look: 1 };
  const marks = todayMarks(db, c.brand);
  const marked = (p) => marks[`setup:${p.id}`]?.status === 'done';
  const sorted = problems.sort((x, y) => rank[x.severity] - rank[y.severity] || y.spend_7d - x.spend_7d);
  return { brand: c.brand, as_of: isoOf(c.to), checked_ads: live.length, planned_ads: live.length ? 1 : 0,
    problems: sorted.filter((p) => !marked(p)),
    marked: sorted.filter(marked).map((p) => ({ ...p, marked: { by: marks[`setup:${p.id}`].by, at: marks[`setup:${p.id}`].at } })),
    fix: { on: true, reread: true, reread_checks: REREAD_CHECKS },
    clear: live.filter((a) => !wrong.has(a.id)).map((a) => ({ id: a.id, name: a.name, where: where(a), spend_7d: a.spend_7d })),
    notes: [], rule: { new_ad_set_max_budget: 20, new_days: 7, scale_set_min_ads: c.rules.scale_set_min_ads, fresh_ad_days: c.rules.fresh_ad_days,
      page_load_min_pct: c.rules.page_load_min_pct, page_load_min_clicks: c.rules.page_load_min_clicks } };
}

function todayAnswer(c, db) {
  const today = todayNum();
  const marks = todayMarks(db, c.brand);
  const recent = { ...c, from: c.to - 6, prevFrom: c.to - 13, prevTo: c.to - 7, days: 7, platform: 'meta' };
  const ads = metaAds(recent);
  // A card about a stalled ad is left to its ad set's Stalled tests card: no ad shows twice (as ads/today.py).
  const stalled = new Set(ads.filter(isStalled).map((a) => a.id));
  const aboutStalled = (a) => ['stop', 'iterate', 'test'].includes(a.group) && stalled.has(a.id.split(':')[1]);
  const found = [...actionList(c, db).filter((a) => !aboutStalled(a)).map(todayCard), ...stalledCards(ads, c.rules), ...audienceCards(c)];
  const cards = found.map((x) => {
    const m = marks[x.id];
    const state = markState(m, today);
    return state === 'open' ? { ...x, state } : { ...x, state, reason: m.reason ?? null, look_again: m.look_again ?? null };
  });
  const rank = (x, y) => y.money_per_day - x.money_per_day || TODAY_ORDER.indexOf(x.group) - TODAY_ORDER.indexOf(y.group);
  const waiting = ads.filter((a) => a.verdict === 'testing' && a.status === 'ACTIVE' && !isStalled(a)).sort((x, y) => y.lifetime.spend - x.lifetime.spend)
    .map((a) => ({ id: a.id, title: a.name, where: `${a.campaign} › ${a.ad_set}`, days_live: a.days_live, spent: a.lifetime.spend,
      why: `In its test: $${Math.round(a.lifetime.spend)} of $${Math.round(c.rules.test_spend)} spent.`,
      look_again: a.days_live < 3 ? isoOf(c.to + 3 - a.days_live + 1) : null }));
  const overview = routes.find((r) => r[1] === '/ads/overview')[2]({ query: { brand: c.brand, platform: 'all' }, db });
  const m = overview.metrics;
  const claimed = overview.platforms.filter((p) => p.value !== null && p.value !== undefined);
  const mer = m.mer_ex_bulk.value, breakEven = c.rules.break_even_mer;
  const state = mer === null ? null : Math.round(mer * 100) === Math.round(breakEven * 100) ? 'at' : mer > breakEven ? 'above' : 'below';
  return { brand: c.brand, as_of: isoOf(c.to), today: isoOf(today),
    store: { from: overview.from, to: overview.to, mer, break_even: breakEven, state, sales: m.sales_ex_bulk.value,
      spend: m.total_spend.value, platforms: claimed.map((p) => ({ platform: p.platform, roas: p.roas, value: p.value })) },
    cards: cards.filter((x) => x.state === 'open').sort(rank),
    held_back: {},  // the sample never has more than six cards of a kind
    later: cards.filter((x) => x.state === 'later').sort((x, y) => x.look_again.localeCompare(y.look_again)),
    marked: cards.filter((x) => x.state === 'done' || x.state === 'dismissed'),
    waiting: waiting.slice(0, 15), waiting_count: waiting.length,
    history: db.ads.history.filter((h) => h.brand === c.brand).slice(0, 30).map((h) => ({ reason: null, look_again: null, ...h })),
    groups: TODAY_GROUPS, notes: [],
    rule: { min_full_days: 3, mark_holds_days: MARK_HOLDS_DAYS, look_again_max_days: 60, google_days: 30 },
    read_only: 'Flowmerce does not change anything in Meta or Google. Make the change in Ads Manager, then mark it here.' };
}
