# Handoff · Auditor de contraseñas con IA

Estado al cerrar la sesión: **Fases 1–6 completadas.**
No hay commit: todo `projects/password-auditor/` está sin trackear en
`/mnt/datos/Portafolio`. Integración en el portafolio (README raíz, tarjeta,
CI y Makefile) también sin commitear.

## Ubicación y comandos

```bash
cd /mnt/datos/Portafolio/projects/password-auditor
npm test                    # 50/50 en verde
npm run build:data          # descarga/entrena artefactos (build-time)
npm run serve               # servidor endurecido; abrir /frontend/
```

## Estructura actual

```text
projects/password-auditor/
├── README.md                    # propósito, uso, métricas, límites y licencias
├── package.json                 # v0.5.0, ESM, sin dependencias
├── docs/
│   ├── 01-fundamentos.md        # Fase 1: entropía, heurísticas, privacidad
│   ├── 02-logica.md             # Fase 2: DP, costes, curva, tests
│   ├── 03-modelo-ia.md          # Fase 3: dataset, 3-gramas, evaluación
│   ├── 05-seguridad.md          # Fase 5: amenaza, verificación, límites
│   ├── assets/captura-ui.png    # captura real de la UI (Fase 6)
│   └── HANDOFF.md               # este documento
├── frontend/                    # Fase 4: UI estática, sin frameworks
│   ├── index.html               # CSP estricta, sin formulario
│   ├── style.css                # tema claro/oscuro, foco visible
│   └── app.js                   # importa ../src/index.js; solo DOM
├── src/
│   ├── index.js                 # exports públicos
│   ├── audit.js                 # auditPassword()
│   ├── estimate.js              # DP + caps + integración del modelo
│   ├── patterns.js              # diccionario, secuencia, repeat, teclado, fecha
│   ├── dictionary.js            # ranks, normalización, leetspeak
│   ├── entropy.js               # pools, entropía bruta
│   ├── scoring.js               # score 0–100, etiquetas, crack times
│   ├── ml/ngram.js              # inferencia local del modelo
│   └── data/
│       ├── dictionaries.js      # seed español/inglés
│       ├── passwords.generated.js  # top 20k (CC-BY-SA)
│       ├── ngram.generated.js      # modelo (CC-BY-SA)
│       └── ATTRIBUTION.md
├── tests/audit.test.js          # 22 tests del motor
├── tests/ui.test.js             # 7 tests estáticos de la UI
├── tests/ui-runtime.test.js     # 7 tests de integración con DOM mínimo
├── tests/security.test.js       # 9 tests de grafo, CSP y no-persistencia
├── tests/serve.test.js          # 5 tests del servidor endurecido
├── tools/serve.mjs              # servidor local: loopback, sin listado, cabeceras
└── tools/build-model.mjs        # pipeline reproducible
```

## API y contrato

```js
import { auditPassword } from './src/index.js';
const result = auditPassword(passwordString);
```

Devuelve:

```text
{
  score, label, length,
  entropyBits, rawEntropyBits, guesses,
  crackTimes: { onlineThrottled, offlineFastHash, offlineSlowHash },
  factors: [{ id, kind, signal, detail, bits, bitsDelta }],
  recommendations: string[],
  truncated
}
```

- Lanza `TypeError` si no recibe string.
- No toca red, DOM, reloj ni almacenamiento. No incluye la contraseña en el resultado.
- `entropyBits` = suma de `rawEntropyBits` + `bitsDelta` de factores (tolerancia de redondeo).
- Señales (`signal`) usadas: `common-password`, `dictionary-word`, `sequence`,
  `repeat`, `keyboard`, `date`, `ml-likelihood`, `cap`, `brute`, `truncated`.
- Límite de análisis: 256 caracteres (`truncated: true`).

## Decisiones clave

- Segmentación por programación dinámica con coste mínimo en intentos (estilo
  zxcvbn simplificado): diccionario, secuencias, repeticiones, teclado, fecha,
  modelo 3-gramas y fallback de fuerza bruta.
- Curva de score: 0→0, 28→20, 40→40, 60→65, 80→85, ≥100→100.
- Caps: contraseña común → máx. 10 bits; una sola palabra → máx. 40 bits.
- Modelo: 3-gramas con suavizado add-α y backoff; **no** red neuronal. Solo
  compite como token si mejora la cota de fuerza bruta del tramo.
- Tiempos separados para online, hash rápido y KDF lento; no se muestra un único
  “años”.
- Datos: `Pwdb_top-100000.txt` (SecLists/Probable-Wordlists), CC-BY-SA 4.0.
  Código MIT; datos derivados conservan CC-BY-SA. Atribución en
  `src/data/ATTRIBUTION.md`.
- Entrenamiento 90k / validación 10k. Evaluación: 4,77 bits/carácter en humanos
  vs 10,04 en aleatorias; separación 5,27. Es un sanity check por split de
  frecuencia, no un benchmark independiente.
- Artefactos: diccionario top 20k (~203 KB) + modelo (~342 KB), generados y
  versionados. El dataset crudo no se versiona.

## Casos de referencia actuales

| Entrada | Score | Etiqueta |
|---|---:|---|
| `123456` | 0 | Muy débil |
| `P@ssw0rd1!` | 10 | Muy débil |
| `contraseñasegura` | 14 | Muy débil |
| `correct horse battery staple` | 58 | Razonable |
| `extraordinariamente` | ~81 | Muy fuerte (el modelo aplica) |
| `X9!vQ2#mR7@t` | 80 | Muy fuerte |

## Fase 4 (UI) completada

`frontend/` con `index.html`, `style.css` y `app.js`. La UI no duplica el motor:
`app.js` hace `import('../src/index.js')` en el primer input (carga diferida de
los ~550 KB de artefactos) y pinta el resultado tal cual llega.

- Campo `type="password"`, mostrar/ocultar con `aria-pressed`, `autocomplete="new-password"`,
  `spellcheck="false"`, `autocapitalize="none"`, `autocorrect="off"` y pistas
  `data-lpignore`/`data-1p-ignore`/`data-bwignore` para gestores.
- Sin `<form>`, sin red, sin analítica, sin CDN/fuentes externas, sin
  `localStorage`/cookies/IndexedDB y sin `console.*` ni `innerHTML`.
- CSP en `<meta>`: `default-src 'none'; script-src 'self'; style-src 'self';
  connect-src 'none'`, más `referrer=no-referrer`. Todo el CSS/JS es externo.
- Medidor `role="meter"` con `aria-valuenow`/`aria-valuetext`, etiqueta, entropía
  efectiva y bruta, longitud, combinaciones, tres escenarios de crackeo, desglose
  de factores y recomendaciones. Estado vacío neutro (“Sin evaluar”).
- Tema claro/oscuro, `:focus-visible`, `prefers-reduced-motion`, enlace de salto
  y textos en `es`.
- Se vacía el campo en `pagehide` para reducir su presencia en bfcache.
- El desglose solo usa `detail` del motor (ya redactados sin texto); probado con
  un test que falla si aparece la contraseña o cualquiera de sus palabras.
- Servido con `npm run serve` (`node tools/serve.mjs`, loopback + cabeceras);
  `file://` no funciona por CORS de módulos (la UI muestra un error explicativo).

Verificado con un Firefox real headless (Xvfb): la passphrase de referencia pinta
score 58, medidor, tiempos y factores; sin peticiones distintas de las locales.
Queda pendiente capturarla de forma reproducible para la Fase 6.

### Cambio colateral en Fase 2

`humanizeSeconds` mostraba `3.3e+7 años` en la UI. Ahora usa “mil años” y
“millones de años” para evitar notación científica; añadido test.

## Fase 5 (seguridad) completada

Ver `docs/05-seguridad.md` para el modelo de amenaza, la evidencia y los límites.
Resumen:

- Servidor propio `tools/serve.mjs` (antes `python3 -m http.server`, que escuchaba
  en 0.0.0.0 y listaba directorios): solo loopback, sin listado, lista blanca de
  extensiones, bloqueo de `..`/dotfiles, solo GET/HEAD, `no-store` en HTML y
  cabeceras reales (CSP con `frame-ancestors`, `nosniff`, `X-Frame-Options`,
  `Permissions-Policy`, COOP/CORP).
- Verificación empírica con Firefox real detrás de un proxy que solo permite
  `127.0.0.1:8099`: **14 peticiones, todas locales**; 0 de la página a terceros.
  Los `CONNECT` a dominios de Mozilla venían del propio navegador y se bloquearon.
  Sin petición de favicon (icono `data:,`) ni referrer.
- Revisados autofill, historial, caché, bfcache, portapapeles, logs, source maps,
  dependencias, inyección DOM y coste de entrada. Documentados los riesgos de un
  backend y los límites del navegador (memoria no borrable, extensiones, SO).
- Nuevos tests: `tests/security.test.js` (9) y `tests/serve.test.js` (5).

## Fase 6 (documentación e integración) completada

- `README.md` del proyecto: propósito, arquitectura del algoritmo/IA, privacidad,
  uso, API, métricas, tabla de casos, límites, licencias y captura real.
- Captura de la UI en `docs/assets/captura-ui.png` (Firefox + Xvfb, passphrase de
  ejemplo, sin cromo del navegador).
- README raíz: fila en la tabla de proyectos, badge `projects-2`, total de tests
  (101 entre ambos) y árbol de estructura actualizado.
- `docs/index.html`: tarjeta del proyecto, estadísticas 02/101 y `styles.css` con
  separación entre tarjetas.
- CI: job `password-auditor` en `.github/workflows/ci.yml` con Node 20 y
  `npm test` dentro del proyecto (sin `npm install`: cero dependencias).
- `Makefile`: targets `test-auditor` y `run-auditor`; `ci` incluye las pruebas del
  auditor.

Demo publicada: `.github/workflows/pages.yml` ensambla `docs/` + `frontend/` + `src/`
en un artefacto y despliega con Pages (build_type `workflow`). URL:
`https://josec220404.github.io/portafolio/projects/password-auditor/frontend/`.
Pages no permite cabeceras propias: en la demo solo aplica la CSP del `<meta>`.

Opcional, no bloqueante: captura reproducible en CI.

## Limitaciones conocidas

- El modelo es estadístico; no entiende nombres propios ni contexto personal.
- Dataset sesgado a listas filtradas y mayoritariamente inglés/portugués; el seed
  español ayuda pero no sustituye un dataset local.
- Falsos positivos leves por subcadenas leetspeak en cadenas aleatorias; el score
  sigue alto en los casos probados.
- Cobertura de palabras y frases no es exhaustiva.
- Navegador: no hay borrado seguro de memoria; el modelo de amenaza excluye
  dispositivo/extensiones comprometidos.
