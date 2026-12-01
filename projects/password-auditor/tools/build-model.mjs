#!/usr/bin/env node
/**
 * Genera artefactos locales de la Fase 3 a partir de una lista pública de
 * contraseñas filtradas:
 *
 *   src/data/passwords.generated.js   top N para el diccionario de ranks
 *   src/data/ngram.generated.js       modelo de lenguaje de caracteres (3-gramas)
 *
 * Uso:
 *   npm run build:data
 *   npm run build:data -- --input /ruta/Pwdb_top-100000.txt
 *
 * En tiempo de ejecución no se descarga nada: estos archivos se versionan y se
 * importan como módulos ES. La contraseña del usuario nunca abandona el cliente.
 *
 * Dataset por defecto: SecLists / Pwdb_top-100000.txt, derivado de
 * Probable-Wordlists (CC-BY-SA 4.0). Ver src/data/ATTRIBUTION.md.
 */

import { createHash } from 'node:crypto';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCE_URL =
  'https://raw.githubusercontent.com/danielmiessler/SecLists/master/Passwords/Common-Credentials/Pwdb_top-100000.txt';

const DEFAULTS = {
  trainLimit: 100_000,
  dictionaryLimit: 20_000,
  trigramLimit: 12_000,
  alpha: 0.5,
};

function parseArgs(argv) {
  const options = { ...DEFAULTS, input: null };
  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index];
    if (arg === '--input') options.input = argv[++index];
    else if (arg === '--train-limit') options.trainLimit = Number(argv[++index]);
    else if (arg === '--dictionary-limit') options.dictionaryLimit = Number(argv[++index]);
    else if (arg === '--trigram-limit') options.trigramLimit = Number(argv[++index]);
  }
  return options;
}

const options = parseArgs(process.argv.slice(2));
const sourceText = options.input
  ? await readFile(resolve(options.input), 'utf8')
  : await (await fetch(SOURCE_URL)).text();
const sourceSha256 = createHash('sha256').update(sourceText).digest('hex');

const lines = sourceText
  .split(/\r?\n/)
  .filter((line) => line.length > 0)
  .slice(0, options.trainLimit);

if (lines.length < 1_000) {
  throw new Error(`Dataset demasiado pequeño: ${lines.length} líneas`);
}

const START = '\u0001';
const END = '\u0002';
const KEY_SEPARATOR = '\u0000';

// Split temporal: el top de la lista entrena y el tramo final evalúa. Es una
// separación por frecuencia, no aleatoria; se documenta como sanity check y no
// como benchmark independiente.
const validationStart = Math.max(1_000, Math.floor(lines.length * 0.9));
const trainLines = lines.slice(0, validationStart);
const validationLines = lines.slice(validationStart);

const unigram = new Map();
const bigram = new Map();
const trigram = new Map();
const bigramContext = new Map();
const trigramContext = new Map();
const vocabulary = new Set();

for (const line of trainLines) {
  const chars = [START, ...Array.from(line), END];
  for (const char of chars) vocabulary.add(char);
  for (let index = 0; index < chars.length; index += 1) {
    const char = chars[index];
    unigram.set(char, (unigram.get(char) ?? 0) + 1);
    if (index >= 1) {
      const a = chars[index - 1];
      const key = a + KEY_SEPARATOR + char;
      bigram.set(key, (bigram.get(key) ?? 0) + 1);
      bigramContext.set(a, (bigramContext.get(a) ?? 0) + 1);
    }
    if (index >= 2) {
      const a = chars[index - 2];
      const b = chars[index - 1];
      const key = a + KEY_SEPARATOR + b + KEY_SEPARATOR + char;
      trigram.set(key, (trigram.get(key) ?? 0) + 1);
      const context = a + KEY_SEPARATOR + b;
      trigramContext.set(context, (trigramContext.get(context) ?? 0) + 1);
    }
  }
}

const vocabularySize = vocabulary.size;
const tokenCount = [...unigram.values()].reduce((total, count) => total + count, 0);
const alpha = options.alpha;
const log2 = (value) => Math.log2(value);
const unigramProbability = (char) =>
  ((unigram.get(char) ?? 0) + alpha) / (tokenCount + alpha * vocabularySize);
const bigramProbability = (a, b) =>
  ((bigram.get(a + KEY_SEPARATOR + b) ?? 0) + alpha) /
  ((bigramContext.get(a) ?? 0) + alpha * vocabularySize);
const trigramProbability = (a, b, c) =>
  ((trigram.get(a + KEY_SEPARATOR + b + KEY_SEPARATOR + c) ?? 0) + alpha) /
  ((trigramContext.get(a + KEY_SEPARATOR + b) ?? 0) + alpha * vocabularySize);

const exportedUnigram = {};
for (const char of vocabulary) {
  exportedUnigram[char] = Number(log2(unigramProbability(char)).toFixed(4));
}

const exportedBigrams = [...bigram.keys()]
  .map((key) => {
    const [a, b] = key.split(KEY_SEPARATOR);
    return [a, b, Number(log2(bigramProbability(a, b)).toFixed(4))];
  })
  .sort((left, right) => right[2] - left[2]);

const exportedTrigrams = [...trigram.entries()]
  .sort((left, right) => right[1] - left[1])
  .slice(0, options.trigramLimit)
  .map(([key]) => {
    const [a, b, c] = key.split(KEY_SEPARATOR);
    return [a, b, c, Number(log2(trigramProbability(a, b, c)).toFixed(4))];
  });

const dictionary = [...new Set(lines.slice(0, options.dictionaryLimit))];

const model = {
  version: 1,
  kind: 'character-trigram-language-model',
  source: {
    url: SOURCE_URL,
    sha256: sourceSha256,
    license: 'CC-BY-SA-4.0',
    trainedOn: trainLines.length,
    validationLines: validationLines.length,
  },
  vocabularySize,
  unknownLog2: Number(log2(alpha / (tokenCount + alpha * vocabularySize)).toFixed(4)),
  unigram: exportedUnigram,
  bigrams: exportedBigrams,
  trigrams: exportedTrigrams,
};

// Evaluación del artefacto serializado (no de las tablas completas): usa el
// mismo backoff que el runtime y sirve para detectar si el modelo separa
// secuencias humanas de cadenas aleatorias.
const exportUnigram = new Map(Object.entries(model.unigram));
const exportBigram = new Map(
  model.bigrams.map(([a, b, probability]) => [a + KEY_SEPARATOR + b, probability]),
);
const exportTrigram = new Map(
  model.trigrams.map(([a, b, c, probability]) => [
    a + KEY_SEPARATOR + b + KEY_SEPARATOR + c,
    probability,
  ]),
);

function serializedModelBitsPerChar(text) {
  const chars = [START, ...Array.from(text), END];
  let total = 0;
  for (let index = 0; index < chars.length; index += 1) {
    const char = chars[index];
    let probability;
    if (index >= 2) {
      probability = exportTrigram.get(
        chars[index - 2] +
          KEY_SEPARATOR +
          chars[index - 1] +
          KEY_SEPARATOR +
          char,
      );
    }
    if (probability === undefined && index >= 1) {
      probability = exportBigram.get(
        chars[index - 1] + KEY_SEPARATOR + char,
      );
    }
    if (probability === undefined) {
      probability = exportUnigram.get(char) ?? model.unknownLog2;
    }
    total += probability;
  }
  return text.length === 0 ? 0 : -total / [...text].length;
}

const evalSample = validationLines.slice(0, 2_000);
const humanBits = evalSample.map(serializedModelBitsPerChar);
const randomAlphabet =
  'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%^&*';
let randomState = 0x12345678;
const nextRandom = () => {
  randomState = (1664525 * randomState + 1013904223) >>> 0;
  return randomState / 0x100000000;
};
const randomBits = evalSample.map((line) => {
  const length = Math.max(4, [...line].length);
  let generated = '';
  for (let index = 0; index < length; index += 1) {
    generated += randomAlphabet[Math.floor(nextRandom() * randomAlphabet.length)];
  }
  return serializedModelBitsPerChar(generated);
});
const mean = (values) =>
  values.reduce((total, value) => total + value, 0) / values.length;

model.eval = {
  kind: 'sanity-check-frequency-split',
  sampleSize: evalSample.length,
  humanBitsPerChar: Number(mean(humanBits).toFixed(2)),
  randomBitsPerChar: Number(mean(randomBits).toFixed(2)),
  separationBitsPerChar: Number(
    (mean(randomBits) - mean(humanBits)).toFixed(2),
  ),
};

const banner = `// @generated por tools/build-model.mjs — no editar a mano.
// Datos derivados de SecLists/Pwdb_top-100000.txt (Probable-Wordlists, CC-BY-SA 4.0).
// El código del proyecto es MIT; este artefacto de datos conserva su licencia.
`;

const dataDir = resolve(ROOT, 'src/data');
await mkdir(dataDir, { recursive: true });

await writeFile(
  resolve(dataDir, 'passwords.generated.js'),
  `${banner}
export const GENERATED_PASSWORDS = ${JSON.stringify(dictionary)};

export const PASSWORD_DATA_META = ${JSON.stringify(
    {
      source: SOURCE_URL,
      sha256: sourceSha256,
      license: 'CC-BY-SA-4.0',
      entries: dictionary.length,
    },
    null,
    2,
  )};
`,
);

await writeFile(
  resolve(dataDir, 'ngram.generated.js'),
  `${banner}
export const NGRAM_MODEL = ${JSON.stringify(model)};
`,
);

console.log(
  JSON.stringify(
    {
      dictionary: dictionary.length,
      trainedOn: trainLines.length,
      validationLines: validationLines.length,
      vocab: vocabularySize,
      bigrams: exportedBigrams.length,
      trigrams: exportedTrigrams.length,
      bytes: {
        passwords: Buffer.byteLength(JSON.stringify(dictionary)),
        model: Buffer.byteLength(JSON.stringify(model)),
      },
    },
    null,
    2,
  ),
);
