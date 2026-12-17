"""Agente basado en LLM para consultas en lenguaje natural sobre modelos BIM (IFC).

Las clases del agente se importan bajo demanda, de modo que las herramientas
(herramientas, entorno, glosario) se pueden usar sin instalar LangGraph ni OpenAI.
"""

__all__ = ["Config", "AgenteBIM", "Respuesta"]


def __getattr__(nombre):
    if nombre == "Config":
        from .config import Config
        return Config
    if nombre in ("AgenteBIM", "Respuesta"):
        from . import agente
        return getattr(agente, nombre)
    raise AttributeError(f"module 'bim_agente' has no attribute {nombre!r}")
