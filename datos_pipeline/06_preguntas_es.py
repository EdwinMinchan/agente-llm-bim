"""Paso 6. Preguntas de ifc-bench en español para la partición de prueba de los 5 modelos
piloto de la semana 13 (fzk_house, duplex, ac20, wbdg_office y smiley_west).

Une la pregunta original, su traducción (traducciones_es.csv) y la respuesta de referencia,
y añade las anotaciones del esquema de la semana 13: clases IFC, términos en español, tipo
de respuesta y si la pregunta es respondible con el modelo. Las 12 preguntas anotadas a mano
en la semana 13 conservan sus anotaciones; las demás se anotan con reglas y quedan marcadas
para revisión.

Salida: salidas/preguntas_es_v1.jsonl

    python datos_pipeline/06_preguntas_es.py
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

from config import DATOS, RAIZ, SALIDAS

sys.path.insert(0, str(RAIZ))
from bim_agente.glosario import normalizar  # noqa: E402

PILOTO = ["fzk_house", "duplex", "ac20", "wbdg_office", "smiley_west"]
CATEGORIAS = {1: "Recuperación directa", 2: "Agregación",
              3: "Cálculo geométrico/espacial", 4: "Información incompleta"}

# Patrón en la pregunta original (inglés) -> clase IFC.
CLASES = [
    (r"\bdoors?\b|doorknob", "IfcDoor"), (r"\bwindows?\b|glazed", "IfcWindow"),
    (r"\bwalls?\b|fa[cç]ade|envelope", "IfcWall"), (r"\bslabs?\b", "IfcSlab"),
    (r"\brooms?\b|\bspaces?\b|bathroom|toilet|floor area|footprint|area allocated|utili[sz]ation", "IfcSpace"),
    (r"\blevels?\b|\bfloors?\b(?! slab)|storey|attic|basement|floor-to-floor", "IfcBuildingStorey"),
    (r"\bstairs?\b", "IfcStair"), (r"\bcolumns?\b", "IfcColumn"), (r"\bbeams?\b", "IfcBeam"),
    (r"\broof\b", "IfcRoof"), (r"\bceilings?\b|coverings?|skirting|flooring", "IfcCovering"),
    (r"furniture", "IfcFurnishingElement"), (r"sanitary", "IfcSanitaryTerminal"),
    (r"pip(e|ing)", "IfcPipeSegment"), (r"foundation", "IfcFooting"),
    (r"structural|load-bearing|load bearing", "IfcElement (estructural)"),
    (r"heating|cooling|mep|electrical|ventilation", "IfcDistributionElement"),
    (r"\bbuilding'?s? (type|function|name)|project name|location", "IfcBuilding"),
    (r"software|ifc standard|modell?ing standard", "IfcApplication"),
    (r"materials?|concrete", "IfcMaterial"), (r"phases?", "IfcTask / Status"),
]
EXTRA_ES = ["ancho", "altura", "espesor", "área", "longitud", "volumen", "cota", "tipo", "material",
            "cantidad", "porcentaje", "nivel", "piso", "sótano", "ático", "fachada", "exterior",
            "interior", "resistencia al fuego", "portante", "tabiquería", "función", "garantía", "costo"]


def terminos_glosario():
    datos = json.loads((RAIZ / "bim_agente" / "conocimiento" / "glosario.json").read_text(encoding="utf-8"))
    terminos = {t for e in datos for t in e["es"]} | set(EXTRA_ES)
    return sorted(terminos, key=len, reverse=True)


TERMINOS = terminos_glosario()


def clases_ifc(pregunta_en):
    q = pregunta_en.lower()
    vistas = [c for patron, c in CLASES if re.search(patron, q)]
    return list(dict.fromkeys(vistas)) or ["IfcProduct"]


def terminos_es(pregunta_es):
    q = " " + normalizar(pregunta_es) + " "
    hallados = []
    for t in TERMINOS:
        n = normalizar(t)
        if re.search(rf"(?<![a-z]){re.escape(n)}(s|es)?(?![a-z])", q) and not any(n in normalizar(h) for h in hallados):
            hallados.append(t)
    return hallados[:6]


def tipo_respuesta(pregunta_en):
    q = pregunta_en.lower().strip()
    if re.match(r"^(how many|how much)", q) or "number of" in q:
        return "conteo"
    if "percent" in q:
        return "porcentaje"
    if re.match(r"^(are|is|can|does|do) ", q):
        return "sí/no"
    if re.search(r"breakdown|grouped|by type|by level|by function|distribut|each|which|list|all the|what are|types", q):
        return "lista"
    if re.search(r"narrowest|widest|maximum|minimum|average|largest|tallest|total|height|width|thickness|"
                 r"elevation|depth|area|volume|length|guid", q):
        return "valor numérico"
    return "texto"


def main():
    q = pd.read_csv(DATOS / "QA" / "ifc-bench-v2.csv").merge(
        pd.read_csv(DATOS / "QA" / "eval-split-hellin2026.csv"), on="id")
    q = q[q["project"].isin(PILOTO) & (q["ifc_model"] == "arc") & (q["split"] == "test")].sort_values("id")
    es = pd.read_csv(Path(__file__).with_name("traducciones_es.csv")).set_index("id")
    manual = {}
    ruta13 = Path(__file__).parent / "semana13" / "muestra_anotada_es.jsonl"
    if ruta13.exists():
        for linea in ruta13.read_text(encoding="utf-8").splitlines():
            d = json.loads(linea)
            manual[d["id"]] = d
    faltan = sorted(set(q["id"]) - set(es.index))
    if faltan:
        raise SystemExit(f"Faltan traducciones para {len(faltan)} preguntas: {faltan[:10]}")

    SALIDAS.mkdir(exist_ok=True)
    origen = Counter()
    with open(SALIDAS / "preguntas_es_v1.jsonl", "w", encoding="utf-8") as f:
        for r in q.itertuples():
            t = es.loc[r.id]
            base = {
                "id": int(r.id), "proyecto": r.project, "modelo": r.ifc_model,
                "ifc": f"datos/ifc-bench/projects/{r.project}/{r.ifc_model}.ifc",
                "particion": r.split, "categoria": int(r.category), "categoria_nombre": CATEGORIAS[r.category],
                "pregunta_en": r.question, "pregunta_es": t["pregunta_es"], "pregunta": t["pregunta_es"],
                "respuesta_referencia_en": r.ground_truth, "referencia": r.ground_truth,
            }
            if r.id in manual:
                m = manual[r.id]
                anot = {k: m[k] for k in ("clases_ifc", "terminos_es", "tipo_respuesta", "respondible")}
                anot["anotacion"] = "manual (semana 13)"
            else:
                anot = {"clases_ifc": clases_ifc(r.question), "terminos_es": terminos_es(t["pregunta_es"]),
                        "tipo_respuesta": tipo_respuesta(r.question),
                        "respondible": "no (información incompleta en el modelo)" if r.category == 4 else "sí",
                        "anotacion": "automática por reglas; revisar"}
            origen[anot["anotacion"]] += 1
            fila = {**base, **anot, "traduccion": t["estado"],
                    "nota_traduccion": t["nota"] if isinstance(t["nota"], str) else ""}
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")
    print(f"{len(q)} preguntas de prueba de {len(PILOTO)} modelos piloto en preguntas_es_v1.jsonl")
    print("Por categoría:", q["category"].map(CATEGORIAS).value_counts().to_dict())
    print("Anotación:", dict(origen))
    print("Traducción:", es.loc[q["id"], "estado"].value_counts().to_dict())


if __name__ == "__main__":
    main()
