/**
 * Utilidades de entropía. Python/JS usan log2; aquí mantenemos el cálculo en
 * bits para que el resto del pipeline razone en una sola unidad.
 */

const POOLS = Object.freeze({
  lower: 26,
  upper: 26,
  digit: 10,
  symbol: 32,
  space: 1,
  other: 100, // letras/emoji no ASCII: aproximación conservadora, no un charset real
});

/** @returns {'lower'|'upper'|'digit'|'symbol'|'space'|'other'} */
export function classifyChar(char) {
  if (/[a-z]/.test(char)) return 'lower';
  if (/[A-Z]/.test(char)) return 'upper';
  if (/[0-9]/.test(char)) return 'digit';
  if (char === ' ') return 'space';
  if (char.length === 1 && char.charCodeAt(0) >= 33 && char.charCodeAt(0) <= 126) {
    return 'symbol';
  }
  return 'other';
}

/**
 * Tamaño del alfabeto inferido a partir de las clases presentes.
 * Es una cota superior: un atacante no sabe qué clase ocupa cada posición,
 * por eso se usa el pool completo para el coste de fuerza bruta.
 */
export function alphabetSize(text) {
  const chars = [...text];
  if (chars.length === 0) return 0;
  const present = new Set(chars.map(classifyChar));
  let size = 0;
  for (const kind of present) size += POOLS[kind];
  return size;
}

export function bruteForceGuesses(text) {
  const chars = [...text];
  if (chars.length === 0) return 1;
  return Math.pow(alphabetSize(text), chars.length);
}

export function log2(value) {
  return Math.log(value) / Math.LN2;
}

/** Entropía bruta de charset: L · log2(N). */
export function rawEntropyBits(text) {
  const chars = [...text];
  if (chars.length === 0) return 0;
  return chars.length * log2(alphabetSize(text));
}

export const CHARSET_POOLS = POOLS;
