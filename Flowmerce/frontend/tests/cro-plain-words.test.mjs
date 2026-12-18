// Run with: node --test tests/cro-plain-words.test.mjs   (from the frontend folder; no packages needed)
// CRO plain words, phase 2 (owner, 17 Dec 2026: "understood in 3 seconds, like Meta Ads"; coding standards "CRO words"):
// the data pages use Meta Ads names (Sessions, Conv. rate, Add to cart rate, Bounce rate, CTR), short lines, and the
// longer explanations behind the info mark. Phase 1 (Overview, Drop points, Page clicks, Products' Bundles) is tested in
// its own files.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const read = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8');
const cro = read('views/Cro.jsx');
const health = read('components/croSiteHealth.jsx');

/** The JSX of one function in Cro.jsx, from its line to the next top-level function. */
const fn = (name) => {
    const at = cro.indexOf(`function ${name}(`);
    assert.ok(at >= 0, name);
    const next = cro.indexOf('\nfunction ', at + 10);
    return cro.slice(at, next < 0 ? undefined : next).replace(/\/\*[\s\S]*?\*\//g, '');   // the code, not its comments
};

test('Conversion: Sessions and Conv. rate, never "Visits" or "Conversion" as a column', () => {
    const t = fn('ConversionTab');
    assert.match(t, /<th className="r">Sessions<\/th><th className="r">Add to cart rate<\/th><th className="r hide-sm">Checkout rate<\/th><th className="r">Orders<\/th><th className="r">Conv\. rate<\/th>/);
    assert.match(t, /<Card title="Sessions by day">/);
    assert.match(t, /Conversion rate by day <InfoMark text="Completed checkouts ÷ sessions, by store time\."\/>/);
    assert.doesNotMatch(t, /visits|Visits/);
    assert.match(fn('SplitTable'), /\['sessions', 'Sessions'\], \['added_to_cart_rate', 'Add to cart rate'\], \['conversion_rate', 'Conv\. rate'\]/);
    assert.match(cro, /const FUNNEL_LABEL = \{ viewed_product: 'Product views', added_to_cart: 'Add to cart', reached_checkout: 'Checkout', completed_checkout: 'Purchases' \};/);
    assert.doesNotMatch(fn('GeoCard'), /[Vv]isits/);
    // the % beside a funnel step says what it is a share of, so the points after it are not read as its change
    assert.match(fn('FullFunnel'), /`\$\{pct\(prevStep \? \(s\.count \/ prevStep\) \* 100 : null, 1\)\} of step before`/);
    assert.match(fn('FullFunnel'), /the points after it are the change in the share of all sessions/);
});

test('Landing pages: the bounce explanation moved from a box on the page to the info mark', () => {
    const t = fn('LandingReport');
    assert.doesNotMatch(t, /<Notice tone="info" title="Bounce">/);
    assert.match(t, /Landing pages <InfoMark text=\{`Bounce rate is Shopify's: a session that saw only one page\./);
    assert.match(t, /<span className="k"><Icon name="alert" size="sm"\/>Bounce rate up<\/span>/);
    assert.match(fn('LandingTable'), /<th className="r">Sessions<\/th><th>Bounce rate<\/th><th className="r hide-sm">Add to cart rate<\/th><th className="r">Conv\. rate<\/th>/);
    assert.match(fn('LandingTable'), /\{p\.path === '\/' \? 'Homepage' : p\.path\}/);
    // Meta's own word for what an ad brings: landing page views (ads_landing.py ad_visits = lpv)
    assert.match(fn('AdsLandingCard'), /<th className="r hide-sm">Landing page views<\/th>/);
    // what is left per LPV is before product costs, so never called profit (ads_landing.py left_per_ad_visit)
    assert.match(fn('AdsLandingCard'), />Cost \/ LPV<\/th><th [^>]*before product costs">Left \/ LPV<\/th>/);
    assert.match(fn('AdsLandingPhoneCards'), /<span>Left \/ LPV, before product cost<\/span>/);
    assert.doesNotMatch(cro, /[Pp]rofit \/ LPV/);
    // the empty state keeps its reason
    assert.match(t, /Shopify reports complete days only: pick a range that ends yesterday or earlier\./);
});

test('Site health: short card titles, the long notes behind info marks', () => {
    assert.match(health, /title=\{<>Store speed for shoppers <InfoMark text=\{info\}\/><\/>\} sub="3 in 4 page loads get this or better"/);
    assert.match(health, /title=\{<>Us against the benchmark <InfoMark text=\{info\}/);
    assert.doesNotMatch(health, /Google Chrome report <InfoMark/);   // its figures are on the benchmark card
    assert.match(health, /<div style=\{TEXT\}>\{limitText\(k, limits\)\}<\/div>/);   // the limit is readable, on phones too
    // the benchmark is the tab's first card, and each cell shows its own figure under its own heading
    assert.match(fn('SiteHealthTab'), /<div className="layout-grid">\s*<Benchmark b=\{d\.benchmark\}/);
    for (const cell of [/data-label="Us">\{[^\n]*benchFigure\(r\.key, r\.us\)/, /data-label="Good is"[^\n]*goodIs\(r\.key, limits\)/, /data-label="Best competitor"[^\n]*benchFigure\(r\.key, r\.best\)[^\n]*bestNames\(r\.best_names\)/, /data-label="Our place"[^\n]*placeText\(r\)/, /data-label="Result"[^\n]*rate\.label/]) assert.match(health, cell);
    // speed figures count page loads, not sessions (site_health.py *_view_count; Google's are per page load too)
    assert.match(health, /\{pct\(m\.good_share, 0\)\} of page loads good/);
    assert.match(health, /sub="3 in 4 page loads get this or better"/);
    assert.doesNotMatch(health.replace(/\/\*[\s\S]*?\*\//g, ''), /[Ss]essions|[Vv]isits? /);   // the code, not its comments
    assert.match(fn('SiteHealthTab'), /for 3 in 4 phone page loads\./);
    const s = fn('SearchCard');
    assert.match(s, /<span className="k">Search rate<\/span>/);
    assert.match(s, /<span className="k">Search CTR<\/span>/);
    assert.match(s, /<th className="r">CTR<\/th>/);
});

test('Cart & checkout and Sales: Meta names, and the long subtitles behind info marks', () => {
    const c = fn('CheckoutHealth');
    assert.match(c, /\{ k: 'cvr', label: 'Conversion rate', value: cvr/);
    assert.doesNotMatch(c, /Visits that bought|Each check is worth 25 points[^"]*<\/div>/);
    assert.match(fn('PaymentsCard'), /<span className="k">Success rate<\/span>/);
    assert.match(fn('DiscountCodesCard'), /Discount codes <InfoMark text="From Shopify's sales report\./);
    assert.doesNotMatch(fn('DiscountCodesCard'), /<div className="muted xs mt-8">An order that used two codes/);
});

test('Products: "Lost sales" (as on Page clicks), not "Left on the table"', () => {
    assert.doesNotMatch(cro, /[Ll]eft on the table/);
    assert.match(cro, /<th className="r">Lost sales<\/th>/);
    assert.match(fn('PriceBandsCard'), /\{withViews \? <span className="r">Conv\. rate<\/span> : null\}/);
    assert.match(cro, /Waiting for GA4 product views\.">\{v\.message\} Sales, refunds, price bands and bundles below are complete\./);
    assert.match(fn('CheckoutHealth'), /label: 'Cart kept rate', value: 100 - cart/);
});

// ---------------------------------------------------------------- phase 2b: the other CRO pages
const comp = (name) => read(`components/${name}.jsx`).replace(/\/\*[\s\S]*?\*\//g, '');   // the code, not its comments

test('Visitor journey and Page attention: Meta names and sessions, the source notes behind info marks', () => {
    const j = comp('croJourney');
    assert.match(j, /label: 'Product view rate', source: 'GA4'/);
    assert.match(j, /label: 'Add to cart rate', source: 'Shopify'/);
    assert.match(j, /label: 'Checkout rate', source: 'Shopify'/);
    assert.match(j, /label: 'Conversion rate', source: 'Shopify', help: 'Sessions that completed checkout, out of all sessions/);
    assert.match(j, /<Card title=\{<>Visitor journey <InfoMark text=\{`Product view rate comes from GA4 in people/);
    assert.doesNotMatch(j, />Visits<|Visits \(Shopify\)|'Ordered'|'Viewed a product'/);
    // Product view rate is GA4 people, so only the other rates are out of Shopify sessions (journey.py)
    assert.match(j, /The other rates are out of all Shopify sessions\./);
    assert.doesNotMatch(j, /Each rate is out of all sessions/);
    const a = comp('croAttention');
    assert.match(a, /<th style=\{TEXT\}>Page<\/th><th className="r" style=\{TEXT\}>Sessions<\/th>/);   // 15px since 17 Dec 2026
    assert.match(a, />Scroll depth<\/th>/);
    assert.match(a, /Too few sessions on this device to rank/);   // the few flag is per device (lib/cro.js attentionRows)
    const help = read('lib/cro.js');
    assert.match(help, /key: 'rage_clicks', label: 'Rage clicks', help: 'Sessions with fast repeated clicks/);
    assert.match(a, /Page attention <InfoMark text=\{`From Microsoft Clarity\./);
    assert.doesNotMatch(a, /Script errors mostly come from apps[^`]*<\/div>/);
});

test('Customer interest, Homepage ideas, Competitors and Team tasks: the long lead lines behind info marks, 15 px text', () => {
    const i = comp('croInterest');
    assert.match(i, /<h2 style=\{BIG\.h2\}>\{card\.title\}<\/h2>\s*<p style=\{BIG\.lead\}>\{card\.lead\}<\/p>/);   // the lead is the one short line
    assert.doesNotMatch(i, /fontSize: 1[0-4]\b/);   // owner: 15 px or more
    const h = comp('croHomepage');
    assert.match(h, /Each homepage, part by part <InfoMark text="Our homepage and the brands we watch/);
    assert.match(h, /'Nothing to fix'\} · last checked \$\{fmtZoned\(ours\.read_at, storeTimezone\(brand\)\)\}`/);
    assert.match(h, /\{ key: 'order', label: 'Conversion rate',/);
    assert.doesNotMatch(h, /'Visits |Of the visits /);
    assert.match(comp('croCompetitors'), /real Chrome page loads experienced over 28 days/);
    assert.match(comp('croTasks'), /title=\{<>Team <InfoMark text="Who can be given a task/);
});

test('Action plan, Experiments and Change log: one short line each, the how behind the info mark', () => {
    assert.match(fn('RecommendationsTab'), /biggest impact first <InfoMark text="Impacts are estimates to rank the list \(mostly sessions × conversion rate gap × average order/);
    assert.doesNotMatch(fn('RecommendationsTab'), /<div className="muted xs">Impacts are estimates/);
    assert.match(fn('ChangeLogTab'), /\{canChange \? <Card title=\{<>Log a store change <InfoMark /);
    assert.match(fn('ExperimentsTab'), /Each test vs the same days just before it <InfoMark text="Each test is compared with the same number of days/);
    assert.match(fn('MorningBrief'), /sub="Yesterday, what needs a look, today's actions"/);
});
