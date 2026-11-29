# Features para detección de phishing en URLs

Documento de Fase 1. Lista curada de features extraíbles **solo del texto de la URL**.
No incluye señales que requieran WHOIS, DNS, contenido de la página ni capturas.

## Tabla de features

| # | Feature | Tipo | Fuente | Justificación |
|---|---------|------|--------|---------------|
| 1 | `host_es_ip` | bool | URL | Hosts con IP cruda casi nunca piden credenciales legítimamente. |
| 2 | `tiene_arroba` | bool | URL | El `@` esconde el host real tras un prefijo decorativo. |
| 3 | `n_guiones_host` | int | URL | Phishing abusa de guiones para imitar marcas. |
| 4 | `longitud_url` | int | URL | URLs de phishing tienden a ser más largas. |
| 5 | `longitud_host` | int | URL | Variante específica sobre el host. |
| 6 | `n_subdominios` | int | URL | Muchos subdominios empujan el dominio registrado fuera del foco. |
| 7 | `es_https` | bool | URL | Señal débil; el modelo debe aprender su bajo peso. |
| 8 | `puerto_no_estandar` | bool | URL | Puerto distinto de 80/443 es raro en sitios de consumo. |
| 9 | `es_acortador` | bool | URL | Lista de acortadores conocidos; destino real oculto. |
| 10 | `tld_en_lista_riesgo` | bool | URL | TLDs gratuitos concentran phishing. |
| 11 | `tld_categoria` | categórica | URL | Riesgo aprendido por categoría de TLD. |
| 12 | `marca_en_subdominio_o_ruta` | bool | URL | Marca conocida fuera del dominio registrado. |
| 13 | `distancia_edicion_dominio_marca` | int | URL | Levenshtein mínimo contra lista de marcas. |
| 14 | `tokens_sensibles_count` | int | URL | Conteo de `login`, `secure`, `verify`, etc. |
| 15 | `tiene_extension_peligrosa` | bool | URL | `.php`, `.exe`, `.zip` en la ruta. |
| 16 | `host_tiene_no_ascii` | bool | URL | Ataques homográficos. |
| 17 | `n_caracteres_no_ascii` | int | URL | Granularidad sobre la anterior. |
| 18 | `entropia_dominio` | float | URL | Dominios DGA o autogenerados. |
| 19 | `ratio_digitos_host` | float | URL | Hosts con muchos dígitos son atípicos en marcas. |
| 20 | `profundidad_ruta` | int | URL | Phishing apila segmentos de ruta. |

## Descartadas (ruido o redundancia)

- `www` presente/ausente.
- Longitud del TLD (colineal con `tld_en_lista_riesgo`).
- `n_puntos_host` (equivalente a `n_subdominios`).
- Guiones sueltos sin marca asociada.

## Límites del proyecto

- Solo se analiza el texto de la URL. Nada de WHOIS, DNS, contenido HTML, capturas ni comportamiento.
- No detecta phishing alojado en dominios legítimos comprometidos (docs.google.com, github.io, etc.).
- No detecta campañas que usan URLs limpias con el payload en el contenido.