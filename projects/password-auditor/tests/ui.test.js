import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import test from 'node:test';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const read = (relative) => readFileSync(join(root, relative), 'utf8');

const html = read('frontend/index.html');
const css = read('frontend/style.css');
const app = read('frontend/app.js');
const frontend = { 'index.html': html, 'style.css': css, 'app.js': app };

test('la UI existe y reutiliza el motor en lugar de duplicarlo', () => {
  for (const file of Object.keys(frontend)) {
    assert.ok(frontend[file].length > 0, `${file} está vacío`);
  }
  const imports = [...app.matchAll(/import\s*\(\s*'([^']+)'\s*\)/g)].map(
    (match) => match[1],
  );
  assert.deepEqual(imports, ['../src/index.js']);
});

test('no hay red, persistencia ni telemetría en el código de la UI', () => {
  const forbidden = [
    ['fetch(', 'fetch'],
    ['XMLHttpRequest', 'XHR'],
    ['WebSocket', 'WebSocket'],
    ['EventSource', 'EventSource'],
    ['sendBeacon', 'sendBeacon'],
    ['localStorage', 'localStorage'],
    ['sessionStorage', 'sessionStorage'],
    ['indexedDB', 'IndexedDB'],
    ['document.cookie', 'cookies'],
    ['console.', 'logging'],
    ['innerHTML', 'innerHTML'],
    ['eval(', 'eval'],
    ['new Function', 'Function constructor'],
  ];
  for (const [needle, label] of forbidden) {
    assert.ok(!app.includes(needle), `app.js contiene ${label}`);
  }
});

test('la página no carga recursos externos', () => {
  const external = /(?:src|href)\s*=\s*["'](?:https?:)?\/\//gi;
  for (const [file, source] of Object.entries(frontend)) {
    const hits = [...source.matchAll(external)];
    assert.equal(hits.length, 0, `${file} referencia ${hits[0]?.[0]}`);
  }
});

test('la CSP es estricta y coherente con el código', () => {
  const match = html.match(
    /http-equiv="Content-Security-Policy"\s+content="([^"]+)"/i,
  );
  assert.ok(match, 'falta la meta CSP');
  const policy = match[1];
  const directives = new Map(
    policy
      .split(';')
      .map((part) => part.trim())
      .filter(Boolean)
      .map((part) => {
        const [name, ...values] = part.split(/\s+/);
        return [name.toLowerCase(), values];
      }),
  );

  assert.deepEqual(directives.get('default-src'), ["'none'"]);
  assert.deepEqual(directives.get('script-src'), ["'self'"]);
  assert.deepEqual(directives.get('style-src'), ["'self'"]);
  assert.deepEqual(directives.get('connect-src'), ["'none'"]);
  assert.ok(!policy.includes('unsafe-inline'), 'CSP permite unsafe-inline');
  assert.ok(!policy.includes('unsafe-eval'), 'CSP permite unsafe-eval');
  assert.ok(!/https?:/.test(policy), 'CSP permite orígenes remotos');

  // Sin estilos ni scripts en línea: la CSP podría ser más laxa de lo declarado.
  assert.ok(!/<style[\s>]/i.test(html), 'hay un <style> en línea');
  assert.ok(!/\sstyle="/i.test(html), 'hay atributos style en línea');
  assert.ok(!/<script(?![^>]*\bsrc=)/i.test(html), 'hay script en línea');
});

test('el campo cumple los atributos de privacidad acordados', () => {
  const input = html.match(/<input\b[\s\S]*?\/?>/);
  assert.ok(input, 'no hay campo de entrada');
  const tag = input[0];
  assert.match(tag, /type="password"/);
  assert.match(tag, /autocomplete="new-password"/);
  assert.match(tag, /spellcheck="false"/);
  assert.match(tag, /autocapitalize="none"/);
  assert.match(tag, /autocorrect="off"/);
  assert.match(tag, /id="password"/);
  assert.ok(!/<form\b/i.test(html), 'hay un <form> que podría enviar datos');
});

test('el medidor es accesible y respeta el movimiento reducido', () => {
  assert.match(html, /role="meter"/);
  assert.match(html, /aria-valuemin="0"/);
  assert.match(html, /aria-valuemax="100"/);
  assert.match(html, /aria-value(?:now|text)="[^"]+"/);
  assert.match(html, /aria-live="polite"/);
  assert.match(css, /prefers-reduced-motion/);
  assert.match(css, /:focus-visible/);
});

test('la UI no muestra el texto de la contraseña en el desglose', () => {
  const body = app.match(/function renderResult[\s\S]*?\n}\n/);
  assert.ok(body, 'no se encontró renderResult');
  assert.ok(
    !/input\.value|password/i.test(body[0]),
    'renderResult usa el texto de la entrada',
  );
});
