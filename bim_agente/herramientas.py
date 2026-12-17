"""Herramientas de solo lectura sobre un archivo IFC.

Son funciones puras: reciben la ruta del archivo y devuelven datos serializables.
El servidor MCP (mcp_server.py) y el agente usan estas mismas funciones.
"""
from __future__ import annotations

import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any

import ifcopenshell
import ifcopenshell.util.element as ue


@lru_cache(maxsize=4)
def _abrir(ruta: str, _mtime: float) -> ifcopenshell.file:
    return ifcopenshell.open(ruta)


def abrir(ruta: str | Path) -> ifcopenshell.file:
    """Abre el modelo (con caché por ruta y fecha de modificación)."""
    p = Path(ruta).resolve()
    if not p.exists():
        raise FileNotFoundError(f"No existe el archivo IFC: {p}")
    return _abrir(str(p), p.stat().st_mtime)


def _norm(texto: str | None) -> str:
    t = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower().strip()


def _nivel(elemento) -> str | None:
    """Nombre del nivel del elemento. Sube por la estructura espacial hasta el
    IfcBuildingStorey: los espacios se agregan al nivel (IfcRelAggregates) en lugar
    de estar contenidos en él, y un elemento puede estar contenido en un espacio."""
    cont = ue.get_container(elemento) or ue.get_aggregate(elemento)
    while cont is not None and not cont.is_a("IfcBuildingStorey"):
        cont = ue.get_aggregate(cont)
    return cont.Name if cont is not None else None


def _limpio(psets: dict[str, dict]) -> dict[str, dict]:
    """Quita la clave interna 'id' que añade IfcOpenShell a cada conjunto."""
    return {n: {k: v for k, v in p.items() if k != "id"} for n, p in psets.items()}


def resumen_modelo(ruta: str) -> dict[str, Any]:
    """Esquema, proyecto, niveles y número de elementos por tipo."""
    m = abrir(ruta)
    proyectos = m.by_type("IfcProject")
    niveles = sorted(m.by_type("IfcBuildingStorey"), key=lambda n: (n.Elevation or 0.0))
    conteo = Counter(e.is_a() for e in m.by_type("IfcElement"))
    return {
        "esquema": m.schema,
        "proyecto": proyectos[0].Name if proyectos else None,
        "niveles": [
            {"nombre": n.Name, "elevacion": n.Elevation, "global_id": n.GlobalId} for n in niveles
        ],
        "elementos_por_tipo": dict(conteo.most_common()),
        "espacios": len(m.by_type("IfcSpace")),
    }


def buscar_elementos(
    ruta: str,
    tipo: str,
    nivel: str | None = None,
    nombre_contiene: str | None = None,
    limite: int = 100,
) -> dict[str, Any]:
    """Elementos de una clase IFC (incluye subclases), filtrados por nivel y nombre."""
    m = abrir(ruta)
    try:
        candidatos = m.by_type(tipo)
    except RuntimeError:
        return {"error": f"La clase '{tipo}' no existe en el esquema {m.schema}."}
    salida = []
    for e in candidatos:
        niv = _nivel(e)
        if nivel and _norm(nivel) != _norm(niv):
            continue
        if nombre_contiene and _norm(nombre_contiene) not in _norm(e.Name):
            continue
        salida.append({"global_id": e.GlobalId, "tipo": e.is_a(), "nombre": e.Name, "nivel": niv})
    return {"total": len(salida), "elementos": salida[:limite], "truncado": len(salida) > limite}


def leer_propiedades(ruta: str, global_id: str) -> dict[str, Any]:
    """Atributos, nivel, tipo, material y conjuntos de propiedades de un elemento."""
    m = abrir(ruta)
    try:
        e = m.by_guid(global_id)
    except RuntimeError:
        return {"error": f"No existe un elemento con GlobalId '{global_id}'."}
    tipo = ue.get_type(e)
    material = ue.get_material(e)
    atributos = {
        k: v
        for k, v in e.get_info(recursive=False).items()
        if isinstance(v, (str, int, float, bool)) and k not in ("id",)
    }
    return {
        "global_id": e.GlobalId,
        "clase": e.is_a(),
        "atributos": atributos,
        "nivel": _nivel(e),
        "tipo": tipo.Name if tipo is not None else None,
        "material": getattr(material, "Name", None) if material is not None else None,
        # Incluye las propiedades heredadas del tipo (IfcRelDefinesByType).
        "conjuntos": _limpio(ue.get_psets(e)),
    }


def listar_propiedades(ruta: str, tipo: str) -> dict[str, Any]:
    """Qué conjuntos y propiedades existen para una clase y en cuántos elementos.

    Es la herramienta clave frente a la heterogeneidad: muestra los nombres reales
    que usa este modelo antes de escribir una consulta.
    """
    m = abrir(ruta)
    try:
        elementos = m.by_type(tipo)
    except RuntimeError:
        return {"error": f"La clase '{tipo}' no existe en el esquema {m.schema}."}
    cuenta: dict[str, Counter] = defaultdict(Counter)
    for e in elementos:
        for nombre, props in _limpio(ue.get_psets(e)).items():
            for p in props:
                cuenta[nombre][p] += 1
    return {
        "tipo": tipo,
        "total_elementos": len(elementos),
        "conjuntos": {n: dict(c) for n, c in sorted(cuenta.items())},
    }


def existe_global_id(ruta: str, global_id: str) -> bool:
    try:
        abrir(ruta).by_guid(global_id)
        return True
    except RuntimeError:
        return False
