# Fase 5 · Seguridad y privacidad

Objetivo: demostrar que la contraseña analizada no abandona el dispositivo ni
persiste, y dejar por escrito qué protege el diseño y qué queda fuera de su
alcance.

## Modelo de amenaza

**Se protege**

- Que el texto de la contraseña salga por la red (fetch/XHR/WebSocket/balizas,
  CDN, fuentes, analítica, favicon remoto).
- Que se guarde en disco o en almacenamiento del navegador (cookies,
  `localStorage`, IndexedDB, caché HTTP del documento).
- Que quede en logs, source maps o en el DOM de la página.
- Que el resultado (entropía, patrones detectados) se filtre: también revela
  hábitos y se mantiene local.

**No se protege** (fuera de alcance, documentado abajo): equipo o sistema
operativo comprometidos, keyloggers, extensiones del navegador con permisos
sobre la página, capturas de pantalla, DevTools del propio usuario, memoria o
swap del SO y gestores de portapapeles.

## Verificación empírica de red

Método: servidor local `node tools/serve.mjs --log`, un proxy de registro que
solo permite `127.0.0.1:8099` y devuelve 403 al resto, y Firefox real bajo Xvfb
con proxy manual y sin precarga, telemetría ni actualizaciones
(`network.proxy.*`, `network.dns.disablePrefetch`, `network.prefetch-next`,
`network.http.speculative-parallel-limit=0`,
`browser.places.speculativeConnect.enabled=false`).

Resultado con la passphrase de referencia escrita en el campo:

```text
14 peticiones, todas a 127.0.0.1:8099:
  /frontend/index.html            /src/estimate.js
  /frontend/style.css              /src/ml/ngram.js
  /frontend/app.js                 /src/data/dictionaries.js
  /src/index.js                    /src/data/passwords.generated.js
  /src/audit.js                    /src/data/ngram.generated.js
  /src/scoring.js                  /src/patterns.js
  /src/entropy.js                  /src/dictionary.js
0 peticiones de la página a terceros.
```

El proxy solo registró `CONNECT` a dominios de Mozilla (telemetría, settings,
push) procedentes del propio navegador, no de la página: quedaron bloqueados y
la UI siguió funcionando. La página no pidió favicon (se usa `data:,`) ni
referrer (`no-referrer`).

Limitación honesta: el proxy no etiqueta el iniciador; la conclusión se apoya en
el registro del servidor (solo sirvió los 14 ficheros), en que el código no usa
APIs de red (`tests/security.test.js`) y en la CSP `connect-src 'none'`.

El arnés dinámico (Xvfb + `xdotool` + proxy) no se versiona porque depende de
utilidades del escritorio; las comprobaciones estáticas sí quedan en CI.

## Comprobaciones automatizadas

- `tests/security.test.js`: imports solo relativos en el motor (nada remoto ni
  paquetes), cero APIs de red/persistencia/portapapeles/historial en la UI, sin
  source maps, sin dependencias en `package.json`, HTML sin contenido activo ni
  manejadores `on*`, CSS sin `@import` ni `url(//...)`, y servidor restringido.
- `tests/ui.test.js`: CSP declarada, atributos del campo, accesibilidad,
  ausencia de recursos externos.
- `tests/ui-runtime.test.js`: ejecuta `app.js` y verifica que ni la contraseña
  ni sus palabras aparecen en el DOM.
- `tests/serve.test.js`: cabeceras reales, MIME, 404 fuera de lista blanca,
  traversal, dotfiles, métodos y ausencia de listado.

## Vectores revisados

| Vector | Estado | Detalle |
|---|---|---|
| Autofill | Mitigado parcialmente | `autocomplete="new-password"`, sin `name`, `data-lpignore`/`data-1p-ignore`/`data-bwignore`. El navegador aún puede ofrecer guardar; no es controlable por la página. |
| Historial | Sin exposición | No hay navegación ni query string con la entrada. |
| Caché | Sin persistencia | HTML con `Cache-Control: no-store`; estáticos `no-cache`. El valor nunca se serializa. |
| bfcache | Mitigado | `pagehide` vacía el campo y al restaurar se pinta el estado neutro. |
| Portapapeles | No se usa | No se llama a `navigator.clipboard`; `Permissions-Policy` bloquea clipboard-read/write. Pegar lo gestiona el SO. |
| Logs | Ninguno | Sin `console.*`; el servidor solo registra método/ruta/estado. |
| Source maps | Ninguno | Sin build de UI ni `.map`; test que falla si aparecen. |
| Dependencias | Cero | Sin CDN, sin fuentes externas, sin paquetes npm. |
| Favicon/referrer | Sin petición extra | Icono `data:,` y `Referrer-Policy: no-referrer`. |
| Inyección DOM | Sin superficie | Todo con `textContent`; sin `innerHTML`/`eval`/`new Function`. Los `detail` del motor son texto fijo. |
| DoS de entrada | Acotado | Análisis limitado a 256 caracteres; peor caso ~200 ms en hilo principal. |
| Integridad de artefactos | Versionados | Diccionario y modelo se generan en build-time; no se descargan en runtime. |

## Cabeceras

La CSP del HTML (`<meta>`) es defensa en profundidad, pero `frame-ancestors`,
`X-Frame-Options`, `Permissions-Policy` y `Cross-Origin-*` solo funcionan como
cabecera HTTP. `tools/serve.mjs` las envía; cualquier despliegue estático debe
replicarlas.

La demo pública en GitHub Pages se sirve **sin cabeceras propias** porque Pages
no las permite: allí solo aplica la CSP del `<meta>`, sin `frame-ancestors`,
`X-Frame-Options` ni `Permissions-Policy`. Para producción, usar un host que
permita definirlas.

```nginx
add_header Content-Security-Policy "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'none'; font-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'" always;
add_header X-Content-Type-Options "nosniff" always;
add_header X-Frame-Options "DENY" always;
add_header Referrer-Policy "no-referrer" always;
add_header Permissions-Policy "camera=(), microphone=(), geolocation=(), payment=(), usb=(), clipboard-read=(), clipboard-write=()" always;
add_header Cross-Origin-Opener-Policy "same-origin" always;
add_header Cross-Origin-Resource-Policy "same-origin" always;
```

Reglas de despliegue:

- Servir solo por HTTPS y con `Strict-Transport-Security`, aunque el análisis sea
  local: evita que un intermediario altere el HTML servido.
- Aplicar `Cache-Control: no-store` al documento y `no-cache` a los estáticos.
- No publicar el proyecto en la raíz de un dominio compartido sin acotar la CSP
  y las rutas: otro contenido del mismo origen podría intentar leer el DOM.
- Mantener el escaneo de dependencias aunque hoy no haya ninguna.

## Riesgos de enviar la contraseña a un backend

Este producto no lo necesita, y hacerlo cambiaría el modelo de amenaza: el texto
pasaría por logs de acceso, WAF, APM, terminación TLS, réplicas, backups y
personal con acceso. Cualquier backend futuro debería minimizar el dato (calcular
y descartar, sin persistir), no registrarlo, restringir retención y auditar
accesos; aun así, seguiría siendo peor que el cálculo local para una herramienta
de este tipo.

## Límites del navegador

- Las cadenas de JavaScript no se pueden borrar de forma segura: el GC decide
  cuándo desaparecen y pueden quedar copias (eventos, consola, buffer del motor).
- Extensiones con acceso a la página, keyloggers, malware, capturas y gestores de
  portapapeles ven la entrada aunque la página no haga nada malo.
- El navegador puede guardar credenciales si el usuario acepta el diálogo de
  autofill; la página solo puede desincentivarlo.
- Swap e hibernación pueden escribir memoria en disco.
- Servir en loopback evita la red, pero cualquier proceso del mismo usuario puede
  conectarse al puerto local; no lo expongas en la LAN.
- La CSP no sustituye a revisar el código: protege de cargas remotas, no de una
  inyección que ya exista en el propio origen.

## Mapeo OWASP Top 10 (2021)

- A03 Inyección: `textContent`, sin HTML dinámico ni `eval`.
- A05 Mala configuración: CSP + cabeceras + `no-store` + lista blanca de rutas.
- A06 Componentes vulnerables: cero dependencias; artefactos versionados.
- A08 Integridad: datos generados en build-time y atribución trazable.
- A09 Registro y monitorización: no se registra la entrada; el servidor local
  solo deja método/ruta/estado.

## Pendiente

- Captura reproducible en CI (hoy la captura es manual).
- Si se publica en otro dominio: HSTS, cabeceras reales verificadas en producción
  y revisión de la política CSP con `Report-Only` antes de aplicarla.
