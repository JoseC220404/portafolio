#!/usr/bin/env python3
"""
FASE 3 — Modelado de la ontología OWL 2 (documento: semana 3)
==============================================================
Genera ontologia/videojuegos.owl  →  abrir en Protégé y verificar con HermiT.

Estructura según el documento:
  - 7 clases: Videojuego, Genero, Desarrollador, Publicador, Plataforma,
    Personaje, Saga  (tabla de atributos del documento = datatype properties)
  - Object properties con dominio/rango:
      perteneceAGenero, desarrolladoPor, publicadoPor, disponibleEn,
      apareceEn, parteDeSaga, esSecuelaDe (+ esPrecuelaDe como inversa)
  - Axiomas OWL 2 con gancho de razonamiento (los que HermiT "resuelve"):
      * AllDisjoint(Videojuego, Genero, Plataforma, Personaje, Saga, Empresa)
        → consistencia; Desarrollador y Publicador heredan de Empresa y NO son
          disjuntos entre sí: Nintendo es ambos roles en vgchartz
      * Videojuego ⊑ desarrolladoPor exactly 1     → cardinalidad
      * Videojuego ⊑ perteneceAGenero some Genero  → existencial
      * EstudioIndie ≡ Desarrollador ∧ esIndependiente value true
      * JuegoDeSaga  ≡ Videojuego ∧ parteDeSaga some Saga
      * esSecuelaDe Irreflexive + Asymmetric; esPrecuelaDe ≡ inverseOf
  - ABox de demostración (individuos de ejemplo, coherentes con la Fase 2):
      la Fase 4 (triplificación) bulk-instanciará el resto.
"""
from pathlib import Path

from owlready2 import AllDisjoint, AllDifferent, DataProperty, FunctionalProperty, \
    IrreflexiveProperty, AsymmetricProperty, ObjectProperty, Thing, \
    get_ontology, sync_reasoner_hermit

BASE = Path(__file__).resolve().parents[1]
IRI = "http://www.semanticweb.org/alexis/ontologies/2026/11/videojuegos#"

onto = get_ontology(IRI)

with onto:
    # ------------------------------------------------------------------ clases
    class Videojuego(Thing):
        pass

    class Genero(Thing):
        pass

    # Superclase para empresas: una misma empresa (p.ej. Nintendo) puede ser
    # Desarrollador Y Publicador en vgchartz — no deben ser disjuntas entre sí.
    # La disjunción aplica a nivel Empresa frente a las demás clases.
    class Empresa(Thing):
        pass

    class Desarrollador(Empresa):
        pass

    class Publicador(Empresa):
        pass

    class Plataforma(Thing):
        pass

    class Personaje(Thing):
        pass

    class Saga(Thing):
        pass

    AllDisjoint([Videojuego, Genero, Plataforma, Personaje, Saga, Empresa])

    # ------------------------------------------------- datatype properties
    # (los atributos de la tabla de entidades del documento)
    class titulo(DataProperty, FunctionalProperty):
        domain = [Videojuego]
        range = [str]

    class fechaLanzamiento(DataProperty, FunctionalProperty):
        domain = [Videojuego]
        range = [int]

    class metacriticScore(DataProperty, FunctionalProperty):
        domain = [Videojuego]
        range = [int]

    class ratingESRB(DataProperty, FunctionalProperty):
        domain = [Videojuego]
        range = [str]

    class nombreGenero(DataProperty, FunctionalProperty):
        domain = [Genero]
        range = [str]

    class descripcion(DataProperty, FunctionalProperty):
        domain = [Genero]
        range = [str]

    class nombreEstudio(DataProperty, FunctionalProperty):
        domain = [Desarrollador]
        range = [str]

    class paisOrigen(DataProperty, FunctionalProperty):
        domain = [Desarrollador]
        range = [str]

    class anioFundacion(DataProperty, FunctionalProperty):
        domain = [Desarrollador]
        range = [int]

    class esIndependiente(DataProperty, FunctionalProperty):
        domain = [Desarrollador]
        range = [bool]

    class nombreEmpresa(DataProperty, FunctionalProperty):
        domain = [Publicador]
        range = [str]

    class sedeCentral(DataProperty, FunctionalProperty):
        domain = [Publicador]
        range = [str]

    class nombrePlataforma(DataProperty, FunctionalProperty):
        domain = [Plataforma]
        range = [str]

    class fabricante(DataProperty, FunctionalProperty):
        domain = [Plataforma]
        range = [str]

    class nombrePersonaje(DataProperty, FunctionalProperty):
        domain = [Personaje]
        range = [str]

    class rol(DataProperty, FunctionalProperty):
        domain = [Personaje]
        range = [str]

    class primeraAparicion(DataProperty, FunctionalProperty):
        domain = [Personaje]
        range = [str]

    class nombreSaga(DataProperty, FunctionalProperty):
        domain = [Saga]
        range = [str]

    class universoNarrativo(DataProperty, FunctionalProperty):
        domain = [Saga]
        range = [str]

    # -------------------------------------------------- object properties
    class perteneceAGenero(ObjectProperty):
        domain = [Videojuego]
        range = [Genero]

    class desarrolladoPor(ObjectProperty, FunctionalProperty):
        domain = [Videojuego]
        range = [Desarrollador]

    class publicadoPor(ObjectProperty, FunctionalProperty):
        domain = [Videojuego]
        range = [Publicador]

    class disponibleEn(ObjectProperty):
        domain = [Videojuego]
        range = [Plataforma]

    class apareceEn(ObjectProperty):
        domain = [Personaje]
        range = [Videojuego]

    class parteDeSaga(ObjectProperty, FunctionalProperty):
        domain = [Videojuego]
        range = [Saga]

    class esSecuelaDe(ObjectProperty, IrreflexiveProperty, AsymmetricProperty):
        domain = [Videojuego]
        range = [Videojuego]

    class esPrecuelaDe(ObjectProperty):
        domain = [Videojuego]
        range = [Videojuego]

    esSecuelaDe.inverse_property = esPrecuelaDe

    # ------------------------------------------------ axiomas de clase (TBox)
    # cardinalidad y existenciales de Videojuego (coherentes con la Fase 2)
    Videojuego.is_a.append(desarrolladoPor.exactly(1))
    Videojuego.is_a.append(perteneceAGenero.some(Genero))
    Videojuego.is_a.append(disponibleEn.some(Plataforma))

    # clase definida: el razonador clasifica solo los estudios indie (CQ10)
    class EstudioIndie(Desarrollador):
        equivalent_to = [Desarrollador & esIndependiente.value(True)]

    # clase definida: el razonador clasifica los juegos que pertenecen a sagas
    class JuegoDeSaga(Videojuego):
        equivalent_to = [Videojuego & parteDeSaga.some(Saga)]

    # ------------------------------------------ individuos de demostración
    # (subconjunto coherente con data/processed; la Fase 4 instanciará todo)
    rpg = Genero("RPG", nombreGenero="RPG",
                 descripcion="Progresión de personajes y narrativa extensa.")
    aventura = Genero("Aventura", nombreGenero="Aventura",
                      descripcion="Exploración y resolución de acertijos narrativos.")

    pc = Plataforma("PC", nombrePlataforma="PC")
    ps3 = Plataforma("PlayStation_3", nombrePlataforma="PlayStation 3",
                     fabricante="Sony")
    ps4 = Plataforma("PlayStation_4", nombrePlataforma="PlayStation 4",
                     fabricante="Sony")

    from_soft = Desarrollador(
        "FromSoftware", nombreEstudio="FromSoftware",
        paisOrigen="Japón", anioFundacion=1986)
    thatgamecompany = Desarrollador(
        "ThatGameCompany", nombreEstudio="ThatGameCompany",
        paisOrigen="Estados Unidos", anioFundacion=2006,
        esIndependiente=True)  # ← HermiT debería inferir EstudioIndie

    # OJO: nombre e IRI deben coincidir con el canónico del ETL (vgchartz
    # registra "Namco Bandai Games") — si difieren, al fusionar el grafo el
    # juego Dark_Souls tendría DOS publicadores y publicadoPor es funcional.
    namco = Publicador("Namco_Bandai_Games", nombreEmpresa="Namco Bandai Games",
                       sedeCentral="Tokio, Japón")

    dark_souls_saga = Saga("Saga_Dark_Souls", nombreSaga="Dark Souls",
                           universoNarrativo="Edad del Fuego (Lordran, Drangleic, Lothric)")

    ds1 = Videojuego("Dark_Souls", titulo="Dark Souls", fechaLanzamiento=2011,
                     metacriticScore=89, ratingESRB="M",
                     desarrolladoPor=from_soft, publicadoPor=namco,
                     disponibleEn=[ps3, pc], perteneceAGenero=[rpg],
                     parteDeSaga=dark_souls_saga)
    ds2 = Videojuego("Dark_Souls_II", titulo="Dark Souls II",
                     fechaLanzamiento=2014, metacriticScore=91,
                     ratingESRB="T", desarrolladoPor=from_soft,
                     publicadoPor=namco, disponibleEn=[ps3, pc],
                     perteneceAGenero=[rpg], parteDeSaga=dark_souls_saga,
                     esSecuelaDe=[ds1])
    ds3 = Videojuego("Dark_Souls_III", titulo="Dark Souls III",
                     fechaLanzamiento=2016, metacriticScore=89,
                     ratingESRB="M", desarrolladoPor=from_soft,
                     publicadoPor=namco, disponibleEn=[ps4, pc],
                     perteneceAGenero=[rpg], parteDeSaga=dark_souls_saga,
                     esSecuelaDe=[ds2])

    journey = Videojuego("Journey", titulo="Journey", fechaLanzamiento=2012,
                         metacriticScore=92, ratingESRB="E",
                         desarrolladoPor=thatgamecompany,
                         disponibleEn=[ps3], perteneceAGenero=[aventura])

    solaire = Personaje("Solaire_de_Astora", nombrePersonaje="Solaire de Astora",
                         rol="Personaje secundario",
                         primeraAparicion="Dark Souls (2011)",
                         apareceEn=[ds1])

    AllDifferent([ds1, ds2, ds3, journey])

# ---------------------------------------------------------------- guardar
salida = BASE / "ontologia" / "videojuegos.owl"
salida.parent.mkdir(parents=True, exist_ok=True)
onto.save(file=str(salida), format="rdfxml")
print(f"✅ Ontología guardada en {salida}")
print(f"   Clases: {len(list(onto.classes()))} | "
      f"ObjectProperties: {len(list(onto.object_properties()))} | "
      f"DataProperties: {len(list(onto.data_properties()))} | "
      f"Individuos: {len(list(onto.individuals()))}")

# ---------------------------------------------------------------- HermiT
print("\n=== Verificación con el razonador HermiT ===")
try:
    with onto:
        sync_reasoner_hermit(onto, infer_property_values=True)
    print("✅ HermiT: la ontología es CONSISTENTE")

    # ¿HermiT clasificó ThatGameCompany como EstudioIndie? (axioma definido)
    tipos_tgc = [c.name for c in thatgamecompany.is_a
                 if hasattr(c, "name") and isinstance(c, type)]
    print(f"   ThatGameCompany ⇒ {tipos_tgc}")

    # ¿HermiT clasificó los Dark Souls como JuegoDeSaga?
    for j in (ds1, ds2, ds3, journey):
        tipos = [c.name for c in j.is_a
                 if hasattr(c, "name") and isinstance(c, type)]
        print(f"   {j.name} ⇒ {tipos}")

    # ¿HermiT infirió esPrecuelaDe (inversa de esSecuelaDe)?
    precuelas = list(ds1.esPrecuelaDe)
    print(f"   Dark_Souls.esPrecuelaDe ⇒ {[p.name for p in precuelas]} "
          f"(inferido de la inversa)")
except Exception as e:
    print(f"❌ HermiT falló: {e}")
    raise SystemExit(1)
