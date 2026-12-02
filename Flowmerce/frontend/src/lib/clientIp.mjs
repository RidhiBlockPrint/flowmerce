/**
 * The visitor's address, used only by the hosted sign-in lockout: middleware.js passes it to the Python API,
 * which pauses an address after repeated wrong passwords (modules/seo/auth.py).
 *
 * Each host passes the real address in its own header:
 *   - Render: the first entry of X-Forwarded-For (the default here).
 *   - DigitalOcean App Platform: `do-connecting-ip`. Its X-Forwarded-For can hold DigitalOcean's own ingress
 *     address instead, which would lump every visitor together, so one person's 5 wrong passwords would lock
 *     everyone out. Set CLIENT_IP_HEADER=do-connecting-ip there.
 *
 * The named header is read only when CLIENT_IP_HEADER asks for it, so on a host that does not set it a visitor
 * cannot send their own copy to dodge the lockout.
 */
export function clientAddress(headers, env = process.env) {
  const name = String(env.CLIENT_IP_HEADER || '').trim().toLowerCase();
  if (name) {
    const value = (headers.get(name) || '').split(',')[0].trim();
    if (value) return value;
  }
  return (headers.get('x-forwarded-for') || '').split(',')[0].trim() || 'unknown';
}
