# Fase 1 · Fundamentos: entropía, longitud, variedad y heurísticas

> Documento base del **Auditor de contraseñas con IA**. Define el modelo mental y las
> decisiones que guiarán la implementación de las fases 2–6. No contiene código todavía.

## 1. Qué significa “fortaleza” y contra qué amenaza

Una contraseña no es fuerte en abstracto: lo es **frente a un modelo de ataque concreto**.
La métrica útil es *cuántos intentos necesita un atacante para acertarla*, no cuántos
caracteres tiene.

| Escenario | Tasa aproximada de intentos | Implicación |
|---|---|---|
| Online con *rate limiting* / bloqueos | 10⁰–10² por segundo | La latencia y el lockout dominan; el diccionario importa más que la entropía bruta. |
| Offline sobre hash rápido (MD5, SHA-1, SHA-256 sin sal) | 10¹⁰–10¹² por segundo (GPU) | Un dump filtrado se ataca a escala masiva. |
| Offline sobre KDF lento (bcrypt cost 12, Argon2id) | 10²–10⁵ por segundo | El coste del hash compra margen, pero no sustituye una buena contraseña. |

Consecuencia de diseño: el auditor **estima resistencias**, no certifica seguridad. Una
contraseña fuerte no compensa reutilizarla, carecer de MFA o un backend que almacene
credenciales en claro.

## 2. Entropía: qué mide y qué no

### 2.1 Definición

Para una variable aleatoria con símbolos $s_i$ y probabilidades $p_i$:

```text
H = -Σ p_i · log2(p_i)        (bits)
```

Si el generador elige **uniformemente** entre $N$ símbolos y la contraseña tiene longitud
$L$, cada posición aporta $\log_2(N)$ bits:

```text
H = L · log2(N)
```

| Configuración | Bits teóricos | Comentario |
|---|---:|---|
| 8 minúsculas (`a-z`, N=26) | 37,6 | Equivale a una búsqueda trivial para un atacante offline. |
| 12 minúsculas | 56,4 | Aceptable como mínimo si es aleatoria de verdad. |
| 16 minúsculas | 75,2 | Buena, pero solo si no sigue un patrón. |
| 12 caracteres ASCII imprimibles (N=95) | 78,8 | La variedad añade ~1,87 bits/carácter frente a `a-z`. |
| 16 ASCII imprimibles | 105,1 | El límite práctico lo pone el patrón, no el alfabeto. |
| 4 palabras Diceware (N=7776) | 51,7 | Memorizable y aleatoria: la longitud vía palabras funciona. |
| 5 palabras Diceware | 64,6 | Compromiso habitual entre usabilidad y resistencia. |

### 2.2 Las tres trampas habituales

1. **La fórmula supone uniformidad.** `aaaaaaaa` tiene 8 caracteres y “37,6 bits” según
   la fórmula, pero un atacante la prueba en el primer intento. La uniformidad es una
   propiedad del *generador*, no del resultado.
2. **La entropía de Shannon no es la métrica de peor caso.** Para adivinar, lo relevante
   es la *min-entropía*, $H_{min} = -\log_2(\max p_i)$, o directamente el número esperado
   de intentos bajo la distribución real de contraseñas humanas. Esa distribución es
   desconocida y sesgada hacia diccionarios, nombres, fechas y patrones de teclado.
3. **El atacante no recorre el alfabeto; recorre lo probable.** Los ataques modernos
   (diccionarios, reglas de mangling, PCFG, modelos neuronales) ordenan candidatos por
   probabilidad. Por eso una contraseña “compleja” pero predecible (`P@ssw0rd1!`) cae
   antes que una frase larga y aleatoria.

### 2.3 De bits a tiempo

Una aproximación habitual es que el número esperado de intentos es del orden de
$2^{H-1}$ (la mitad del espacio, en media). El tiempo es `intentos / tasa`.

Ejemplo con 40 bits estimados y 10¹⁰ intentos/s: ≈ 5,5 × 10¹¹ / 10¹⁰ ≈ **55 segundos**.
Con 60 bits: ≈ 1,8 años. Con 80 bits: ≈ 1,9 millones de años. La diferencia entre 40 y 60
bits no es “un 50 % mejor”: es varios órdenes de magnitud.

> Por eso el resultado debe mostrarse como **rango/orden de magnitud** y con el escenario
> de ataque indicado. Un único número de “años” transmite una precisión falsa, porque
> depende del hardware, del hash y de la distribución de candidatos.

## 3. Longitud frente a variedad

- Añadir un carácter multiplica el espacio por $N$; añadir un charset lo multiplica por
  $(\text{nuevo } N / \text{anterior } N)^L$ por posición. Ambos crecen, pero **la
  longitud es más robusta frente a patrones humanos**.
- Pasar de 26 a 95 símbolos añade solo $\log_2(95/26) \approx 1{,}87$ bits por carácter.
  En cambio, duplicar la longitud eleva la resistencia al cuadrado.
- Las reglas de composición (“mayúscula + número + símbolo”) producen sustituciones
  predecibles (`a→@`, `o→0`, `e→3`, `!` al final). Un atacante con reglas las modela.
  NIST SP 800-63B desaconseja exigir composición arbitraria y prioriza longitud,
  blocklist de contraseñas comprometidas y MFA.
- La alternativa práctica es una **passphrase aleatoria** (4–5 palabras de un diccionario
  grande) o una contraseña generada por gestor. La memoria humana no es una fuente de
  aleatoriedad fiable.

## 4. Entropía frente a heurísticas

| Enfoque | Qué aporta | Qué ignora | Papel en el proyecto |
|---|---|---|---|
| Entropía por charset | Límite superior rápido y explicable | Patrones, diccionario, teclado, fechas | Punto de partida y cota, nunca el resultado final. |
| Heurísticas | Detectan lo que la fórmula no ve: palabras comunes, secuencias, repeticiones, leetspeak | Calibración precisa; pueden ser arbitrarias | Penalizaciones explicables y *caps* de puntuación. |
| Modelo probabilístico (zxcvbn, PCFG, ML) | Ordena candidatos según probabilidad real | Requiere datos, puede heredar sesgos del dataset | Fase 3: estimación local de “golpeabilidad”. |

La lección de zxcvbn (Wheeler, 2016) es que un estimador útil **descompone** la contraseña
en tokens (palabras de diccionario, secuencias, fechas, patrones de teclado), asigna a cada
token un coste en intentos y busca la segmentación de **coste mínimo**. Esa segmentación es
la que se puede explicar al usuario.

Decisión del proyecto: **híbrido explicable**. La entropía ajustada por patrones es la
métrica; las heurísticas aportan detección y el desglose. No se usará una “suma de puntos”
opaca como única fuente.

## 5. Diseño del puntaje 0–100 (contrato para la Fase 2)

El puntaje es una **función de comunicación**, monótona con la resistencia estimada. La
métrica subyacente es la entropía efectiva $H_{eff}$ (bits), obtenida al penalizar la
entropía bruta con los patrones detectados.

Anclas de la curva (interpolación lineal por tramos, saturación en 100):

| $H_{eff}$ (bits) | Puntaje | Etiqueta |
|---:|---:|---|
| 0 | 0 | Muy débil |
| 28 | 20 | Débil |
| 40 | 40 | Razonable |
| 60 | 65 | Fuerte |
| 80 | 85 | Muy fuerte |
| ≥100 | 100 | Muy fuerte |

Reglas adicionales, siempre visibles en el desglose:

- Contraseña presente en la lista de las más comunes → puntaje máximo 10, sin importar
  la longitud.
- Una sola palabra de diccionario sin transformaciones → tope 40.
- Patrones detectados (secuencia, repetición, teclado, fecha) restan bits y se listan con
  su motivo; nunca se aplican penalizaciones invisibles.
- No se premia la “complejidad” por sí misma: `P@ssw0rd1!` debe quedar por debajo de una
  passphrase larga aunque use más clases de caracteres.
- La salida incluirá: puntaje, etiqueta, $H_{eff}$, intentos estimados, tiempos para
  varios escenarios y una lista de recomendaciones accionables.

Contrato previsto de la función pura (Fase 2):

```text
auditPassword(password, options?) -> {
  score, label, entropyBits, guesses,
  crackTimes: { onlineThrottled, offlineFastHash, offlineSlowHash },
  factors: [{ id, kind, detail, bitsDelta }],
  recommendations: string[]
}
```

Sin red, sin almacenamiento, sin efectos secundarios: misma entrada ⇒ misma salida.

## 6. Privacidad y superficie de ataque (base para Fases 4–5)

La decisión arquitectónica es **ejecución 100 % local en el navegador**:

- La contraseña nunca sale del cliente: no hay `fetch`, WebSocket, balizas, analítica ni
  fuentes/scripts de terceros.
- No se persiste en `localStorage`, `sessionStorage`, cookies, IndexedDB ni en la URL.
- El campo usa `type="password"`, `autocomplete="new-password"`, sin autocorrección,
  autocapitalización ni corrector ortográfico.
- Nada de `console.log` con la entrada; los errores tampoco deben incluirla.
- CSP estricta y recursos locales para reducir el riesgo de *supply chain*.
- Los datasets de contraseñas filtradas se usan solo como **referencia pública**
  (p. ej., top-N agregado); la comparación ocurre en memoria.

Riesgos de enviar contraseñas a un backend: logs de acceso y de aplicación, trazas APM,
volcados de memoria, backups, bases de datos, terceros, errores 4xx/5xx con payload,
y un radio de impacto enorme si el servicio se compromete. Aunque se cifre en tránsito,
el servidor ve el dato en claro. Para una herramienta de auditoría no hay necesidad
funcional de ese riesgo.

Límites honestos: el navegador no permite borrado seguro de memoria; extensiones
maliciosas, teclados o un dispositivo comprometido quedan fuera del modelo de amenaza.
Se documentará esta frontera.

## 7. Decisiones registradas

1. **Local-first**, sin backend para el análisis.
2. **Entropía ajustada + heurísticas explicables**, no una fórmula de charset ni una caja
   negra.
3. **Puntaje como comunicación**, con etiquetas y tiempos por escenario.
4. **Lista de contraseñas comunes** como datos públicos empaquetados; no se sube nada.
5. **Dependencias mínimas**: JS modular sin framework; si se usa un modelo, se serializa
   a un artefacto ligero y se ejecuta en el cliente.
6. **Accesibilidad y transparencia** desde la interfaz: cada punto del desglose debe poder
   justificarse con una regla legible.

## 8. Referencias

- Shannon, C. E. (1948). *A Mathematical Theory of Communication*.
- NIST SP 800-63B, *Digital Identity Guidelines — Authentication and Lifecycle Management*
  (longitud, blocklist, ausencia de reglas de composición, MFA).
- OWASP, *Authentication Cheat Sheet* y *Password Storage Cheat Sheet*.
- Wheeler, D. L. (2016). *zxcvbn: Low-Budget Password Strength Estimation*, USENIX Security.
- Weir, Aggarwal, Medeiros, Glodek (2009). *Password Cracking Using Probabilistic
  Context-Free Grammars*.
- Melicher et al. (2016). *Fast, Lean, and Accurate: Modeling Password Guessability Using
  Neural Networks*.
