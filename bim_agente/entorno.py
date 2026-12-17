"""Entorno de ejecución del código que escribe el agente.

Cada bloque se ejecuta en un proceso aparte, con límite de tiempo y con el modelo
ya abierto en la variable `model`. Antes de ejecutar se revisa el código para
rechazar escrituras, accesos al sistema e importaciones no permitidas.

Nota: es una barrera de solo lectura para un prototipo, no un sandbox de
seguridad. Para ejecutar código de modelos no confiables use un contenedor.
"""
from __future__ import annotations

import ast
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

MODULOS_PERMITIDOS = {
    "ifcopenshell", "math", "json", "re", "collections", "statistics",
    "itertools", "functools", "datetime", "decimal", "fractions", "typing",
}
# ifcopenshell.api modifica el modelo: se bloquea por completo.
SUBMODULOS_PROHIBIDOS = ("ifcopenshell.api",)
NOMBRES_PROHIBIDOS = {
    "open", "exec", "eval", "compile", "__import__", "input", "breakpoint",
    "globals", "locals", "vars", "setattr", "delattr",
}
ATRIBUTOS_PROHIBIDOS = {
    "write", "remove", "create_entity", "api", "system", "popen",
    "__dict__", "__class__", "__subclasses__", "__globals__", "__builtins__",
}

PREAMBULO = """\
import json, math, re, collections, statistics, itertools
import ifcopenshell
import ifcopenshell.util.element as ue
import ifcopenshell.util.unit as uu

model = ifcopenshell.open({ruta!r})

def nivel_de(elemento):
    \"\"\"Nombre del nivel (IfcBuildingStorey) que contiene al elemento, o None.\"\"\"
    c = ue.get_container(elemento) or ue.get_aggregate(elemento)
    while c is not None and not c.is_a("IfcBuildingStorey"):
        c = ue.get_aggregate(c)
    return c.Name if c is not None else None

def psets(elemento):
    \"\"\"Conjuntos de propiedades y cantidades, incluidos los heredados del tipo.\"\"\"
    return {{n: {{k: v for k, v in p.items() if k != "id"}}
            for n, p in ue.get_psets(elemento).items()}}

# ---- código del agente ----
"""


@dataclass
class Resultado:
    ok: bool
    salida: str
    error: str = ""
    truncado: bool = False

    def como_observacion(self) -> str:
        if self.ok:
            cuerpo = self.salida if self.salida.strip() else "(el código no imprimió nada; use print)"
            return cuerpo + ("\n[salida truncada]" if self.truncado else "")
        return f"ERROR:\n{self.error}"


def validar(codigo: str) -> str | None:
    """Devuelve None si el código es aceptable, o el motivo del rechazo."""
    try:
        arbol = ast.parse(codigo)
    except SyntaxError as e:
        return f"Error de sintaxis: {e.msg} (línea {e.lineno})"
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            for alias in nodo.names:
                motivo = _revisar_modulo(alias.name)
                if motivo:
                    return motivo
        elif isinstance(nodo, ast.ImportFrom):
            motivo = _revisar_modulo(nodo.module or "")
            if motivo:
                return motivo
        elif isinstance(nodo, ast.Name) and nodo.id in NOMBRES_PROHIBIDOS:
            return f"No se permite usar '{nodo.id}': el entorno es de solo lectura."
        elif isinstance(nodo, ast.Attribute) and nodo.attr in ATRIBUTOS_PROHIBIDOS:
            return f"No se permite usar '.{nodo.attr}': el entorno es de solo lectura."
    return None


def _revisar_modulo(nombre: str) -> str | None:
    if nombre.startswith(SUBMODULOS_PROHIBIDOS):
        return f"No se permite importar '{nombre}': modifica el modelo."
    if nombre.split(".")[0] not in MODULOS_PERMITIDOS:
        return f"No se permite importar '{nombre}'. Módulos disponibles: {sorted(MODULOS_PERMITIDOS)}."
    return None


def ejecutar(codigo: str, ruta_ifc: str, timeout: int = 60, max_salida: int = 6000) -> Resultado:
    """Valida y ejecuta el código sobre el modelo. Nunca lanza excepciones."""
    motivo = validar(codigo)
    if motivo:
        return Resultado(ok=False, salida="", error=motivo)
    ruta = str(Path(ruta_ifc).resolve())
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "consulta.py"
        script.write_text(PREAMBULO.format(ruta=ruta) + codigo, encoding="utf-8")
        try:
            p = subprocess.run(
                [sys.executable, str(script)],
                capture_output=True, text=True, timeout=timeout, cwd=tmp,
            )
        except subprocess.TimeoutExpired:
            return Resultado(ok=False, salida="", error=f"Tiempo agotado ({timeout} s).")
    if p.returncode != 0:
        # Solo las últimas líneas: el LLM necesita el error, no la traza completa.
        error = "\n".join(p.stderr.strip().splitlines()[-6:])
        return Resultado(ok=False, salida=p.stdout[:max_salida], error=error or "Error desconocido.")
    truncado = len(p.stdout) > max_salida
    return Resultado(ok=True, salida=p.stdout[:max_salida], truncado=truncado)
