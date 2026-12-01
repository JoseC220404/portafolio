# Atribución de datos

El código de este proyecto está bajo licencia MIT (ver `LICENSE` en la raíz del
repositorio). Los siguientes artefactos de **datos** son derivados y conservan su
propia licencia:

## `src/data/passwords.generated.js` y `src/data/ngram.generated.js`

- **Fuente:** SecLists — `Passwords/Common-Credentials/Pwdb_top-100000.txt`
  <https://github.com/danielmiessler/SecLists>
- **Origen de la lista:** Probable-Wordlists, agregado de contraseñas filtradas
  públicas <https://github.com/berzerk0/Probable-Wordlists>
- **Licencia:** Creative Commons Attribution-ShareAlike 4.0 International
  (CC-BY-SA-4.0) <https://creativecommons.org/licenses/by-sa/4.0/>
- **Uso:** top 20.000 para el diccionario de ranks y estadísticas de 1/2/3-gramas
  para el modelo de lenguaje local.
- **SHA-256 de la fuente:** `07f876a616f08fb2cc5c3e0ce04e4a6d1123380580472b0997baebc4e8226977`

Los artefactos derivados se distribuyen bajo CC-BY-SA 4.0. Si se redistribuyen
modificados, deben mantenerse la atribución y la misma licencia para los datos.
El código que los consume sigue siendo MIT.

No se versiona el volcado crudo completo; se pueden regenerar con
`npm run build:data` desde la fuente indicada.

## `src/data/dictionaries.js`

Lista semilla de palabras y contraseñas frecuentes mantenida por el proyecto con
fines de demostración. No contiene datos personales ni credenciales de usuarios.
