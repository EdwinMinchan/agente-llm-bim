"""Paso 8. Glosario v2: une tres fuentes de vocabulario para relacionar el español de obra
con IFC.

1. bSDD de buildingSMART en español (semana 13): 15 clases y sus propiedades estándar.
2. Glosario del prototipo: sinónimos de uso peruano (placa, tabiquería, losa aligerada...).
3. Nombres propios de cada software observados en 7 modelos: conjuntos como
   «BaseQuantities», «ArchiCADProperties» o «PSet_Revit_Dimensions», con su equivalente
   estándar cuando existe.

Salidas: salidas/glosario_v2.csv y salidas/nombres_por_software.csv

    python datos_pipeline/08_glosario_v2.py
"""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import ifcopenshell
import ifcopenshell.util.element as ue

from config import DATOS, RAIZ, SALIDAS

S13 = Path(__file__).parent / "semana13"
MODELOS = {"fzk_house": "ARCHICAD 20", "ac20": "ARCHICAD 20", "smiley_west": "ARCHICAD 20",
           "duplex": "Revit 2011", "wbdg_office": "Revit (IFC2X3)", "city_house_munich": "Revit 2025",
           "fantasy_hotel_2": "Revit 2024"}
EQUIVALENTES = {
    "BaseQuantities": "Qto_<Clase>BaseQuantities (cantidades estándar con el nombre genérico de IFC2X3)",
    "ArchiCADQuantities": "Cantidades propias de ARCHICAD en alemán (Fläche, Netto-Volumen, Höhe); equivalen a Qto_*",
    "ArchiCADProperties": "Propiedades de ARCHICAD en alemán; «Tragende Funktion» ≈ LoadBearing, «Lage» ≈ IsExternal",
    "GSA Space Areas": "Qto_SpaceBaseQuantities.NetFloorArea (área del ambiente)",
    "PSet_Revit_Dimensions": "Dimensiones de Revit ≈ Qto_<Clase>BaseQuantities",
    "Dimensions": "Dimensiones de Revit ≈ Qto_<Clase>BaseQuantities",
    "PSet_Revit_Constraints": "Restricciones de Revit (nivel base, desfases)",
    "Constraints": "Restricciones de Revit (nivel base, desfases)",
    "PSet_Revit_Identity Data": "Datos de identidad de Revit (marca, comentarios)",
    "Identity Data": "Datos de identidad de Revit; puede repetir Manufacturer",
    "PSet_Revit_Type_Identity Data": "≈ Pset_ManufacturerTypeInformation (Manufacturer, Model)",
    "PSet_Revit_Phasing": "Fase de construcción ≈ Pset_<Clase>Common.Status",
    "Phasing": "Fase de construcción ≈ Pset_<Clase>Common.Status",
    "PSet_Revit_Type_Other": "Otros parámetros de tipo de Revit (p. ej. ReplacementCost)",
}


def tipo_conjunto(nombre, software=()):
    if nombre.startswith("Pset_"):
        return "estándar IFC (propiedades)"
    if nombre.startswith("Qto_"):
        return "estándar IFC (cantidades)"
    if nombre.startswith(("AC_Pset", "ArchiCAD")):
        return "propio de ARCHICAD"
    if nombre.startswith("PSet_Revit") or nombre in ("Identity Data", "Dimensions", "Constraints", "Phasing",
                                                     "Other", "Data", "Text", "Graphics", "Materials and Finishes"):
        return "propio de Revit"
    if nombre == "BaseQuantities":
        return "cantidades base (nombre genérico)"
    if software and all("Revit" in s for s in software):
        return "propio de Revit"
    if software and all("ARCHICAD" in s for s in software):
        return "propio de ARCHICAD"
    return "otro"


def main():
    filas = []
    for e in json.loads((RAIZ / "bim_agente" / "conocimiento" / "glosario.json").read_text(encoding="utf-8")):
        for t in e["es"]:
            filas.append({"termino_es": t, "destino_ifc": e["ifc"], "tipo": e["clase"],
                          "fuente": "glosario del prototipo (uso peruano)", "nota": e["nota"][:200]})
    n_bsdd = 0
    if (S13 / "glosario_clases_es.csv").exists():
        for r in csv.DictReader(open(S13 / "glosario_clases_es.csv", encoding="utf-8")):
            for t in r["terminos_es"].split(";"):
                filas.append({"termino_es": t.strip(), "destino_ifc": r["clase_ifc"], "tipo": "entidad",
                              "fuente": "bSDD es-ES (semana 13)", "nota": r["definicion_es"][:200]})
                n_bsdd += 1
        vistos = set()
        for r in csv.DictReader(open(S13 / "glosario_propiedades_es.csv", encoding="utf-8")):
            clave = (r["nombre_es"], r["pset"], r["propiedad"])
            if r["nombre_es"] and clave not in vistos:
                vistos.add(clave)
                filas.append({"termino_es": r["nombre_es"], "destino_ifc": f"{r['pset']}.{r['propiedad']}",
                              "tipo": "propiedad", "fuente": "bSDD es-ES (semana 13)",
                              "nota": f"Clase {r['clase_ifc']}; tipo de dato {r['tipo']}"})
                n_bsdd += 1

    conjuntos = defaultdict(lambda: {"modelos": set(), "software": set(), "elementos": 0, "props": Counter()})
    for proyecto, software in MODELOS.items():
        m = ifcopenshell.open(str(DATOS / "projects" / proyecto / "arc.ifc"))
        for e in list(m.by_type("IfcElement")) + list(m.by_type("IfcSpace")):
            for nombre, props in ue.get_psets(e).items():
                c = conjuntos[nombre]
                c["modelos"].add(proyecto)
                c["software"].add(software)
                c["elementos"] += 1
                c["props"].update(k for k in props if k != "id")
    nombres = []
    for nombre, c in sorted(conjuntos.items(), key=lambda x: -x[1]["elementos"]):
        nombres.append({"conjunto": nombre, "tipo": tipo_conjunto(nombre, c["software"]), "software": "; ".join(sorted(c["software"])),
                        "modelos": "; ".join(sorted(c["modelos"])), "elementos": c["elementos"],
                        "propiedades_frecuentes": "; ".join(k for k, _ in c["props"].most_common(8)),
                        "equivalente_estandar": EQUIVALENTES.get(nombre, "")})
        if nombre in EQUIVALENTES:
            filas.append({"termino_es": nombre, "destino_ifc": EQUIVALENTES[nombre], "tipo": "conjunto propio",
                          "fuente": f"nombres por software ({'; '.join(sorted(c['software']))})", "nota": ""})

    SALIDAS.mkdir(exist_ok=True)
    with open(SALIDAS / "glosario_v2.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["termino_es", "destino_ifc", "tipo", "fuente", "nota"])
        w.writeheader()
        w.writerows(filas)
    with open(SALIDAS / "nombres_por_software.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(nombres[0]))
        w.writeheader()
        w.writerows(nombres)
    tipos = Counter(n["tipo"] for n in nombres)
    print(f"glosario_v2.csv: {len(filas)} entradas ({Counter(x['fuente'].split(' (')[0] for x in filas)})")
    print(f"nombres_por_software.csv: {len(nombres)} conjuntos en {len(MODELOS)} modelos: {dict(tipos)}")


if __name__ == "__main__":
    main()
