// Cloudflare Pages middleware: a shared-password gate for the report site.
// Active only when the DASHBOARD_PASSWORD secret is set; delete the secret to make the site public
// or to rely on Cloudflare Access instead. Sessions are signed with a key derived from the password,
// so changing the password signs everyone out.
const COOKIE = 'snoking_session';
const DAYS = 30;
const enc = new TextEncoder();

async function key(password) {
  const raw = await crypto.subtle.digest('SHA-256', enc.encode('snoking-session:' + password));
  return crypto.subtle.importKey('raw', raw, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign', 'verify']);
}

const hex = buf => [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, '0')).join('');
const unhex = s => new Uint8Array((s.match(/../g) || []).map(h => parseInt(h, 16)));

async function sign(password, expires) {
  return `${expires}.${hex(await crypto.subtle.sign('HMAC', await key(password), enc.encode(String(expires))))}`;
}

async function valid(password, cookie) {
  const [expires, mac] = (cookie || '').split('.');
  if (!expires || !mac || Number(expires) < Date.now()) return false;
  return crypto.subtle.verify('HMAC', await key(password), unhex(mac), enc.encode(expires));
}

// Compare digests, not strings, so timing does not reveal how much of a guess was right.
async function same(a, b) {
  const [x, y] = await Promise.all([a, b].map(s => crypto.subtle.digest('SHA-256', enc.encode(s))));
  return crypto.subtle.timingSafeEqual ? crypto.subtle.timingSafeEqual(x, y) : hex(x) === hex(y);
}

function cookieValue(request) {
  const m = (request.headers.get('Cookie') || '').match(new RegExp(`(?:^|;\\s*)${COOKIE}=([^;]+)`));
  return m && m[1];
}

function loginPage(message, status = 200) {
  const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>Sno-King water-quality report</title>
<style>
:root{--paper:#fbfaf7;--ink:#1a1a1a;--soft:#5f5f5a;--rule:#d6d3cc;--flag:#a61b1b}
@media (prefers-color-scheme:dark){:root{--paper:#161615;--ink:#e8e6e1;--soft:#a19e96;--rule:#3a3936;--flag:#ff8f85}}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Helvetica Neue",Arial,sans-serif}
main{max-width:360px;margin:12vh auto;padding:0 24px}
h1{font:600 24px/1.2 "Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif;margin:0 0 6px;border-bottom:2px solid var(--ink);padding-bottom:12px}
p{color:var(--soft);font-size:14px}
label{display:block;font-size:12px;color:var(--soft);text-transform:uppercase;letter-spacing:.04em;margin:18px 0 4px}
input{font:inherit;width:100%;box-sizing:border-box;padding:7px 8px;border:1px solid var(--rule);background:var(--paper);color:var(--ink);border-radius:2px}
button{margin-top:14px;font:inherit;background:var(--ink);color:var(--paper);border:0;padding:7px 16px;border-radius:2px;cursor:pointer}
.error{color:var(--flag)}
</style></head><body><main>
<h1>Sno-King water-quality report</h1>
<p>This report is shared with the Sno-King Watershed Council. Enter the password you were given.</p>
${message ? `<p class="error">${message}</p>` : ''}
<form method="post" action="/login"><label for="p">Password</label><input id="p" name="password" type="password" autocomplete="current-password" autofocus required>
<button type="submit">View the report</button></form>
</main></body></html>`;
  return new Response(html, { status, headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex' } });
}

function redirect(location, cookie) {
  const headers = { Location: location, 'Cache-Control': 'no-store' };
  if (cookie) headers['Set-Cookie'] = cookie;
  return new Response(null, { status: 303, headers });
}

export async function onRequest({ request, env, next }) {
  const password = env.DASHBOARD_PASSWORD;
  const url = new URL(request.url);
  if (!password) {
    const response = await next();
    const out = new Response(response.body, response);
    out.headers.set('X-Robots-Tag', 'noindex');
    return out;
  }
  if (url.pathname === '/login') {
    if (request.method !== 'POST') return loginPage('');
    const form = await request.formData();
    if (!(await same(String(form.get('password') || ''), password))) return loginPage('That password is not right.', 401);
    const expires = Date.now() + DAYS * 864e5;
    return redirect('/', `${COOKIE}=${await sign(password, expires)}; Path=/; Max-Age=${DAYS * 86400}; HttpOnly; Secure; SameSite=Lax`);
  }
  if (url.pathname === '/logout') return redirect('/login', `${COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax`);
  if (!(await valid(password, cookieValue(request)))) return redirect('/login');
  const response = await next();
  const out = new Response(response.body, response);
  out.headers.set('X-Robots-Tag', 'noindex');
  out.headers.set('Cache-Control', 'private, no-store');
  return out;
}
