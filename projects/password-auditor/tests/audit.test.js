import assert from 'node:assert/strict';
import test from 'node:test';

import {
  auditPassword,
  dictionarySize,
  estimatePassword,
  humanizeSeconds,
  labelForScore,
  scoreFromBits,
} from '../src/index.js';
import { ngramBitsPerChar, NGRAM_META } from '../src/ml/ngram.js';

const reconstructedBits = (result) =>
  result.rawEntropyBits +
  result.factors.reduce((total, factor) => total + factor.bitsDelta, 0);

test('rechaza entradas que no son strings', () => {
  assert.throws(() => auditPassword(null), TypeError);
  assert.throws(() => auditPassword(123456), TypeError);
});

test('una contraseña vacía puntúa 0 y no rompe el contrato', () => {
  const result = auditPassword('');
  assert.equal(result.score, 0);
  assert.equal(result.label, 'Muy débil');
  assert.equal(result.entropyBits, 0);
  assert.equal(result.length, 0);
  assert.ok(Array.isArray(result.factors));
  assert.ok(result.recommendations.length > 0);
});

test('el puntaje siempre queda en 0–100 y la etiqueta es coherente', () => {
  const samples = ['', 'a', 'password', 'P@ssw0rd1!', 'correct horse battery staple', 'X9!vQ2#mR7@t'];
  for (const sample of samples) {
    const result = auditPassword(sample);
    assert.ok(result.score >= 0 && result.score <= 100);
    assert.equal(result.label, labelForScore(result.score));
  }
});

test('las contraseñas comunes y sus variantes leetspeak quedan capadas', () => {
  for (const sample of ['123456', 'password', 'qwerty', 'letmein', 'P@ssw0rd1!', 'Password1!']) {
    const result = auditPassword(sample);
    assert.ok(result.score <= 10, `${sample} puntuó ${result.score}`);
    assert.ok(
      result.factors.some((factor) =>
        ['common-password', 'common-password-cap'].includes(factor.signal),
      ),
      `${sample} no expone la señal de contraseña común`,
    );
  }
});

test('detecta secuencias, repeticiones, teclado y fechas', () => {
  const cases = {
    abcdefgh: 'sequence',
    aaaaaaaa: 'repeat',
    qwertyui: 'keyboard',
    '01/01/1990': 'date',
  };
  for (const [sample, signal] of Object.entries(cases)) {
    const result = auditPassword(sample);
    assert.ok(
      result.factors.some((factor) => factor.signal === signal),
      `${sample} no detectó ${signal}: ${JSON.stringify(result.factors)}`,
    );
  }
});

test('los patrones reducen la entropía frente al charset bruto', () => {
  for (const sample of ['abcdefgh', 'aaaaaaaa', 'qwertyui', '01/01/1990']) {
    const result = auditPassword(sample);
    assert.ok(
      result.entropyBits < result.rawEntropyBits,
      `${sample}: ${result.entropyBits} no es menor que ${result.rawEntropyBits}`,
    );
  }
});

test('una passphrase de palabras comunes supera a una palabra con leetspeak', () => {
  const weak = auditPassword('P@ssw0rd1!');
  const better = auditPassword('correct horse battery staple');
  assert.ok(better.score > weak.score, `${better.score} <= ${weak.score}`);
});

test('más longitud aleatoria implica más puntaje', () => {
  const samples = ['k7#Qm2!x', 'k7#Qm2!x9Lp$', 'k7#Qm2!x9Lp$4Vz@'];
  const scores = samples.map((sample) => auditPassword(sample).score);
  assert.ok(scores[0] < scores[1]);
  assert.ok(scores[1] <= scores[2]);
});

test('el desglose reconstruye la entropía efectiva', () => {
  for (const sample of ['password', 'P@ssw0rd1!', 'abcdefgh', 'correct horse battery staple', 'X9!vQ2#mR7@t']) {
    const result = auditPassword(sample);
    assert.ok(
      Math.abs(reconstructedBits(result) - result.entropyBits) <= 0.15,
      `${sample}: suma ${reconstructedBits(result)} vs ${result.entropyBits}`,
    );
  }
});

test('guesses y tiempos de crackeo son coherentes y ordenados', () => {
  const result = auditPassword('k7#Qm2!x');
  assert.ok(Math.abs(Math.log2(result.guesses) - result.entropyBits) < 0.01);
  const { onlineThrottled, offlineFastHash, offlineSlowHash } = result.crackTimes;
  assert.ok(onlineThrottled.seconds > offlineSlowHash.seconds);
  assert.ok(offlineSlowHash.seconds > offlineFastHash.seconds);
  assert.ok(onlineThrottled.human.length > 0);
});

test('la función es pura: misma entrada, misma salida', () => {
  const first = auditPassword('correct horse battery staple');
  const second = auditPassword('correct horse battery staple');
  assert.deepEqual(first, second);
});

test('no expone la contraseña ni fragmentos en el resultado', () => {
  const secret = 'Zx9!Qm2#Lp7@';
  const serialized = JSON.stringify(auditPassword(secret));
  assert.ok(!serialized.includes(secret));
  assert.ok(!serialized.includes('Zx9'));
});

test('cuenta longitud por code points, no por unidades UTF-16', () => {
  const result = auditPassword('😀😀');
  assert.equal(result.length, 2);
  assert.ok(Number.isFinite(result.entropyBits));
});

test('limita el análisis de entradas enormes sin lanzar', () => {
  const result = auditPassword('a'.repeat(300));
  assert.equal(result.truncated, true);
  assert.ok(result.recommendations.length > 0);
});

test('la curva de puntaje es monótona y satura en 100', () => {
  assert.equal(scoreFromBits(0), 0);
  assert.equal(scoreFromBits(28), 20);
  assert.equal(scoreFromBits(40), 40);
  assert.equal(scoreFromBits(60), 65);
  assert.equal(scoreFromBits(80), 85);
  assert.equal(scoreFromBits(100), 100);
  assert.equal(scoreFromBits(10_000), 100);
  assert.equal(scoreFromBits(-5), 0);
});

test('los diccionarios semilla están disponibles para la Fase 3', () => {
  const size = dictionarySize();
  assert.ok(size.passwords >= 100);
  assert.ok(size.words >= 100);
});

test('estimatePassword mantiene el mismo núcleo que auditPassword', () => {
  const estimate = estimatePassword('Tr0ub4dor&3');
  const audit = auditPassword('Tr0ub4dor&3');
  assert.equal(estimate.bits, audit.entropyBits);
});

test('el artefacto del modelo tiene procedencia y licencia trazables', () => {
  assert.equal(NGRAM_META.trainedOn, 90_000);
  assert.equal(NGRAM_META.validationLines, 10_000);
  assert.equal(NGRAM_META.license, 'CC-BY-SA-4.0');
  assert.ok(NGRAM_META.trigrams >= 1_000);
  assert.ok(NGRAM_META.bigrams >= 1_000);
  assert.ok(NGRAM_META.eval.separationBitsPerChar > 2);
});

test('el modelo n-grama separa secuencias humanas de aleatorias', () => {
  const human = ngramBitsPerChar('password');
  const random = ngramBitsPerChar('x7#Qm2!x');
  assert.ok(human < random, `${human} no es menor que ${random}`);
});

test('el modelo entra como factor cuando una secuencia no está en el diccionario', () => {
  const result = auditPassword('extraordinariamente');
  assert.ok(
    result.factors.some((factor) => factor.signal === 'ml-likelihood'),
    JSON.stringify(result.factors),
  );
});

test('el modelo no degrada una contraseña aleatoria larga', () => {
  const result = auditPassword('X9!vQ2#mR7@t');
  assert.ok(result.score >= 75, `puntuó ${result.score}`);
  assert.ok(!result.factors.some((factor) => factor.signal === 'ml-likelihood'));
});

test('los tiempos largos se leen en años, sin notación científica', () => {
  const year = 31_557_600;
  assert.equal(humanizeSeconds(year * 33_000), '33 mil años');
  assert.equal(humanizeSeconds(year * 33_000_000), '33 millones de años');
  assert.equal(humanizeSeconds(90), '2 min');
  assert.equal(humanizeSeconds(0.2), 'instantáneo');
});
