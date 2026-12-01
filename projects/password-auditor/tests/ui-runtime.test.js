import assert from 'node:assert/strict';
import test from 'node:test';

/**
 * Arnés DOM mínimo: ejecuta `frontend/app.js` tal cual en Node, sin
 * dependencias, para comprobar el cableado de la UI y que el desglose no
 * filtra el texto de la contraseña. No sustituye a probar en un navegador.
 */
class FakeElement {
  constructor(tagName = 'div') {
    this.tagName = tagName.toUpperCase();
    this.children = [];
    this.attributes = new Map();
    this.dataset = {};
    this.className = '';
    this.hidden = false;
    this.value = '';
    this.type = 'password';
    this.listeners = new Map();
    this._text = '';
    const values = new Map();
    this.style = {
      values,
      setProperty(name, value) {
        values.set(name, String(value));
      },
      getPropertyValue(name) {
        return values.get(name) ?? '';
      },
    };
  }

  set textContent(value) {
    this._text = String(value);
    this.children = [];
  }

  get textContent() {
    return this._text + this.children.map((child) => child.textContent).join('');
  }

  append(...nodes) {
    this.children.push(...nodes);
  }

  replaceChildren(...nodes) {
    this.children = nodes;
  }

  setAttribute(name, value) {
    this.attributes.set(name, String(value));
  }

  getAttribute(name) {
    return this.attributes.get(name) ?? null;
  }

  addEventListener(type, handler) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(handler);
  }

  dispatch(type) {
    for (const handler of this.listeners.get(type) ?? []) handler({ type });
  }

  focus() {
    this.focused = true;
  }
}

const ids = [
  'password',
  'toggle-visibility',
  'clear',
  'status',
  'score-value',
  'score-label',
  'meter',
  'meter-fill',
  'empty-hint',
  'truncated',
  'stat-bits',
  'stat-raw',
  'stat-length',
  'stat-guesses',
  'crack-times',
  'factors',
  'recs-section',
  'recommendations',
  'error',
];

const elements = new Map(ids.map((id) => [id, new FakeElement(id === 'password' ? 'input' : 'div')]));
const rafQueue = [];

globalThis.document = {
  getElementById: (id) => elements.get(id) ?? null,
  createElement: (tag) => new FakeElement(tag),
};
globalThis.window = { addEventListener() {} };
globalThis.requestAnimationFrame = (callback) => {
  rafQueue.push(callback);
  return rafQueue.length;
};

await import('../frontend/app.js');

const el = (id) => elements.get(id);
const text = (id) => el(id).textContent;

async function type(value) {
  el('password').value = value;
  el('password').dispatch('input');
  while (rafQueue.length > 0) {
    for (const callback of rafQueue.splice(0)) callback(0);
    await new Promise((resolve) => setTimeout(resolve, 25));
  }
}

const { auditPassword } = await import('../src/index.js');

test('el estado inicial es neutro y no muestra cifras inventadas', () => {
  assert.equal(text('score-value'), '—');
  assert.equal(text('score-label'), 'Sin evaluar');
  assert.equal(el('meter').getAttribute('aria-valuenow'), '0');
  assert.equal(el('empty-hint').hidden, false);
  assert.equal(el('recs-section').hidden, true);
  assert.equal(el('factors').children.length, 0);
});

test('analiza una passphrase real y pinta el desglose completo', async () => {
  const password = 'correct horse battery staple';
  await type(password);

  const expected = auditPassword(password);
  assert.equal(text('score-value'), String(expected.score));
  assert.equal(text('score-label'), expected.label);
  assert.equal(el('meter').getAttribute('aria-valuenow'), String(expected.score));
  assert.equal(text('stat-length'), String(expected.length));
  assert.equal(text('stat-bits'), String(expected.entropyBits.toLocaleString('es-ES', { maximumFractionDigits: 2 })));
  assert.equal(el('factors').children.length, expected.factors.length);
  assert.equal(el('crack-times').children.length, 3);
  assert.equal(el('recommendations').children.length, expected.recommendations.length);
  assert.equal(el('recs-section').hidden, false);
  assert.equal(el('empty-hint').hidden, true);
  assert.equal(el('error').hidden, true);
  assert.equal(text('meter-fill'), '');
});

test('el desglose no filtra el texto ni fragmentos de la contraseña', async () => {
  const password = 'correct horse battery staple';
  await type(password);

  const rendered = [
    text('factors'),
    text('crack-times'),
    text('recommendations'),
    text('status'),
    el('meter').getAttribute('aria-valuetext'),
    el('meter-fill').style.getPropertyValue('--fill'),
  ].join(' ');

  assert.ok(!rendered.includes(password));
  for (const word of password.split(' ')) {
    assert.ok(!rendered.includes(word), `aparece "${word}" en el resultado`);
  }
});

test('muestra el aviso de truncado en entradas enormes', async () => {
  await type('a'.repeat(300));
  assert.equal(el('truncated').hidden, false);
  assert.match(text('truncated'), /256/);
});

test('volver a vaciar el campo restaura el estado neutro', async () => {
  await type('');
  assert.equal(text('score-value'), '—');
  assert.equal(el('meter').getAttribute('aria-valuenow'), '0');
  assert.equal(el('factors').children.length, 0);
  assert.equal(el('crack-times').children.length, 0);
  assert.equal(el('recs-section').hidden, true);
  assert.equal(el('empty-hint').hidden, false);
});

test('el botón de visibilidad alterna el tipo y su estado accesible', () => {
  el('toggle-visibility').dispatch('click');
  assert.equal(el('password').type, 'text');
  assert.equal(text('toggle-visibility'), 'Ocultar');
  assert.equal(el('toggle-visibility').getAttribute('aria-pressed'), 'true');

  el('toggle-visibility').dispatch('click');
  assert.equal(el('password').type, 'password');
  assert.equal(text('toggle-visibility'), 'Mostrar');
  assert.equal(el('toggle-visibility').getAttribute('aria-pressed'), 'false');
});

test('el botón de limpiar vacía el campo y devuelve el foco', () => {
  el('password').value = 'algo';
  el('clear').dispatch('click');
  assert.equal(el('password').value, '');
  assert.equal(el('password').focused, true);
});
