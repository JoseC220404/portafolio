# Fase 2 · Lógica de fortaleza y desglose explicable

> Implementación de referencia: `src/`. Pruebas: `tests/audit.test.js` (21 casos,
> incluidos los del modelo de la Fase 3).
> Ejecutar con `npm test` desde `projects/password-auditor/`.

## 1. Qué se implementó

Una función pura, sin dependencias y sin efectos secundarios:

```js
import { auditPassword } from './src/index.js';

const result = auditPassword('una-cadena-de-prueba');
// {
//   score, label, length,
//   entropyBits, rawEntropyBits, guesses,
//   crackTimes: { onlineThrottled, offlineFastHash, offlineSlowHash },
//   factors: [{ id, kind, signal, detail, bits, bitsDelta }],
//   recommendations: string[],
//   truncated
// }
```

No recibe ni devuelve datos de red, DOM, reloj o almacenamiento. El texto de la
contraseña no aparece en el resultado ni en los `detail`: solo se describen los
patrones detectados (tipo, longitud, rank, etc.). Esto permite renderizar el
desglose sin volcar el secreto al DOM.

## 2. Pipeline

```text
password
  → generar candidatos (diccionario, secuencia, repetición, teclado, fecha, modelo)
  → programación dinámica: segmentación de coste mínimo en intentos
  → entropía efectiva = log2(producto de costes)
  → caps para contraseñas comunes / una sola palabra
  → puntaje 0–100 + etiqueta + tiempos + recomendaciones
```

### 2.1 Por qué segmentación y no “sumar reglas”

La fórmula `L · log2(N)` es una cota superior. `P@ssw0rd1!` tiene 10 caracteres y
un alfabeto de 95, pero un atacante no explora `95^9`: prueba `password`, sus
variantes leetspeak, sufijos numéricos y símbolos finales. El estimador divide la
cadena en tokens y elige la combinación **más barata para el atacante** usando
programación dinámica (el mismo principio que zxcvbn, con un subconjunto local
de datos y reglas explicables).

Para cada posición final se comparan:

- el fallback de fuerza bruta por carácter, con coste `log2(pool)`;
- cada coincidencia candidata que termina en esa posición.

El coste total es la suma de `log2(intentos del token)`; minimizarla equivale a
minimizar el producto de intentos. La selección se reconstruye hacia atrás y se
expone como factores.

### 2.2 Coste de cada patrón

| Patrón | Coste estimado (intentos) | Motivo |
|---|---:|---|
| Fuerza bruta | `pool^L` (por carácter: `pool`) | Cota superior; el atacante no conoce la composición por posición. |
| Diccionario | `rank × variantes de mayúsculas × variantes leetspeak` | Las listas se ordenan por frecuencia; el rank es una aproximación. |
| Secuencia | `10 × longitud` | `123456`, `abcdef` y descendentes se prueban temprano. |
| Repetición | `pool(bloque)^longitud × repeticiones` | `aaaaaaaa` no tiene la entropía de 8 caracteres aleatorios. |
| Teclado | `10 × longitud` | Filas, columnas y vecinos (`qwerty`, `1qaz`, ...). |
| Fecha | `100` (año) / `36500` (fecha completa) | Años y cumpleaños son un espacio pequeño y frecuente. |
| Modelo 3-gramas | `2^ngramBits(tramo)` | Se añade en la Fase 3 solo si mejora la fuerza bruta del tramo. |

Los diccionarios públicos (`src/data/dictionaries.js` + top generado en
`src/data/passwords.generated.js`) se ordenan por frecuencia y se usan como rank.
La Fase 3 amplía la cobertura con el pipeline de datos y el modelo local, sin
cambiar el contrato.

### 2.3 Caps de seguridad

Dos límites evitan que una cadena larga pero predecible “compre” puntaje:

- la cadena completa está en la lista de contraseñas comunes (incluyendo lectura
  leetspeak) → **máximo 10 bits**;
- la cadena completa es una única palabra de diccionario → **máximo 40 bits**.

El cap aparece como factor propio (`kind: "cap"`) con su `bitsDelta`, de modo que
el desglose sigue siendo auditable.

## 3. Puntaje y tiempos

La curva está en `src/scoring.js` y es monótona:

| Entropía efectiva | Puntaje | Etiqueta |
|---:|---:|---|
| 0 | 0 | Muy débil |
| 28 | 20 | Débil |
| 40 | 40 | Razonable |
| 60 | 65 | Fuerte |
| 80 | 85 | Muy fuerte |
| ≥100 | 100 | Muy fuerte |

El puntaje es una herramienta de comunicación; la magnitud defendible es
`entropyBits`. Los tiempos se calculan como `(intentos / 2) / tasa` para tres
escenarios explícitos:

| Escenario | Tasa asumida |
|---|---:|
| Online con rate limiting | 10 intentos/s |
| Offline, hash rápido en GPU | 10¹⁰ intentos/s |
| Offline, bcrypt/Argon2id | 10⁴ intentos/s |

Se muestran los tres para evitar la falsa precisión de un único “años”.

## 4. Invariantes y pruebas

`npm test` verifica, entre otras cosas:

- contrato y tipos; puntaje siempre en `[0, 100]`;
- contraseñas comunes y leetspeak (`P@ssw0rd1!`) con tope;
- detección de secuencia, repetición, teclado y fecha;
- `entropyBits < rawEntropyBits` cuando hay patrón;
- una passphrase de palabras comunes supera a una palabra con leetspeak;
- monotonía con la longitud de cadenas aleatorias;
- el desglose reconstruye la entropía (`rawEntropyBits + Σ bitsDelta`);
- coherencia `guesses ≈ 2^entropyBits` y orden de los tiempos;
- pureza (misma entrada ⇒ misma salida);
- el resultado serializado no contiene la contraseña;
- longitud por code points y truncado seguro de entradas enormes.

## 5. Decisiones y límites

- **Sin dependencias de runtime.** El núcleo es JS estándar; se puede importar en
  el navegador como módulo ES. La Fase 4 solo añade la capa de UI.
- **Cobertura limitada.** El top de 20.000 contraseñas y el seed no representan
  toda la población; la Fase 3 añade el modelo de 3-gramas para secuencias fuera
  del diccionario. Los resultados no deben interpretarse como una auditoría
  exhaustiva.
- **Heurísticas conservadoras en lo grande, no exactas en lo pequeño.** Las
  fechas, secuencias y repeticiones usan fórmulas simples y documentadas; no
  modelan todavía PCFG ni frecuencias condicionales.
- **Límite de análisis:** 256 caracteres por rendimiento (`truncated: true`). Es
  una cota conservadora: se analiza el prefijo y no se regala entropía al resto.
- **Unicode:** la longitud se cuenta por code points y las clases no ASCII usan
  un pool aproximado de 100; no se pretende modelar todos los alfabetos.
- **No hay borrado seguro de memoria** en el navegador. La garantía es “no
  transmisión ni persistencia”, no resistencia a un dispositivo comprometido.

## 6. Siguiente fase

La Fase 3 ampliará el diccionario y añadirá un modelo/patrones locales para
detectar contraseñas comunes y estructuras que el seed actual no cubre, siempre
con inferencia en el cliente y sin enviar la entrada. El contrato de
`auditPassword` se mantiene para no reescribir la UI de la Fase 4.
