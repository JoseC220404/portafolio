import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';

import { createStaticServer } from '../tools/serve.mjs';

let server;
let origin;

before(async () => {
  server = createStaticServer();
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  origin = `http://127.0.0.1:${server.address().port}`;
});

after(async () => {
  await new Promise((resolve) => server.close(resolve));
});

const get = (path, init = {}) =>
  fetch(origin + path, { redirect: 'manual', ...init });

test('sirve la UI con cabeceras de seguridad reales', async () => {
  const response = await get('/frontend/index.html');
  assert.equal(response.status, 200);
  assert.match(response.headers.get('content-type'), /^text\/html/);
  assert.equal(response.headers.get('cache-control'), 'no-store');
  assert.equal(response.headers.get('x-content-type-options'), 'nosniff');
  assert.equal(response.headers.get('referrer-policy'), 'no-referrer');
  assert.equal(response.headers.get('x-frame-options'), 'DENY');
  assert.match(
    response.headers.get('permissions-policy'),
    /clipboard-read=\(\)/,
  );

  const csp = response.headers.get('content-security-policy');
  assert.match(csp, /frame-ancestors 'none'/);
  assert.match(csp, /connect-src 'none'/);
  assert.ok(!csp.includes('unsafe-inline'));
});

test('sirve módulos con MIME correcto y caché revalidable', async () => {
  const response = await get('/src/index.js');
  assert.equal(response.status, 200);
  assert.match(response.headers.get('content-type'), /^text\/javascript/);
  assert.equal(response.headers.get('cache-control'), 'no-cache');
  assert.match(await response.text(), /auditPassword/);
});

test('resuelve / y los directorios con índice sin listar contenido', async () => {
  const rootRedirect = await get('/');
  assert.equal(rootRedirect.status, 302);
  assert.equal(rootRedirect.headers.get('location'), '/frontend/');

  const index = await get('/frontend/');
  assert.equal(index.status, 200);
  assert.match(await index.text(), /Auditor de contraseñas/);

  const listing = await get('/src/');
  assert.equal(listing.status, 404);
});

test('no expone manifiestos, dotfiles ni rutas fuera de la raíz', async () => {
  for (const path of [
    '/package.json',
    '/.env',
    '/.git/config',
    '/frontend/../package.json',
    '/frontend/%2e%2e/package.json',
    '/%2e%2e/%2e%2e/etc/passwd',
    '/frontend/..%2f..%2fpackage.json',
  ]) {
    const response = await get(path);
    assert.equal(response.status, 404, `${path} devolvió ${response.status}`);
  }
});

test('rechaza métodos de escritura y responde HEAD sin cuerpo', async () => {
  const post = await get('/frontend/index.html', { method: 'POST' });
  assert.equal(post.status, 405);
  assert.equal(post.headers.get('allow'), 'GET, HEAD');

  const head = await get('/frontend/index.html', { method: 'HEAD' });
  assert.equal(head.status, 200);
  assert.ok(Number(head.headers.get('content-length')) > 0);
  assert.equal(await head.text(), '');
});
