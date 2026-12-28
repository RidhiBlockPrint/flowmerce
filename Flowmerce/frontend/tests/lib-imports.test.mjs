/* A screen that calls a lib/ helper it does not import breaks only when a person opens it: the build does not say so.
 * On 25 Dec 2026 CRO > Overview broke this way (presetRange) while every test and the build passed. */
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import test from 'node:test';

const SRC = new URL('../src/', import.meta.url);
const files = readdirSync(SRC, { recursive: true }).map((f) => f.replaceAll('\\', '/')).filter((f) => /\.(jsx|js|mjs)$/.test(f));
const read = (f) => readFileSync(new URL(f, SRC), 'utf8');

const exported = new Set();
for (const f of files.filter((x) => /^lib\/[^/]+$/.test(x)))
    for (const m of read(f).matchAll(/^export (?:async )?(?:function|const|class) (\w+)/gm)) exported.add(m[1]);

/** The lib/ helpers `text` calls without importing or defining them. */
export function missing(text) {
    const code = text.replace(/\/\*[^]*?\*\//g, '').replace(/(^|[^:'"`])\/\/.*$/gm, '$1');
    const called = new Set([...code.matchAll(/(?<![\w.$'"-])(\w+)\(/g)].map((m) => m[1]).filter((n) => exported.has(n)));
    const own = (n) => new RegExp(`import[^;]*\\b${n}\\b[^;]*from|(?:function|const|let|class) ${n}\\b|(?:const|let) [\\[{][^=]*\\b${n}\\b[^=]*[\\]}] =`
        + `|\\{[^{}()]*\\b${n}\\b[^{}()]*\\}\\s*(?:=[^)]*)?\\)|[(,]\\s*${n}\\s*[,)]\\s*(?:=>|\\{)`).test(code);
    return [...called].filter((n) => !own(n));
}

test('every lib helper a screen calls is imported there', () => {
    assert.ok(exported.has('presetRange') && files.length > 100);
    const found = files.flatMap((f) => missing(read(f)).map((n) => `${f}: ${n}`));
    assert.deepEqual(found, []);
});

test('the check sees the mistake it is for', () => {
    const cro = read('views/Cro.jsx');
    assert.deepEqual(missing(cro.replace('    presetRange, signedPts', '    signedPts')), ['presetRange']);
});
