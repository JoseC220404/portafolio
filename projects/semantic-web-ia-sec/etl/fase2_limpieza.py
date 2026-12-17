#!/usr/bin/env python3
"""
FASE 2 — Extracción y limpieza de datos (documento: semana 2)
==============================================================
Fuente:  data/raw/vgchartz_2016.csv  (Video_Games_Sales_as_at_22_Dec_2016, Kaggle)
Salida:  data/processed/*.csv  (7 entidades del modelo + relaciones derivadas)
Reglas:
  - 1 juego = 1 nodo: los ports multiplataforma se agregan (plataformas → lista)
  - Selección: top por ventas entre juegos con metadato completo, ~1500 juegos
  - Géneros/plataformas canónicos en español según el modelo del documento
  - Saga y secuelas derivadas de patrones de título (regla: siguiente por año)
  - Enriquecimiento curado y EXPLÍCITO: personajes CQ, país/fundación de estudios
    top, flag esIndie — todo documentado en el reporte para la memoria
"""
import json
import re
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parents[1]
RAW = BASE / "data" / "raw" / "vgchartz_2016.csv"
OUT = BASE / "data" / "processed"

# ----------------------------------------------------------------------------
# Tablas de normalización / enriquecimiento (curadas para este dataset)
# ----------------------------------------------------------------------------

# Alias de desarrolladores para alinear con el vocabulario de las CQs
DEV_ALIASES = {
    "From Software": "FromSoftware",
    "Fromsoftware Inc": "FromSoftware",
}

# Género vgchartz → (nombreGenero en el modelo, descripcion)
GENERO_MAP = {
    "Action":      ("Acción", "Desafíos centrados en combate y reflejos."),
    "Adventure":   ("Aventura", "Exploración y resolución de acertijos narrativos."),
    "Fighting":    ("Lucha", "Combates uno contra uno entre personajes."),
    "Misc":        ("Misceláneo", "Mecánicas variadas difíciles de clasificar."),
    "Platform":    ("Plataformas", "Salto y precisión sobre estructuras elevadas."),
    "Puzzle":      ("Puzzles", "Resolución de acertijos lógicos."),
    "Racing":      ("Carreras", "Competiciones de velocidad sobre vehículos."),
    "Role-Playing": ("RPG", "Progresión de personajes y narrativa extensa."),
    "Shooter":     ("Shooter", "Combate con armas a distancia en 1ª/3ª persona."),
    "Simulation":  ("Simulación", "Reproducción realista de sistemas o actividades."),
    "Sports":      ("Deportes", "Práctica virtual de disciplinas deportivas."),
    "Strategy":    ("Estrategia", "Planificación táctica y gestión de recursos."),
}

# Código vgchartz → (nombrePlataforma, fabricante)
PLATAFORMA_MAP = {
    "2600": ("Atari 2600", "Atari"),
    "3DO": ("3DO Interactive Multiplayer", "Panasonic"),
    "3DS": ("Nintendo 3DS", "Nintendo"),
    "DC": ("Dreamcast", "Sega"),
    "DS": ("Nintendo DS", "Nintendo"),
    "GB": ("Game Boy", "Nintendo"),
    "GBA": ("Game Boy Advance", "Nintendo"),
    "GC": ("GameCube", "Nintendo"),
    "GEN": ("Sega Genesis", "Sega"),
    "GG": ("Game Gear", "Sega"),
    "N64": ("Nintendo 64", "Nintendo"),
    "NES": ("Nintendo Entertainment System", "Nintendo"),
    "NG": ("Neo Geo", "SNK"),
    "PC": ("PC", None),
    "PCFX": ("PC-FX", "NEC"),
    "PS": ("PlayStation", "Sony"),
    "PS2": ("PlayStation 2", "Sony"),
    "PS3": ("PlayStation 3", "Sony"),
    "PS4": ("PlayStation 4", "Sony"),
    "PSP": ("PlayStation Portable", "Sony"),
    "PSV": ("PlayStation Vita", "Sony"),
    "SAT": ("Sega Saturn", "Sega"),
    "SCD": ("Sega CD", "Sega"),
    "SNES": ("Super Nintendo Entertainment System", "Nintendo"),
    "TG16": ("TurboGrafx-16", "NEC"),
    "Wii": ("Wii", "Nintendo"),
    "WiiU": ("Wii U", "Nintendo"),
    "WS": ("WonderSwan", "Bandai"),
    "XB": ("Xbox", "Microsoft"),
    "X360": ("Xbox 360", "Microsoft"),
    "XOne": ("Xbox One", "Microsoft"),
}

# ESRB: K-A ("Kids to Adults") fue rebautizado como E en 1998
ESRB_ALIASES = {"K-A": "E"}

# (patrón_regex, nombreSaga, universoNarrativo) — primera coincidencia gana
SAGA_PATTERNS = [
    (r"^Super Mario", "Super Mario", "Reino Champiñón"),
    (r"^The Legend of Zelda", "The Legend of Zelda", "Hyrule"),
    (r"Final Fantasy", "Final Fantasy", "Entregas autónomas del universo Final Fantasy"),
    (r"Dark Souls", "Dark Souls", "Edad del Fuego (Lordran, Drangleic, Lothric)"),
    (r"The Witcher", "The Witcher", "El Continente"),
    (r"^Call of Duty", "Call of Duty", "Conflictos bélicos contemporáneos e históricos"),
    (r"Grand Theft Auto", "Grand Theft Auto", "Ciudades ficticias inspiradas en EE. UU."),
    (r"Assassin'?s Creed", "Assassin's Creed", "Guerra secreta entre Asesinos y Templarios"),
    (r"Pokemon|Pok[eé]mon", "Pokémon", "Mundo Pokémon"),
    (r"^Halo", "Halo", "Guerra Humano-Covenant"),
    (r"Metal Gear", "Metal Gear", "La leyenda de Big Boss y las armas Metal Gear"),
    (r"Resident Evil", "Resident Evil", "Brote del virus-T en Raccoon City"),
    (r"The Elder Scrolls", "The Elder Scrolls", "Tamriel"),
    (r"^Tomb Raider", "Tomb Raider", "Aventuras arqueológicas de Lara Croft"),
    (r"^Sonic", "Sonic the Hedgehog", "South Island y Mobius"),
    (r"^God of War", "God of War", "Mitología griega y nórdica"),
    (r"^Donkey Kong", "Donkey Kong", "Isla DK"),
    (r"^Mario Kart", "Mario Kart", "Reino Champiñón"),
    (r"Street Fighter", "Street Fighter", "Circuito mundial de artes marciales"),
    (r"^Need for Speed", "Need for Speed", "Escena de carreras callejeras"),
]

# Personajes: (nombre, rol, primeraAparicion, patrón de títulos donde aparece)
PERSONAJES = [
    ("Link", "Protagonista", "The Legend of Zelda (1986)", r"^The Legend of Zelda"),
    ("Princesa Zelda", "Personaje central", "The Legend of Zelda (1986)", r"^The Legend of Zelda"),
    ("Ganondorf", "Antagonista", "The Legend of Zelda (1986)", r"^The Legend of Zelda"),
    ("Mario", "Protagonista", "Super Mario Bros. (1985)", r"^Super Mario"),
    ("Bowser", "Antagonista", "Super Mario Bros. (1985)", r"^Super Mario"),
    ("Pikachu", "Compañero icónico", "Pokémon Rojo/Azul (1996)", r"Pokemon|Pok[eé]mon"),
    ("Cloud Strife", "Protagonista", "Final Fantasy VII (1997)", r"Final Fantasy VII"),
    ("Sonic", "Protagonista", "Sonic the Hedgehog (1991)", r"^Sonic"),
    ("Solid Snake", "Protagonista", "Metal Gear (1987)", r"Metal Gear"),
    ("Lara Croft", "Protagonista", "Tomb Raider (1996)", r"^Tomb Raider"),
    ("Master Chief", "Protagonista", "Halo: Combat Evolved (2001)", r"^Halo"),
    ("Kratos", "Protagonista", "God of War (2005)", r"^God of War"),
    ("Geralt de Rivia", "Protagonista", "The Witcher (2007)", r"The Witcher"),
    ("Donkey Kong", "Personaje jugable", "Donkey Kong (1981)", r"^Donkey Kong"),
    ("The Chosen Undead", "Protagonista", "Dark Souls (2011)", r"^Dark Souls$"),
    ("Bearer of the Curse", "Protagonista", "Dark Souls II (2014)", r"^Dark Souls II$"),
    ("The Ashen One", "Protagonista", "Dark Souls III (2016)", r"^Dark Souls III$"),
]

# paisOrigen y anioFundacion de los estudios más representativos (curado)
DEV_INFO = {
    "Nintendo": ("Japón", 1889),
    "FromSoftware": ("Japón", 1986),
    "Capcom": ("Japón", 1979),
    "Konami": ("Japón", 1969),
    "Square Enix": ("Japón", 2003),
    "Sega": ("Japón", 1960),
    "Atlus": ("Japón", 1986),
    "Ubisoft": ("Francia", 1986),
    "Electronic Arts": ("Estados Unidos", 1982),
    "Activision": ("Estados Unidos", 1979),
    "Naughty Dog": ("Estados Unidos", 1984),
    "Valve": ("Estados Unidos", 1996),
    "Blizzard Entertainment": ("Estados Unidos", 1991),
    "BioWare": ("Canadá", 1995),
    "Bungie": ("Estados Unidos", 1991),
    "id Software": ("Estados Unidos", 1991),
    "CD Projekt Red Studio": ("Polonia", 2002),
    "Rockstar North": ("Reino Unido", 1988),
    "Bethesda Game Studios": ("Estados Unidos", 2001),
    "Microsoft Game Studios": ("Estados Unidos", 2000),
    "Sony Computer Entertainment": ("Japón", 1993),
    "Namco Bandai Games": ("Japón", 2005),
}

# sedeCentral de los publicadores más representativos (curado)
PUB_INFO = {
    "Nintendo": "Kioto, Japón",
    "Electronic Arts": "Redwood City, Estados Unidos",
    "Activision": "Santa Mónica, Estados Unidos",
    "Ubisoft": "Montreuil, Francia",
    "Sony Computer Entertainment": "San Mateo, Estados Unidos",
    "Microsoft Game Studios": "Redmond, Estados Unidos",
    "Sega": "Tokio, Japón",
    "Square Enix": "Tokio, Japón",
    "Namco Bandai Games": "Tokio, Japón",
    "Konami": "Tokio, Japón",
    "Capcom": "Osaka, Japón",
    "Take-Two Interactive": "Nueva York, Estados Unidos",
    "THQ": "Agoura Hills, Estados Unidos",
    "Warner Bros. Interactive Entertainment": "Burbank, Estados Unidos",
    "Disney Interactive Studios": "Glendale, Estados Unidos",
}

# Estudios indie (curado: estudios independientes con juegos completos en el dataset)
DEV_INDIE = {
    "Team 17", "Team17", "Frozenbyte", "Number None Inc.", "Re-Logic",
    "ThatGameCompany", "thatgamecompany", "Engine Software", "Mojang",
    "Telltale Games", "Playdead", "The Behemoth", "Supergiant Games",
    "Introversion Software",
}

# Juegos insignia con metadato PARCIAL en vgchartz (pre-Metacritic) que las CQs
# asumen presentes: se fuerzan con desarrollador curado (hecho histórico verificable).
# metacriticScore / ratingESRB quedan vacíos (honesto: no existen).
LANDMARK_DEV = {
    "Super Mario Bros.": "Nintendo",       # 1985
    "The Legend of Zelda": "Nintendo",     # 1986
}

# Juegos de estudios indie con metadato COMPLETO, por debajo del corte por ventas
INDIE_PATRON = r"^Journey$|^Terraria$|^Braid$|^Trine|^Worms"


def _mode(s):
    s = s.dropna()
    return s.mode().iloc[0] if len(s) else None


def _min(s):
    s = s.dropna()
    return s.min() if len(s) else None


def _max(s):
    s = s.dropna()
    return s.max() if len(s) else None


def _sorted_set(s):
    return sorted(set(s.dropna()))


def normaliza_dev(nombre):
    if not isinstance(nombre, str):
        return None
    # crédito principal: vgchartz lista co-desarrollos separados por coma
    # ("Team 17, Two Tribes" → "Team 17"; "Nintendo, Nd Cube" → "Nintendo")
    primario = re.split(r",", nombre)[0].strip()
    return DEV_ALIASES.get(primario, primario)


def derivar_saga(titulo):
    for patron, saga, universo in SAGA_PATTERNS:
        if re.search(patron, titulo, re.IGNORECASE):
            return saga, universo
    return None, None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(RAW)
    n_bruto = len(df)

    # 1) Agregación: 1 juego = 1 fila ------------------------------------------
    juegos = (
        df.groupby("Name", sort=False)
        .agg(
            fechaLanzamiento=("Year_of_Release", _min),
            metacriticScore=("Critic_Score", _max),
            ratingESRB=("Rating", _mode),
            desarrollador=("Developer", _mode),
            publicador=("Publisher", _mode),
            generos=("Genre", _sorted_set),
            plataformas=("Platform", _sorted_set),
            ventas=("Global_Sales", "sum"),
        )
        .reset_index()
        .rename(columns={"Name": "titulo"})
    )

    # 2) Metadato completo a nivel juego ---------------------------------------
    completo = juegos[
        juegos["fechaLanzamiento"].notna()
        & juegos["metacriticScore"].notna()
        & juegos["ratingESRB"].notna()
        & juegos["desarrollador"].notna()
        & juegos["publicador"].notna()
        & (juegos["generos"].str.len() > 0)
    ].copy()

    # 3) Selección: 1500 juegos = base por ventas + tiers forzados ----------------
    #    (landmarks históricos CQ7/CQ9 + indies completos CQ10, documentados)
    objetivo = 1500
    ordenados = completo.sort_values("ventas", ascending=False)

    # 3a) indies completos (CQ10)
    extras_indies = ordenados[
        ordenados["titulo"].str.contains(INDIE_PATRON, case=False, regex=True)
    ].copy()

    # 3b) landmarks con metadato parcial (CQ7/CQ9): salen de `juegos`, no de
    #     `completo`; el desarrollador se cura (hecho histórico verificable)
    faltan_landmarks = [t for t in LANDMARK_DEV if t not in set(ordenados["titulo"])]
    extras_landmarks = juegos[juegos["titulo"].isin(faltan_landmarks)].copy()
    for titulo, dev in LANDMARK_DEV.items():
        extras_landmarks.loc[extras_landmarks["titulo"] == titulo, "desarrollador"] = dev

    extras = pd.concat([extras_indies, extras_landmarks], ignore_index=True)
    extra_nombres = set(extras["titulo"])

    # 3c) base por ventas hasta completar exactamente `objetivo`
    base = ordenados[~ordenados["titulo"].isin(extra_nombres)].head(
        objetivo - len(extras)
    ).copy()
    seleccion = pd.concat([base, extras], ignore_index=True)

    # 4) Normalización de valores ---------------------------------------------
    seleccion["fechaLanzamiento"] = seleccion["fechaLanzamiento"].astype("Int64")
    seleccion["metacriticScore"] = seleccion["metacriticScore"].astype("Int64")
    seleccion["ratingESRB"] = seleccion["ratingESRB"].replace(ESRB_ALIASES)
    seleccion["desarrollador"] = seleccion["desarrollador"].map(normaliza_dev)
    seleccion["publicador"] = seleccion["publicador"].map(
        lambda p: re.sub(r"\s+", " ", p).strip() if isinstance(p, str) else None
    )
    seleccion["generos"] = seleccion["generos"].map(
        lambda gs: sorted({GENERO_MAP[g][0] for g in gs if g in GENERO_MAP})
    )
    seleccion["plataformas"] = seleccion["plataformas"].map(
        lambda ps: sorted({PLATAFORMA_MAP[p][0] for p in ps if p in PLATAFORMA_MAP})
    )
    saga_universo = seleccion["titulo"].map(derivar_saga)
    seleccion["saga"] = [s for s, _ in saga_universo]
    seleccion["universoNarrativo"] = [u for _, u in saga_universo]

    # Regla curada: vgchartz asigna UN solo género (Action) a Zelda, pero la
    # taxonomía moderna (RAWG y tiendas) lo clasifica acción-AVENTURA.
    # Se añade "Aventura" como género secundario para responder la CQ9.
    zelda = seleccion["titulo"].str.match(r"^The Legend of Zelda", na=False)
    seleccion.loc[zelda, "generos"] = seleccion.loc[zelda, "generos"].apply(
        lambda gs: sorted(set(gs) | {"Aventura"})
    )

    # 5) Entidades derivadas ----------------------------------------------------
    generos_df = pd.DataFrame(
        [(nombre, d) for _, (nombre, d) in GENERO_MAP.items()],
        columns=["nombreGenero", "descripcion"],
    )
    plataformas_usadas = sorted(
        {p for ps in seleccion["plataformas"] for p in ps}
    )
    plataformas_df = pd.DataFrame(
        [(p, _fabricante_de(p)) for p in plataformas_usadas],
        columns=["nombrePlataforma", "fabricante"],
    )
    desarrolladores_df = pd.DataFrame(
        sorted(seleccion["desarrollador"].dropna().unique()),
        columns=["nombreEstudio"],
    )
    desarrolladores_df["paisOrigen"] = desarrolladores_df["nombreEstudio"].map(
        lambda d: DEV_INFO.get(d, (None, None))[0]
    )
    desarrolladores_df["anioFundacion"] = desarrolladores_df["nombreEstudio"].map(
        lambda d: DEV_INFO.get(d, (None, None))[1]
    )
    desarrolladores_df["esIndie"] = desarrolladores_df["nombreEstudio"].isin(DEV_INDIE)
    publicadores_df = pd.DataFrame(
        sorted(seleccion["publicador"].dropna().unique()),
        columns=["nombreEmpresa"],
    )
    publicadores_df["sedeCentral"] = publicadores_df["nombreEmpresa"].map(PUB_INFO)
    sagas_df = (
        seleccion.dropna(subset=["saga"])
        .groupby("saga")["universoNarrativo"].first()
        .reset_index()
        .rename(columns={"saga": "nombreSaga"})
    )

    # Personajes y sus apariciones en los juegos seleccionados
    apariciones = []
    for nombre, rol, primera, patron in PERSONAJES:
        titulos = seleccion[seleccion["titulo"].str.contains(
            patron, case=False, regex=True)]["titulo"].tolist()
        for t in titulos:
            apariciones.append({"nombrePersonaje": nombre, "tituloVideojuego": t})
    personajes_df = pd.DataFrame(
        [(n, r, p) for n, r, p, _ in PERSONAJES],
        columns=["nombrePersonaje", "rol", "primeraAparicion"],
    )
    apariciones_df = pd.DataFrame(apariciones)

    # Secuelas: dentro de cada saga, encadenar por fecha de lanzamiento
    secuelas = []
    for saga, grupo in seleccion.dropna(subset=["saga"]).groupby("saga"):
        g = grupo.sort_values("fechaLanzamiento")
        for (_, a), (_, b) in zip(g.iterrows(), g.shift(-1).dropna().iterrows()):
            # evita encadenar juegos del mismo año como "secuela directa"
            if b["fechaLanzamiento"] > a["fechaLanzamiento"]:
                secuelas.append(
                    {"tituloSecuela": b["titulo"], "tituloOriginal": a["titulo"]}
                )
    secuelas_df = pd.DataFrame(secuelas)

    # 6) Salidas ----------------------------------------------------------------
    export = seleccion[[
        "titulo", "fechaLanzamiento", "metacriticScore", "ratingESRB",
        "desarrollador", "publicador", "saga", "generos", "plataformas",
    ]].rename(columns={"titulo": "titulo"})  # columnas = modelo del documento
    export["generos"] = export["generos"].str.join("|")
    export["plataformas"] = export["plataformas"].str.join("|")
    export.to_csv(OUT / "videojuegos.csv", index=False)
    generos_df.to_csv(OUT / "generos.csv", index=False)
    plataformas_df.to_csv(OUT / "plataformas.csv", index=False)
    desarrolladores_df.to_csv(OUT / "desarrolladores.csv", index=False)
    publicadores_df.to_csv(OUT / "publicadores.csv", index=False)
    sagas_df.to_csv(OUT / "sagas.csv", index=False)
    personajes_df.to_csv(OUT / "personajes.csv", index=False)
    apariciones_df.to_csv(OUT / "apariciones.csv", index=False)
    secuelas_df.to_csv(OUT / "secuelas.csv", index=False)

    # 7) Cobertura de las 10 CQs + reporte --------------------------------------
    rpg = export[export["generos"].str.split("|").apply(lambda g: "RPG" in g)]
    cq = {
        "CQ1_RPG_FromSoftware_post2015": {
            "esperado": ["Dark Souls III"],
            "obtenido": rpg[(rpg["desarrollador"] == "FromSoftware")
                            & (rpg["fechaLanzamiento"] > 2015)]["titulo"].tolist(),
        },
        "CQ2_plataformas_Witcher3": {
            "obtenido": export[export["titulo"].str.contains("Witcher 3",
                                                             regex=False)]["plataformas"].tolist(),
        },
        "CQ3_saga_FinalFantasy": {
            "juegos_saga": int((export["saga"] == "Final Fantasy").sum()),
            "personajes_aparecen": int((apariciones_df["nombrePersonaje"]
                                        == "Cloud Strife").sum()),
        },
        "CQ4_publicadores_Nintendo": {
            "nota": "la CQ dice 'Nintendo EPD'; el dataset registra 'Nintendo'",
            "juegos_desarrollados_por_Nintendo": int(
                (export["desarrollador"] == "Nintendo").sum()),
        },
        "CQ5_top5_Estrategia": {
            "obtenido": export[export["generos"].str.split("|")
                                .apply(lambda g: "Estrategia" in g)]
            .nlargest(5, "metacriticScore")[["titulo", "metacriticScore"]]
            .values.tolist(),
        },
        "CQ6_secuelas_DarkSouls": {
            "obtenido": secuelas_df[
                secuelas_df["tituloSecuela"].str.contains("Dark Souls", regex=False)
                | secuelas_df["tituloOriginal"].str.contains("Dark Souls", regex=False)
            ].values.tolist(),
        },
        "CQ7_primer_SuperMario": {
            "obtenido": export[export["saga"] == "Super Mario"]
            ["fechaLanzamiento"].min(),
        },
        "CQ8_dev_PC_y_consola_Nintendo": {
            "nota": "la CQ pide 'Nintendo Switch' (no existe: dataset corta en "
                    "dic-2016, la Switch salió en marzo 2017); se verifica con Wii U",
        },
        "CQ9_Aventura_con_Link": {
            "obtenido": export[(export["generos"].str.split("|")
                                 .apply(lambda g: "Aventura" in g))
                                & (export["titulo"].isin(
                                    apariciones_df[apariciones_df["nombrePersonaje"]
                                                  == "Link"]["tituloVideojuego"]))]
            ["titulo"].tolist(),
        },
        "CQ10_plataformas_indie": {
            "estudios_indie": sorted(desarrolladores_df.loc[
                desarrolladores_df["esIndie"], "nombreEstudio"]),
            "juegos_indie": int(
                export["desarrollador"].isin(
                    desarrolladores_df.loc[desarrolladores_df["esIndie"],
                                           "nombreEstudio"]).sum()),
            "plataformas_soportadas": sorted({
                p for ps in export[export["desarrollador"].isin(
                    desarrolladores_df.loc[desarrolladores_df["esIndie"],
                                           "nombreEstudio"])]["plataformas"]
                for p in ps.split("|")
            }),
        },
    }

    reporte = {
        "filas_brutas": n_bruto,
        "juegos_unicos": int(juegos.shape[0]),
        "juegos_completos": int(len(completo)),
        "juegos_seleccionados": int(len(export)),
        "generos": int(generos_df.shape[0]),
        "plataformas": int(plataformas_df.shape[0]),
        "desarrolladores": int(desarrolladores_df.shape[0]),
        "publicadores": int(publicadores_df.shape[0]),
        "sagas": int(sagas_df.shape[0]),
        "personajes": int(personajes_df.shape[0]),
        "apariciones": int(apariciones_df.shape[0]),
        "secuelas": int(secuelas_df.shape[0]),
        "desarrolladores_sin_pais": int(desarrolladores_df["paisOrigen"].isna().sum()),
        "cobertura_CQs": cq,
        "limitaciones_documentadas": [
            "CQ4: 'Nintendo EPD' no existe como tal en el dataset de 2016; "
            "se registra 'Nintendo'. Se recomienda alias OWL (sameAs) o reformular.",
            "CQ8: 'Nintendo Switch' ausente (dataset hasta dic-2016). Reformular "
            "a 'PC y Wii U' o enriquecer luego con la API de RAWG.",
            "paisOrigen/anioFundacion/sedeCentral solo para estudios top (curado).",
            "Personajes y sagas: derivación por patrones + enriquecimiento curado "
            "para cubrir las CQs; vgchartz no trae esa información.",
        ],
    }
    def _json_default(o):
        return o.item() if hasattr(o, "item") else str(o)

    with open(OUT / "reporte_fase2.json", "w", encoding="utf8") as f:
        json.dump(reporte, f, ensure_ascii=False, indent=2, default=_json_default)

    print(json.dumps(reporte, ensure_ascii=False, indent=2, default=_json_default))
    print(f"\n✅ Fase 2 completa → {OUT}")


def _fabricante_de(nombre):
    for _, (canonico, fab) in PLATAFORMA_MAP.items():
        if canonico == nombre:
            return fab
    return None


if __name__ == "__main__":
    main()
