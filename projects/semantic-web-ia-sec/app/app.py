#!/usr/bin/env python3
"""
FASE 7 — Interfaz web interactiva (documento: semana 7)
========================================================
Streamlit + chatbot sobre el pipeline Text-to-Cypher + grafo Pyvis.
"""
import re
import sys
import tempfile
import urllib.request
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "pipeline"))
sys.path.insert(0, str(BASE / "etl"))

from text2cypher import MODEL, consultar  # noqa: E402
from fase5_carga_neo4j import cypher_rows  # noqa: E402

st.set_page_config(page_title="Grafo de Videojuegos · QA Semántico",
                   page_icon="🎮", layout="centered")

# propiedades clave por label (para localizar resultados en el grafo)
PROPS = [("Videojuego", "titulo"), ("Saga", "nombreSaga"),
         ("Personaje", "nombrePersonaje"), ("Desarrollador", "nombreEstudio"),
         ("Plataforma", "nombrePlataforma"), ("Genero", "nombreGenero"),
         ("Publicador", "nombreEmpresa")]
COLORES = {"Videojuego": "#4e79a7", "Genero": "#59a14f",
           "Desarrollador": "#f28e2b", "Publicador": "#76b7b2",
           "Plataforma": "#b07aa1", "Personaje": "#edc948",
           "Saga": "#e15759", "EstudioIndie": "#9c755f"}
CQS_EJEMPLO = [
    "¿Qué juegos RPG fueron desarrollados por FromSoftware tras 2015?",
    "¿En qué plataformas está disponible 'The Witcher 3'?",
    "¿Qué personajes pertenecen a la saga 'Final Fantasy' y en qué juegos aparecen?",
    "¿Cuáles son los 5 mejores juegos en Metacritic del género Estrategia?",
    "¿Qué juegos son secuelas directas dentro de la saga 'Dark Souls'?",
    "¿En qué año se lanzó el primer juego de la saga 'Super Mario'?",
    "¿Qué juegos comparten género Aventura y cuentan con el personaje Link?",
    "¿Qué plataformas soportan videojuegos de estudios Indie?",
]


@st.cache_data(ttl=30, show_spinner=False)
def ping_stack():
    try:
        cypher_rows("MATCH (n) RETURN count(n) AS n")
        juegos = cypher_rows("MATCH (n:Videojuego) RETURN count(n) AS n")[0]["n"]
        neo = f"✅ Neo4j · {juegos} juegos"
    except Exception:
        neo = "❌ Neo4j no responde"
    try:
        with urllib.request.urlopen("http://localhost:11434/api/tags",
                                    timeout=5) as r:
            import json as _json
            modelos = [m["name"] for m in _json.loads(r.read())["models"]]
        ollama = f"✅ Ollama · {', '.join(modelos)}"
    except Exception:
        ollama = "❌ Ollama no responde"
    return neo, ollama


def subgrafo_pyvis(filas, max_semillas=8, max_vecinos=12):
    """Localiza los valores devueltos en el grafo y dibuja su vecindad."""
    valores = [str(v) for fila in filas for v in fila.values()]
    semillas = []
    vistos = set()
    for valor in valores:
        if valor in vistos or not valor.strip():
            continue
        vistos.add(valor)
        if len(semillas) >= max_semillas:
            break
        for label, prop in PROPS:
            n = cypher_rows(
                f"MATCH (n:{label} {{{prop}: $v}}) RETURN count(n) AS n",
                {"v": valor})[0]["n"]
            if n == 1:
                semillas.append((label, prop, valor))
                break
    if not semillas:
        return None

    net = Network(height="430px", directed=True, bgcolor="#0e1117",
                  font_color="#e0e0e0")
    nodos_agregados = set()
    for label, prop, valor in semillas:
        sid = f"{label}|{valor}"
        if sid not in nodos_agregados:
            net.add_node(sid, label=valor, color=COLORES[label],
                         size=22, title=f"{label}: {valor}")
            nodos_agregados.add(sid)
        vecinos = cypher_rows(
            f"MATCH (n:{label} {{{prop}: $v}})-[r]-(x) "
            f"RETURN type(r) AS rel, labels(x) AS lx, "
            f"coalesce(x.titulo, x.nombreGenero, x.nombreEstudio, "
            f"x.nombreEmpresa, x.nombrePlataforma, x.nombreSaga, "
            f"x.nombrePersonaje, '') AS nombre LIMIT {max_vecinos}",
            {"v": valor})
        for fila in vecinos:
            xl = fila["lx"][0]
            xid = f"{xl}|{fila['nombre']}"
            if xid not in nodos_agregados:
                net.add_node(xid, label=fila["nombre"],
                             color=COLORES.get(xl, "#999999"), size=12,
                             title=f"{xl}: {fila['nombre']}")
                nodos_agregados.add(xid)
            net.add_edge(sid, xid, label=fila["rel"], arrows="to",
                         color="#555555", font={"size": 9})

    # las relaciones APARECE_EN van personaje→juego: arista hacia la semilla
    net.repulsion(node_distance=140, spring_length=110)
    archivo = tempfile.NamedTemporaryFile(suffix=".html", delete=False,
                                          dir="/tmp/opencode")
    net.save_graph(archivo.name)
    return open(archivo.name, encoding="utf8").read()


# ------------------------------------------- respuesta en lenguaje natural
HUMANIZA = {
    "metacriticScore": "Metacritic", "metacritic": "Metacritic",
    "score": "Metacritic", "titulo": "título", "titulo1": "juego",
    "titulo2": "relacionado con", "secuela": "secuela",
    "original": "precedido por", "fechaLanzamiento": "año de lanzamiento",
    "anio": "año", "ratingESRB": "clasificación ESRB",
    "nombreGenero": "género", "genero": "género",
    "nombrePlataforma": "plataforma", "plataforma": "plataforma",
    "plataformas": "plataformas", "nombreEstudio": "estudio",
    "estudio": "estudio", "nombreEmpresa": "publicador",
    "publicador": "publicador", "nombreSaga": "saga", "saga": "saga",
    "nombrePersonaje": "personaje", "personaje": "personaje",
}


def respuesta_nl(resultado):
    """Respuesta en español, determinista, desde los datos (sin más LLM)."""
    filas, cols = resultado["filas"], resultado["columnas"]
    if not filas:
        return None
    m = re.search(r"'([^']+)'", resultado["cypher"] or "")
    sujeto = m.group(1) if m else None
    if len(filas) == 1 and len(cols) == 1:
        col = HUMANIZA.get(cols[0], cols[0])
        val = filas[0][cols[0]]
        if sujeto and str(sujeto).lower() not in str(val).lower():
            return f"**{sujeto}** → {col}: **{val}**"
        return f"**{col}: {val}**"
    lineas = []
    for fila in filas[:8]:
        partes = [f"**{fila[c]}**" if i == 0 else
                  f"{HUMANIZA.get(c, c)}: {fila[c]}"
                  for i, c in enumerate(cols) if fila.get(c) is not None]
        lineas.append(" · ".join(partes))
    extra = f"\n- …y {len(filas) - 8} más." if len(filas) > 8 else ""
    cab = f"**{len(filas)} resultado(s)"
    if sujeto:
        cab += f" sobre *{sujeto}*"
    return cab + ":**\n" + "\n".join(f"- {l}" for l in lineas) + extra


def render_asistente(pregunta, resultado, vivo=True):
    """Render común: respuesta NL primero; detalles y grafo, en desplegables."""
    if resultado.get("fuera_de_alcance"):
        # negativa honesta del modelo: la pregunta cae fuera del esquema
        st.info(resultado["fuera_de_alcance"])
        st.caption("Sobre lo que sí puedo responder: Metacritic, año de "
                   "lanzamiento, clasificación ESRB, géneros, plataformas, "
                   "desarrolladores, publicadores, sagas, personajes y "
                   "secuelas — y sus relaciones.")
        return
    nl = respuesta_nl(resultado)
    if nl:
        st.markdown(nl)
    else:
        # distinguir "el dato no existe en el grafo" de "reformula"
        m = re.search(r"'([^']+)'", resultado["cypher"] or "")
        entidad = m.group(1) if m else None
        if resultado.get("sugerencias"):
            st.markdown("No encontré esa entidad. ¿Quisiste decir: "
                        + " · ".join(f"**{s}**"
                                     for s in resultado["sugerencias"]) + "?")
        elif entidad:
            st.info(f"El grafo no tiene datos para esa consulta sobre "
                    f"**{entidad}** — la entidad existe, pero es posible que "
                    f"esa relación no esté registrada en los datos "
                    f"(p. ej., sin personajes asociados). Prueba con otra "
                    f"propiedad o reformula.")
        else:
            st.warning("La consulta se ejecutó pero no devolvió filas. "
                       "Prueba a reformular la pregunta.")
        return
    if vivo and resultado.get("correccion"):
        st.caption(f"🔎 {resultado['correccion']}")
    with st.expander("🛠️ Detalles técnicos — Cypher generado y validación"):
        st.markdown(f"`Cypher` · intento {resultado['intentos']} · "
                    f"LLM {resultado['t_llm']:.1f}s · "
                    f"Neo4j {resultado['t_db'] * 1000:.0f} ms")
        if resultado.get("rechazos"):
            st.markdown("**Intentos auto-corregidos por el escudo:**")
            for motivo in resultado["rechazos"]:
                st.warning(motivo)
        st.code(resultado["cypher"], language="cypher")
        st.dataframe(resultado["filas"], width="stretch")
    try:
        html = subgrafo_pyvis(resultado["filas"])
    except Exception as e:  # la viz nunca debe tumbar el chat
        html = None
        st.caption(f"vista de grafo no disponible ({e})")
    if html:
        with st.expander("🕸️ Ver el subgrafo interactivo (Pyvis)",
                         expanded=len(resultado["filas"]) > 4):
            components.html(html, height=450)


# ---------------------------------------------------------------- UI
st.title("🎮 Grafo de Conocimiento de Videojuegos")
st.caption("Web Semántica + LLM local · pregunta en lenguaje natural → "
           "**qwen2.5-coder:3b** traduce a Cypher → se valida → se ejecuta "
           "en Neo4j · RAG estructurado sin alucinaciones")

with st.sidebar:
    st.header("⚙️ Stack local")
    neo, ollama = ping_stack()
    st.markdown(f"- {neo}\n- {ollama}")
    st.markdown("**Escudo anti-alucinaciones** (cada consulta pasa por):")
    st.markdown("1. Lint sintáctico (anti-Mongo/SQL)\n"
                "2. Lint topológico (relaciones imposibles)\n"
                "3. Lint de fidelidad (filtros inventados)\n"
                "4. `EXPLAIN` en Neo4j + reintento con feedback")
    st.divider()
    st.markdown("**Preguntas objetivo del proyecto**")
    for cq in CQS_EJEMPLO:
        if st.button(cq, key=cq, width="stretch",
                     type="secondary"):
            st.session_state["pendiente"] = cq

if "historial" not in st.session_state:
    st.session_state["historial"] = []

# procesar pregunta pendiente (botones CQ)
if "pendiente" in st.session_state:
    pregunta = st.session_state.pop("pendiente")
else:
    pregunta = None

pregunta_chat = st.chat_input("Pregunta sobre los 1.500 juegos…")
if pregunta_chat:
    pregunta = pregunta_chat

if pregunta:
    with st.chat_message("user"):
        st.write(pregunta)
    with st.chat_message("assistant"):
        with st.spinner(f"🧠 {MODEL} traduciendo a Cypher…"):
            resultado = consultar(pregunta)
        render_asistente(pregunta, resultado)
    st.session_state["historial"].append((pregunta, resultado))
    ya_renderizada = True
else:
    ya_renderizada = False

# re-render del historial (evitando duplicar la entrada recién dibujada)
resto = (st.session_state["historial"][:-1] if ya_renderizada
         else st.session_state["historial"])
for pregunta, resultado in resto:
    with st.chat_message("user"):
        st.write(pregunta)
    with st.chat_message("assistant"):
        render_asistente(pregunta, resultado, vivo=False)
