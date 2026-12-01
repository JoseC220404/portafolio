import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const walk = (directory) =>
  readdirSync(join(root, directory), { recursive: true })
    .map((entry) => join(directory, String(entry)))
    .filter((entry) => /\.(?:js|mjs|html|css|json|map)$/.test(entry));

const engineFiles = walk('src');
const frontendFiles = walk('frontend');
const projectFiles = walk('.');

const read = (file) => readFileSync(join(root, file), 'utf8');

test('el motor solo importa módulos relativos: nada remoto ni paquetes', () => {
  for (const file of engineFiles.filter((entry) => entry.endsWith('.js'))) {
    const source = read(file);
    const specifiers = [
      ...source.matchAll(/\bfrom\s+['"]([^'"]+)['"]/g),
      ...source.matchAll(/\bimport\s*\(\s*['"]([^'"]+)['"]\s*\)/g),
      ...source.matchAll(/\bimport\s+['"]([^'"]+)['"]/g),
    ].map((match) => match[1]);

    for (const specifier of specifiers) {
      assert.ok(
        specifier.startsWith('./') || specifier.startsWith('../'),
        `${file} importa "${specifier}"`,
      );
    }
  }
});

test('no se ejecuta JavaScript remoto ni se descargan datos en runtime', () => {
  const runtime = [...engineFiles, ...frontendFiles]
    .filter((entry) => entry.endsWith('.js'))
    .filter((entry) => !entry.includes('/data/'));
  const forbidden = [
    /https?:\/\//,
    /\bimport\s*\(\s*['"]\/\//,
    /\bnew\s+Worker\s*\(/,
    /\bnavigator\.serviceWorker\b/,
    /\bSharedWorker\b/,
    /\bBroadcastChannel\b/,
    /\bpostMessage\b/,
    /\bwindow\.open\b/,
  ];

  for (const file of runtime) {
    const source = read(file);
    for (const pattern of forbidden) {
      assert.ok(!pattern.test(source), `${file} coincide con ${pattern}`);
    }
  }

  // Los artefactos de datos sí contienen URLs de procedencia (licencias), pero
  // no deben traer código activo.
  for (const file of ['src/data/passwords.generated.js', 'src/data/ngram.generated.js']) {
    const source = read(file);
    for (const needle of ['fetch(', 'XMLHttpRequest', 'import(', 'eval(', 'new Function', '<script']) {
      assert.ok(!source.includes(needle), `${file} contiene "${needle}"`);
    }
  }
});

test('la UI no usa APIs de red, persistencia, portapapeles ni historial', () => {
  const app = read('frontend/app.js');
  const forbidden = [
    'fetch(',
    'XMLHttpRequest',
    'WebSocket',
    'EventSource',
    'sendBeacon',
    'localStorage',
    'sessionStorage',
    'indexedDB',
    'document.cookie',
    'navigator.clipboard',
    'execCommand',
    'history.pushState',
    'history.replaceState',
    'location.assign',
    'location.replace',
    'document.write',
    'console.',
    'innerHTML',
    'eval(',
    'new Function',
  ];

  for (const needle of forbidden) {
    assert.ok(!app.includes(needle), `frontend/app.js contiene "${needle}"`);
  }
});

test('no hay source maps ni artefactos de build servibles', () => {
  for (const file of projectFiles) {
    assert.ok(!file.endsWith('.map'), `existe ${file}`);
  }
  for (const file of [...engineFiles, ...frontendFiles]) {
    assert.ok(
      !/sourceMappingURL/.test(read(file)),
      `${file} referencia un source map`,
    );
  }
});

test('no hay dependencias de terceros en package.json', () => {
  const manifest = JSON.parse(read('package.json'));
  assert.equal(manifest.dependencies, undefined);
  assert.equal(manifest.devDependencies, undefined);
  assert.equal(manifest.peerDependencies, undefined);
  assert.equal(manifest.scripts.serve, 'node tools/serve.mjs');
});

test('el HTML no incorpora contenido activo ni manejadores en línea', () => {
  const html = read('frontend/index.html');
  assert.ok(!/<(?:iframe|object|embed|base|form)\b/i.test(html));
  assert.ok(!/\son[a-z]+\s*=/i.test(html), 'hay un manejador on*- en línea');
  assert.ok(!/target\s*=\s*["']_blank/i.test(html));
  assert.ok(!/javascript:/i.test(html));
  assert.ok(
    /<link\s+rel="icon"\s+href="data:,"\s*\/>/.test(html),
    'falta el favicon en línea que evita una petición extra',
  );
});

test('el CSS no importa hojas ni recursos remotos', () => {
  const css = read('frontend/style.css');
  assert.ok(!/@import\b/i.test(css));
  assert.ok(!/url\(\s*['"]?(?:https?:)?\/\//i.test(css));
  assert.ok(!/expression\s*\(/i.test(css));
});

test('el servidor local limita host, métodos, rutas y extensiones', () => {
  const source = read('tools/serve.mjs');
  assert.match(source, /host:\s*'127\.0\.0\.1'/);
  assert.match(source, /'GET'/, 'debe permitir solo GET');
  assert.match(source, /request\.method !== 'GET'/);
  assert.match(source, /part === '\.\.'/);
  assert.match(source, /Cache-Control': isHtml \? 'no-store'/);
  assert.match(source, /frame-ancestors 'none'/);
  assert.match(source, /X-Content-Type-Options/);
  assert.ok(!/readdir|readdirSync/.test(source), 'no debe listar directorios');
  assert.ok(
    !source.includes('serve-index'),
    'el servidor no debe incluir listado de directorios',
  );
});

test('la documentación de seguridad cubre el modelo de amenaza', () => {
  const doc = read('docs/05-seguridad.md');
  for (const topic of [
    'backend',
    'memoria',
    'extensiones',
    'autofill',
    'portapapeles',
    'bfcache',
    'CSP',
    'cabeceras',
  ]) {
    assert.match(doc, new RegExp(topic, 'i'), `falta "${topic}"`);
  }
});
