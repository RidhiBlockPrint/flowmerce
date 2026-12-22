// Run with: node --test tests/instagram-gift-address.test.mjs   (from the frontend folder; no packages needed)
// A creator's private address link (owner, 22 Dec 2026; docs/plans/instagram-gift-go-live.md 2.2 and 4.4): what the
// sign-in gate lets through, the creator's page, and the team's side. The rules are the server's, pinned in
// tests/unit/instagram/test_gift_address.py and tests/integration/test_gift_address_http.py. Made-up data only.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { GET } from '../src/app/gift-address/route.js';
import { MAX_BYTES, addressLink, apiBody, isAddressCall, isAddressPage, linksOn, smallBody } from '../src/lib/giftAddress.mjs';
import { creatorHistoryText } from '../src/lib/instagramCreators.js';
import { ADDRESS_FIELDS, linkText, startAddress } from '../src/lib/instagramGifts.js';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const gate = read('../src/middleware.js');
const asking = (text) => new Request('http://x.test/api/gift-address', { method: 'POST', body: text });

test('without signing in, exactly one page and two calls open', () => {
    assert.ok(isAddressPage('GET', '/gift-address'));
    assert.ok(isAddressCall('POST', '/api/gift-address') && isAddressCall('POST', '/api/gift-address/check'));
    for (const path of ['/gift-address/', '/gift-address/x', '/gift-addresses', '/GIFT-ADDRESS', '/', '/instagram']) assert.equal(isAddressPage('GET', path), false, path);
    for (const path of ['/api/gift-address/', '/api/gift-address/checks', '/api/gift-address/check/x', '/api/instagram/gift-orders', '/gift-address'])
        assert.equal(isAddressCall('POST', path), false, path);
    assert.equal(isAddressPage('POST', '/gift-address'), false);
    for (const method of ['GET', 'PUT', 'DELETE']) assert.equal(isAddressCall(method, '/api/gift-address'), false, method);
});

test('the gate opens them only while links are switched on', () => {
    for (const word of ['on', ' ON ', '1', 'true', 'yes']) assert.ok(linksOn({ INSTAGRAM_GIFT_ADDRESS_LINK: word }), word);
    for (const word of ['', 'off', undefined, 'test']) assert.equal(linksOn({ INSTAGRAM_GIFT_ADDRESS_LINK: word }), false, String(word));
    assert.match(gate, /if \(linksOn\(\) && isAddressPage\(/);
    assert.match(gate, /if \(linksOn\(\) && isAddressCall\(/);
});

test('a browser that claims to be the server is refused before the exception', () => {
    assert.ok(gate.indexOf("request.headers.has(INTERNAL_HEADER)") < gate.indexOf('linksOn() && isAddressCall'));
});

test('a body over 4 KB is refused, whatever length it claims', async () => {
    const exact = JSON.stringify({ secret: '' }).length;
    assert.ok(await smallBody(asking(JSON.stringify({ secret: 'a'.repeat(MAX_BYTES - exact) }))));
    assert.equal(await smallBody(asking(JSON.stringify({ secret: 'a'.repeat(MAX_BYTES - exact + 1) }))), null);
});

test('reading a long body stops at the limit', async () => {
    let given = 0;
    const endless = new ReadableStream({ pull(c) { given += 1; c.enqueue(new Uint8Array(1024).fill(32)); } });
    assert.equal(await smallBody({ body: endless }), null);
    assert.ok(given < 10, `${given} pieces were read`);
});

test('a body that is not an object is refused; letters split between pieces arrive whole', async () => {
    for (const text of ['', 'x', '[]', 'null', '"a"', '{"a":']) assert.equal(await smallBody(asking(text)), null, text);
    const bytes = new TextEncoder().encode('{"secret":"é"}');
    const split = new ReadableStream({ start(c) { c.enqueue(bytes.slice(0, 12)); c.enqueue(bytes.slice(12)); c.close(); } });
    assert.deepEqual(await smallBody({ body: split }), { secret: 'é' });
});

test('the visitor cannot choose the network address the limit counts, or send anything else', () => {
    assert.deepEqual(apiBody({ secret: 's', address: { zip: '1' }, network: 'mine', collab_id: 'c' }, '203.0.113.7'),
        { secret: 's', address: { zip: '1' }, network: '203.0.113.7' });
});

test('the secret sits after the #, so it is in no page request', () => {
    assert.equal(addressLink('https://a.test', '/flowmerce', 'SECRET'), 'https://a.test/flowmerce/gift-address#SECRET');
    const url = new URL(addressLink('https://a.test', undefined, 'SECRET'));
    assert.equal(url.pathname + url.search, '/gift-address');
});

test("the creator's page asks nobody else for anything and is not to be indexed", async () => {
    const answer = GET();
    const html = await answer.text();
    assert.equal(answer.headers.get('x-robots-tag'), 'noindex, nofollow');
    assert.equal(answer.headers.get('cache-control'), 'no-store');
    assert.doesNotMatch(html, /https?:\/\//, 'no address of another site');
    assert.doesNotMatch(html, /auth\/me|Flowmerce|flowmerce|innerHTML|localStorage/);
    const policy = answer.headers.get('content-security-policy');
    const nonce = /script-src 'nonce-([^']+)'/.exec(policy)[1];
    assert.match(policy, /default-src 'none'.*connect-src 'self'.*frame-ancestors 'none'/);
    assert.equal(html.split(`nonce="${nonce}"`).length, 3, 'its style and its script carry the code');
    assert.doesNotMatch(await GET().text(), new RegExp(nonce.replace(/[+/=]/g, '\\$&')), 'a new code every visit');
});

test("the creator's page asks for each address line, with a label, and says when it is deleted", async () => {
    const html = await GET().text();
    for (const [key] of ADDRESS_FIELDS) {
        assert.match(html, new RegExp(`<label for="${key}">`), key);
        assert.match(html, new RegExp(`name="${key}"`), key);
    }
    assert.match(html, /We delete it from our system once Amazon has the order, and in any case within 30 days/);
    new Function(/<script nonce="[^"]+">([\s\S]*)<\/script>/.exec(html)[1]);   // the page's script can be read
});

test('a received address fills the gift form; otherwise its boxes are empty', () => {
    const address = { name: 'Testa Gifting', line1: '1 Sample Street', line2: '', city: 'Exampleville', state: 'NY', zip: '10001', phone: '', other: 'x' };
    assert.deepEqual(startAddress({ state: 'received', address }), { name: 'Testa Gifting', line1: '1 Sample Street', line2: '', city: 'Exampleville', state: 'NY', zip: '10001', phone: '' });
    for (const link of [undefined, null, { state: 'waiting' }]) assert.ok(Object.values(startAddress(link)).every((v) => v === ''));
    assert.match(linkText({ state: 'received', at: '2026-12-22T10:00:00Z' }), /the creator sent on/);
    assert.equal(linkText({ state: 'none' }), '');
    assert.equal(linkText(undefined), '');
});

test('the round says what happened, in its history too', () => {
    assert.equal(creatorHistoryText({ change: { address_link: 'made' } }), 'Private address link made');
    assert.equal(creatorHistoryText({ change: { address_link: 'received' } }), 'Delivery address received from the creator');
});

test('replacing a link that is out, or an address that came, is asked first', () => {
    const screen = read('../src/components/instagramGiftAddress.jsx');
    assert.match(screen, /ASK_FIRST\[link\.state\] \? setAsking\(true\) : make\(\)/);
    assert.match(screen, /received: 'The address already received is deleted/);
});
