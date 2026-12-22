// Run with: node --test tests/middleware-gift-address.test.mjs   (from the frontend folder; no packages needed)
// The sign-in gate itself (src/middleware.js) run for a creator's private address link (owner, 22 Dec 2026): what it
// passes on to the API, and what stays behind sign-in. next/server is a small stand-in and the API is faked.
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';
import { beforeEach, test } from 'node:test';

const STAND_IN = `data:text/javascript,${encodeURIComponent(`export class NextResponse extends Response {
  static json(body, init) { return new NextResponse(JSON.stringify(body), init); }
  static next() { return new NextResponse(null, { headers: { 'x-passed': 'on' } }); }
  static redirect(url, status) { return new NextResponse(null, { status, headers: { location: String(url) } }); }
}`)}`;
registerHooks({ resolve: (name, context, next) => (name === 'next/server' ? { url: STAND_IN, shortCircuit: true } : next(name, context)) });
const { middleware } = await import('../src/middleware.js');

let calls;
let api;
beforeEach(() => {
    Object.assign(process.env, { FLOWMERCE_LOGIN_PASSWORD: 'made-up-key-for-tests', FLOWMERCE_INTERNAL_SECRET: 'made-up-internal', FLOWMERCE_API_ORIGIN: 'http://api.test',
        INSTAGRAM_GIFT_ADDRESS_LINK: 'on' });
    delete process.env.FLOWMERCE_HOSTED;
    calls = [];
    api = () => Response.json({ ok: true });
    globalThis.fetch = async (url, init) => { calls.push({ url: String(url), headers: init.headers, body: JSON.parse(init.body) }); return api(); };
});

function visit(method, path, { body, headers = {} } = {}) {
    const request = new Request(`http://site.test${path}`, { method, body, headers: { host: 'site.test', 'x-forwarded-for': '203.0.113.7', ...headers } });
    return middleware(Object.assign(request, { nextUrl: new URL(request.url), cookies: { get: () => undefined } }));
}
const sent = JSON.stringify({ secret: 's', address: { city: 'Exampleville' }, network: 'mine', other: 1 });

test('each call goes to its own address at the API, marked as the server\'s own, with only what it needs', async () => {
    for (const path of ['/api/gift-address', '/api/gift-address/check']) {
        calls = [];
        const answer = await visit('POST', path, { body: sent });
        assert.equal(answer.status, 200);
        assert.equal(answer.headers.get('cache-control'), 'no-store');
        assert.equal(calls.length, 1);
        assert.equal(calls[0].url, `http://api.test${path}`);
        assert.equal(calls[0].headers['x-flowmerce-internal'], 'made-up-internal');
        assert.deepEqual(calls[0].body, { secret: 's', address: { city: 'Exampleville' }, network: '203.0.113.7' });
    }
});

test('the API\'s refusal reaches the creator as it is', async () => {
    api = () => Response.json({ error: 'This link no longer works.' }, { status: 404 });
    const answer = await visit('POST', '/api/gift-address/check', { body: sent });
    assert.equal(answer.status, 404);
    assert.deepEqual(await answer.json(), { error: 'This link no longer works.' });
});

test('an API that does not answer gives plain words, not a crash', async () => {
    api = () => { throw new Error('1 Sample Street'); };
    const answer = await visit('POST', '/api/gift-address', { body: sent });
    assert.equal(answer.status, 503);
    assert.doesNotMatch(await answer.text(), /Sample Street/);
});

test('a long body, or a browser posing as the server, never reaches the API', async () => {
    assert.equal((await visit('POST', '/api/gift-address', { body: 'a'.repeat(5000) })).status, 400);
    assert.equal((await visit('POST', '/api/gift-address', { body: sent, headers: { 'x-flowmerce-internal': 'made-up-internal' } })).status, 403);
    assert.equal(calls.length, 0);
});

test('the page opens without signing in; everything next to it does not', async () => {
    assert.equal((await visit('GET', '/gift-address')).headers.get('x-passed'), 'on');
    for (const path of ['/gift-address/x', '/instagram', '/']) assert.equal((await visit('GET', path)).status, 307, path);
    for (const path of ['/api/gift-address/x', '/api/instagram/gift-orders/address-link']) assert.equal((await visit('POST', path, { body: sent })).status, 401, path);
    assert.equal(calls.length, 0);
});

test('switched off, the page and the calls are like any other address', async () => {
    process.env.INSTAGRAM_GIFT_ADDRESS_LINK = '';
    assert.equal((await visit('GET', '/gift-address')).status, 307);
    assert.equal((await visit('POST', '/api/gift-address', { body: sent })).status, 401);
    assert.equal(calls.length, 0);
});

test('a hosted copy without a password still serves nothing', async () => {
    Object.assign(process.env, { FLOWMERCE_LOGIN_PASSWORD: '', FLOWMERCE_HOSTED: '1' });
    assert.equal((await visit('GET', '/gift-address')).status, 503);
    assert.equal((await visit('POST', '/api/gift-address', { body: sent })).status, 503);
});
