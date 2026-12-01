/**
 * La puntuación 0–100 es una función de comunicación monótona con la entropía
 * efectiva. Las anclas están documentadas en `docs/01-fundamentos.md` y se
 * mantienen separadas del estimador para poder recalibrarlas sin tocar el DP.
 */
const SCORE_ANCHORS = Object.freeze([
  { bits: 0, score: 0 },
  { bits: 28, score: 20 },
  { bits: 40, score: 40 },
  { bits: 60, score: 65 },
  { bits: 80, score: 85 },
  { bits: 100, score: 100 },
]);

export function scoreFromBits(bits) {
  if (!Number.isFinite(bits) || bits <= 0) return 0;
  if (bits >= 100) return 100;

  for (let index = 1; index < SCORE_ANCHORS.length; index += 1) {
    const previous = SCORE_ANCHORS[index - 1];
    const current = SCORE_ANCHORS[index];
    if (bits <= current.bits) {
      const ratio = (bits - previous.bits) / (current.bits - previous.bits);
      return Math.round(previous.score + ratio * (current.score - previous.score));
    }
  }
  return 100;
}

export function labelForScore(score) {
  if (score < 20) return 'Muy débil';
  if (score < 40) return 'Débil';
  if (score < 60) return 'Razonable';
  if (score < 80) return 'Fuerte';
  return 'Muy fuerte';
}

/**
 * Escenarios de ataque explícitos. No se muestra un único “años”: el mismo
 * hash se rompe a velocidades distintas según cómo se almacene.
 */
export const ATTACK_SCENARIOS = Object.freeze({
  onlineThrottled: {
    label: 'Online con rate limiting',
    ratePerSecond: 10,
  },
  offlineFastHash: {
    label: 'Offline, hash rápido (GPU)',
    ratePerSecond: 10_000_000_000,
  },
  offlineSlowHash: {
    label: 'Offline, KDF lento (bcrypt/Argon2id)',
    ratePerSecond: 10_000,
  },
});

export function humanizeSeconds(seconds) {
  if (!Number.isFinite(seconds) || seconds < 1) return 'instantáneo';
  if (seconds < 60) return `${Math.round(seconds)} s`;
  if (seconds < 3_600) return `${Math.round(seconds / 60)} min`;
  if (seconds < 86_400) return `${Math.round(seconds / 3_600)} h`;
  if (seconds < 31_557_600) return `${Math.round(seconds / 86_400)} días`;

  const years = seconds / 31_557_600;
  if (years < 1_000) return `${Math.round(years)} años`;
  if (years < 1_000_000) return `${Math.round(years / 1_000)} mil años`;
  return `${Math.round(years / 1_000_000)} millones de años`;
}

export function crackTimes(guesses) {
  const result = {};
  for (const [key, scenario] of Object.entries(ATTACK_SCENARIOS)) {
    // En media, el atacante acierta tras la mitad de los candidatos.
    const seconds = Math.max(0, (guesses / 2) / scenario.ratePerSecond);
    result[key] = {
      label: scenario.label,
      seconds,
      human: humanizeSeconds(seconds),
    };
  }
  return result;
}

export { SCORE_ANCHORS };
