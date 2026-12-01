import { alphabetSize, classifyChar } from './entropy.js';
import {
  DICTIONARY_MAX_LENGTH,
  caseVariations,
  leetVariationCost,
  leetVariants,
  lookupDictionary,
  toLookupKey,
} from './dictionary.js';

/**
 * Coincidencias candidatas. `end` es exclusivo y `guesses` es el coste estimado
 * de ese token aislado. Los detalles nunca contienen el texto de la contraseña:
 * la explicación debe ser útil sin volcar el secreto al DOM o a la consola.
 *
 * @typedef {{
 *   start: number, end: number, pattern: string, guesses: number,
 *   meta?: Record<string, unknown>
 * }} Match
 */

const KEYBOARD_SEQUENCES = Object.freeze([
  'qwertyuiop',
  'asdfghjkl',
  'zxcvbnm',
  '1234567890',
  'qwertzuiop',
  'azertyuiop',
  'qsdfghjklm',
  '1qaz',
  '2wsx',
  '3edc',
  '4rfv',
  '5tgb',
  '6yhn',
  '7ujm',
  '8ik,',
  '9ol.',
  '0p;/',
  'qazwsxedcrfvtgbyhnujmikolp',
]);

/** @param {Match[]} matches */
function dedupeMatches(matches) {
  const byKey = new Map();
  for (const match of matches) {
    const key = `${match.start}:${match.end}:${match.pattern}`;
    const previous = byKey.get(key);
    if (!previous || match.guesses < previous.guesses) byKey.set(key, match);
  }
  return [...byKey.values()];
}

function dictionaryMatches(chars) {
  const matches = [];
  const n = chars.length;

  for (let start = 0; start < n; start += 1) {
    let raw = '';
    for (let end = start + 1; end <= n; end += 1) {
      if (end - start > DICTIONARY_MAX_LENGTH) break;
      raw += chars[end - 1];
      const key = toLookupKey(raw);
      const variants = leetVariants(key);
      for (const variant of variants) {
        const entry = lookupDictionary(variant.text);
        if (!entry) continue;
        matches.push({
          start,
          end,
          pattern: 'dictionary',
          guesses:
            entry.rank *
            caseVariations(raw) *
            leetVariationCost(variant.substitutions),
          meta: {
            entryType: entry.type,
            rank: entry.rank,
            length: end - start,
            leetSubstitutions: variant.substitutions,
          },
        });
      }
    }
  }
  return dedupeMatches(matches);
}

function sequenceMatches(chars) {
  const matches = [];
  const n = chars.length;
  let start = 0;

  while (start < n - 2) {
    const kind = classifyChar(chars[start]);
    const first = chars[start].codePointAt(0);
    const second = chars[start + 1].codePointAt(0);
    const step = second - first;

    if (Math.abs(step) !== 1 || kind !== classifyChar(chars[start + 1])) {
      start += 1;
      continue;
    }

    let end = start + 2;
    while (end < n) {
      const previous = chars[end - 1].codePointAt(0);
      const current = chars[end].codePointAt(0);
      if (
        current - previous !== step ||
        classifyChar(chars[end]) !== classifyChar(chars[end - 1])
      ) {
        break;
      }
      end += 1;
    }

    if (end - start >= 3) {
      matches.push({
        start,
        end,
        pattern: 'sequence',
        guesses: 10 * (end - start),
        meta: { length: end - start, direction: step > 0 ? 'asc' : 'desc' },
      });
    }
    start = end;
  }
  return matches;
}

function repeatMatches(chars) {
  const matches = [];
  const n = chars.length;

  for (let start = 0; start < n - 1; start += 1) {
    const maxUnit = Math.min(8, Math.floor((n - start) / 2));
    for (let unitLength = 1; unitLength <= maxUnit; unitLength += 1) {
      const unit = chars.slice(start, start + unitLength).join('');
      let count = 1;
      while (
        start + (count + 1) * unitLength <= n &&
        chars
          .slice(start + count * unitLength, start + (count + 1) * unitLength)
          .join('') === unit
      ) {
        count += 1;
      }
      if (count < 2) continue;
      // El pool del patrón repetido, no el del string completo:
      // evita sobrevalorar `aaaaaaaa` como 26^8.
      const unitGuesses = Math.pow(Math.max(2, alphabetSize(unit)), unitLength);
      matches.push({
        start,
        end: start + unitLength * count,
        pattern: 'repeat',
        guesses: unitGuesses * count,
        meta: { unitLength, count },
      });
    }
  }
  return matches;
}

function keyboardMatches(password) {
  const chars = [...password];
  const n = chars.length;
  const matches = [];

  for (const sequence of KEYBOARD_SEQUENCES) {
    for (let start = 0; start < n; start += 1) {
      for (let length = 3; length <= Math.min(10, n - start); length += 1) {
        const fragment = chars
          .slice(start, start + length)
          .join('')
          .toLowerCase();
        if (!sequence.includes(fragment)) continue;
        matches.push({
          start,
          end: start + length,
          pattern: 'keyboard',
          guesses: 10 * length,
          meta: { length },
        });
      }
    }
  }
  return dedupeMatches(matches);
}

function parseDate(text) {
  if (/^(19|20)\d{2}$/.test(text)) {
    return { kind: 'year', guesses: 100 };
  }

  const separated = text.match(/^(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{2,4})$/);
  if (separated) {
    const day = Number(separated[1]);
    const month = Number(separated[2]);
    const year = Number(separated[3].padStart(4, '19'));
    if (isValidDate(day, month, year)) {
      return { kind: 'date', guesses: 36500 };
    }
  }

  const digits = text.replace(/[\/\-.]/g, '');
  if (/^\d{6}$/.test(digits)) {
    const day = Number(digits.slice(0, 2));
    const month = Number(digits.slice(2, 4));
    const year = Number(`19${digits.slice(4)}`);
    if (isValidDate(day, month, year)) {
      return { kind: 'date', guesses: 36500 };
    }
    const usDay = Number(digits.slice(2, 4));
    const usMonth = Number(digits.slice(0, 2));
    if (isValidDate(usDay, usMonth, year)) {
      return { kind: 'date', guesses: 36500 };
    }
  }

  if (/^\d{8}$/.test(digits)) {
    for (const [dayIndex, monthIndex, yearIndex] of [
      [0, 2, 4],
      [2, 0, 4],
    ]) {
      const day = Number(digits.slice(dayIndex, dayIndex + 2));
      const month = Number(digits.slice(monthIndex, monthIndex + 2));
      const year = Number(digits.slice(yearIndex));
      if (isValidDate(day, month, year)) {
        return { kind: 'date', guesses: 36500 };
      }
    }
  }

  return null;
}

function isValidDate(day, month, year) {
  if (month < 1 || month > 12 || day < 1 || day > 31) return false;
  if (year < 1900 || year > 2099) return false;
  const date = new Date(Date.UTC(year, month - 1, day));
  return (
    date.getUTCFullYear() === year &&
    date.getUTCMonth() === month - 1 &&
    date.getUTCDate() === day
  );
}

function dateMatches(password) {
  const chars = [...password];
  const n = chars.length;
  const matches = [];

  for (let start = 0; start < n; start += 1) {
    for (let length = 4; length <= Math.min(10, n - start); length += 1) {
      const text = chars.slice(start, start + length).join('');
      const info = parseDate(text);
      if (!info) continue;
      matches.push({
        start,
        end: start + length,
        pattern: 'date',
        guesses: info.guesses,
        meta: { kind: info.kind, length },
      });
    }
  }
  return dedupeMatches(matches);
}

/**
 * Genera todas las coincidencias candidatas. La selección final la hace el
 * programador dinámico de `estimate.js`.
 */
export function generateMatches(password) {
  const chars = [...password];
  const matches = [
    ...dictionaryMatches(chars),
    ...sequenceMatches(chars),
    ...repeatMatches(chars),
    ...keyboardMatches(password),
    ...dateMatches(password),
  ];
  return dedupeMatches(matches);
}

export { KEYBOARD_SEQUENCES, parseDate };
