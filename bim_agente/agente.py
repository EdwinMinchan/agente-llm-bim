"""Orquestador del agente: ciclo de razonamiento, acción y observación (CodeAct).

El grafo de LangGraph tiene cuatro nodos:

    preparar  -> arma el contexto: resumen del modelo y conocimiento recuperado
    orquestar -> el LLM decide: ejecutar código, consultar el glosario o responder
    ejecutar  -> corre el código en el entorno aislado y devuelve la observación
    verificar -> contrasta la respuesta con la evidencia: entregar, reintentar o abstenerse
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from . import entorno, herramientas
from .config import Config
from .glosario import BaseConocimiento
from .llm import LLM, ClienteLLM
from .verificador import verificar

SISTEMA = """Eres un agente que responde consultas en español sobre un modelo BIM en formato IFC.
No conoces de antemano cómo está organizado el modelo: debes explorarlo con código y responder \
solo con lo que observes.

En cada turno responde con UNA sola de estas acciones:

1. Código para explorar el modelo, en un bloque ```python. Se ejecuta con IfcOpenShell y recibirás \
lo que imprima. Ya están definidos:
   - model: el archivo IFC abierto (solo lectura).
   - ue: ifcopenshell.util.element; uu: ifcopenshell.util.unit.
   - nivel_de(elemento): nombre del nivel que contiene al elemento.
   - psets(elemento): diccionario {{conjunto: {{propiedad: valor}}}}, incluye lo heredado del tipo.
   Usa print para todo lo que necesites ver, incluidos los GlobalId de los elementos relevantes.
{accion_glosario}
{n_final}. La respuesta final, en un bloque ```json con esta forma:
   {{"respuesta": "texto en español, con unidades", "valor": <número, texto o null>,
     "global_ids": ["..."], "abstencion": false}}

Reglas:
- Primero explora: revisa los nombres reales de niveles, conjuntos y propiedades de ESTE modelo. \
Un mismo dato puede tener nombres distintos (estándar, personalizado o en otro idioma).
- La respuesta final debe salir de resultados que ya ejecutaste. No estimes ni deduzcas valores.
- Cita en "global_ids" los elementos que sustentan la respuesta.
- Si el dato no existe en el modelo, responde con "abstencion": true, "valor": null, y explica \
qué buscaste. No inventes.
- No modifiques el modelo ni escribas archivos."""

ACCION_GLOSARIO = """
2. Una consulta al glosario BIM español–inglés y a las notas de IFC, en un bloque ```glosario \
con los términos a buscar.
"""

_BLOQUE = re.compile(r"```(\w*)[ \t]*\n(.*?)```", re.S)


class Estado(TypedDict, total=False):
    pregunta: str
    ruta_ifc: str
    mensajes: list[dict[str, str]]
    pasos: int
    reintentos: int
    tokens: int
    evidencias: list[dict[str, Any]]
    accion: str
    contenido: Any
    motivos: list[str]
    respuesta: dict[str, Any]


@dataclass
class Respuesta:
    texto: str
    valor: Any = None
    global_ids: list[str] = field(default_factory=list)
    abstencion: bool = False
    verificada: bool = False
    motivos: list[str] = field(default_factory=list)
    pasos: list[dict[str, Any]] = field(default_factory=list)
    llamadas_llm: int = 0
    tokens: int = 0
    segundos: float = 0.0

    def como_dict(self) -> dict[str, Any]:
        return asdict(self)


def interpretar(texto: str) -> tuple[str, Any]:
    """Clasifica la salida del LLM: ('codigo', str), ('glosario', str), ('final', dict) o ('invalida', None).

    Si hay código y respuesta final en el mismo turno, gana el código: una respuesta
    escrita antes de ver el resultado no tiene sustento.
    """
    bloques = _BLOQUE.findall(texto)
    for lenguaje, cuerpo in bloques:
        if lenguaje.lower() in ("python", "py"):
            return "codigo", cuerpo.strip()
    for lenguaje, cuerpo in bloques:
        if lenguaje.lower() == "glosario":
            return "glosario", cuerpo.strip()
    candidatos = [c for lang, c in bloques if lang.lower() in ("json", "")]
    candidatos.append(texto)
    for c in candidatos:
        obj = _json_final(c)
        if obj is not None:
            return "final", obj
    return "invalida", None


def _json_final(texto: str) -> dict | None:
    inicio, fin = texto.find("{"), texto.rfind("}")
    if inicio == -1 or fin <= inicio:
        return None
    try:
        obj = json.loads(texto[inicio : fin + 1])
    except json.JSONDecodeError:
        return None
    if isinstance(obj, dict) and "respuesta" in obj:
        obj.setdefault("valor", None)
        obj.setdefault("abstencion", False)
        ids = obj.get("global_ids") or []
        obj["global_ids"] = [str(g) for g in ids] if isinstance(ids, list) else []
        return obj
    return None


class AgenteBIM:
    def __init__(self, cfg: Config | None = None, llm: LLM | None = None,
                 conocimiento: BaseConocimiento | None = None):
        self.cfg = cfg or Config()
        self.llm = llm or ClienteLLM(self.cfg)
        self.kb = (conocimiento or BaseConocimiento()) if self.cfg.usar_glosario else None
        self._grafo = self._construir()

    # ------------------------------------------------------------------ nodos
    def _preparar(self, s: Estado) -> Estado:
        resumen = herramientas.resumen_modelo(s["ruta_ifc"])
        sistema = SISTEMA.format(
            accion_glosario=ACCION_GLOSARIO if self.kb else "",
            n_final=3 if self.kb else 2,
        )
        partes = [f"Resumen del modelo:\n{json.dumps(resumen, ensure_ascii=False, indent=1)}"]
        if self.kb:
            contexto = self.kb.contexto(s["pregunta"], self.cfg.k_glosario)
            if contexto:
                partes.append(f"Conocimiento recuperado para esta consulta:\n{contexto}")
        partes.append(f"Consulta del usuario: {s['pregunta']}")
        return {
            "mensajes": [
                {"role": "system", "content": sistema},
                {"role": "user", "content": "\n\n".join(partes)},
            ],
            "pasos": 0, "reintentos": 0, "tokens": 0, "evidencias": [], "motivos": [],
        }

    def _orquestar(self, s: Estado) -> Estado:
        texto, tokens = self.llm.chat(s["mensajes"])
        accion, contenido = interpretar(texto)
        mensajes = s["mensajes"] + [{"role": "assistant", "content": texto}]
        if accion == "glosario" and not self.kb:
            accion = "invalida"
        if accion == "invalida":
            mensajes.append({
                "role": "user",
                "content": "No pude interpretar tu turno. Responde con un bloque ```python para "
                           "explorar el modelo o con un bloque ```json con la respuesta final.",
            })
        return {
            "mensajes": mensajes, "accion": accion, "contenido": contenido,
            "pasos": s["pasos"] + 1, "tokens": s["tokens"] + tokens,
        }

    def _ejecutar(self, s: Estado) -> Estado:
        if s["accion"] == "glosario":
            hallado = self.kb.contexto(s["contenido"], self.cfg.k_glosario) or "Sin coincidencias en el glosario."
            evidencia = {"tipo": "glosario", "entrada": s["contenido"], "salida": hallado, "ok": False}
            observacion = f"Glosario:\n{hallado}"
        else:
            r = entorno.ejecutar(s["contenido"], s["ruta_ifc"], self.cfg.timeout_codigo, self.cfg.max_salida)
            evidencia = {
                "tipo": "codigo", "entrada": s["contenido"], "ok": r.ok,
                "salida": r.salida if r.ok else r.error, "truncado": r.truncado,
            }
            observacion = f"Resultado de la ejecución:\n{r.como_observacion()}"
        return {
            "evidencias": s["evidencias"] + [evidencia],
            "mensajes": s["mensajes"] + [{"role": "user", "content": observacion}],
        }

    def _verificar(self, s: Estado) -> Estado:
        propuesta = s["contenido"]
        if not self.cfg.usar_verificador:
            return {"respuesta": {**propuesta, "verificada": False, "motivos": []}}
        juez = self.llm if self.cfg.verificador_llm else None
        v = verificar(propuesta, s["evidencias"], s["ruta_ifc"], s["pregunta"], juez)
        if v.aprobado:
            return {"respuesta": {**propuesta, "verificada": True, "motivos": []}}
        if s["reintentos"] >= self.cfg.max_reintentos:
            return {"respuesta": self._abstencion(
                "No se pudo sustentar una respuesta con la evidencia obtenida del modelo.", v.motivos)}
        aviso = ("El verificador no aprobó la respuesta:\n- " + "\n- ".join(v.motivos) +
                 "\nCorrige con más exploración del modelo, o abstente si el dato no existe.")
        return {
            "reintentos": s["reintentos"] + 1, "motivos": v.motivos,
            "mensajes": s["mensajes"] + [{"role": "user", "content": aviso}],
        }

    def _agotado(self, s: Estado) -> Estado:
        return {"respuesta": self._abstencion(
            f"No se alcanzó una respuesta en {self.cfg.max_pasos} pasos.", s.get("motivos", []))}

    @staticmethod
    def _abstencion(texto: str, motivos: list[str]) -> dict[str, Any]:
        return {"respuesta": texto, "valor": None, "global_ids": [], "abstencion": True,
                "verificada": True, "motivos": motivos}

    # ------------------------------------------------------------------ grafo
    def _tras_orquestar(self, s: Estado) -> str:
        if s["accion"] == "final":
            return "verificar"
        if s["pasos"] >= self.cfg.max_pasos:
            return "agotado"
        return "orquestar" if s["accion"] == "invalida" else "ejecutar"

    def _tras_verificar(self, s: Estado) -> str:
        if "respuesta" in s:
            return "fin"
        return "agotado" if s["pasos"] >= self.cfg.max_pasos else "orquestar"

    def _construir(self):
        g = StateGraph(Estado)
        g.add_node("preparar", self._preparar)
        g.add_node("orquestar", self._orquestar)
        g.add_node("ejecutar", self._ejecutar)
        g.add_node("verificar", self._verificar)
        g.add_node("agotado", self._agotado)
        g.add_edge(START, "preparar")
        g.add_edge("preparar", "orquestar")
        g.add_conditional_edges("orquestar", self._tras_orquestar,
                                {"verificar": "verificar", "ejecutar": "ejecutar",
                                 "orquestar": "orquestar", "agotado": "agotado"})
        g.add_edge("ejecutar", "orquestar")
        g.add_conditional_edges("verificar", self._tras_verificar,
                                {"fin": END, "orquestar": "orquestar", "agotado": "agotado"})
        g.add_edge("agotado", END)
        return g.compile()

    # ------------------------------------------------------------------ API
    def consultar(self, pregunta: str, ruta_ifc: str) -> Respuesta:
        """Responde una consulta sobre el archivo IFC indicado."""
        inicio = time.time()
        herramientas.abrir(ruta_ifc)  # falla pronto si el archivo no existe
        final = self._grafo.invoke(
            {"pregunta": pregunta, "ruta_ifc": str(ruta_ifc)},
            config={"recursion_limit": 4 * self.cfg.max_pasos + 20},
        )
        r = final["respuesta"]
        return Respuesta(
            texto=str(r.get("respuesta", "")), valor=r.get("valor"),
            global_ids=list(r.get("global_ids") or []), abstencion=bool(r.get("abstencion")),
            verificada=bool(r.get("verificada")), motivos=list(r.get("motivos") or []),
            pasos=final.get("evidencias", []), llamadas_llm=final.get("pasos", 0),
            tokens=final.get("tokens", 0), segundos=round(time.time() - inicio, 2),
        )
