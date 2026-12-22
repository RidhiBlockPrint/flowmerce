/*
 * A creator's private address link (owner, 22 Dec 2026; docs/plans/instagram-gift-go-live.md 2.2 and 4.4): the pure
 * parts of the sign-in gate's exception for it (middleware.js) and of the round's link state.
 *
 * Without signing in a visitor reaches exactly one page and two calls, each matched whole, and only while
 * INSTAGRAM_GIFT_ADDRESS_LINK is on. The link's secret sits after the # and so is never sent with a page request;
 * the page sends it in the body of the two calls, which may not be longer than MAX_BYTES.
 */
export const ADDRESS_PAGE = '/gift-address';
export const ADDRESS_CALLS = ['/api/gift-address', '/api/gift-address/check'];
export const MAX_BYTES = 4096;
const ON = ['on', '1', 'true', 'yes'];   // the words the server's switches take (instagram/config.py)

export const linksOn = (env = process.env) => ON.includes(String(env.INSTAGRAM_GIFT_ADDRESS_LINK || '').trim().toLowerCase());
export const isAddressCall = (method, pathname) => method === 'POST' && ADDRESS_CALLS.includes(pathname);
export const isAddressPage = (method, pathname) => (method === 'GET' || method === 'HEAD') && pathname === ADDRESS_PAGE;

/** The request's body as an object, or null when it is too long or not one. Reading stops at the limit, so a visitor
 *  cannot make the server hold a large body, whatever length the request claims. */
export async function smallBody(request) {
    if (!request.body) return null;
    const decoder = new TextDecoder();
    let size = 0;
    let text = '';
    for await (const chunk of request.body) {
        size += chunk.byteLength;
        if (size > MAX_BYTES) return null;
        text += decoder.decode(chunk, { stream: true });
    }
    try {
        const body = JSON.parse(text + decoder.decode());
        return body && typeof body === 'object' && !Array.isArray(body) ? body : null;
    } catch { return null; }
}

/** What the API is told: only the two things the page sends, and the visitor's network address as the gate sees
 *  it (clientIp.mjs), never one from the visitor's body. */
export const apiBody = (body, network) => ({ secret: body.secret, address: body.address, network: String(network).slice(0, 60) });

/** The private link itself. */
export const addressLink = (origin, basePath, secret) => `${origin}${basePath ?? ''}${ADDRESS_PAGE}#${secret}`;
