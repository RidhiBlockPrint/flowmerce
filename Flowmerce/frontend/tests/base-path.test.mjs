// Run with: node --test tests/base-path.test.mjs   (from the frontend folder; no packages needed)
// The live app is served under /flowmerce (NEXT_PUBLIC_BASE_PATH). Next.js adds that to <Link> and the router, but an
// address written by hand must go through lib/base.js withBase, or it works on this computer and breaks live
// (22 Dec 2026: four such links had to be patched by hand at the release).
// What it cannot see: an address that arrives in data or from another file, except the `.to` and `.link` of our own lists
// and helpers such as stepHref; nor one put together in several steps.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { test } from 'node:test';

const SRC = new URL('../src/', import.meta.url);
const ROOTED = /[`'"]\/(?!\/)/;                 // a text starting with "/" but not "//cdn..."
const RAW_TAG = /<(?:a|img|form|video|audio|source|iframe|embed|object|area)\s/g;
const ADDRESS_ATTRIBUTE = /\b(?:href|src|srcSet|poster|action|data)=/g;
const BROWSER_CALL = /\b(?:fetch|window\.open|location\.(?:assign|replace)|sendBeacon|new EventSource)\(/g;
const BROWSER_SET = /\blocation(?:\.href)?\s*=(?![=>])|\.(?:src|href)\s*=(?![=>])/g;
// These work with the app's own paths on the server side, where the base path is never part of the address.
const SERVER_FILES = ['middleware.js', 'lib/giftAddress.mjs'];

const files = readdirSync(SRC, { recursive: true }).map((f) => String(f).replaceAll('\\', '/')).filter((f) => /\.(jsx?|mjs)$/.test(f));
const withoutComments = (text) => text.replace(/\/\*[\s\S]*?\*\//g, (c) => c.replace(/[^\n]/g, ' ')).replace(/(^|\s)\/\/.*$/gm, '$1');
const sources = files.map((name) => ({ name, text: withoutComments(readFileSync(new URL(name, SRC), 'utf8')) }));

/** The index just after the bracket that closes the one at `open`. Brackets inside plain quoted texts are skipped. */
function closing(text, open) {
    let depth = 0;
    for (let i = open; i < text.length; i += 1) {
        const c = text[i];
        if ((c === "'" || c === '"') && text.indexOf(c, i + 1) > 0) i = text.indexOf(c, i + 1);
        else if ('({['.includes(c)) depth += 1;
        else if (')}]'.includes(c)) { depth -= 1; if (!depth) return i + 1; }
    }
    return text.length;
}

/** `text` with every withBase(...) taken out: what is left has no base path added. */
function outsideWithBase(text) {
    const at = text.search(/\bwithBase\(/);
    return at < 0 ? text : text.slice(0, at) + outsideWithBase(text.slice(closing(text, text.indexOf('(', at))));
}

/** The address attributes of the plain tags in `text` (Next's <Link> and our components are not plain tags). */
function tagAddresses(text) {
    const found = [];
    for (const tag of text.matchAll(RAW_TAG)) {
        let end = tag.index;
        while (end < text.length && text[end] !== '>') end = text[end] === '{' ? closing(text, end) : end + 1;
        const inside = text.slice(tag.index, end);
        for (const a of inside.matchAll(ADDRESS_ATTRIBUTE)) {
            const from = a.index + a[0].length;
            found.push(inside[from] === '{' ? inside.slice(from, closing(inside, from)) : inside.slice(from, inside.indexOf(inside[from], from + 1) + 1));
        }
    }
    return found;
}

/** The names of functions that give back one of the app's own addresses, such as stepHref. */
function addressHelpers(text) {
    const written = [...text.matchAll(/function (\w+)\([^)]*\) \{(?:(?!\nfunction |\nexport )[\s\S])*?return [`'"]\/(?!\/)/g)];
    const arrows = [...text.matchAll(/const (\w+) = \([^)]*\) => [`'"]\/(?!\/)/g)];
    return [...written, ...arrows].map((m) => m[1]);
}

/** The names in `text` that hold one of the app's own addresses without the base path: const href = `/articles/${id}`. */
function addressNames(text) {
    return [...text.matchAll(/\b(?:const|let) (\w+) = ([`'"]\/(?!\/)[^;\n]*)/g)].map((m) => m[1]);
}

/** Every hand-written address in `text` that would lose the base path. */
function brokenAddresses(text, helpers = []) {
    const uses = helpers.length ? new RegExp(`\\b(?:${helpers.join('|')})\\(`) : null;
    const names = addressNames(text);
    const isName = (value) => names.includes(value.replace(/^[{(\s]+|[;})\s]+$/g, ''));
    const lacksBase = (value) => {
        const rest = outsideWithBase(value);
        return isName(rest) || ROOTED.test(rest) || /\.(?:to|link)\b/.test(rest) || Boolean(uses?.test(rest));
    };
    const calls = [...text.matchAll(BROWSER_CALL)].map((m) => text.slice(m.index, closing(text, m.index + m[0].length - 1)));
    const sets = [...text.matchAll(BROWSER_SET)].map((m) => text.slice(m.index, text.indexOf(';', m.index) + 1 || text.length));
    return [
        ...tagAddresses(text).filter(lacksBase),
        ...calls.filter((call) => {
            const first = outsideWithBase(call).split(/,\s*[{'"]/)[0];
            return ROOTED.test(first) || isName(first.slice(first.indexOf('(')));
        }),
        ...sets.filter((line) => ROOTED.test(outsideWithBase(line)) || isName(line.slice(line.indexOf('=') + 1))),
        // The API's or sign-in's full address kept in a variable first. Calls through lib/api.js leave out "/api".
        ...(outsideWithBase(text).match(/[`'"]\/api\/[^`'"\n]*/g) ?? []),
    ];
}

test('every hand-written address in the app gets the base path', () => {
    const helpers = sources.flatMap((s) => addressHelpers(s.text));
    assert.ok(helpers.includes('stepHref'), 'the helpers that give addresses are found');
    const broken = sources.filter((s) => !SERVER_FILES.includes(s.name) && !s.name.startsWith('demo/'))
        .flatMap((s) => brokenAddresses(s.text, helpers).map((address) => `${s.name}: ${address.slice(0, 120)}`));
    assert.deepEqual(broken, [], 'use withBase() from lib/base.js, or next/link for a page');
});

test('each way of writing an address by hand is caught, and is fine with withBase', () => {
    for (const [wrong, right] of [
        ['<a className="x" href="/auth/logout">', "<a className=\"x\" href={withBase('/auth/logout')}>"],
        ['<a onClick={() => go(1)} href={`/ads${qs({ a: 1 })}`}>', '<a onClick={() => go(1)} href={withBase(`/ads${qs({ a: 1 })}`)}>'],
        ['<img alt="" src={ok ? `/api/x/${id}` : null}/>', '<img alt="" src={ok ? withBase(`/api/x/${id}`) : null}/>'],
        ['<form method="post" action="/auth/login">', "<form method=\"post\" action={withBase('/auth/login')}>"],
        ['<a href={t.link}>', '<a href={withBase(t.link)}>'],
        ['<a href={stepHref(p.id, s.step)}>', '<a href={withBase(stepHref(p.id, s.step))}>'],
        ["await fetch('/api' + path, { method })", "await fetch(withBase('/api' + path), { method })"],
        ["window.open('/articles')", "window.open(withBase('/articles'))"],
        ["window.location.assign('/login')", "window.location.assign(withBase('/login'))"],
        ["window.location.href = '/login';\n", "window.location.href = withBase('/login');\n"],
        ["<a href='/ads'>", "<a href={withBase('/ads')}>"],
        ["window.location.href =\n    '/login';\n", "window.location.href =\n    withBase('/login');\n"],
        ['const to = `/articles/${id}`;\nreturn <a href={to}>', 'const to = `/articles/${id}`;\nreturn <a href={withBase(to)}>'],
        ["const u = '/auth/logout';\nwindow.location.assign(u);", "const u = '/auth/logout';\nwindow.location.assign(withBase(u));"],
        ["const u = '/auth/logout';\nlocation.href = u;", "const u = '/auth/logout';\nlocation.href = withBase(u);"],
        ['const thumb = (p) => `/api/dropbox/thumb${qs({ p })}`;', 'const thumb = (p) => withBase(`/api/dropbox/thumb${qs({ p })}`);'],
    ]) {
        assert.notDeepEqual(brokenAddresses(wrong, ['stepHref']), [], wrong);
        assert.deepEqual(brokenAddresses(right, ['stepHref']), [], right);
    }
});

test('other sites, Next links and calls through api are left alone', () => {
    for (const fine of ['<a href={a.live_url}>', '<a href="https://dhl.com/x">', '<img src="//cdn.shopify.com/a.jpg"/>', '<Link href="/ads">',
        "api.get('/auth/me')", "fetch(url, { headers: { Accept: '/x' } })"])
        assert.deepEqual(brokenAddresses(fine), [], fine);
});

/** lib/base.js as a build with this base path sees it. */
async function builtWith(base) {
    const before = process.env.NEXT_PUBLIC_BASE_PATH;
    if (base === undefined) delete process.env.NEXT_PUBLIC_BASE_PATH; else process.env.NEXT_PUBLIC_BASE_PATH = base;
    try { return await import(`../src/lib/base.js?base=${base}`); }
    finally { if (before === undefined) delete process.env.NEXT_PUBLIC_BASE_PATH; else process.env.NEXT_PUBLIC_BASE_PATH = before; }
}

test('the sign-in page knows itself under the base path, so an expired session never sends it back to itself', () => {
    assert.match(sources.find((s) => s.name === 'lib/api.js').text, /location\.pathname === withBase\('\/login'\)/);
});

test('without a base path nothing changes', async () => {
    const { withBase, stripBase } = await builtWith(undefined);
    assert.equal(withBase('/api/x'), '/api/x');
    assert.equal(stripBase('/flowmerce/articles?tab=x'), '/flowmerce/articles?tab=x');
});

test('under /flowmerce the path is added once and taken off again', async () => {
    const { withBase, stripBase } = await builtWith('/flowmerce');
    assert.equal(withBase('/api/x'), '/flowmerce/api/x');
    assert.deepEqual(['/flowmerce', '/flowmerce/ads?tab=x', '/flowmerces/x', '/ads'].map(stripBase),
        ['/', '/ads?tab=x', '/flowmerces/x', '/ads']);
});
