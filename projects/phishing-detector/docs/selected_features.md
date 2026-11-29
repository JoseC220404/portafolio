# Features seleccionadas — PhiUSIIL Phishing URL Dataset

Fase 3.1. Criterio: solo entran features calculables desde el string de la URL
en producción, sin leakage y sin requerir descarga de la página.

## Features que entran (20)

| # | Columna del dataset | Tipo | Razón |
|---|---------------------|------|-------|
| 1 | `URLLength` | int | Propiedad directa del string. Sin leakage. |
| 2 | `DomainLength` | int | Misma familia, sobre el dominio. |
| 3 | `IsDomainIP` | bool | Señal fuerte: hosts con IP cruda rara vez son legítimos. |
| 4 | `NoOfSubDomain` | int | Phishing empuja el dominio real con subdominios falsos. |
| 5 | `TLDLength` | int | Colineal parcial con TLD, pero captura exotismo sin one-hot. |
| 6 | `CharContinuationRate` | float | Tasa de caracteres consecutivos repetidos. Ofuscación barata. *Verificar en paper.* |
| 7 | `HasObfuscation` | bool | Presencia de ofuscación en el string de la URL. *Verificar en paper.* |
| 8 | `NoOfObfuscatedChar` | int | Conteo de caracteres ofuscados. *Verificar en paper.* |
| 9 | `ObfuscationRatio` | float | Ratio de ofuscación sobre el total. *Verificar en paper.* |
| 10 | `NoOfLettersInURL` | int | Composición del string, calculable en producción. |
| 11 | `LetterRatioInURL` | float | Normaliza la anterior contra URLs infladas. |
| 12 | `NoOfDegitsInURL` | int | Hosts con dígitos son atípicos en marcas reales. (Typo del CSV.) |
| 13 | `DegitRatioInURL` | float | Normaliza la anterior. |
| 14 | `NoOfEqualsInURL` | int | Parámetros con `=` sugieren formularios o redirecciones. |
| 15 | `NoOfQMarkInURL` | int | Query strings raras dejan huella. |
| 16 | `NoOfAmpersandInURL` | int | Phishing abusa de query params; el conteo lo captura. |
| 17 | `NoOfOtherSpecialCharsInURL` | int | Caracteres no alfanuméricos fuera de los ya contados. |
| 18 | `SpacialCharRatioInURL` | float | Ratio de especiales; captura ofuscación barata. (Typo del CSV.) |
| 19 | `IsHTTPS` | bool | Señal débil; el modelo debe poder aprender su bajo peso. |
| 20 | `TLD` | categórica | Codificación en Fase 4, no entra como string. |

## Features que NO entran (leakage o scope)

| Columna | Motivo |
|---------|--------|
| `URLSimilarityIndex` | Leakage: compara contra corpus de URLs legítimas del propio dataset. |
| `TLDLegitimateProb` | Leakage: `P(legítima\|TLD)` calculada sobre el dataset. |
| `URLCharProb` | Leakage: probabilidad de caracteres estimada del corpus. |
| `FILENAME` | Identificador del dataset. No existe en producción. |
| `URL` | String crudo. Memoriza dominios; materia prima, no feature. |
| `Domain` | String crudo. De él sí extraigo `DomainLength`. |

## Features descartadas por scope (requieren descarga de la página)

`HasTitle`, `Title`, `DomainTitleMatchScore`, `URLTitleMatchScore`, `HasFavicon`,
`Robots`, `IsResponsive`, `NoOfURLRedirect`, `NoOfSelfRedirect`, `HasDescription`,
`NoOfPopup`, `NoOfiFrame`, `HasExternalFormSubmit`, `HasSocialNet`,
`HasSubmitButton`, `HasHiddenFields`, `HasPasswordField`, `Bank`, `Pay`, `Crypto`,
`HasCopyrightInfo`, `NoOfImage`, `NoOfCSS`, `NoOfJS`, `NoOfSelfRef`,
`NoOfEmptyRef`, `NoOfExternalRef`, `LineOfCode`, `LargestLineLength`.

## Nota sobre Fase 1

En Fase 1 diseñé 20 features desde primeros principios (entropía, Levenshtein
contra marcas, `@` en URL, acortadores, etc.). El dataset PhiUSIIL provee 20
features URL-only que cubren parte de ese espacio con otras métricas. Uso las
del dataset para el baseline. La comparación con mi lista propia queda como
iteración futura y se documenta en el README.