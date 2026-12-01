import { NGRAM_MODEL } from '../data/ngram.generated.js';

/**
 * Modelo de lenguaje de caracteres (3-gramas) entrenado offline sobre
 * contraseñas filtradas públicas. No es una red neuronal: es un modelo
 * estadístico interpretable que estima P(secuencia) y sirve como señal
 * complementaria al diccionario y a las reglas estructurales.
 *
 * La inferencia es una simple consulta de tablas en memoria. No hay red,
 * workers, WebAssembly ni dependencias externas.
 */

const START = '\u0001';
const END = '\u0002';
const KEY_SEPARATOR = '\u0000';

const unigram = new Map(Object.entries(NGRAM_MODEL.unigram));
const bigrams = new Map(
  NGRAM_MODEL.bigrams.map(([a, b, log2Probability]) => [
    a + KEY_SEPARATOR + b,
    log2Probability,
  ]),
);
const trigrams = new Map(
  NGRAM_MODEL.trigrams.map(([a, b, c, log2Probability]) => [
    a + KEY_SEPARATOR + b + KEY_SEPARATOR + c,
    log2Probability,
  ]),
);

function sanitize(char) {
  // Los marcadores son internos; si el usuario los escribe se tratan como
  // carácter desconocido para no romper la secuencia.
  return char === START || char === END ? '\uFFFD' : char;
}

function log2ProbabilityAt(sequence, index) {
  const char = sequence[index];
  if (index >= 2) {
    const trigram = trigrams.get(
      sequence[index - 2] +
        KEY_SEPARATOR +
        sequence[index - 1] +
        KEY_SEPARATOR +
        char,
    );
    if (trigram !== undefined) return trigram;
  }
  if (index >= 1) {
    const bigram = bigrams.get(
      sequence[index - 1] + KEY_SEPARATOR + char,
    );
    if (bigram !== undefined) return bigram;
  }
  return unigram.get(char) ?? NGRAM_MODEL.unknownLog2;
}

/**
 * Log2 de la probabilidad de la secuencia completa, incluyendo marcadores de
 * inicio y fin. Es negativo (o 0); cuanto más negativo, menos “humana” es la
 * cadena para el modelo.
 */
export function ngramLog2Probability(text) {
  const chars = Array.from(text).map(sanitize);
  const sequence = [START, ...chars, END];
  let total = 0;
  for (let index = 0; index < sequence.length; index += 1) {
    total += log2ProbabilityAt(sequence, index);
  }
  return total;
}

/** Bits estimados por el modelo para la cadena: -log2 P(secuencia). */
export function ngramBits(text) {
  return Math.max(0, -ngramLog2Probability(text));
}

export function ngramBitsPerChar(text) {
  const length = [...text].length;
  return length === 0 ? 0 : ngramBits(text) / length;
}

export const NGRAM_META = Object.freeze({
  ...NGRAM_MODEL.source,
  version: NGRAM_MODEL.version,
  kind: NGRAM_MODEL.kind,
  vocabularySize: NGRAM_MODEL.vocabularySize,
  trigrams: NGRAM_MODEL.trigrams.length,
  bigrams: NGRAM_MODEL.bigrams.length,
  eval: NGRAM_MODEL.eval,
});
