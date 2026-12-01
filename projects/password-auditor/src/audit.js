import { estimatePassword } from './estimate.js';
import {
  crackTimes,
  labelForScore,
  scoreFromBits,
} from './scoring.js';

/**
 * Punto de entrada puro del auditor. No toca red, DOM, almacenamiento ni reloj:
 * misma entrada ⇒ misma salida. El resultado no incluye el texto de la
 * contraseña ni fragmentos de ella.
 *
 * @param {string} password
 */
export function auditPassword(password) {
  if (typeof password !== 'string') {
    throw new TypeError('auditPassword espera un string');
  }

  const estimate = estimatePassword(password);
  const score = scoreFromBits(estimate.bits);
  const label = labelForScore(score);
  const length = [...password].length;
  const signals = new Set(estimate.factors.map((factor) => factor.signal));

  const recommendations = [];
  const fullDictionaryType = estimate.dictionaryMatch?.type ?? null;

  if (fullDictionaryType === 'password') {
    recommendations.push(
      'Descarta esta contraseña: figura en listas públicas de credenciales filtradas y se prueba en los primeros intentos.',
    );
  } else if (fullDictionaryType === 'word') {
    recommendations.push(
      'Una sola palabra de diccionario es predecible; combina varias palabras no relacionadas o genera una cadena aleatoria.',
    );
  }

  if (length < 12) {
    recommendations.push(
      'Amplía la longitud a 12–16 caracteres o usa una frase de 4–5 palabras aleatorias.',
    );
  }

  if (
    ['sequence', 'repeat', 'keyboard', 'date'].some((signal) =>
      signals.has(signal),
    )
  ) {
    recommendations.push(
      'Evita secuencias, repeticiones, fechas y patrones de teclado: los atacantes los prueban antes que el espacio completo.',
    );
  }

  if (score < 60 && fullDictionaryType === null) {
    recommendations.push(
      'Si necesitas recordarla, una passphrase larga y aleatoria suele resistir más que una palabra con símbolos predecibles.',
    );
  }

  recommendations.push(
    score >= 80
      ? 'Sin cambios urgentes: guárdala en un gestor de contraseñas y no la reutilices.'
      : 'Usa una contraseña única por servicio y activa la verificación en dos pasos.',
  );

  return {
    score,
    label,
    length,
    entropyBits: estimate.bits,
    rawEntropyBits: estimate.rawBits,
    guesses: estimate.guesses,
    crackTimes: crackTimes(estimate.guesses),
    factors: estimate.factors,
    recommendations: [...new Set(recommendations)].slice(0, 4),
    truncated: estimate.truncated,
  };
}

export { estimatePassword };
