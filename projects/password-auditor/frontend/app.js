let enginePromise = null;
let frame = 0;
let token = 0;

function loadEngine() {
  enginePromise ??= import('../src/index.js');
  return enginePromise;
}

const els = {
  input: document.getElementById('password'),
  toggle: document.getElementById('toggle-visibility'),
  clear: document.getElementById('clear'),
  status: document.getElementById('status'),
  scoreValue: document.getElementById('score-value'),
  scoreLabel: document.getElementById('score-label'),
  meter: document.getElementById('meter'),
  meterFill: document.getElementById('meter-fill'),
  emptyHint: document.getElementById('empty-hint'),
  truncated: document.getElementById('truncated'),
  statBits: document.getElementById('stat-bits'),
  statRaw: document.getElementById('stat-raw'),
  statLength: document.getElementById('stat-length'),
  statGuesses: document.getElementById('stat-guesses'),
  crackTimes: document.getElementById('crack-times'),
  factors: document.getElementById('factors'),
  recsSection: document.getElementById('recs-section'),
  recommendations: document.getElementById('recommendations'),
  error: document.getElementById('error'),
};

const numberFormat = new Intl.NumberFormat('es-ES', {
  maximumFractionDigits: 2,
});
const compactFormat = new Intl.NumberFormat('es-ES', {
  notation: 'compact',
  maximumFractionDigits: 1,
});
const scientificFormat = new Intl.NumberFormat('es-ES', {
  notation: 'scientific',
  maximumSignificantDigits: 3,
});

function formatBits(value) {
  return numberFormat.format(value);
}

function formatGuesses(value) {
  if (!Number.isFinite(value)) return '—';
  if (value < 1e6) return numberFormat.format(Math.round(value));
  if (value < 1e12) return compactFormat.format(value);
  return scientificFormat.format(value);
}

function levelForScore(score) {
  if (score < 20) return 0;
  if (score < 40) return 1;
  if (score < 60) return 2;
  if (score < 80) return 3;
  return 4;
}

function listItem(...children) {
  const li = document.createElement('li');
  li.append(...children);
  return li;
}

function span(className, text) {
  const node = document.createElement('span');
  node.className = className;
  node.textContent = text;
  return node;
}

function setError(message) {
  els.error.textContent = message;
  els.error.hidden = message === '';
}

function renderEmpty() {
  els.status.textContent = 'Sin evaluar';
  els.scoreValue.textContent = '—';
  els.scoreLabel.textContent = 'Sin evaluar';
  els.scoreLabel.dataset.level = '0';
  els.meter.dataset.level = '0';
  els.meter.setAttribute('aria-valuenow', '0');
  els.meter.setAttribute('aria-valuetext', 'Sin evaluar');
  els.meterFill.style.setProperty('--fill', '0');
  els.emptyHint.hidden = false;
  els.truncated.hidden = true;
  els.recsSection.hidden = true;
  els.statBits.textContent = '—';
  els.statRaw.textContent = '—';
  els.statLength.textContent = '—';
  els.statGuesses.textContent = '—';
  els.crackTimes.replaceChildren();
  els.factors.replaceChildren();
  els.recommendations.replaceChildren();
}

function renderResult(result, engine) {
  const level = levelForScore(result.score);

  els.status.textContent = `Fortaleza: ${result.label} (${result.score} de 100)`;
  els.scoreValue.textContent = String(result.score);
  els.scoreLabel.textContent = result.label;
  els.scoreLabel.dataset.level = String(level);
  els.meter.dataset.level = String(level);
  els.meter.setAttribute('aria-valuenow', String(result.score));
  els.meter.setAttribute(
    'aria-valuetext',
    `${result.score} de 100, ${result.label}`,
  );
  els.meterFill.style.setProperty('--fill', String(result.score));

  els.statBits.textContent = formatBits(result.entropyBits);
  els.statRaw.textContent = formatBits(result.rawEntropyBits);
  els.statLength.textContent = String(result.length);
  els.statGuesses.textContent = formatGuesses(result.guesses);

  els.emptyHint.hidden = true;

  if (result.truncated) {
    els.truncated.textContent = `Análisis limitado a ${engine.MAX_ANALYSIS_LENGTH} caracteres por rendimiento.`;
    els.truncated.hidden = false;
  } else {
    els.truncated.hidden = true;
  }

  els.crackTimes.replaceChildren(
    ...Object.values(result.crackTimes).map((scenario) =>
      listItem(
        span('crack__label', scenario.label),
        span('crack__value', scenario.human),
      ),
    ),
  );

  els.factors.replaceChildren(
    ...result.factors.map((factor) => {
      const meta = document.createElement('span');
      meta.className = 'factors__meta';
      if (factor.kind === 'brute') {
        meta.append(span('factors__bits', 'fuerza bruta'));
      } else {
        meta.append(span('factors__bits', `${formatBits(factor.bits)} bits`));
        if (factor.bitsDelta !== 0) {
          const sign = factor.bitsDelta > 0 ? '+' : '−';
          meta.append(
            span(
              'factors__delta',
              `${sign}${formatBits(Math.abs(factor.bitsDelta))} bits`,
            ),
          );
        } else if (factor.kind === 'base') {
          meta.append(span('factors__bits', 'referencia'));
        }
      }
      return listItem(span('factors__detail', factor.detail), meta);
    }),
  );

  els.recsSection.hidden = result.recommendations.length === 0;
  els.recommendations.replaceChildren(
    ...result.recommendations.map((text) => {
      const li = document.createElement('li');
      li.textContent = text;
      return li;
    }),
  );
}

async function runAudit() {
  frame = 0;
  const value = els.input.value;
  const current = ++token;

  setError('');

  if (value.length === 0) {
    renderEmpty();
    return;
  }

  let engine;
  try {
    engine = await loadEngine();
  } catch {
    if (current !== token) return;
    els.status.textContent = 'Error';
    setError(
      'No se pudo cargar el motor de análisis. Abre esta página desde un servidor HTTP local (por ejemplo, en la raíz del proyecto: python3 -m http.server 8080) en lugar de file://.',
    );
    return;
  }

  if (current !== token) return;

  let result;
  try {
    result = engine.auditPassword(value);
  } catch {
    els.status.textContent = 'Error';
    setError('No se pudo analizar la entrada.');
    return;
  }

  if (current !== token) return;

  renderResult(result, engine);
}

function scheduleAudit() {
  if (frame) return;
  frame = requestAnimationFrame(runAudit);
}

function clearAll() {
  token += 1;
  els.input.value = '';
  if (els.input.type === 'text') {
    els.input.type = 'password';
    els.toggle.textContent = 'Mostrar';
    els.toggle.setAttribute('aria-pressed', 'false');
  }
  renderEmpty();
  setError('');
  els.input.focus();
}

function toggleVisibility() {
  const hidden = els.input.type === 'password';
  els.input.type = hidden ? 'text' : 'password';
  els.toggle.textContent = hidden ? 'Ocultar' : 'Mostrar';
  els.toggle.setAttribute('aria-pressed', String(hidden));
  els.input.focus();
}

els.input.addEventListener('input', scheduleAudit);
els.toggle.addEventListener('click', toggleVisibility);
els.clear.addEventListener('click', clearAll);

// Al salir de la página se vacía el campo para no dejar el valor en la caché
// de navegación (bfcache).
window.addEventListener('pagehide', () => {
  els.input.value = '';
});

// Si el navegador restaura la página desde bfcache, el campo ya está vacío.
window.addEventListener('pageshow', (event) => {
  if (event.persisted) renderEmpty();
});

renderEmpty();
