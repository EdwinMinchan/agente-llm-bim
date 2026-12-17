"""Paso 4. Llamadas controladas a las herramientas del agente sobre un caso real, con traza.

No interviene ningún LLM: se ejecutan a mano los pasos que haría el agente para la
pregunta q0240 (duplex/arc) y se compara el resultado con la respuesta de referencia.

Salida: salidas/traza_q0240.json

    python datos_pipeline/04_traza_herramientas.py
"""
import json
import sys
import time

from config import RAIZ, SALIDAS

sys.path.insert(0, str(RAIZ))
from bim_agente import entorno, herramientas  # noqa: E402

caso = next(json.loads(l) for l in (SALIDAS / "consultas_desarrollo.jsonl").open(encoding="utf-8")
            if json.loads(l)["id"] == "q0240")
ifc = str(RAIZ / caso["ifc"])
traza = []


def paso(nombre, funcion, *args):
    t0 = time.time()
    salida = funcion(*args)
    traza.append({"paso": len(traza) + 1, "herramienta": nombre, "entrada": list(args[1:]),
                  "segundos": round(time.time() - t0, 2), "salida": salida})
    return salida


resumen = paso("resumen_modelo", herramientas.resumen_modelo, ifc)
props = paso("listar_propiedades", herramientas.listar_propiedades, ifc, "IfcSpace")

CODIGO = """espacios = sorted(model.by_type("IfcSpace"), key=lambda e: e.Name)
for e in espacios:
    print(e.Name, e.GlobalId, nivel_de(e))
print("TOTAL", len(espacios))"""
r = paso("ejecutar_codigo", lambda ruta, codigo: vars(entorno.ejecutar(codigo, ruta)), ifc, CODIGO)

# Barrera de solo lectura: una escritura debe ser rechazada antes de ejecutarse.
w = paso("ejecutar_codigo", lambda ruta, codigo: vars(entorno.ejecutar(codigo, ruta)), ifc,
         "model.write('copia.ifc')")

obtenidos = sorted(l.split()[0] for l in r["salida"].splitlines() if not l.startswith("TOTAL"))
esperados = sorted(l.lstrip("- ").strip() for l in caso["referencia"].splitlines() if l.startswith("- "))
registro = {
    "id": caso["id"], "pregunta": caso["pregunta"], "pregunta_en": caso["pregunta_en"],
    "ifc": caso["ifc"], "referencia": caso["referencia"], "traza": traza,
    "validacion": {
        "ambientes_obtenidos": len(obtenidos), "ambientes_en_referencia": len(esperados),
        "coinciden": obtenidos == esperados,
        "escritura_rechazada": (not w["ok"]) and "No se permite" in w["error"],
    },
}
(SALIDAS / "traza_q0240.json").write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")
print("Pregunta:", caso["pregunta"])
print("Esquema:", resumen["esquema"], "| niveles:", [n["nombre"] for n in resumen["niveles"]])
print("Conjuntos de IfcSpace:", list(props["conjuntos"])[:6])
print("Salida del código:", r["salida"].splitlines()[:3], "...", r["salida"].splitlines()[-1])
print("Validación:", registro["validacion"])
print("Tiempos (s):", [p["segundos"] for p in traza])
