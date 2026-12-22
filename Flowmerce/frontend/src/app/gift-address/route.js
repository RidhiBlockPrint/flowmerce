/*
 * The creator's address page (owner, 22 Dec 2026; docs/plans/instagram-gift-go-live.md 2.2): Flowmerce's only page for
 * people outside the team. It is written out here as one small document instead of a React page, so that nothing of the
 * app comes with it: no menu, no sign-in call, no Google Fonts, no script but its own (the security policy allows
 * nothing else). It names the brand and nothing else about the gift, the creator or Flowmerce.
 *
 * The link's secret is after the # and goes only into the body of the page's two calls (check, then send). Every link
 * that does not work gets the same words, which come from the server, as do the messages about a field. When the
 * server cannot be reached the page says so and the typed address stays in the boxes.
 */
export const dynamic = 'force-dynamic';   // a fresh one-time code for the page's own style and script on every visit

const FIELDS = [
    ['name', 'Full name', 'name', true], ['line1', 'Street address', 'address-line1', true],
    ['line2', 'Apartment, suite, unit (optional)', 'address-line2', false], ['city', 'City', 'address-level2', true],
    ['state', 'State', 'address-level1', true], ['zip', 'ZIP code', 'postal-code', true], ['phone', 'Phone (optional)', 'tel', false],
];

const box = ([key, label, fill, required]) => {
    const common = `id="${key}" name="${key}" autocomplete="${fill}"${required ? ' required' : ''}`;
    const input = key === 'state' ? `<select ${common}><option value="">Choose</option></select>`
        : `<input ${common}${key === 'zip' ? ' inputmode="numeric"' : key === 'phone' ? ' type="tel"' : ''}>`;
    return `<div class="f-${key}"><label for="${key}">${label}</label>${input}</div>`;
};

const STYLE = `
*{box-sizing:border-box}
body{margin:0;background:#F7F5F2;color:#2B2622;font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:520px;margin:0 auto;padding:32px 20px 48px}
.brand{margin:0 0 20px;font-weight:600;color:#8A3324}
h1{font-size:26px;line-height:1.25;margin:0 0 8px}
p{margin:0 0 16px}
form{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:24px}
form>*{grid-column:1/-1}
.f-state{grid-column:1}.f-zip{grid-column:2}
label{display:block;margin-bottom:4px;font-size:14px;font-weight:600}
input,select{width:100%;height:46px;padding:0 12px;font:inherit;color:inherit;background:#fff;border:1px solid #A79F96;border-radius:8px}
:focus-visible{outline:3px solid #D9A441;outline-offset:1px}
#end-title{outline:0}
button{width:100%;height:50px;font:inherit;font-weight:600;color:#fff;background:#8A3324;border:0;border-radius:8px;cursor:pointer}
button:disabled{opacity:.6;cursor:default}
.small{font-size:14px;color:#5C544D;margin:0}
.wrong{color:#A3221A;font-weight:600;margin:0}
[hidden]{display:none!important}`;

const script = (base) => `
const $ = (id) => document.getElementById(id);
const secret = location.hash.slice(1);
const show = (id) => { for (const k of ['wait', 'ask', 'end']) $(k).hidden = k !== id; };
const finish = (title, text) => { $('end-title').textContent = title; $('end-text').textContent = text; show('end'); $('end-title').focus(); };
async function call(path, body) {
  let answer;
  try {
    answer = await fetch(${JSON.stringify(`${base}/api/gift-address`)} + path, { method: 'POST', credentials: 'omit',
      headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'blog-ops' }, body: JSON.stringify(body) });
  } catch { return { status: 0, data: {} }; }
  let data = {};
  try { data = await answer.json(); } catch { /* no words from the server: the page uses its own */ }
  return { status: answer.status, data };
}
const TRY_AGAIN = 'We could not reach our server. Please check your connection and try again in a few minutes.';
const words = (data) => data.error || TRY_AGAIN;
async function start() {
  const { status, data } = await call('/check', { secret });
  if (status !== 200) return finish(status === 404 ? 'This link is closed' : 'Please try again', words(data));
  document.title = 'Your delivery address · ' + data.brand;
  for (const el of document.querySelectorAll('.b')) el.textContent = data.brand;
  for (const code of data.states) $('state').add(new Option(code, code));
  for (const [key, most] of Object.entries(data.field_limits)) if ($(key).tagName === 'INPUT') $(key).maxLength = most;
  show('ask');
}
$('form').addEventListener('submit', async (e) => {
  e.preventDefault();
  $('wrong').hidden = true;
  $('send').disabled = true;
  $('send').textContent = 'Sending…';
  const address = { country: 'US', ...Object.fromEntries(new FormData($('form'))) };
  const { status, data } = await call('', { secret, address });
  if (status === 200) { $('form').reset(); return finish('Thank you', 'We have your address. You can close this page.'); }
  if (status === 404) return finish('This link is closed', words(data));
  $('send').disabled = false;
  $('send').textContent = 'Send my address';
  $('wrong').textContent = words(data);
  $('wrong').hidden = false;
});
addEventListener('hashchange', () => location.reload());
start();`;

const page = (nonce, base) => `<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Your delivery address</title><link rel="icon" href="data:,">
<style nonce="${nonce}">${STYLE}</style></head>
<body><main>
<div id="wait" role="status">Opening your link…</div>
<div id="ask" hidden>
<p class="brand b"></p>
<h1>Where should we send your parcel?</h1>
<p>Please fill in your delivery address. We ship to addresses in the United States only.</p>
<form id="form">${FIELDS.map(box).join('')}
<p class="small">We use your address only to send you this parcel through Amazon. We delete it from our system once Amazon has the order, and in any case within 30 days.</p>
<p id="wrong" class="wrong" role="alert" hidden></p>
<button id="send">Send my address</button></form>
</div>
<div id="end" hidden><p class="brand b"></p><h1 id="end-title" tabindex="-1"></h1><p id="end-text"></p></div>
<noscript><p>Please turn on JavaScript in your browser, then open the link again.</p></noscript>
</main><script nonce="${nonce}">${script(base)}</script></body></html>`;

export function GET() {
    const nonce = btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(16))));
    return new Response(page(nonce, process.env.NEXT_PUBLIC_BASE_PATH ?? ''), { headers: {
        'Content-Type': 'text/html; charset=utf-8',
        'Cache-Control': 'no-store',
        'X-Robots-Tag': 'noindex, nofollow',
        'Content-Security-Policy': `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`,
    } });
}
