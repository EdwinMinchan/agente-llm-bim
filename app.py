"""Interfaz de chat del prototipo.

Uso:  streamlit run app.py
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import streamlit as st

from bim_agente import herramientas
from bim_agente.agente import AgenteBIM
from bim_agente.config import Config
from bim_agente.linea_base import LineaBase

st.set_page_config(page_title="Consultas BIM", page_icon="🏗️", layout="wide")
st.title("Consultas en lenguaje natural sobre modelos BIM")

CONDICIONES = {
    "C3 · Agente completo (glosario y verificador)": "C3",
    "C2 · Agente con glosario, sin verificador": "C2",
    "C1 · Agente sin glosario ni verificador": "C1",
    "C0 · Línea base estática (una sola pasada)": "C0",
}

with st.sidebar:
    st.header("Modelo IFC")
    subido = st.file_uploader("Archivo .ifc", type=["ifc"])
    ruta_texto = st.text_input("o ruta en el disco", value="datos/demo.ifc")
    st.header("Configuración")
    condicion = CONDICIONES[st.selectbox("Condición", list(CONDICIONES))]
    cfg_base = Config()
    modelo = st.text_input("Modelo LLM", value=cfg_base.modelo)
    base_url = st.text_input("Servidor (API compatible con OpenAI)", value=cfg_base.base_url)
    if st.button("Borrar conversación"):
        st.session_state.pop("chat", None)

# El archivo subido se guarda una vez en una carpeta temporal de la sesión.
if subido is not None:
    carpeta = Path(st.session_state.setdefault("tmp", tempfile.mkdtemp(prefix="bim_")))
    ruta = carpeta / subido.name
    if not ruta.exists() or ruta.stat().st_size != subido.size:
        ruta.write_bytes(subido.getbuffer())
    ruta_ifc = str(ruta)
else:
    ruta_ifc = ruta_texto

try:
    resumen = herramientas.resumen_modelo(ruta_ifc)
except Exception as e:  # archivo inexistente o dañado
    st.warning(f"No se pudo abrir el modelo: {e}")
    st.stop()

with st.sidebar:
    st.caption(f"Esquema {resumen['esquema']} · {len(resumen['niveles'])} niveles · "
               f"{sum(resumen['elementos_por_tipo'].values())} elementos")


def mostrar(r: dict) -> None:
    (st.warning if r["abstencion"] else st.markdown)(r["texto"])
    if r["global_ids"]:
        with st.expander(f"Elementos citados ({len(r['global_ids'])} GlobalId)"):
            st.code("\n".join(r["global_ids"]))
    if r["pasos"]:
        with st.expander(f"Evidencia: {len(r['pasos'])} pasos ejecutados"):
            for i, p in enumerate(r["pasos"], 1):
                fallo = p["tipo"] == "codigo" and not p["ok"]
                st.markdown(f"**Paso {i} · {p['tipo']}**" + (" · error" if fallo else ""))
                st.code(p["entrada"], language="python" if p["tipo"] == "codigo" else "text")
                st.code(p["salida"] or "(sin salida)", language="text")
    for m in r["motivos"]:
        st.caption(f"Verificador: {m}")
    estado = "verificada" if r["verificada"] else "sin verificar"
    st.caption(f"{r['condicion']} · {estado} · {r['llamadas_llm']} llamadas al LLM · "
               f"{r['tokens']} tokens · {r['segundos']} s")


chat = st.session_state.setdefault("chat", [])
for turno in chat:
    with st.chat_message(turno["rol"]):
        st.markdown(turno["texto"]) if turno["rol"] == "user" else mostrar(turno["respuesta"])

pregunta = st.chat_input("Escribe tu consulta sobre el modelo, en español")
if pregunta:
    chat.append({"rol": "user", "texto": pregunta})
    with st.chat_message("user"):
        st.markdown(pregunta)
    with st.chat_message("assistant"):
        with st.spinner("Explorando el modelo..."):
            try:
                if condicion == "C0":
                    sistema = LineaBase(Config(modelo=modelo, base_url=base_url))
                else:
                    sistema = AgenteBIM(Config.condicion(condicion, modelo=modelo, base_url=base_url))
                r = {**sistema.consultar(pregunta, ruta_ifc).como_dict(), "condicion": condicion}
            except Exception as e:
                st.error(f"No se pudo consultar el LLM en {base_url}: {e}")
                st.stop()
        mostrar(r)
    chat.append({"rol": "assistant", "respuesta": r})
