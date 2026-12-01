import { COMMON_WORDS, COMMON_PASSWORDS } from './data/dictionaries.js';
import { GENERATED_PASSWORDS } from './data/passwords.generated.js';

/**
 * Normalización para comparar sin alterar el análisis del texto original:
 * minúsculas y eliminación de diacríticos. Las posiciones siguen siendo las
 * del string original; solo se normaliza la clave de búsqueda.
 */
export function toLookupKey(text) {
  return text
    .toLowerCase()
    .normalize('NFD')
    .replace(/\p{M}/gu, '');
}

function buildRankMap(entries) {
  const map = new Map();
  for (const entry of entries) {
    const key = toLookupKey(entry);
    if (!map.has(key)) {
      map.set(key, { type: null, rank: map.size + 1, length: [...entry].length });
    }
  }
  return map;
}

// El artefacto generado va primero (rank real del dataset); el seed añade
// cobertura en español y variantes que no aparecen en el top descargado.
const passwordRanks = buildRankMap([
  ...GENERATED_PASSWORDS,
  ...COMMON_PASSWORDS,
]);
for (const entry of passwordRanks.values()) entry.type = 'password';

const wordRanks = buildRankMap(COMMON_WORDS);
for (const entry of wordRanks.values()) entry.type = 'word';

export function dictionarySize() {
  return {
    passwords: passwordRanks.size,
    words: wordRanks.size,
  };
}

export function lookupDictionary(key) {
  return passwordRanks.get(key) ?? wordRanks.get(key) ?? null;
}

let maxLength = 0;
for (const key of [...passwordRanks.keys(), ...wordRanks.keys()]) {
  maxLength = Math.max(maxLength, [...key].length);
}

/** Limita el coste de las búsquedas por subcadena en entradas muy largas. */
export const DICTIONARY_MAX_LENGTH = Math.min(maxLength, 24);

const LEET_OPTIONS = Object.freeze({
  '@': ['a'],
  4: ['a'],
  8: ['b'],
  3: ['e'],
  6: ['g'],
  9: ['g'],
  1: ['i', 'l'],
  0: ['o'],
  5: ['s'],
  $: ['s'],
  7: ['t'],
  2: ['z'],
  '!': ['i'],
});

/**
 * Variantes de una clave para detectar leetspeak. Incluye el carácter literal
 * (`password1` → `passwordi`, `passwordl`, `password1`) y limita la explosión
 * combinatoria: más de 32 variantes no aporta valor frente a la fuerza bruta.
 */
export function leetVariants(key) {
  const chars = [...key];
  if (!chars.some((char) => LEET_OPTIONS[char])) {
    return [{ text: key, substitutions: 0 }];
  }

  const results = [];
  const visit = (index, current, substitutions) => {
    if (results.length >= 32) return;
    if (index === chars.length) {
      results.push({ text: current, substitutions });
      return;
    }
    const char = chars[index];
    const mapped = LEET_OPTIONS[char] ?? [];
    // Primero el carácter literal: así los diccionarios contienen también la
    // forma original (`123456`, `password1`) y no solo su lectura leetspeak.
    const options = [char, ...mapped.filter((option) => option !== char)];
    for (const option of options) {
      visit(
        index + 1,
        current + option,
        substitutions + (option === char ? 0 : 1),
      );
      if (results.length >= 32) return;
    }
  };
  visit(0, '', 0);
  return results;
}

/**
 * Coste relativo de mayúsculas: un atacante prueba variantes de capitalización.
 * No es una probabilidad exacta, pero evita tratar `Password` como una palabra
 * distinta de `password`.
 */
export function caseVariations(text) {
  const letters = [...text].filter((char) => /\p{L}/u.test(char));
  if (letters.length === 0) return 1;
  const upper = letters.filter((char) => /\p{Lu}/u.test(char)).length;
  if (upper === 0) return 1;
  if (upper === letters.length && letters.length > 1) return 2;
  return Math.pow(2, Math.min(upper, 4));
}

export function leetVariationCost(substitutions) {
  return Math.pow(2, Math.min(substitutions, 5));
}
