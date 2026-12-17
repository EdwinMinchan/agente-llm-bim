"""Paso 1. Descarga ifc-bench (preguntas, documentación y 50 modelos IFC) y verifica cada
archivo contra el índice del repositorio. Ejecuta descargar_modelos.py, que está en la raíz
de la carpeta de evidencias y solo usa la biblioteca estándar.

    python datos_pipeline/01_descargar.py [--max-mb 50] [--segundos 160]
"""
import runpy
import sys
from pathlib import Path

script = Path(__file__).resolve().parents[1] / "descargar_modelos.py"
sys.argv[0] = str(script)
runpy.run_path(str(script), run_name="__main__")
