// An article body split into sections at each <h2>, so one section can be compared and put back on its own.
// Plain functions (no React), tested in tests/unit/web/sections.test.mjs.

const plain = (h) => String(h || '').replace(/<[^>]+>/g, ' ').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();
const norm = (h) => String(h || '').replace(/\s+/g, ' ').trim();
const pictures = (h) => [...String(h || '').matchAll(/<img\b[^>]*\bsrc="([^"]*)"/gi)].map((m) => m[1]).join('|');

/** [{ key, heading, html }]. key '' is the opening before the first heading; a repeated heading gets "#2", "#3". */
export function splitSections(html) {
    const seen = {};
    const out = [];
    for (const part of String(html || '').split(/(?=<h2\b)/i)) {
        const m = /^<h2\b[^>]*>([\s\S]*?)<\/h2>/i.exec(part);
        const heading = m ? plain(m[1]) : '';
        if (!m && !plain(part) && !/<img\b/i.test(part))
            continue;   // an empty opening
        let key = heading.toLowerCase();
        seen[key] = (seen[key] || 0) + 1;
        if (seen[key] > 1)
            key += `#${seen[key]}`;
        out.push({ key, heading, html: part });
    }
    return out;
}

/** Paragraph-sized pieces of text, for showing what changed inside a section. */
export function blocks(html) {
    return String(html || '').split(/(?=<(?:h[1-6]|p|ul|ol|blockquote|table|figure)\b)/i).map(plain).filter(Boolean);
}

/** What differs between an earlier body and the body now, one entry per section:
 *  kind 'changed' | 'removed' (in the earlier body only) | 'added' (in the body now only). */
export function compareSections(oldHtml, newHtml) {
    const a = splitSections(oldHtml);
    const b = splitSections(newHtml);
    const out = [];
    const order = [...a.map((s) => s.key), ...b.map((s) => s.key).filter((k) => !a.some((s) => s.key === k))];
    for (const key of order) {
        const o = a.find((s) => s.key === key);
        const n = b.find((s) => s.key === key);
        if (o && n && norm(o.html) === norm(n.html))
            continue;
        const ob = blocks(o?.html);
        const nb = blocks(n?.html);
        out.push({
            key, heading: (o ?? n).heading,
            kind: !n ? 'removed' : !o ? 'added' : 'changed',
            removed: ob.filter((x) => !nb.includes(x)),
            added: nb.filter((x) => !ob.includes(x)),
            pictures: pictures(o?.html) !== pictures(n?.html),
        });
    }
    return out;
}

/** The body now with one section put back as it was in the earlier body. A section added since is taken out;
 *  a section removed since goes back after the nearest earlier section that still exists. */
export function putBackSection(newHtml, oldHtml, key) {
    const cur = splitSections(newHtml);
    const old = splitSections(oldHtml);
    const o = old.find((s) => s.key === key);
    const ci = cur.findIndex((s) => s.key === key);
    if (!o) {
        if (ci >= 0)
            cur.splice(ci, 1);
    }
    else if (ci >= 0) {
        cur[ci] = o;
    }
    else {
        let at = key === '' ? 0 : (cur[0]?.key === '' ? 1 : 0);
        if (key !== '') {
            for (let j = old.indexOf(o) - 1; j >= 0; j--) {
                const k = cur.findIndex((s) => s.key === old[j].key);
                if (k >= 0) { at = k + 1; break; }
            }
        }
        cur.splice(at, 0, o);
    }
    return cur.map((s) => s.html).join('');
}

/** A short name for one change, for the list of unsaved steps. */
export function describeChange(before, after, labels) {
    const parts = [];
    for (const k of Object.keys(labels)) {
        if (k === 'body_html' || (before[k] ?? '') === (after[k] ?? ''))
            continue;
        parts.push(labels[k]);
    }
    if ((before.body_html ?? '') !== (after.body_html ?? '')) {
        const secs = compareSections(before.body_html, after.body_html);
        const names = secs.map((s) => (s.key === '' ? 'the opening' : `“${s.heading}”`));
        if (secs.length === 1 && secs[0].kind !== 'changed')
            parts.push(`${secs[0].kind === 'removed' ? 'Deleted' : 'Added'} section ${names[0]}`);
        else {
            const pic = secs.some((s) => s.pictures) ? 'Picture in ' : 'Text in ';
            parts.push(names.length ? pic + names.slice(0, 2).join(', ') + (names.length > 2 ? ` and ${names.length - 2} more` : '') : 'Text');
        }
    }
    return parts.join(' · ') || 'Change';
}
