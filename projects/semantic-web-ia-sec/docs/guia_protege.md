# Guía: verificación en Protégé con HermiT (Fase 3)

> Objetivo de la rúbrica: *"Ontología consistente en Protégé superando HermiT"* (25% de la nota).
> La ontología ya fue verificada automáticamente por script (`ontologia/construir_ontologia.py`),
> pero la memoria exige evidencia visual en Protégé. Esta guía es tu checklist de capturas.

**Instalación:** `~/.local/opt/Protege-5.6.9/` (portable, trae su propio Java 11, no toca el sistema)

```bash
~/.local/opt/Protege-5.6.9/protege &
```

---

## Paso 1 — Abrir la ontología

1. Menú **File → Open…**
2. Selecciona `~/semantic-web-videojuegos/ontologia/videojuegos.owl`
3. Acepta el diálogo de métricas si aparece (verás: 10 clases, 8 object properties, 19 data properties, 14 individuos)

## Paso 2 — Recorrer la estructura (captura 1: el modelo)

En la pestaña **Active Ontology** verás las métricas del axiom header.
Luego pestaña **Entities → Classes**:

- Jerarquía esperada: `Thing` con las 7 clases del documento + `Empresa` (padre de `Desarrollador` y `Publicador`), `EstudioIndie` y `JuegoDeSaga`
- Al hacer clic en `EstudioIndie`, mira el panel **Description**:
  `SubClassOf (…): Desarrollador and esIndependiente value "true"^^boolean` ← *el axioma definido*
- Al hacer clic en `Videojuego`: verás `disponibleEn some Plataforma`,
  `desarrolladoPor exactly 1`, `perteneceAGenero some Genero` ← *los axiomas de clase*

📸 **Captura 1:** la clase `EstudioIndie` seleccionada con su axioma `EquivalentTo` visible.

## Paso 3 — Arrancar HermiT (captura 2: consistencia)

1. Pestaña **Reasoner → HermiT 1.4.5…** → **Start**
2. Tras ~1 segundo, el menú Reasoner muestra las opciones ya habilitadas
   (Explanation…, Inconsistent ontology…). En la barra de estado no hay errores.

📸 **Captura 2:** menú Reasoner desplegado tras arrancar HermiT.

## Paso 4 — Verificar las inferencias (capturas 3 y 4: el razonador "piensa")

### 4a. Clasificación automática de individuos

Pestaña **Entities → Individuals** (o Views → Individuals si no la ves):

- **ThatGameCompany** → su tipo aparece en **morado/amarillo** con la etiqueta
  `EstudioIndie` (inferido — Protégé resalta lo que HermiT dedujo, no lo escribimos nosotros)
- **Dark_Souls**, **Dark_Souls_II**, **Dark_Souls_III** → `JuegoDeSaga` inferido
- **Journey** → solo `Videojuego` (correcto: no tiene saga)

📸 **Captura 3:** la ficha de ThatGameCompany mostrando `EstudioIndie` como tipo inferido.

### 4b. Propiedad inversa inferida

Selecciona el individuo **Dark_Souls** y mira su panel **Description**:

- `esPrecuelaDe → Dark_Souls_II` aparece **resaltado como inferido**: HermiT lo dedujo
  solo de `esSecuelaDe.inverseOf esPrecuelaDe` (en los datos solo escribimos
  `Dark_Souls_II esSecuelaDe Dark_Souls`)

📸 **Captura 4:** Dark_Souls con `esPrecuelaDe Dark_Souls_II` inferido.

## Paso 5 — Comprobación de inconsistencia controlada (OPCIONAL, apta para lucirse)

Para demostrar que HermiT está *de verdad* razonando (y no solo decorando):

1. **Individuals** → clic derecho sobre `Journey` → `Add…` → type → escribe `EstudioIndie`
2. HermiT se re-arranca solo → Protégé marca la ontología **INCONSISTENTE**:
   `Journey` es `Videojuego`, las clases son disjuntas, y además no tiene `esIndependiente=true`
3. 📸 **Captura 5 (opcional):** el error de inconsistencia explicado
   (Reasoner → Explain inconsistency → verás los axiomas que entran en conflicto)
4. **Deshacer**: selecciona `Journey` → quítale el tipo `EstudioIndie` → vuelve a estar consistente.
   ⚠️ No guardes el .owl con la inconsistencia; de hecho…

## ⚠️ Al terminar

- **No sobrescribas** `videojuegos.owl` desde Protégé (lo genera el script).
  Si quieres guardar algo, usa *File → Save as…* con otro nombre (p. ej. `videojuegos_protege.owl`).
- Las capturas guárdalas en `docs/capturas/` del proyecto para la memoria.

## Qué demuestran las capturas (mapa a la rúbrica)

| Captura | Evidencia |
|---|---|
| 1 | Modelado formal OWL 2 (clases + axiomas del documento) |
| 2 | Ontología **consistente** bajo HermiT |
| 3 | Razonamiento real: clasificación automática vía axioma definido (CQ10) |
| 4 | Razonamiento real: propiedad inversa (CQ6, secuelas/precuelas) |
| 5 | Capacidad de diagnóstico de inconsistencias |
