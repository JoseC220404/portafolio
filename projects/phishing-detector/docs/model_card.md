# Model card — Phishing Detector

**Versión:** 1.0 · **Fecha:** 2026-11-29 · **Modelo:** regresión logística (scikit-learn) sobre 19 features URL-only.

## Uso previsto

Clasificar el **texto de una URL** como `phishing` o `legitima` para fines
demostrativos y de portafolio. La respuesta incluye las 19 features y el
veredicto del modelo, más una capa de reputación auditable.

**No apto para:** bloquear tráfico, decidir accesos, ni sustituir a un
escáner con WHOIS/DNS/contenido de página. El coste de un falso negativo en
seguridad real es alto; aquí no se optimiza para ese escenario.

## Datos

- **Fuente:** [PhiUSIIL Phishing URL Dataset (UCI, id 967)](https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset), 235 795 filas, 56 columnas.
- **Etiquetas:** `0 = phishing` (100 945), `1 = legítima` (134 850).
- **Split:** `GroupShuffleSplit` por `Domain`, 80/20, `random_state=42`. Intersección de dominios entre train y test: **0**.
- **Reputación:** lista de los 10 000 dominios más populares de [Tranco](https://tranco-list.eu/), excluyendo acortadores y hosts gratuitos.

### Sesgos detectados en el dataset

| Señal | Legítimas | Phishing | Consecuencia |
|---|---:|---:|---|
| Host empieza con `www.` | **100 %** | 41 % | `DomainLength`/`NoOfSubDomain` filtraban la etiqueta. |
| URL con path | **0 %** | 60 % | El modelo aprendía «path ⇒ phishing». |
| Longitud media del host (con `www.`) | 19.2 | 24.5 | Los dominios cortos legítimos (google.com, github.com) parecían anómalos. |

La exactitud alta del split **no** implica buen comportamiento en URLs reales:
antes de corregir esto, `amazon.com`, `github.com` y **todas** las URLs con
path de sitios populares se clasificaban como phishing con confianza ≈ 1.0.

## Mitigaciones

1. **Normalización:** se elimina el prefijo `www.` del host antes de extraer features.
2. **Augmentación:** se añade una copia sintética de cada URL legítima de *train* con una ruta habitual (`/about`, `/login`, `/docs/...`). El test nunca se modifica.
3. **Capa de reputación:** si el host (o un subdominio) está en Tranco top 10k y no es un acortador/host gratuito, el veredicto final es `legitima` con `reason="trusted_domain"`. Se devuelve también el veredicto del modelo para que la decisión sea auditable.
4. **Validación de entrada:** la API exige `http/https` y un host válido (422 en caso contrario).

## Métricas (split por dominio, 46 721 URLs de test)

| Modelo | Exactitud | Precisión (phishing) | Recall (phishing) | F1 | ROC-AUC |
|---|---:|---:|---:|---:|---:|
| A — features del dataset (referencia offline) | 0.9967 | 0.9996 | 0.9926 | 0.9961 | 0.9986 |
| B — features propias, sin augmentar | 0.9705 | 0.9729 | 0.9571 | 0.9649 | 0.9877 |
| **B+aug — modelo en producción** | **0.9468** | **0.9708** | **0.9015** | **0.9349** | **0.9725** |
| A+B — 38 features (referencia offline) | 0.9968 | 0.9996 | 0.9927 | 0.9962 | 0.9984 |

B+aug sacrifica exactitud en un test donde los legítimos no tienen paths, pero
generaliza: en el conjunto de estrés con URLs reales, el pipeline pasa de
0.818 (modelo solo) a **0.909** (modelo + reputación). Ver `python ml/evaluate.py`.

## Limitaciones conocidas

- Las probabilidades **no están calibradas**: colinealidad entre `URLLength`,
  `NoOfLettersInURL` y `NoOfDegitsInURL` produce coeficientes grandes y
  confianzas saturadas. Usar el ranking, no el porcentaje, como señal.
- No detecta phishing alojado en un dominio legítimo comprometido ni cuando
  el payload está solo en el path de un host de confianza (p. ej.
  `ipfs.io/ipfs/...`).
- No reconoce acortadores: `bit.ly/...` puede devolver `legitima`.
- No analiza HTML, DNS, WHOIS, certificados ni reputación de IP.
- Dominios IDN/punycode y URLs ofuscadas con Unicode pueden alterar los conteos.
- El conjunto de estrés es pequeño y curado; no es una estimación de precisión en producción.

## Ética

Un falso positivo puede bloquear acceso legítimo; un falso negativo puede
exponer credenciales. Este proyecto SEÑALA, nunca decide por el usuario. El
frontend muestra las features y el motivo del veredicto para que cualquier
decisión sea revisable.

## Reproducir

```bash
cd backend
pip install -r requirements-dev.txt
python data/download.py
python ml/train.py          # reentrena y reescribe ml/*.pkl y ml/metrics.json
python -m pytest tests -q
python ml/evaluate.py
```
