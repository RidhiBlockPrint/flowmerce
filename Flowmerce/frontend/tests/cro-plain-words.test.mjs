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
    assert.match(health, /title=\{<>Google Chrome report <InfoMark /);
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
