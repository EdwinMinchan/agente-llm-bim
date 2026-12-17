"""Parámetros comunes del pipeline de datos."""
from pathlib import Path

REPO = "ifc-bench/ifc-bench"          # antes sylvainHellin/ifc-bench (el ID antiguo redirige)
# Revisión fijada: versión v2.1.0 del 15/12/2026. Cambiarla altera las respuestas de referencia.
REVISION = "2ae12a0010e7bf77935346a7f3dd14f03243e5a4"

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "datos" / "ifc-bench"
SALIDAS = RAIZ / "salidas"

CATEGORIAS = {
    1: "recuperacion_directa",
    2: "agregacion",
    3: "calculo_geometrico_espacial",
    4: "informacion_incompleta",
}
SEMILLA = 42
