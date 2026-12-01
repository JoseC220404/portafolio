# Fase 3 · Modelo local de detección de patrones

> Artefactos: `src/data/passwords.generated.js`, `src/data/ngram.generated.js`.
> Pipeline reproducible: `tools/build-model.mjs`. Inferencia: `src/ml/ngram.js`.
> Pruebas: `tests/audit.test.js` (21 casos, incluidos los del modelo).

## 1. Objetivo y enfoque

La Fase 2 detectaba patrones con reglas + un diccionario semilla. La Fase 3 añade
dos piezas entrenadas **offline** y ejecutadas **solo en el cliente**:

1. **Diccionario por frecuencia real** — top 20.000 contraseñas de una lista
   pública de brechas, con su rank como coste de intentos.
2. **Modelo de lenguaje de caracteres (3-gramas)** — estima la probabilidad de
   una secuencia según cómo se escriben las contraseñas humanas. Se usa como un
   token alternativo en la segmentación, no como una caja negra que sustituya al
   resto del estimador.

No es una red neuronal. Es un modelo estadístico ligero: tablas de frecuencias
de 1, 2 y 3 caracteres con suavizado add-α y *backoff*. La decisión es deliberada:
el artefacto pesa menos de 350 KB, la inferencia es una consulta en memoria y
cada señal se puede auditar. Una red neuronal pequeña no aportaría una mejora
clara con este tamaño de datos y dificultaría explicar el resultado.

## 2. Dataset y entrenamiento

| Elemento | Valor |
|---|---|
| Fuente | SecLists · `Passwords/Common-Credentials/Pwdb_top-100000.txt` |
| Origen | Probable-Wordlists (agregado de brechas públicas) |
| Licencia de los datos | CC-BY-SA 4.0 |
| Líneas | 100.000 (únicas en la lista) |
| Entrenamiento / validación | 90.000 / 10.000 (split por frecuencia) |
| Vocabulario | 96 caracteres observados + marcadores de inicio/fin |
| 2-gramas exportados | 3.736 |
| 3-gramas exportados | 12.000 (los más frecuentes) |
| Tamaño de artefactos | ≈ 203 KB diccionario + ≈ 342 KB modelo |
| Suavizado | α = 0,5 |

La lista está ordenada de más a menos frecuente. El split es temporal/frecuencial
(entrenar con la cabeza, validar con la cola), no aleatorio: sirve como *sanity
check* de separación, no como benchmark independiente. La validación no se usa
para ajustar hiperparámetros.

El diccionario de ranks usa las primeras 20.000 entradas completas (no solo el
conjunto de entrenamiento), porque su función es cubrir candidatos frecuentes en
producción. El seed de la Fase 2 se conserva como complemento para español y
variantes que no entren en ese top.

### Probabilidades

Con `α = 0,5`, `V` el tamaño del vocabulario y `N` el total de tokens:

```text
P(c)       = (count(c) + α) / (N + α·V)
P(c | a)   = (count(a,c) + α) / (count(a) + α·V)
P(c | a,b) = (count(a,b,c) + α) / (count(a,b) + α·V)
```

En inferencia se intenta el 3-grama; si no está exportado, 2-grama; si tampoco,
unigrama; si el carácter es desconocido, `unknownLog2`. Los marcadores de inicio
y fin permiten modelar los extremos de la contraseña.

## 3. Integración con el estimador

El modelo genera candidatos para subcadenas de 4 a 16 caracteres. Un candidato
solo se añade si su coste `2^ngramBits(span)` **mejora la cota de fuerza bruta**
del mismo tramo. Después, el programador dinámico de la Fase 2 compite todos los
tokens (diccionario, reglas, modelo, fuerza bruta) y elige la segmentación más
barata.

Esto tiene tres propiedades útiles:

- **No penaliza cadenas aleatorias:** si el modelo las considera improbables, su
  coste supera al de fuerza bruta y el token se descarta.
- **No duplica el diccionario:** si una palabra ya está en el rank, su coste suele
  ser menor; el DP la prefiere.
- **Es explicable:** el factor aparece como `signal: "ml-likelihood"` con su
  `bitsDelta` y sin exponer el texto del tramo.

Ejemplo real del test: `extraordinariamente` no está en el diccionario, pero el
modelo la reconoce como una secuencia humana mucho más probable que una cadena
aleatoria de la misma longitud. El resultado incluye el factor del modelo y el
desglose sigue sumando la entropía efectiva.

## 4. Evaluación

El artefacto serializado se evalúa con el mismo *backoff* que usa el navegador:

| Conjunto | Bits/carácter medios |
|---|---:|
| Validación (10.000 contraseñas humanas) | 4,77 |
| Cadenas aleatorias sintéticas, longitudes equivalentes | 10,04 |
| Separación | **5,27 bits/carácter** |

Interpretación: el modelo asigna secuencias humanas con una probabilidad mucho
mayor que cadenas aleatorias, que es justo la señal que necesita el estimador.
No se reporta “accuracy” porque no hay una etiqueta supervisada de fortaleza; la
métrica honesta aquí es la separación de verosimilitud, junto con los tests de
comportamiento.

Advertencias:

- La validación comparte la distribución de la lista (sesgo hacia contraseñas
  filtradas y frecuentes), no la población general de usuarios.
- Las cadenas “aleatorias” son sintéticas y no representan todos los ataques.
- Un likelihood bajo no implica que la contraseña sea segura: el modelo solo
  detecta parecido con lo humano/frecuente.

## 5. Privacidad y seguridad

- **Sin red en runtime:** los artefactos son módulos ES versionados; no hay
  `fetch`, XHR, WebSocket, trabajadores remotos ni telemetría.
- **Sin persistencia:** ni `localStorage`, ni cookies, ni IndexedDB.
- **Sin logs:** el estimador no imprime la entrada; los `detail` describen el
  patrón, no el texto.
- **Datos públicos:** el diccionario y el modelo derivan de una lista pública de
  brechas; no contienen contraseñas del usuario.
- **Límite:** el navegador no ofrece borrado seguro de memoria. Un dispositivo o
  una extensión comprometidos quedan fuera del modelo de amenaza.

## 6. Reproducibilidad

```bash
cd projects/password-auditor
npm run build:data
# o, con una copia local del dataset:
npm run build:data -- --input /ruta/Pwdb_top-100000.txt
npm test
```

El script descarga la fuente solo en tiempo de build, entrena, serializa y
reporta el resumen. Los artefactos no incluyen fecha para que el resultado sea
reproducible. El hash SHA-256 de la fuente queda en `PASSWORD_DATA_META` y en
`NGRAM_META`.

## 7. Licencia de los datos

El código del proyecto es MIT. Los artefactos derivados de Pwdb conservan
**CC-BY-SA 4.0**. Atribución y enlaces en
[`src/data/ATTRIBUTION.md`](../src/data/ATTRIBUTION.md). No se versiona el volcado
crudo de 100.000 líneas, solo el top 20.000 y las tablas de n-gramas necesarias
para la demo.

## 8. Limitaciones y siguientes pasos

- Modelo de caracteres, no de palabras ni semántico: no entiende nombres propios,
  contexto del usuario ni relaciones entre servicios.
- Entrenado en una lista agregada, mayoritariamente en inglés/portugués; el seed
  español ayuda, pero no sustituye un dataset local representativo.
- Solo se exportan los 12.000 3-gramas más frecuentes; el resto cae a *backoff*.
- La ventana de modelado es de 16 caracteres por token; cadenas más largas se
  segmentan.
- Fase 4: exponer el desglose y las señales en una UI accesible, sin persistencia
  ni red. Fase 5: verificar CSP, ausencia de fugas y dependencias.
