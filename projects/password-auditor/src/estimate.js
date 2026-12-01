import { alphabetSize, log2 } from './entropy.js';
import {
  leetVariationCost,
  leetVariants,
  lookupDictionary,
  toLookupKey,
} from './dictionary.js';
import { ngramBits } from './ml/ngram.js';
import { generateMatches } from './patterns.js';

const MAX_ANALYSIS_LENGTH = 256;

function round(value, decimals = 2) {
  const factor = 10 ** decimals;
  return Math.round(value * factor) / factor;
}

function fullDictionaryMatch(password) {
  const key = toLookupKey(password);
  let best = null;
  for (const variant of leetVariants(key)) {
    const entry = lookupDictionary(variant.text);
    if (!entry) continue;
    const guesses =
      entry.rank * leetVariationCost(variant.substitutions);
    if (!best || guesses < best.guesses) {
      best = { entry, guesses, substitutions: variant.substitutions };
    }
  }
  return best;
}

function describeMatch(match) {
  const meta = match.meta ?? {};
  switch (match.pattern) {
    case 'dictionary':
      if (meta.entryType === 'password') {
        return meta.leetSubstitutions > 0
          ? `Contraseña común (puesto ${meta.rank}); se detectó tras normalizar sustituciones leetspeak`
          : `Contraseña común (puesto ${meta.rank})`;
      }
      return meta.leetSubstitutions > 0
        ? `Palabra común (puesto ${meta.rank}); se detectó tras normalizar sustituciones leetspeak`
        : `Palabra común (puesto ${meta.rank})`;
    case 'sequence':
      return meta.direction === 'asc'
        ? `Secuencia ascendente de ${meta.length} caracteres`
        : `Secuencia descendente de ${meta.length} caracteres`;
    case 'repeat':
      return `Repetición de un bloque de ${meta.unitLength} carácter(es) × ${meta.count}`;
    case 'keyboard':
      return `Patrón de teclado de ${meta.length} caracteres`;
    case 'date':
      return meta.kind === 'year'
        ? 'Año predecible'
        : 'Fecha predecible';
    case 'model':
      return `Modelo local: secuencia poco aleatoria de ${meta.length} caracteres`;
    default:
      return 'Patrón detectado';
  }
}

function signalForMatch(match) {
  if (match.pattern === 'dictionary') {
    return match.meta?.entryType === 'password'
      ? 'common-password'
      : 'dictionary-word';
  }
  if (match.pattern === 'model') return 'ml-likelihood';
  return match.pattern;
}

/**
 * El modelo de 3-gramas compite como un token más en el DP, pero solo para
 * tramos donde mejora la cota de fuerza bruta. Así puede cubrir combinaciones
 * humanas que no están en el diccionario sin penalizar cadenas aleatorias.
 */
function modelMatches(chars, bruteCost) {
  const matches = [];
  const n = chars.length;

  for (let start = 0; start < n; start += 1) {
    const maxLength = Math.min(16, n - start);
    for (let length = 4; length <= maxLength; length += 1) {
      const span = chars.slice(start, start + length).join('');
      const bits = ngramBits(span);
      if (bits >= length * bruteCost - 1) continue;
      matches.push({
        start,
        end: start + length,
        pattern: 'model',
        guesses: Math.pow(2, bits),
        meta: { length, bits: round(bits) },
      });
    }
  }
  return matches;
}

/**
 * Estimador local basado en segmentación de coste mínimo (estilo zxcvbn
 * simplificado): cada token tiene un coste en intentos y el DP elige la
 * combinación más barata. La entropía efectiva es log2(producto de costes).
 */
export function estimatePassword(password) {
  const allChars = [...password];
  const truncated = allChars.length > MAX_ANALYSIS_LENGTH;
  const chars = truncated ? allChars.slice(0, MAX_ANALYSIS_LENGTH) : allChars;
  const analyzedText = chars.join('');
  const n = chars.length;

  if (n === 0) {
    return {
      bits: 0,
      rawBits: 0,
      guesses: 1,
      factors: [
        {
          id: 'base',
          kind: 'base',
          signal: null,
          detail: 'Sin caracteres',
          bits: 0,
          bitsDelta: 0,
        },
      ],
      dictionaryMatch: null,
      truncated: false,
    };
  }

  const pool = Math.max(2, alphabetSize(analyzedText));
  const rawBits = n * log2(pool);
  const bruteCost = log2(pool);
  const matchesByEnd = Array.from({ length: n + 1 }, () => []);

  for (const match of generateMatches(analyzedText)) {
    matchesByEnd[match.end].push(match);
  }
  for (const match of modelMatches(chars, bruteCost)) {
    matchesByEnd[match.end].push(match);
  }

  const best = Array(n + 1).fill(Number.POSITIVE_INFINITY);
  const back = Array(n + 1).fill(null);
  best[0] = 0;

  const relax = (end, match, cost) => {
    if (!Number.isFinite(best[match.start])) return;
    const candidate = best[match.start] + cost;
    const current = best[end];
    const better = candidate < current - 1e-9;
    const tieWithPattern =
      Math.abs(candidate - current) <= 1e-9 &&
      match.pattern !== 'brute' &&
      back[end]?.match.pattern === 'brute';
    if (better || tieWithPattern) {
      best[end] = candidate;
      back[end] = { start: match.start, match, cost };
    }
  };

  for (let end = 1; end <= n; end += 1) {
    // Fallback de fuerza bruta por carácter; el pool global es una cota
    // superior porque el atacante no conoce la composición por posición.
    relax(
      end,
      { start: end - 1, end, pattern: 'brute', guesses: pool },
      bruteCost,
    );
    for (const match of matchesByEnd[end]) {
      relax(end, match, Math.max(0, log2(match.guesses)));
    }
  }

  const tokens = [];
  let cursor = n;
  while (cursor > 0) {
    const entry = back[cursor];
    if (!entry) break;
    tokens.unshift({ start: entry.start, end: cursor, match: entry.match });
    cursor = entry.start;
  }

  if (truncated) {
    tokens.push({
      start: n,
      end: allChars.length,
      match: {
        start: n,
        end: allChars.length,
        pattern: 'limit',
        guesses: 1,
      },
    });
  }

  const factors = [
    {
      id: 'base',
      kind: 'base',
      signal: null,
      detail: `Entropía bruta (${n} caracteres, alfabeto de ${pool})`,
      bits: round(rawBits),
      bitsDelta: 0,
    },
  ];

  let bruteRun = null;
  const flushBrute = () => {
    if (!bruteRun) return;
    factors.push({
      id: `brute-${bruteRun.start}-${bruteRun.end}`,
      kind: 'brute',
      signal: 'brute',
      detail: `${bruteRun.end - bruteRun.start} carácter(es) sin patrón detectado`,
      bits: 0,
      bitsDelta: 0,
    });
    bruteRun = null;
  };

  for (const token of tokens) {
    if (token.match.pattern === 'brute') {
      if (bruteRun && bruteRun.end === token.start) {
        bruteRun.end = token.end;
      } else {
        flushBrute();
        bruteRun = { start: token.start, end: token.end };
      }
      continue;
    }
    if (token.match.pattern === 'limit') continue;
    flushBrute();
    const length = token.end - token.start;
    const bruteBits = length * bruteCost;
    const tokenBits = Math.max(0, log2(token.match.guesses));
    factors.push({
      id: `${token.match.pattern}-${token.start}-${token.end}`,
      kind: 'pattern',
      signal: signalForMatch(token.match),
      detail: describeMatch(token.match),
      bits: round(tokenBits),
      bitsDelta: round(tokenBits - bruteBits),
    });
  }
  flushBrute();

  if (truncated) {
    factors.push({
      id: 'limit',
      kind: 'limit',
      signal: 'truncated',
      detail: `Análisis limitado a ${MAX_ANALYSIS_LENGTH} caracteres por rendimiento`,
      bits: 0,
      bitsDelta: 0,
    });
  }

  let bits = Math.max(0, best[n]);
  const fullMatch = fullDictionaryMatch(analyzedText);
  if (fullMatch) {
    const cap = fullMatch.entry.type === 'password' ? 10 : 40;
    if (bits > cap) {
      factors.push({
        id: 'cap',
        kind: 'cap',
        signal:
          fullMatch.entry.type === 'password'
            ? 'common-password-cap'
            : 'dictionary-cap',
        detail:
          fullMatch.entry.type === 'password'
            ? 'Tope de 10 bits: la cadena completa es una contraseña común'
            : 'Tope de 40 bits: la cadena completa es una sola palabra de diccionario',
        bits: cap,
        bitsDelta: round(cap - bits),
      });
      bits = cap;
    }
  }

  return {
    bits: round(bits),
    rawBits: round(rawBits),
    guesses: Math.pow(2, bits),
    factors,
    dictionaryMatch: fullMatch
      ? { type: fullMatch.entry.type, rank: fullMatch.entry.rank }
      : null,
    truncated,
  };
}

export { MAX_ANALYSIS_LENGTH };
