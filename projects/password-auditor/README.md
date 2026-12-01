# Auditor de contraseñas · local-first

[![CI](https://github.com/JoseC220404/portafolio/actions/workflows/ci.yml/badge.svg)](https://github.com/JoseC220404/portafolio/actions/workflows/ci.yml)
![tests](https://img.shields.io/badge/tests-50-2ea44f)
![Node](https://img.shields.io/badge/node-%E2%89%A520-339933)
![dependencies](https://img.shields.io/badge/runtime%20deps-0-blue)
![license](https://img.shields.io/badge/license-MIT-green)

Auditor de fortaleza de contraseñas que corre **íntegramente en el navegador**.
Estima entropía efectiva con segmentación por coste mínimo (diccionario,
leetspeak, secuencias, repeticiones, teclado, fechas y un modelo de 3-gramas),
explica qué parte de la contraseña aporta o resta bits y muestra tiempos de
crackeo para tres escenarios de ataque.

> **No escribas una contraseña real.** Usa ejemplos o una contraseña que vayas a
> descartar. La herramienta no envía ni guarda nada, pero un equipo, una extensión
> o un keylogger comprometidos quedan fuera de su control (ver
> [`docs/05-seguridad.md`](docs/05-seguridad.md)).

![Captura de la interfaz: campo enmascarado, score 58/100 y desglose por factores](docs/assets/captura-ui.png)

## Por qué existe

Mostrar solo “años en romperla” o una barra de color esconde el motivo. Aquí cada
resultado se descompone en factores con su coste en bits, y el modelo estadístico
solo interviene cuando mejora la cota de fuerza bruta: una cadena aleatoria no se
penaliza por parecer extraña.

- Sin red, sin analítica, sin CDN, sin almacenamiento y sin dependencias en
  runtime.
- Motor puro y verificable: misma entrada ⇒ misma salida; no toca DOM, reloj ni
  `fetch`.
- UI accesible (`role="meter"`, `aria-live`, foco visible, movimiento reducido).

## Demo

En línea: <https://josec220404.github.io/portafolio/projects/password-auditor/frontend/>

En local:

```bash
cd projects/password-auditor
npm run serve          # node tools/serve.mjs
```

Abrir <http://127.0.0.1:8080/frontend/>. No hay build: los módulos se sirven tal
cual. `file://` no funciona por CORS de módulos; la UI muestra un error
explicativo. El servidor de desarrollo escucha solo en loopback, no lista
directorios y aplica cabeceras de seguridad (CSP, `nosniff`, `frame-ancestors`).

## Cómo se calcula

```text
texto (máx. 256 caracteres)
  → candidatos por patrón: diccionario/leetspeak, secuencia, repetición,
    teclado, fecha, modelo 3-gramas, fuerza bruta
  → programación dinámica: segmentación de coste mínimo en intentos
  → topes: contraseña común ≤ 10 bits; una sola palabra ≤ 40 bits
  → entropía efectiva (bits) → curva de score 0–100 → tiempos de crackeo
```

- **Curva de score**: 0 bits → 0; 28 → 20; 40 → 40; 60 → 65; 80 → 85; ≥100 → 100.
- **Tiempos de ataque** separados, porque el mismo hash se rompe a velocidades
  muy distintas: online con rate limiting (10/s), hash rápido en GPU (10¹⁰/s) y
  KDF lento tipo bcrypt/Argon2id (10⁴/s). Se muestra la media (la mitad de los
  candidatos).
- **Modelo**: 3-gramas con suavizado add-α y backoff, entrenado con contraseñas
  filtradas. No es una red neuronal; compite como un token más y solo si mejora
  la fuerza bruta del tramo. Detalle en
  [`docs/03-modelo-ia.md`](docs/03-modelo-ia.md).
- **Explicabilidad**: cada factor declara `detail`, `bits` y `bitsDelta` frente a
  la fuerza bruta del mismo tramo. Los textos no incluyen la contraseña.

## API

```js
import { auditPassword } from './src/index.js';

const result = auditPassword('correct horse battery staple');
// {
//   score, label, length,
//   entropyBits, rawEntropyBits, guesses,
//   crackTimes: { onlineThrottled, offlineFastHash, offlineSlowHash },
//   factors: [{ id, kind, signal, detail, bits, bitsDelta }],
//   recommendations: string[],
//   truncated
// }
```

- Lanza `TypeError` si no recibe un string.
- Señales: `common-password`, `dictionary-word`, `sequence`, `repeat`, `keyboard`,
  `date`, `ml-likelihood`, `cap`, `brute`, `truncated`.
- `entropyBits` = `rawEntropyBits` + suma de `bitsDelta` (tolerancia de redondeo).
- Entradas de más de 256 caracteres se analizan parcialmente (`truncated: true`).

### Casos de referencia

| Entrada | Score | Etiqueta |
|---|---:|---|
| `123456` | 0 | Muy débil |
| `P@ssw0rd1!` | 10 | Muy débil |
| `contraseñasegura` | 14 | Muy débil |
| `correct horse battery staple` | 58 | Razonable |
| `extraordinariamente` | ~81 | Muy fuerte |
| `X9!vQ2#mR7@t` | 80 | Muy fuerte |

## Calidad y verificación

```bash
npm test                  # 50/50
npm run build:data        # regenera diccionario + modelo (build-time)
```

| Suite | Tests | Qué cubre |
|---|---:|---|
| `tests/audit.test.js` | 22 | entropía, DP, patrones, caps, curva, pureza, truncado, formato |
| `tests/ui.test.js` | 7 | CSP, atributos del campo, accesibilidad, recursos externos |
| `tests/ui-runtime.test.js` | 7 | `app.js` sobre un DOM mínimo: render, estado vacío, fugas, botones |
| `tests/security.test.js` | 9 | grafo de imports, cero red/persistencia/clipboard, source maps, deps |
| `tests/serve.test.js` | 5 | cabeceras, MIME, 404, traversal, dotfiles, métodos |

Verificación de privacidad en un Firefox real detrás de un proxy que solo permite
`127.0.0.1`: **14 peticiones, todas locales, 0 a terceros**. Método, evidencia y
límites en [`docs/05-seguridad.md`](docs/05-seguridad.md).

### Modelo

| Métrica | bits/carácter |
|---|---:|
| Validación: 10.000 contraseñas humanas | 4,77 |
| Cadenas aleatorias sintéticas | 10,04 |
| Separación | **5,27** |

Es un *sanity check* por split de frecuencia, no un benchmark independiente. El
entrenamiento usa 90k / validación 10k; el dataset crudo no se versiona.

## Estructura

```text
password-auditor/
├── frontend/            # UI estática: HTML, CSS y un módulo JS
├── src/                 # motor: DP, patrones, scoring, modelo e inferencia
├── src/data/            # diccionario top 20k y modelo 3-gramas versionados
├── tests/               # 50 tests con node:test, sin dependencias
├── tools/               # build del modelo y servidor local endurecido
└── docs/                # fundamentos, lógica, modelo, seguridad y handoff
```

## Límites conocidos

- El modelo es estadístico: no entiende nombres propios ni contexto personal.
- Dataset sesgado a listas filtradas, mayoritariamente inglés/portugués; el seed
  español ayuda pero no sustituye un dataset local.
- Falsos positivos leves por subcadenas leetspeak en cadenas aleatorias; en los
  casos probados el score sigue alto.
- El navegador no permite borrar memoria de forma segura; extensiones, malware o
  el propio SO pueden ver la entrada.
- El peor caso de análisis (256 caracteres) ronda los 200 ms en el hilo principal;
  la UI agrupa las pulsaciones con `requestAnimationFrame`, pero no usa Web Worker.

## Licencias

- Código: **MIT** (ver [`LICENSE`](../../LICENSE)).
- Diccionario y modelo derivados de *Pwdb_top-100000* (SecLists /
  Probable-Wordlists): **CC-BY-SA 4.0**. Atribución en
  [`src/data/ATTRIBUTION.md`](src/data/ATTRIBUTION.md).

Documentación por fases: [fundamentos](docs/01-fundamentos.md) ·
[lógica](docs/02-logica.md) · [modelo](docs/03-modelo-ia.md) ·
[seguridad](docs/05-seguridad.md).
