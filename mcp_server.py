"""Servidor MCP que expone las herramientas IFC del prototipo.

Permite usar las mismas herramientas desde cualquier cliente MCP (por ejemplo, la
aplicación de escritorio de un asistente) sin modificar el agente.

Uso:  python mcp_server.py            (transporte stdio)
"""
from __future__ import annotations

from typing import Any

try:  # SDK de MCP 2.x
    from mcp.server.mcpserver import MCPServer as _Servidor
except ImportError:  # SDK de MCP 1.x
    from mcp.server.fastmcp import FastMCP as _Servidor

from bim_agente import entorno, herramientas
from bim_agente.glosario import BaseConocimiento

servidor = _Servidor(
    "bim-ifc",
    instructions="Herramientas de solo lectura para consultar modelos BIM en formato IFC.",
)
_kb = BaseConocimiento()


@servidor.tool()
def resumen_modelo(ruta_ifc: str) -> dict[str, Any]:
    """Esquema, proyecto, niveles con su elevación y número de elementos por tipo."""
    return herramientas.resumen_modelo(ruta_ifc)


@servidor.tool()
def buscar_elementos(ruta_ifc: str, tipo: str, nivel: str | None = None,
                     nombre_contiene: str | None = None, limite: int = 100) -> dict[str, Any]:
    """Elementos de una clase IFC (por ejemplo IfcDoor), filtrados por nivel y por nombre."""
    return herramientas.buscar_elementos(ruta_ifc, tipo, nivel, nombre_contiene, limite)


@servidor.tool()
def leer_propiedades(ruta_ifc: str, global_id: str) -> dict[str, Any]:
    """Atributos, nivel, tipo, material y conjuntos de propiedades de un elemento."""
    return herramientas.leer_propiedades(ruta_ifc, global_id)


@servidor.tool()
def listar_propiedades(ruta_ifc: str, tipo: str) -> dict[str, Any]:
    """Conjuntos y propiedades que existen en el modelo para una clase IFC, con su frecuencia."""
    return herramientas.listar_propiedades(ruta_ifc, tipo)


@servidor.tool()
def ejecutar_codigo(ruta_ifc: str, codigo: str) -> dict[str, Any]:
    """Ejecuta código Python de solo lectura con IfcOpenShell. `model` es el archivo abierto;
    también están definidos ue, uu, nivel_de(elemento) y psets(elemento). Use print."""
    r = entorno.ejecutar(codigo, ruta_ifc)
    return {"ok": r.ok, "salida": r.salida, "error": r.error, "truncado": r.truncado}


@servidor.tool()
def consultar_glosario(terminos: str, k: int = 6) -> str:
    """Busca términos de obra en español en el glosario BIM español–inglés y en las notas de IFC."""
    return _kb.contexto(terminos, k) or "Sin coincidencias."


if __name__ == "__main__":
    servidor.run()
