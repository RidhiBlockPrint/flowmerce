// Run with: node --test tests/cro-homepage.test.mjs   (from the frontend folder; no packages needed)
// CRO Homepage ideas, phase 1 (owner, 11 Dec 2026; docs/plans/cro-homepage-ideas.md): the sidebar page, the words the
// view uses (lib/cro.js) and the demo answers in the same shape as /api/cro/homepage-ideas and /api/cro/homepage-sites.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { mock, test } from 'node:test';
import { HOMEPAGE_DEVICES, HOMEPAGE_STATUS, IDEA_CONFIDENCE, TABS, attentionEmpty, checkText, claudeIdeasByMark, gapCount, ideasFirst, offerPlaces, quoteWith, gapsText, homepageChecks, homepageFigures, ideaFigureText, ideaMeasureText, ideasByMark, ideasMadeText, linkedFrom, offerLines, offerTags, offersCompareText, offersSeen, orderRateVerdict, pageName, pricesText, sectionName, signalWhere, staleWords, topStripText, weeklyText } from '../src/lib/cro.js';
import { NAV, tabLabel } from '../src/lib/routes.mjs';
import { demoRequest, resetDemo } from '../src/demo/index.js';

const get = (p) => demoRequest('GET', p);

test('Homepage ideas is its own CRO page, first under Ideas (owner, 16 Dec 2026)', () => {
    const ideas = NAV.find((e) => e.id === 'cro').groups.find((g) => g.id === 'ideas').items.map((i) => i.tab);
    assert.equal(ideas[0], 'homepage');
    assert.equal(tabLabel('/cro', 'homepage'), 'Homepage ideas');
    assert.ok(TABS.some((t) => t.key === 'homepage')); // the link does not fall back to the Overview
});

test('a part reads in plain words: the strip at the top, known kinds, its own words, an app block or its kind', () => {
    assert.equal(sectionName({ role: 'top_bar', kind: 'announcement-bar', text: '20% off' }), 'Strip at the very top');
    assert.equal(sectionName({ role: 'section', kind: 'best_sellers' }), 'Best sellers');
    assert.equal(sectionName({ role: 'section', kind: 'review-cards' }), 'Reviews');
    assert.equal(sectionName({ role: 'section', kind: 'static_primary_hero' }), 'Main photo');
    assert.equal(sectionName({ role: 'section', kind: 'hero_slideshow' }), 'Main photo (slides)');
    assert.equal(sectionName({ role: 'section', kind: 'index-best-seller' }), 'Best sellers'); // the theme's "index-" is dropped
    assert.equal(sectionName({ role: 'section', kind: 'logo_list', headings: ['Recommended By'] }), 'Logos');
    // a kind that says what it is wins over the words in it
    assert.equal(sectionName({ role: 'section', kind: 'hero', headings: ['Up to 70% off'] }), 'Main photo');
    // a theme's own name or a generic kind is named from its words (owner, 14 Dec 2026: "Cpc bf deals", "Custom content")
    assert.equal(sectionName({ role: 'section', kind: 'cpc_bf_deals', headings: ['Pre-Christmas Sale up to 70% OFF'] }), 'Offer banner');
    assert.equal(sectionName({ role: 'section', kind: 'custom_content', headings: ['Enjoy 45% Off Site Wide'] }), 'Offer banner');
    assert.equal(sectionName({ role: 'section', kind: 'custom_content', headings: ['Cotton Print Club:'], buttons: ['Our Story'] }), 'Our story');
    assert.equal(sectionName({ role: 'section', kind: 'gallery_socical', headings: ['Follow @cottonprintclub on Instagram'] }), 'Instagram');
    assert.equal(sectionName({ role: 'section', kind: '176284630479a61e95', text: "1000's of Orders Shipped Secure & Safe Checkout Free USA Shipping Easy Returns" }), 'Trust badges');
    assert.equal(sectionName({ role: 'section', kind: 'custom_content', text: 'Save $20 off your first order, free shipping' }), 'Offer banner'); // an offer before trust
    assert.equal(sectionName({ role: 'section', kind: 'custom_content', headings: ['Ready made bundles'] }), 'Content block');
    assert.equal(sectionName({ role: 'section', kind: 'multicolumn', headings: ['Wholesale Inquiry'] }), 'Columns'); // "Wholesale" is no sale
    assert.equal(sectionName({ role: 'section', kind: '1773663127dc24ddf4' }), 'Block from an app');
    assert.equal(sectionName({ role: 'section', kind: 'b8df6134-366e-4a80-bd20-5be906a434f1' }), 'Block from an app');
    assert.equal(sectionName({ role: 'section', kind: 'shop_the_look' }), 'Shop the look');
    // a product part's "Sale price" and review count do not make it an offer or reviews part; Dawn's photo is the photo
    assert.equal(sectionName({ role: 'section', kind: 'product_grid', text: 'Sale price $15 4.8 (120 reviews)' }), 'Product row');
    assert.equal(sectionName({ role: 'section', kind: 'bestsellers_products', text: '(32 reviews)' }), 'Product row');
    assert.equal(sectionName({ role: 'section', kind: 'image_banner', headings: ['Free shipping on all orders'] }), 'Main photo');
    assert.equal(sectionName({ role: 'section', kind: 'promo_x', text: 'Sale price $15' }), 'Promo x');
    assert.equal(sectionName({ kind: '' }), 'Block from an app');
    assert.equal(sectionName({ headings: ['Old'] }), 'Block from an app'); // a gone part with no kind
});

test('the strip at the top drops the copy themes repeat, and prices read as a range', () => {
    // CPC's strip as read on 14 Dec 2026 (the phone and computer copies run together)
    const cpc = 'PRE-CHRISTMAS SALE UP TO 70% OFF + 90 Days Money-Back Guarantee Up to 70% OFF Sitewide Spend $700, Get $105 Off. Spend $900, Get $135 Off With Code XMAS15 Spend $900, Get $135 Off Free Shipping on All Orders';
    assert.equal(topStripText(cpc), 'PRE-CHRISTMAS SALE UP TO 70% OFF + 90 Days Money-Back Guarantee Sitewide Spend $700, Get $105 Off. Spend $900, Get $135 Off With Code XMAS15 Free Shipping on All Orders');
    assert.equal(topStripText('a b c d x a b c d e y'), 'a b c d x e y'); // the whole repeat goes, the new word stays
    assert.equal(topStripText('Free shipping. Free shipping.'), 'Free shipping. Free shipping.'); // under 4 words is kept
    assert.equal(topStripText('one two three'), 'one two three');
    // messages the theme separates are compared whole: two that share their first words both stay
    assert.equal(topStripText('Free shipping on orders over $50 | Free shipping on orders over $100'), 'Free shipping on orders over $50 · Free shipping on orders over $100');
    assert.equal(topStripText('Sale · sale · Free shipping'), 'Sale · Free shipping');
    assert.equal(topStripText(''), '');
    assert.equal(topStripText(null), '');
    assert.equal(pricesText(['$34.99', '$67.99', '$22.99']), 'Prices shown: $22.99 to $67.99');
    assert.equal(pricesText(['$40', '$40.00']), 'Price shown: $40');
    assert.equal(pricesText(['$1,250']), 'Price shown: $1,250');
    assert.equal(pricesText(['£45.00', '£60']), 'Prices shown: £45 to £60'); // a watched brand's own money sign
    assert.equal(pricesText([]), null);
    assert.equal(pricesText(['$0', 'free']), null);
    assert.equal(pricesText(undefined), null);
});

// ----------------------------------------------------------------------------- Quick fixes (owner, 14 Dec 2026)
const sec = (o) => ({ role: 'section', kind: 'x', headings: [], buttons: [], prices: [], images: 0, text: '', ...o });
const CPC_READ = { is_ours: true, status: 'read', week_start: '2026-12-07', sections: [
    sec({ role: 'top_bar', text: 'PRE-CHRISTMAS SALE UP TO 70% OFF Spend $700, Get $105 Off. Spend $900, Get $135 Off', buttons: ['Quilts 61% off'] }),
    sec({ kind: 'hero_slideshow', images: 2 }),
    sec({ text: 'Free USA Shipping Easy Returns' }),
    sec({ headings: ['Pre-Christmas Sale up to 70% OFF'], buttons: ['Tablecloth Up to 57% OFF'] }),
    sec({ headings: ['Enjoy 45% Off Site Wide'] }),
    sec({ headings: ['Collections for Your Fall and Thanksgiving Celebration'] }),
] };

test('quick fixes find CPC\'s three problems of 14 Dec 2026, with where they are', () => {
    const f = homepageChecks(CPC_READ, '2026-12-14');
    assert.deepEqual(f.map((x) => x.key), ['photo', 'offers', 'season']);
    // owner, 17 Dec 2026: every fix says where on the page, with the page's own words
    assert.deepEqual(f[0].where, [{ place: 'Part 2 · Main photo (slides)', said: ['2 pictures, no heading, no button'] }]);
    assert.equal(f[1].title, '3 different offers on one page: 70% off, 45% off, $105 off / $135 off'); // the buttons' 57% and 61% are one sale's detail
    assert.deepEqual(f[1].where, [
        { place: 'Strip at the very top', said: ['PRE-CHRISTMAS SALE UP TO 70% OFF Spend $700, Get $105 Off.', 'Spend $900, Get $135 Off'], quoted: true },
        { place: 'Part 5 · Offer banner', said: ['Enjoy 45% Off Site Wide'], quoted: true },   // part 4 repeats 70% off: not listed again
    ]);
    assert.equal(f[2].title, '"Thanksgiving" and "Fall" are still on the page, but their seasons are over');
    assert.deepEqual(f[2].where, [{ place: 'Part 6 · X', said: ['Collections for Your Fall and Thanksgiving Celebration'], quoted: true }]); // one part, one line
});

test('quick fixes: a good homepage passes, and nothing shows before ours is read', () => {
    const good = { is_ours: true, status: 'read', sections: [sec({ role: 'top_bar', text: '20% off sitewide' }), sec({ images: 1, headings: ['Hand block printed tablecloths'] }), sec({ headings: ['20% off everything'] })] };
    assert.deepEqual(homepageChecks(good, '2026-12-14'), []);
    // a photo with only a button passes; a part with no pictures is not a photo
    assert.deepEqual(homepageChecks({ ...good, sections: [sec({ images: 3, buttons: ['Shop now'] })] }, '2026-12-14'), []);
    assert.deepEqual(homepageChecks({ ...good, sections: [sec({ images: 0 })] }, '2026-12-14'), []);
    // the main photo is the first part below the strip, wherever the strip is read
    assert.equal(homepageChecks({ ...good, sections: [sec({ images: 2 })] }, '2026-12-14')[0].where[0].place, 'Part 1 · X');
    assert.deepEqual(homepageChecks({ ...good, sections: [sec({ role: 'top_bar', text: 'Hi' }), sec({ images: 1 })] }, '2026-12-14')[0].where[0].said, ['1 picture, no heading, no button']);
    assert.equal(homepageChecks(null, '2026-12-14'), null);
    assert.equal(homepageChecks({ ...CPC_READ, is_ours: false }, '2026-12-14'), null); // a watched brand gets no fixes
    assert.equal(homepageChecks({ ...CPC_READ, status: 'refused' }, '2026-12-14'), null);
    assert.equal(homepageChecks({ ...CPC_READ, sections: [] }, '2026-12-14'), null);
});

test('quoteWith cuts a long sentence round the match; offerPlaces lists each offer once, where it first shows', () => {
    const long = 'Free shipping on every order to the United States and Canada this week only, plus 25% off all quilts and throws today';
    const q = quoteWith(sec({ headings: [long] }), /25% off/i);
    assert.ok(q.includes('25% off') && q.startsWith('…') && q.length <= 72, q);
    assert.equal(quoteWith(sec({ headings: ['Short 10% off'] }), /10% off/i), 'Short 10% off');
    // Ridhi's strip of 17 Dec 2026, one long line: each offer gets its own short quote, 4 words before and 3 after
    const strip = sec({ role: 'top_bar', text: 'PRE-CHRISTMAS SALE UP TO 70% OFF + 90 Days Money-Back Guarantee Sitewide Spend $500, Get 10% Off Sitewide With Code: XMAS15 Extra 15% OFF: XMAS15 Free Worldwide Shipping' });
    assert.equal(quoteWith(strip, /70% OFF/i), 'PRE-CHRISTMAS SALE UP TO 70% OFF + 90 Days…');
    assert.equal(quoteWith(strip, /10% Off/i), '…Sitewide Spend $500, Get 10% Off Sitewide With Code:…');
    assert.equal(quoteWith(strip, /15% OFF/i), '…With Code: XMAS15 Extra 15% OFF: XMAS15 Free…');
    assert.equal(quoteWith(sec({ headings: ['nothing'] }), /10% off/i), null);
    assert.deepEqual(offerPlaces([sec({ role: 'top_bar', text: '20% off sitewide | 20% off sitewide' }), sec({ headings: ['Also 20% off'] }), sec({ headings: ['Save $15 off'] })]),
        [{ place: 'Strip at the very top', said: ['20% off sitewide'], quoted: true }, { place: 'Part 3 · Offer banner', said: ['Save $15 off'], quoted: true }]);
    assert.deepEqual(offerPlaces([]), []);
    // reviewer, 17 Dec 2026: a small offer is not lost inside a bigger one in the same part
    assert.deepEqual(offerPlaces([sec({ role: 'top_bar', text: 'Extra 15% off quilts | Plus 5% off with code' })]),
        [{ place: 'Strip at the very top', said: ['Extra 15% off quilts', 'Plus 5% off with code'], quoted: true }]);
    assert.deepEqual(offerPlaces([sec({ headings: ['Extra 15% off quilts', 'Plus 5% off with code'] })])[0].said, ['Extra 15% off quilts', 'Plus 5% off with code']);
    // two spaces in the page's words still quote ("20%  off" reads "20% off" in the strip's one line)
    assert.deepEqual(offerPlaces([sec({ role: 'top_bar', text: 'Save 20%  off today' })]), [{ place: 'Strip at the very top', said: ['Save 20% off today'], quoted: true }]);
    // an offer the strip cannot quote is listed where it can be
    assert.deepEqual(offerPlaces([sec({ role: 'top_bar', text: 'Free shipping', headings: ['20% off'] }), sec({ headings: ['30% off'] })]).map((w) => w.said),
        [['20% off'], ['30% off']]);
});

test('season fixes: one season, two parts, and a word in the strip\'s button', () => {
    const one = homepageChecks({ is_ours: true, status: 'read', sections: [sec({ images: 1, headings: ['Hi'] }), sec({ headings: ['Thanksgiving table'] })] }, '2026-12-14');
    assert.equal(one[0].title, '"Thanksgiving" is still on the page, but its season is over');
    const two = homepageChecks({ is_ours: true, status: 'read', sections: [sec({ images: 1, headings: ['Hi'] }), sec({ headings: ['Thanksgiving table'] }), sec({ headings: ['Black Friday deals'] })] }, '2026-12-14');
    assert.deepEqual(two[0].where.map((w) => [w.place, w.said]), [['Part 2 · X', ['Thanksgiving table']], ['Part 3 · Offer banner', ['Black Friday deals']]]);
    const three = homepageChecks({ is_ours: true, status: 'read', sections: [sec({ images: 1, headings: ['Hi'] }), sec({ headings: ['Thanksgiving, Black Friday and Cyber Monday'] })] }, '2026-12-14');
    assert.equal(three[0].title, '"Thanksgiving", "Black Friday" and "Cyber Monday" are still on the page, but their seasons are over');
    const strip = homepageChecks({ is_ours: true, status: 'read', sections: [sec({ role: 'top_bar', text: 'Free shipping', buttons: ['Shop Thanksgiving'] }), sec({ images: 1, headings: ['Hi'] })] }, '2026-12-14');
    assert.deepEqual(strip[0].where, [{ place: 'Strip at the very top', said: ['Shop Thanksgiving'], quoted: true }]);
});

test('Claude ideas: the 3 likeliest first, Claude\'s order kept within a level, the rest under More ideas', () => {
    const ideas = [{ key: 'a', confidence: 'low' }, { key: 'b', confidence: 'high' }, { key: 'c', confidence: 'medium' }, { key: 'd', confidence: 'high' }, { key: 'e' }];
    const { top, more } = ideasFirst(ideas);
    assert.deepEqual(top.map((x) => x.key), ['b', 'd', 'c']);
    assert.deepEqual(more.map((x) => x.key), ['a', 'e']);   // no level counts as "Worth a try"
    assert.deepEqual(ideasFirst([]), { top: [], more: [] });
    assert.deepEqual(ideasFirst(undefined).top, []);
});

test('Homepage ideas screen: a quick fix names the page and where; an idea shows the fix, the why folded away', () => {
    const page = readFileSync(new URL('../src/components/croHomepage.jsx', import.meta.url), 'utf8');
    assert.match(page, /<b>Page:<\/b> <a href=\{ours\.url \|\| `https:\/\/\$\{ours\.site\}\/`\}/);
    assert.match(page, /<b>Where:<\/b>/);
    assert.doesNotMatch(page, /What we saw:/);
    assert.match(page, /<summary [^>]*>Why this helps<\/summary>\s*<p [^>]*>\{x\.why\}<\/p>/);
    assert.doesNotMatch(page, /<b>Why:<\/b>/);
    assert.match(page, /\{top\.map\(\(x\) => <ClaudeIdeaRow /);
    assert.match(page, />More ideas \(\{more\.length\}\)<\/summary>/);
    assert.doesNotMatch(page, /fontSize: 1[0-4]\b/);   // owner: 15 px or more
});

test('one offer said twice is one offer; a percent and a dollar offer are two', () => {
    assert.deepEqual(offersSeen([sec({ role: 'top_bar', text: '20% OFF sitewide' }), sec({ headings: ['20% off everything'] })]), ['20% off']);
    assert.deepEqual(offersSeen([sec({ role: 'top_bar', text: '20% off' }), sec({ headings: ['Save $15 off $100'] })]), ['20% off', '$15 off']);
    assert.deepEqual(offersSeen([sec({ text: '45% off in an app block' })]), []); // only the strip's words and headings count
    assert.deepEqual(offersSeen([sec({ role: 'top_bar', text: 'Free shipping over $100' })]), []); // free shipping is not a discount
    assert.deepEqual(offersSeen([]), []);
    assert.deepEqual(offersSeen([sec({ role: 'top_bar', text: '100% cotton, 100% off returns' })]), ['100% off']); // not "00% off"
    assert.deepEqual(offersSeen([sec({ headings: ['Get $105.00 off', 'Get $105 off'] })]), ['$105 off']); // cents read the same
    // two different offers are already one too many
    const two = { is_ours: true, status: 'read', sections: [sec({ role: 'top_bar', text: '20% off' }), sec({ images: 1, headings: ['30% off quilts'] })] };
    assert.deepEqual(homepageChecks(two, '2026-12-14').map((x) => x.title), ['2 different offers on one page: 20% off, 30% off']);
    assert.deepEqual(offersSeen(undefined), []);
});

test('season words are over only after their season, on the store\'s own day', () => {
    const at = (word) => [sec({ headings: [word] })];
    const over = (word, day) => staleWords(at(word), day).length === 1;
    // Thanksgiving: fine through November, over from 1 December
    assert.equal(over('Thanksgiving table', '2026-11-30'), false);
    assert.equal(over('Thanksgiving table', '2026-12-01'), true);
    assert.equal(over('Thanksgiving table', '2027-10-31'), true);
    assert.equal(over('Thanksgiving table', '2027-11-01'), false);
    // Black Friday and Cyber Monday run into the first week of December
    assert.equal(over('Black Friday deals', '2026-12-07'), false);
    assert.equal(over('Black Friday deals', '2026-12-08'), true);
    assert.equal(over('Cyber Week', '2026-12-08'), true);
    assert.equal(over('BFCM', '2026-12-31'), true);
    // Halloween: from 8 November to the end of August
    assert.equal(over('Halloween', '2026-11-07'), false);
    assert.equal(over('Halloween', '2026-11-08'), true);
    assert.equal(over('Halloween', '2027-09-01'), false);
    // Fall only as a season ("Fall collection"), never "fall in love"; over from December to August
    assert.equal(over('The Fall Collection', '2026-12-01'), true);
    assert.equal(over('Shop for fall', '2027-08-31'), true);
    assert.equal(over('Fall collection', '2027-09-01'), false);
    assert.equal(over('Fall in love with linen', '2026-12-14'), false);
    // Christmas: fine until 27 December, over from the 28th (the store's day, passed in), back from October
    assert.equal(over('Christmas gifts', '2026-12-27'), false);
    assert.equal(over('Christmas gifts', '2026-12-28'), true);
    assert.equal(over('Christmas gifts', '2027-09-30'), true);
    assert.equal(over('Christmas gifts', '2027-10-01'), false);
    assert.equal(over('Code XMAS15', '2027-01-05'), false); // a code is not the word "Xmas"
    // Valentine's Day: over from 16 February to the end of November
    assert.equal(over('Valentine gifts', '2027-02-15'), false);
    assert.equal(over('Valentine gifts', '2027-02-16'), true);
    assert.equal(over('Valentine gifts', '2027-12-01'), false);
    // the strip, buttons and plain text are read too, and the first place is named
    const plain = (list) => list.map(({ word, where, at }) => ({ word, where, at }));
    assert.deepEqual(plain(staleWords([sec({ role: 'top_bar', text: 'Thanksgiving sale' }), sec({ buttons: ['Shop Thanksgiving'] })], '2026-12-14')), [{ word: 'Thanksgiving', where: 'the strip at the very top', at: 0 }]);
    assert.deepEqual(plain(staleWords([sec({ text: 'x' }), sec({ buttons: ['Shop Thanksgiving'] })], '2026-12-14')), [{ word: 'Thanksgiving', where: 'part 2', at: 1 }]);
    // a season word in a button is quoted from the button
    assert.deepEqual(homepageChecks({ is_ours: true, status: 'read', sections: [sec({ images: 1, headings: ['Hi'] }), sec({ buttons: ['Shop Thanksgiving'] })] }, '2026-12-14')[0].where,
        [{ place: 'Part 2 · X', said: ['Shop Thanksgiving'], quoted: true }]);
    assert.deepEqual(staleWords(at('Thanksgiving'), ''), []); // no day, no check
    assert.deepEqual(staleWords(at('Thanksgiving'), '2026-12'), []); // a month without its day is no day either
    assert.deepEqual(staleWords(undefined, '2026-12-14'), []);
});

test('the order rate sentence says lower, higher or about the same (within a tenth)', () => {
    assert.match(orderRateVerdict(0.019, 0.022), /less often/); // CPC on phones, 14 Dec 2026
    assert.match(orderRateVerdict(0.0557, 0.0295), /more often/);
    assert.match(orderRateVerdict(0.02, 0.02), /about as often/);
    assert.match(orderRateVerdict(0.0181, 0.02), /about as often/); // 9.5% below
    assert.match(orderRateVerdict(0.0179, 0.02), /less often/); // 10.5% below
    assert.match(orderRateVerdict(0.0219, 0.02), /about as often/); // 9.5% above
    assert.match(orderRateVerdict(0.0223, 0.02), /more often/);
    assert.match(orderRateVerdict(0, 0.02), /less often/); // no orders at all is lower, not unknown
    assert.equal(orderRateVerdict(null, 0.02), null);
    assert.equal(orderRateVerdict(0.02, 0), null);
    assert.equal(orderRateVerdict(0.02, null), null);
});

test('every status but a good read says something', () => {
    assert.equal(HOMEPAGE_STATUS.read, null);
    for (const k of ['refused', 'not_readable', 'failed', 'not_read_yet']) assert.ok(HOMEPAGE_STATUS[k].length > 10, k);
    assert.deepEqual(HOMEPAGE_DEVICES.map((d) => d.key), ['mobile', 'desktop']);
});

test('the figures for a device come from GA4 and Clarity; missing parts are null, never 0', () => {
    const figures = {
        ga4: { visits: { mobile: { home_rate: 0.0557, store_rate: 0.0295, home_visits: 3251 } }, next: { mobile: { pages: [{ path: '/q', share: 0.2 }] } } },
        clarity: { devices: { mobile: { visits: 85, scroll: 17.8, problems: { quick_backs: { rate: 0.18 }, script_errors: { rate: 0.68 } } }, desktop: { visits: 0, scroll: null, problems: {} } } },
    };
    const m = homepageFigures(figures, 'mobile');
    assert.deepEqual([m.homeRate, m.storeRate, m.homeVisits, m.scroll, m.quickBacks, m.scriptErrors], [0.0557, 0.0295, 3251, 17.8, 0.18, 0.68]);
    assert.equal(m.next.length, 1);
    const d = homepageFigures(figures, 'desktop');
    assert.deepEqual([d.homeRate, d.scroll, d.quickBacks, d.next.length], [null, null, null, 0]); // no Clarity visits: no figures
    const none = homepageFigures(null, 'mobile');
    assert.deepEqual([none.homeRate, none.scroll, none.next.length], [null, null, 0]);
});

test('the demo page answers in one request with ours first, then the watched brands', async () => {
    resetDemo();
    const d = await get('/cro/homepage-ideas?brand=ridhi');
    assert.equal(d.sites[0].is_ours, true);
    assert.deepEqual(d.sites.slice(1).map((s) => s.site), d.watch.sites);
    assert.ok(d.sites.every((s) => Array.isArray(s.sections) && Array.isArray(s.removed)));
    assert.ok(d.figures.ga4.next.mobile.pages.length > 0);
    assert.ok(d.sites.some((s) => s.sections.some((x) => x.mark === 'new')));
    assert.ok(d.sites.every((s) => !/brooklinen|robshaw|heather/i.test(s.site))); // made-up brands in the demo
});

test('"Check again now": reads ours again, then the card shows the new time (owner, 18 Dec 2026: "is this old?")', async () => {
    resetDemo();
    const before = (await get('/cro/homepage-ideas?brand=ridhi')).sites;
    const got = await demoRequest('POST', '/cro/homepage-ideas/check?brand=ridhi');
    const after = (await get('/cro/homepage-ideas?brand=ridhi')).sites;
    assert.equal(got.site, after[0].site);
    assert.equal(after[0].read_at, got.read_at);
    assert.ok(got.read_at !== before[0].read_at);
    assert.deepEqual(after.slice(1).map((s) => s.read_at), before.slice(1).map((s) => s.read_at)); // the others wait for Tuesday
    const page = readFileSync(new URL('../src/components/croHomepage.jsx', import.meta.url), 'utf8');
    assert.match(page, /<QuickFixes sites=\{d\.sites\} brand=\{brand\} on=\{d\.switched_on\} onSaved=\{q\.reload\}\/>/);
    assert.match(page, /\{on \? <CheckAgain brand=\{brand\} onSaved=\{onSaved\}\/> : null\}/);   // no button while the read is off
    assert.match(page, /!fixes \? `\$\{HOMEPAGE_STATUS\[ours\.status\]\} \$\{ours\.message/);   // not read: the reason, with the button
    const button = page.slice(page.indexOf('function CheckAgain('), page.indexOf('/** "They do it, we don\'t"'));
    assert.match(button, /await api\.post\(`\/cro\/homepage-ideas\/check\$\{qs\(\{ brand \}\)\}`\);[\s\S]*onSaved\(\);[\s\S]*catch \(e\) \{\s*toast\.error\(e\);/);
    assert.match(button, /canChange \? <Button/);
    assert.match(page, /s\.read_at \? `Last read \$\{fmtZoned\(s\.read_at, storeTimezone\(brand\)\)\}` : 'Not read yet'/);
});

test('the demo read time stays the same between requests and is never later than now, on every weekday', async () => {
    const days = ['2026-12-21', '2026-12-22', '2026-12-23', '2026-12-24', '2026-12-25', '2026-12-26', '2026-12-27']; // Monday to Sunday
    const moments = [...days.map((d) => `${d}T00:00:00Z`), '2026-12-22T16:59:00Z', '2026-12-22T17:01:00Z'];
    try {
        for (const now of moments) {
            mock.timers.enable({ apis: ['Date'], now: Date.parse(now) });
            resetDemo();
            const first = (await get('/cro/homepage-ideas?brand=cpc')).sites.map((s) => s.read_at);
            mock.timers.tick(1000);
            const second = (await get('/cro/homepage-ideas?brand=cpc')).sites.map((s) => s.read_at);
            assert.deepEqual(second, first, now);
            assert.ok(first.every((at) => Date.parse(at) <= Date.parse(now)), now);
            mock.timers.reset();
        }
    } finally {
        mock.timers.reset();
        resetDemo();
    }
});

test('saving the watched brands in the demo cleans the addresses and changes the page', async () => {
    resetDemo();
    const saved = await demoRequest('PUT', '/cro/homepage-sites?brand=ridhi', { sites: ['https://www.Rival-Two.example/x', 'rival-two.example'] });
    assert.deepEqual(saved.sites, ['rival-two.example']);
    assert.equal(saved.saved, true);
    const d = await get('/cro/homepage-ideas?brand=ridhi');
    assert.deepEqual(d.sites.map((s) => s.site), ['ridhi.example', 'rival-two.example']);
});

// ----------------------------------------------------------------------------- Offers calendar (owner, 12 Dec 2026)
const none = { pct: null, pct_up_to: false, product_pct: null, dollars_off: null, free_ship: false, free_ship_over: null, codes: [], deadline: null, events: [], sale: false };

test('a calendar cell shows the main discount first, then free shipping', () => {
    assert.deepEqual(offerLines({ ...none, pct: 70, pct_up_to: true, free_ship: true, free_ship_over: 0 }), ['Up to 70% off', 'Free shipping, all orders']);
    assert.deepEqual(offerLines({ ...none, pct: 25, free_ship: true, free_ship_over: 100 }), ['25% off', 'Free shipping over $100']);
    assert.deepEqual(offerLines({ ...none, dollars_off: 135 }), ['$135 off']);
    assert.deepEqual(offerLines({ ...none, product_pct: 47, sale: true }), ['Some products 47% off']); // never as store-wide
    assert.deepEqual(offerLines({ ...none, sale: true, free_ship: true }), ['Sale', 'Free shipping']);
    assert.deepEqual(offerLines(none), []);
    assert.deepEqual(offerLines(null), []);
});

test('the tags under a cell: events, the deadline, then codes', () => {
    assert.deepEqual(offerTags({ ...none, events: ['Gift guide'], deadline: 'Ends soon', codes: ['XMAS15'] }), ['Gift guide', 'Ends soon', 'Code XMAS15']);
    assert.deepEqual(offerTags(null), []);
});

test('the comparison line sets ours against the watched brands', () => {
    const c = { week: '2026-12-07', ours_pct: 70, ours_free_ship: true, ours_free_ship_over: 0, theirs_read: 6, theirs_pct: [25, 40], theirs_with_pct: 2, theirs_with_free_ship: 4, theirs_free_ship_over: [100, 250] };
    assert.equal(offersCompareText(c), 'Biggest discount: ours 70%, theirs 25%–40% (2 of 6 brands). Free shipping: ours on every order; theirs 4 of 6 brands, minimum $100–$250.');
    assert.equal(offersCompareText({ ...c, ours_pct: null, theirs_pct: [40, 40], theirs_with_pct: 1, ours_free_ship: false, ours_free_ship_over: null, theirs_with_free_ship: 0, theirs_free_ship_over: null }),
        'Biggest discount: ours none shown, theirs 40% (1 of 6 brands). Free shipping: ours none shown; theirs none shown.');
});

test('free shipping words: a minimum, no minimum shown, and every order', () => {
    const c = { ours_pct: 70, theirs_read: 6, theirs_pct: null, theirs_with_pct: 0 };
    const ship = (x) => offersCompareText({ ...c, ...x }).split('Free shipping: ')[1];
    // the live week of 7 Dec 2026: Ridhi says "Free Worldwide Shipping" with no minimum; theirs run from every order to $250
    assert.equal(ship({ ours_free_ship: true, ours_free_ship_over: null, theirs_with_free_ship: 6, theirs_free_ship_over: [0, 250] }),
        'ours yes, no minimum shown; theirs 6 of 6 brands, minimum $0–$250.');
    assert.equal(ship({ ours_free_ship: true, ours_free_ship_over: 100, theirs_with_free_ship: 2, theirs_free_ship_over: [0, 0] }),
        'ours over $100; theirs 2 of 6 brands, on every order.');
    assert.equal(ship({ ours_free_ship: true, ours_free_ship_over: 0, theirs_with_free_ship: 3, theirs_free_ship_over: [150, 150] }),
        'ours on every order; theirs 3 of 6 brands, minimum $150.');
    assert.equal(ship({ ours_free_ship: false, ours_free_ship_over: null, theirs_with_free_ship: 1, theirs_free_ship_over: null }),
        'ours none shown; theirs 1 of 6 brands.');
    assert.equal(offersCompareText({ ...c, theirs_read: 0 }), null); // no brand read: no comparison
    assert.equal(offersCompareText(null), null);
});

test('the demo calendar answers 12 weeks for ours and the watched brands', async () => {
    resetDemo();
    const page = await get('/cro/homepage-ideas?brand=ridhi');
    const d = await get('/cro/homepage-offers?brand=ridhi');
    assert.equal(d.weeks.length, 12);
    assert.deepEqual(d.sites.map((s) => s.site), page.sites.map((s) => s.site));
    assert.equal(d.weeks.at(-1), page.figures_week);
    assert.ok(d.sites.every((s) => d.weeks.every((w) => s.cells[w])));
    assert.equal(d.compare.week, d.weeks.at(-1));
    assert.ok(d.sites.some((s) => Object.values(s.cells).some((c) => c.status === 'failed' && c.offers === null)));
});

// ----------------------------------------------------------------------------- They do it, we don't (owner, 12 Dec 2026)
test('where a signal was seen: the strip at the top or the section number', () => {
    assert.equal(signalWhere({ words: 'Order by Dec 14', at: 1, top_bar: true }), 'in the strip at the very top');
    assert.equal(signalWhere({ words: 'Big sale', at: 3, top_bar: false }), 'near the top of the page');
    assert.equal(signalWhere({ words: 'Shop the look', at: 4, top_bar: false }), 'further down the page');
});

test('the gap card says how many brands were read and how many things we do not show', () => {
    assert.equal(gapsText(null), null);
    assert.equal(gapsText({ read: 0, ours_read: true, gaps: 0 }), null); // nothing read: no card
    assert.equal(gapsText({ read: 6, ours_read: true, gaps: 7 }), "We checked 6 competitor homepages. They do 7 things that we don't.");
    assert.equal(gapsText({ read: 1, ours_read: true, gaps: 1 }), "We checked 1 competitor homepage. They do 1 thing that we don't.");
    assert.equal(gapsText({ read: 3, ours_read: true, gaps: 0 }), "We checked 3 competitor homepages. They do nothing on this list that we don't.");
    assert.match(gapsText({ read: 3, ours_read: false, gaps: 0 }), /our own homepage could not be checked/);
    assert.equal(gapCount({ brands: [{}, {}, {}, {}] }, 10), '4 of 10 brands do this');
    assert.equal(gapCount({ brands: [{}] }, 1), '1 of 1 brand does this');
    assert.equal(gapCount({ brands: [] }, 1), '0 of 1 brand do this');
});

test('the demo page carries the gap count in the same answer, gaps first, only watched brands', async () => {
    resetDemo(); // the demo keeps a saved watch list, so set the three demo brands first
    await demoRequest('PUT', '/cro/homepage-sites?brand=ridhi', { sites: ['rival-one.example', 'rival-two.example', 'big-brand.example'] });
    const d = await get('/cro/homepage-ideas?brand=ridhi');
    const g = d.gaps;
    assert.equal(g.read, 3);
    assert.equal(g.gaps, g.rows.filter((r) => r.gap).length);
    assert.ok(g.gaps > 0);
    assert.ok(g.rows.slice(0, g.gaps).every((r) => r.gap)); // what they show and we don't comes first
    assert.ok(g.rows.every((r) => r.brands.every((b) => d.watch.sites.includes(b.site) && b.words && b.at)));
    await demoRequest('PUT', '/cro/homepage-sites?brand=ridhi', { sites: ['rival-two.example'] });
    const one = (await get('/cro/homepage-ideas?brand=ridhi')).gaps;
    assert.equal(one.read, 1);
    assert.ok(one.rows.every((r) => r.brands.every((b) => b.site === 'rival-two.example')));
    assert.equal(one.rows.find((r) => r.key === 'order_by').gap, false); // only big-brand showed it
});

test('the watch list can take brands from the competitor list (demo), and holds up to 12', async () => {
    resetDemo();
    const s = await get('/cro/homepage-sites/suggest?brand=ridhi');
    assert.ok(s.brands.length > 0 && s.brands.every((b) => b.name && /\.example$/.test(b.site)));
    assert.equal(typeof s.no_website, 'number');
    assert.equal(s.off, null);
    const many = Array.from({ length: 14 }, (_, i) => `rival-${i}.example`);
    const saved = await demoRequest('PUT', '/cro/homepage-sites?brand=ridhi', { sites: many });
    assert.equal(saved.max, 12);
    assert.equal(saved.sites.length, 12);
});

test('a next page reads in words, with the parts of our homepage that link to it', () => {
    assert.equal(pageName('/collections/rectangle-tablecloths'), 'Rectangle tablecloths');
    assert.equal(pageName('/products/dark-salmon-pink-quilt'), 'Dark salmon pink quilt');
    assert.equal(pageName('/search'), 'Search');
    assert.equal(pageName('/collections'), 'All collections');
    assert.equal(pageName('/blogs/news/how-to-wash-linens'), 'Blog: How to wash linens');
    assert.equal(pageName('/'), 'Homepage');
    assert.equal(pageName('/collections/50%-off'), '50% off'); // a malformed % does not break the page
    assert.equal(pageName('/products/' + 'x'.repeat(90)).length, 70);
    assert.equal(linkedFrom([]), null);
    assert.equal(linkedFrom([{ at: 2, top_bar: false, name: 'Main photo' }, { at: 1, top_bar: true, name: 'Top bar' }, { at: 9, top_bar: false, name: 'Journal' }]),
        'Main photo (near the top of the page), Top bar (in the strip at the very top), Journal (further down the page)');
});

test('the visitors card says why it is empty, and the demo fills it', async () => {
    assert.match(attentionEmpty(null), /Not read yet/);
    assert.match(attentionEmpty({ state: 'no_read' }), /has not been read yet/);
    assert.match(attentionEmpty({ state: 'no_links' }), /next weekly read/);
    assert.match(attentionEmpty({ state: 'no_ga4' }), /GA4/);
    assert.equal(attentionEmpty({ state: 'ok' }), null);
    resetDemo();
    const d = await get('/cro/homepage-ideas?brand=ridhi');
    assert.equal(attentionEmpty(d.attention), null);
    const phone = d.attention.devices.mobile;
    assert.ok(phone.pages.length > 0 && phone.pages.some((p) => !p.parts.length)); // one page from the menu
    assert.ok(phone.quiet.every((q) => q.name && q.at > 0));
});

test('a homepage change reads where its 14-day check stands', () => {
    assert.equal(checkText(null), null);
    assert.match(checkText({ day: 0, days: 14, ready: false }), /starts tomorrow and runs 14 days/);
    assert.equal(checkText({ day: 5, days: 14, ready: false }), 'Checking: day 5 of 14.');
    assert.match(checkText({ day: 14, days: 14, ready: true }), /finished\. See the result in Experiments/);
});

test('the weekly order rate reads before and after, or when the after figure comes', () => {
    const side = (rate) => ({ devices: { mobile: { rate, visits: 3000 } } });
    assert.equal(weeklyText({ before: null, after: null }, 'mobile', '12 Jan'), null);
    assert.equal(weeklyText({ before: side(0.0557), after: null }, 'mobile', '12 Jan 2027'),
        'Before: 5.6% of homepage visits ordered. After: comes with the weekly read of 12 Jan 2027.');
    assert.equal(weeklyText({ before: side(0.0557), after: side(0.0612) }, 'mobile', 'x'),
        'Before: 5.6% of homepage visits ordered. After: 6.1% (+0.5 points).');
    assert.match(weeklyText({ before: side(0.06), after: side(0.05) }, 'mobile', 'x'), /\(-1\.0 points\)/);
    assert.match(weeklyText({ before: side(0), after: side(0) }, 'mobile', 'x'), /Before: 0\.0%.*\(\+0\.0 points\)/);
    assert.equal(weeklyText({ before: side(0.05), after: null }, 'desktop', 'x'), null); // no computer figure
});

test('marked ideas leave the list: done goes to Changes we made, not for us to its own fold', async () => {
    const rows = [{ key: 'a', gap: true }, { key: 'b', gap: true }, { key: 'c', gap: true }, { key: 'd', gap: false }];
    const got = ideasByMark(rows, { b: { state: 'done' }, c: { state: 'not_for_us' }, d: { state: 'not_for_us' } });
    assert.deepEqual(got.toTry.map((r) => r.key), ['a']);
    assert.deepEqual(got.notForUs.map((r) => r.key), ['c']); // d is not an idea: we already do it
    assert.deepEqual(ideasByMark(rows, undefined).toTry.map((r) => r.key), ['a', 'b', 'c']);
    resetDemo();
    // an earlier test saves 12 made-up brands; watch the demo's three again so its ideas show
    await demoRequest('PUT', '/cro/homepage-sites?brand=ridhi', { sites: ['rival-one.example', 'rival-two.example', 'big-brand.example'] });
    const d = await get('/cro/homepage-ideas?brand=ridhi');
    assert.ok(ideasByMark(d.gaps.rows, d.marks).toTry.some((r) => r.key === 'gift_guide'));
    assert.equal(d.changes.length, 1);
    assert.equal(d.changes[0].check.days, 14);
    assert.match(checkText(d.changes[0].check), /Checking: day \d+ of 14/);
    assert.ok(weeklyText(d.changes[0].weekly, 'mobile', 'x'));
    const saved = await demoRequest('POST', '/cro/homepage-ideas/mark?brand=ridhi', { key: 'gift_guide', state: 'done', live: d.changes[0].live, note: '' });
    assert.equal(saved.created, true);
    assert.equal(saved.mark.label, 'Gift guide');
    const after = await get('/cro/homepage-ideas?brand=ridhi');
    assert.equal(after.changes.length, 2);
    assert.equal(ideasByMark(after.gaps.rows, after.marks).toTry.some((r) => r.key === 'gift_guide'), false);
    await demoRequest('POST', '/cro/homepage-ideas/mark?brand=ridhi', { key: 'gift_guide', state: 'undone' });
    const back = await get('/cro/homepage-ideas?brand=ridhi');
    assert.equal(back.changes.length, 1);
    assert.ok(ideasByMark(back.gaps.rows, back.marks).toTry.some((r) => r.key === 'gift_guide'));
});

test("Claude's idea reads our figures and its measure in plain words", () => {
    assert.equal(ideaFigureText('phone.home_order_rate_pct', 5.6), 'Phones: 5.6% of visits that start on the homepage order');
    assert.equal(ideaFigureText('computer.store_order_rate_pct', 4.9), 'Computers: 4.9% of all visits order');
    assert.equal(ideaFigureText('phone.home_visits', 3251), 'Phones: 3,251 visits started on the homepage in 4 weeks');
    assert.equal(ideaFigureText('phone.next_share_pct:/collections/rectangle-tablecloths', 21.7),
        'Phones: 21.7% of the pages opened after the homepage are Rectangle tablecloths');
    assert.equal(ideaFigureText('phone.scroll_pct', 18), 'Phones: visitors see about 18% of the homepage');
    assert.equal(ideaFigureText('phone.quick_backs_pct', 18), 'Phones: 18% of homepage visitors come straight back');
    assert.equal(ideaFigureText('phone.script_errors_pct', 68), 'Phones: a script error in 68% of homepage visits');
    assert.match(ideaMeasureText({ kind: 'home_order_rate', page: '' }), /^More visitors who start on the homepage order/);
    assert.match(ideaMeasureText({ kind: 'next_page_share', page: '/collections/quilts' }), /open Quilts next/);
    assert.match(ideaMeasureText({ kind: 'scroll', page: '' }), /scroll further/);
    assert.deepEqual(Object.keys(IDEA_CONFIDENCE), ['high', 'medium', 'low']);
});

test("Claude's ideas say when they were made, the cost and what the check left out", () => {
    const base = { made_at: '2026-12-15T19:00:00Z', brands: ['a', 'b'], cost_usd: 0.1234, dropped: 0 };
    assert.equal(ideasMadeText(base, '15 Dec'), "Made 15 Dec from 2 brands' homepages · Claude cost $0.12 that week.");
    assert.match(ideasMadeText({ ...base, brands: ['a'], dropped: 1, cost_usd: null }, 'x'),
        /^Made x from 1 brand' homepages · 1 idea left out \(words or figures/);
    assert.match(ideasMadeText({ ...base, dropped: 3 }, 'x'), /3 ideas left out/);
    assert.equal(ideasMadeText({ made_at: null }, 'x'), null);
    const items = [{ key: 'a' }, { key: 'b' }, { key: 'c' }];
    const got = claudeIdeasByMark(items, { b: { state: 'done' }, c: { state: 'not_for_us' } });
    assert.deepEqual(got.toTry.map((x) => x.key), ['a']);
    assert.deepEqual(got.notForUs.map((x) => x.key), ['c']);
    assert.deepEqual(claudeIdeasByMark(undefined, undefined), { toTry: [], notForUs: [] });
});

test("the demo shows Claude's ideas; marking one of its own moves it, and the button makes new ones", async () => {
    resetDemo();
    await demoRequest('PUT', '/cro/homepage-sites?brand=ridhi', { sites: ['rival-one.example', 'rival-two.example', 'big-brand.example'] });
    const d = await get('/cro/homepage-ideas?brand=ridhi');
    assert.equal(d.ideas.items.length, 2);
    const own = d.ideas.items.find((x) => x.signal === 'other');
    // each demo quote is really on that demo brand's page, as the server's check demands
    for (const x of d.ideas.items)
        for (const e of x.evidence)
            assert.ok(JSON.stringify(d.sites.find((s) => s.site === e.site).sections).includes(e.words), e.words);
    const saved = await demoRequest('POST', '/cro/homepage-ideas/mark?brand=ridhi', { key: own.key, state: 'not_for_us' });
    assert.equal(saved.mark.label, own.title);
    const after = await get('/cro/homepage-ideas?brand=ridhi');
    assert.deepEqual(claudeIdeasByMark(after.ideas.items, after.marks).notForUs.map((x) => x.key), [own.key]);
    await demoRequest('POST', '/cro/homepage-ideas/mark?brand=ridhi', { key: own.key, state: 'undone' });
    assert.deepEqual(await demoRequest('POST', '/cro/homepage-ideas/make?brand=ridhi'), { running: true });
    assert.deepEqual(await get('/cro/homepage-ideas/make?brand=ridhi'), { running: false });
    const made = await get('/cro/homepage-ideas?brand=ridhi');
    assert.ok(made.ideas.made_at > d.ideas.made_at);
});
