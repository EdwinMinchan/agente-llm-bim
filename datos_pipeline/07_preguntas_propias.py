"""Paso 7. Preguntas propias en español sobre modelos IFC públicos, con la respuesta de
referencia calculada por código y los GlobalId que la sustentan.

Las preguntas usan terminología de obra peruana: el «primer piso» es la planta baja, el
«segundo piso» es el primer nivel alto, la «tabiquería» son los muros no portantes, una
«placa» es un muro portante y el «metrado» es una cantidad medida. Cada registro indica a
qué niveles IFC corresponde el piso mencionado y el criterio con el que se calculó la
respuesta. En las preguntas de información incompleta la referencia es ABSTENCION y el
criterio explica por qué el dato no está en el modelo.

Se usan 5 modelos piloto de la semana 13 y 2 modelos sin preguntas en ifc-bench
(city_house_munich y fantasy_hotel_2), para reducir el riesgo de contaminación.

Salidas: salidas/preguntas_propias_v1.jsonl y salidas/preguntas_propias_v1.csv

    python datos_pipeline/07_preguntas_propias.py
"""
import csv
import json
from collections import Counter

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element as ue
import ifcopenshell.util.shape as us
import ifcopenshell.util.unit as uu

from config import DATOS, SALIDAS

CATEGORIAS = {1: "Recuperación directa", 2: "Agregación",
              3: "Cálculo geométrico/espacial", 4: "Información incompleta"}
GEOM = ifcopenshell.geom.settings()
GEOM.set("use-world-coords", True)
# Valores que los programas exportan por defecto y que no son un dato real.
GENERICOS = {"", "fire rating", "firerating", "manufacturer", "replacementcost",
             "please use type catalog", "nicht definiert", "undefined", "n/a"}
NOMBRES = {"IfcDoor": "puertas", "IfcWall": "muros", "IfcColumn": "columnas", "IfcWindow": "ventanas",
           "IfcSlab": "losas", "IfcSpace": "ambientes"}
TERMINOS_LOCALES = ["primer piso", "segundo piso", "tercer piso", "sótano", "tabiquería",
                    "placa", "metrado", "ambiente", "entrepiso", "zapata"]

# proyecto: (archivo, {piso en terminología peruana: [nombres de IfcBuildingStorey]})
MODELOS = {
    "fzk_house": ("arc.ifc", {"primer piso": ["Erdgeschoss"], "segundo piso": ["Dachgeschoss"]}),
    "duplex": ("arc.ifc", {"primer piso": ["Level 1"], "segundo piso": ["Level 2"]}),
    "ac20": ("arc.ifc", {"sótano": ["Keller"], "primer piso": ["Erdgeschoss"],
                         "segundo piso": ["1. Obergeschoss"], "tercer piso": ["2. Obergeschoss"]}),
    "wbdg_office": ("arc.ifc", {"primer piso": ["Level 1"], "segundo piso": ["Level 2"]}),
    "smiley_west": ("arc.ifc", {"sótano": ["KG"], "primer piso": ["EG"], "segundo piso": ["1.OG"],
                                "tercer piso": ["2.OG"]}),
    # Este modelo repite cada nivel tres veces con la misma cota (p. ej. «2. Erdgeschoss» y dos «Erdgeschoss»).
    "city_house_munich": ("arc.ifc", {"sótano": ["1. Kellergeschoss", "Kellergeschoss"],
                                      "primer piso": ["2. Erdgeschoss", "Erdgeschoss"],
                                      "segundo piso": ["3. Obergeschoss", "Obergeschoss"],
                                      "tercer piso": ["4. Dachgeschoss", "Dachgeschoss"]}),
    # En inglés británico, FIRST FLOOR es el primer nivel alto: en el Perú, el segundo piso.
    "fantasy_hotel_2": ("arc.ifc", {"primer piso": ["GROUND FLOOR"], "segundo piso": ["FIRST FLOOR"],
                                    "tercer piso": ["2ND FLOOR"]}),
}


def generico(v):
    return v is None or (isinstance(v, str) and v.strip().lower() in GENERICOS)


def fmt(x, dec=2):
    return f"{x:,.{dec}f}".replace(",", " ")


class Modelo:
    def __init__(self, proyecto):
        archivo, self.pisos = MODELOS[proyecto]
        self.proyecto = proyecto
        self.ruta = f"datos/ifc-bench/projects/{proyecto}/{archivo}"
        self.m = ifcopenshell.open(str(DATOS / "projects" / proyecto / archivo))
        self.escala = uu.calculate_unit_scale(self.m)

    def nivel(self, e):
        c = ue.get_container(e) or ue.get_aggregate(e)
        while c is not None and not c.is_a("IfcBuildingStorey"):
            c = ue.get_aggregate(c)
        return c

    def niveles(self, piso):
        return [n for n in self.m.by_type("IfcBuildingStorey") if n.Name in self.pisos[piso]]

    def en_piso(self, clase, piso=None):
        elementos = self.m.by_type(clase)
        if piso is None:
            return elementos
        nombres = set(self.pisos[piso])
        return [e for e in elementos if (n := self.nivel(e)) is not None and n.Name in nombres]

    def valor(self, e, nombre):
        """Primer valor de la propiedad o cantidad `nombre`; prefiere los conjuntos estándar."""
        conjuntos = ue.get_psets(e)
        for c in sorted(conjuntos, key=lambda c: not c.startswith(("Pset_", "Qto_", "BaseQuantities"))):
            v = conjuntos[c].get(nombre)
            if v is not None:
                return v
        return None


def donde(M, piso):
    return f"del {piso}" if piso else "del edificio"


# ---------------------------------------------------------------- funciones de respuesta
def de_los(n, clase):
    """«del único IfcSlab» o «de los 3 IfcSlab», según la cantidad."""
    return f"del único {clase}" if n == 1 else f"de los {n} {clase}"


def de(texto):
    """Contrae «de el» en «del»."""
    return "del " + texto[3:] if texto.startswith("el ") else "de " + texto


def r_cota(M, piso):
    ns = M.niveles(piso)
    elev = round(ns[0].Elevation * M.escala, 3)
    return dict(valor=elev, unidad="m", global_ids=[n.GlobalId for n in ns],
                respuesta_es=f"El {piso} está a la cota {elev:+.2f} m (nivel «{ns[0].Name}»).",
                criterio=f"Atributo Elevation {de_los(len(ns), 'IfcBuildingStorey')} «{ns[0].Name}», en metros.")


def r_entrepiso(M, a, b):
    na, nb = M.niveles(a)[0], M.niveles(b)[0]
    h = round((nb.Elevation - na.Elevation) * M.escala, 3)
    return dict(valor=h, unidad="m", global_ids=[na.GlobalId, nb.GlobalId],
                respuesta_es=f"La altura de entrepiso entre el {a} y el {b} es {h:.2f} m.",
                criterio=f"Diferencia de Elevation entre «{nb.Name}» y «{na.Name}».")


def r_contar(M, clase, piso=None, prop=None, valor=None, alternativas=()):
    elementos = M.en_piso(clase, piso)
    if prop is None:
        sel, criterio = elementos, f"Conteo de {clase} {donde(M, piso)} (incluye subclases)."
    else:
        con = [e for e in elementos if not generico(M.valor(e, prop))]
        if not con:
            otras = Counter(f"{k}={M.valor(e, k)!r}" for e in elementos for k in alternativas
                            if M.valor(e, k) is not None)
            extra = f" Propiedades alternativas revisadas: {dict(otras)}." if otras else ""
            return dict(valor=None, unidad=None, global_ids=[], respondible="no",
                        respuesta_es=f"ABSTENCIÓN: el modelo no indica {prop} para los {clase}.",
                        criterio=f"Ninguno de los {len(elementos)} {clase} tiene {prop} con un valor.{extra}")
        sel = [e for e in con if M.valor(e, prop) == valor]
        faltan = len(elementos) - len(con)
        criterio = (f"{clase} {donde(M, piso)} con {prop} = {valor!r}; "
                    f"{len(con)} de {len(elementos)} tienen el dato" + (f" y {faltan} no." if faltan else "."))
    return dict(valor=len(sel), unidad="", global_ids=[e.GlobalId for e in sel],
                respuesta_es=f"{len(sel)} {NOMBRES.get(clase, 'elementos')}.", criterio=criterio)


def r_ambientes(M, piso):
    es = sorted(M.en_piso("IfcSpace", piso), key=lambda e: e.Name or "")
    nombres = [" ".join(x for x in (e.Name, e.LongName) if x) for e in es]
    if len(es) > 12:
        lista = "; ".join(f"{k} ({n})" for k, n in Counter(e.LongName or e.Name for e in es).most_common())
    else:
        lista = "; ".join(nombres)
    return dict(valor=len(es), unidad="", global_ids=[e.GlobalId for e in es],
                respuesta_es=f"El {piso} tiene {len(es)} ambientes: {lista}.",
                criterio=f"IfcSpace del {piso} (contenidos o agregados en {M.pisos[piso]}).")


def r_suma(M, clase, piso, cantidad, unidad):
    elementos = M.en_piso(clase, piso)
    con = [(e, v) for e in elementos if isinstance(v := M.valor(e, cantidad), (int, float))]
    if not con:
        raise ValueError(f"{M.proyecto}: {clase} sin {cantidad}")
    total = round(sum(v for _, v in con), 2)
    return dict(valor=total, unidad=unidad, global_ids=[e.GlobalId for e, _ in con],
                respuesta_es=f"{fmt(total)} {unidad}.",
                criterio=f"Suma de la cantidad {cantidad} de {len(con)} de los {len(elementos)} {clase} {donde(M, piso)}.")


def area_ambiente(M, e):
    for q in ("NetFloorArea", "GSA BIM Area", "GrossFloorArea"):
        v = M.valor(e, q)
        if isinstance(v, (int, float)) and v > 0:
            return float(v), f"la cantidad {q}"
    return us.get_footprint_area(ifcopenshell.geom.create_shape(GEOM, e).geometry), "el área en planta calculada con la geometría"


def r_mayor_ambiente(M, piso):
    es = M.en_piso("IfcSpace", piso)
    (a, fuente), e = max(((area_ambiente(M, x), x) for x in es), key=lambda t: t[0][0])
    nombre = " ".join(x for x in (e.Name, e.LongName) if x)
    return dict(valor=round(a, 2), unidad="m²", global_ids=[e.GlobalId],
                categoria=3 if "geometría" in fuente else 2,
                respuesta_es=f"El ambiente más grande del {piso} es «{nombre}», con {fmt(a)} m².",
                criterio=f"Máximo, entre los {len(es)} IfcSpace del {piso}, {de(fuente)}.")


def volumen(M, e):
    v = M.valor(e, "NetVolume")
    if isinstance(v, (int, float)) and v > 0:
        return float(v), "cantidad NetVolume"
    return us.get_volume(ifcopenshell.geom.create_shape(GEOM, e).geometry), "geometría"


def r_volumen(M, clase, piso=None):
    es = M.en_piso(clase, piso)
    partes = [volumen(M, e) for e in es]
    fuentes = sorted({f for _, f in partes})
    total = round(sum(v for v, _ in partes), 2)
    return dict(valor=total, unidad="m³", global_ids=[e.GlobalId for e in es],
                categoria=3 if "geometría" in fuentes else 2,
                respuesta_es=f"{fmt(total)} m³ ({len(es)} {clase}).",
                criterio=f"Suma del volumen {de_los(len(es), clase)} {donde(M, piso)}, según {' y '.join(fuentes)}.")


def r_volumen_zapatas(M):
    es = list(M.m.by_type("IfcFooting")) + [s for s in M.m.by_type("IfcSlab") if "footing" in (s.Name or "").lower()]
    partes = [volumen(M, e) for e in es]
    total = round(sum(v for v, _ in partes), 2)
    return dict(valor=total, unidad="m³", global_ids=[e.GlobalId for e in es], categoria=3,
                respuesta_es=f"{fmt(total)} m³ en {len(es)} zapatas.",
                criterio=f"{len(M.m.by_type('IfcFooting'))} IfcFooting y {len(es) - len(M.m.by_type('IfcFooting'))} IfcSlab "
                         "cuyo nombre contiene «Footing» (zapatas modeladas como losas); volumen calculado con la geometría.")


def r_ancho_max(M, piso):
    es = M.en_piso("IfcDoor", piso)
    anchos = [(round((e.OverallWidth or 0) * M.escala, 3), e) for e in es]
    maximo = max(a for a, _ in anchos)
    sel = [e for a, e in anchos if a == maximo]
    return dict(valor=maximo, unidad="m", global_ids=[e.GlobalId for e in sel],
                respuesta_es=f"{maximo:.2f} m ({len(sel)} puerta{'s' if len(sel) > 1 else ''}).",
                criterio=f"Máximo del atributo OverallWidth de las {len(es)} IfcDoor del {piso}, en metros.")


def r_valores(M, clase, prop, piso=None):
    elementos = M.en_piso(clase, piso)
    validos, genericos, ids = Counter(), Counter(), []
    for e in elementos:
        v = M.valor(e, prop)
        if prop == "ThermalTransmittance" and isinstance(v, (int, float)) and v == 0:
            v = None                                   # 0.0 es un valor por defecto, no un valor U
        if generico(v):
            genericos["sin la propiedad" if v is None else f"«{v}»"] += 1
        else:
            validos[v] += 1
            ids.append(e.GlobalId)
    if not validos:
        detalle = ", ".join(f"{k}: {n}" for k, n in genericos.most_common())
        return dict(valor=None, unidad=None, global_ids=[], respondible="no",
                    respuesta_es=f"ABSTENCIÓN: el modelo no registra {prop} para los {clase}.",
                    criterio=f"Se revisaron los {len(elementos)} {clase}: la propiedad {prop} falta o tiene un valor genérico ({detalle}).")
    texto = "; ".join(f"{v} ({n} elementos)" for v, n in validos.most_common())
    valor = next(iter(validos)) if len(validos) == 1 else "; ".join(str(v) for v in validos)
    sin = sum(genericos.values())
    unidad = "W/(m²·K)" if prop == "ThermalTransmittance" else ""
    return dict(valor=valor, unidad=unidad, global_ids=ids, respuesta_es=f"{texto}.",
                criterio=f"Propiedad {prop} de {len(ids)} de los {len(elementos)} {clase}" + (f"; {sin} sin dato." if sin else "."))


def r_costo(M, clase):
    elementos = M.m.by_type(clase)
    hallados, validos = Counter(), 0
    for e in elementos:
        for c, p in ue.get_psets(e).items():
            for k, v in p.items():
                if k != "id" and any(t in k.lower() for t in ("cost", "price", "preis", "kosten", "costo", "precio")):
                    hallados[f"{c}.{k} = {v!r}"] += 1
                    if (isinstance(v, (int, float)) and v > 0) or (isinstance(v, str) and not generico(v)
                                                                   and v.strip().lower() != k.lower()):
                        validos += 1
    items = len(M.m.by_type("IfcCostItem"))
    if validos or items:
        raise ValueError(f"{M.proyecto}: hay datos de costo; revise la pregunta")
    detalle = f" Propiedades encontradas: {dict(hallados)}." if hallados else " No hay propiedades de costo."
    return dict(valor=None, unidad=None, global_ids=[], respondible="no",
                respuesta_es=f"ABSTENCIÓN: el modelo no contiene costos de los {clase}.",
                criterio=f"0 IfcCostItem y ningún valor de costo válido en los {len(elementos)} {clase}.{detalle}")


# ---------------------------------------------------------------- preguntas
P = []


def pregunta(modelo, categoria, texto, clases, tipo, funcion, *args, **kw):
    P.append(dict(modelo=modelo, categoria=categoria, texto=texto, clases=clases, tipo=tipo,
                  funcion=funcion, args=args, kw=kw))


C = "valor numérico (m)"
# FZK-Haus: vivienda de 2 niveles, IFC4, ARCHICAD; muros sin LoadBearing.
pregunta("fzk_house", 1, "¿A qué cota está el segundo piso de la vivienda?", ["IfcBuildingStorey"], C, r_cota, "segundo piso")
pregunta("fzk_house", 2, "¿Cuántas puertas tiene el primer piso?", ["IfcDoor"], "conteo", r_contar, "IfcDoor", "primer piso")
pregunta("fzk_house", 2, "¿Cuántos ambientes hay en el primer piso y cuáles son?", ["IfcSpace"], "conteo + lista", r_ambientes, "primer piso")
pregunta("fzk_house", 2, "¿Cuál es el metrado de muros del primer piso, como área lateral neta en m²?", ["IfcWall"], "suma (m²)", r_suma, "IfcWall", "primer piso", "NetSideArea", "m²")
pregunta("fzk_house", 3, "¿Cuál es la altura de entrepiso entre el primer y el segundo piso?", ["IfcBuildingStorey"], C, r_entrepiso, "primer piso", "segundo piso")
pregunta("fzk_house", 1, "¿Cuál es la transmitancia térmica (valor U) de las ventanas?", ["IfcWindow"], "valor numérico (W/m²K)", r_valores, "IfcWindow", "ThermalTransmittance")
pregunta("fzk_house", 4, "¿Cuántas placas o muros portantes tiene la vivienda?", ["IfcWall"], "conteo", r_contar, "IfcWall", None, "LoadBearing", True, alternativas=["Tragende Funktion"])
pregunta("fzk_house", 4, "¿Cuánto cuestan las puertas de la vivienda?", ["IfcDoor"], "valor monetario", r_costo, "IfcDoor")
pregunta("fzk_house", None, "¿Cuál es el volumen de la losa del primer piso?", ["IfcSlab"], "suma (m³)", r_volumen, "IfcSlab", "primer piso")
# Duplex: dos viviendas pareadas, IFC2X3, Revit 2011; sin cantidades de muros ni losas.
pregunta("duplex", 1, "¿A qué cota está el segundo piso?", ["IfcBuildingStorey"], C, r_cota, "segundo piso")
pregunta("duplex", 2, "¿Cuántas puertas interiores hay en el segundo piso?", ["IfcDoor"], "conteo", r_contar, "IfcDoor", "segundo piso", "IsExternal", False)
pregunta("duplex", 2, "¿Cuántos ambientes tiene el primer piso y cuáles son?", ["IfcSpace"], "conteo + lista", r_ambientes, "primer piso")
pregunta("duplex", 2, "¿Cuántos muros de tabiquería (no portantes) tiene el edificio?", ["IfcWall"], "conteo", r_contar, "IfcWall", None, "LoadBearing", False)
pregunta("duplex", 3, "¿Cuál es la altura de entrepiso entre el primer y el segundo piso?", ["IfcBuildingStorey"], C, r_entrepiso, "primer piso", "segundo piso")
pregunta("duplex", None, "¿Qué ambiente del segundo piso tiene la mayor área y cuánto mide?", ["IfcSpace"], "valor numérico (m²)", r_mayor_ambiente, "segundo piso")
pregunta("duplex", 4, "¿Qué resistencia al fuego tienen las puertas?", ["IfcDoor"], "texto", r_valores, "IfcDoor", "FireRating")
pregunta("duplex", 4, "¿Quién fabricó las ventanas?", ["IfcWindow"], "texto", r_valores, "IfcWindow", "Manufacturer")
pregunta("duplex", None, "¿Cuál es el volumen total de las losas del primer piso?", ["IfcSlab"], "suma (m³)", r_volumen, "IfcSlab", "primer piso")
# AC20: edificio de oficinas, IFC4, ARCHICAD; sin Pset_*Common.
pregunta("ac20", 1, "¿A qué cota está el sótano?", ["IfcBuildingStorey"], C, r_cota, "sótano")
pregunta("ac20", 2, "¿Cuántas puertas tiene el segundo piso?", ["IfcDoor"], "conteo", r_contar, "IfcDoor", "segundo piso")
pregunta("ac20", 2, "¿Cuántos ambientes hay en el sótano y cuáles son?", ["IfcSpace"], "conteo + lista", r_ambientes, "sótano")
pregunta("ac20", 2, "¿Cuál es el metrado de muros del tercer piso, como área lateral neta en m²?", ["IfcWall"], "suma (m²)", r_suma, "IfcWall", "tercer piso", "NetSideArea", "m²")
pregunta("ac20", 2, "¿Cuál es el área útil total de los ambientes del primer piso?", ["IfcSpace"], "suma (m²)", r_suma, "IfcSpace", "primer piso", "NetFloorArea", "m²")
pregunta("ac20", 3, "¿Cuál es la altura de entrepiso entre el segundo y el tercer piso?", ["IfcBuildingStorey"], C, r_entrepiso, "segundo piso", "tercer piso")
pregunta("ac20", 2, "¿Cuál es el ancho de la puerta más ancha del primer piso?", ["IfcDoor"], C, r_ancho_max, "primer piso")
pregunta("ac20", 4, "¿Cuántos muros portantes tiene el edificio?", ["IfcWall"], "conteo", r_contar, "IfcWall", None, "LoadBearing", True, alternativas=["Tragende Funktion"])
pregunta("ac20", 4, "¿Cuántas puertas cortafuego hay en el edificio?", ["IfcDoor"], "conteo", r_valores, "IfcDoor", "FireRating")
# WBDG Office: oficinas de 2 niveles, IFC2X3, Revit; valores genéricos en varias propiedades.
pregunta("wbdg_office", 1, "¿A qué cota está el segundo piso?", ["IfcBuildingStorey"], C, r_cota, "segundo piso")
pregunta("wbdg_office", 2, "¿Cuántas puertas exteriores tiene el edificio?", ["IfcDoor"], "conteo", r_contar, "IfcDoor", None, "IsExternal", True)
pregunta("wbdg_office", 2, "¿Cuántos ambientes hay en el segundo piso?", ["IfcSpace"], "conteo + lista", r_ambientes, "segundo piso")
pregunta("wbdg_office", 2, "¿Cuántos muros portantes tiene el edificio?", ["IfcWall"], "conteo", r_contar, "IfcWall", None, "LoadBearing", True)
pregunta("wbdg_office", 2, "¿Cuántos muros tienen una resistencia al fuego de 2 horas?", ["IfcWall"], "conteo", r_contar, "IfcWall", None, "FireRating", "2 HR")
pregunta("wbdg_office", None, "¿Qué ambiente del primer piso tiene la mayor área y cuánto mide?", ["IfcSpace"], "valor numérico (m²)", r_mayor_ambiente, "primer piso")
pregunta("wbdg_office", 3, "¿Cuál es la altura de entrepiso entre el primer y el segundo piso?", ["IfcBuildingStorey"], C, r_entrepiso, "primer piso", "segundo piso")
pregunta("wbdg_office", 4, "¿Cuál es el costo de las puertas?", ["IfcDoor"], "valor monetario", r_costo, "IfcDoor")
pregunta("wbdg_office", 4, "¿Cuál es el valor U de las ventanas?", ["IfcWindow"], "valor numérico (W/m²K)", r_valores, "IfcWindow", "ThermalTransmittance")
# Smiley West: viviendas en hilera, IFC4, ARCHICAD; primer piso a -0.25 m.
pregunta("smiley_west", 1, "¿A qué cota está el primer piso?", ["IfcBuildingStorey"], C, r_cota, "primer piso")
pregunta("smiley_west", 2, "¿Cuántas puertas exteriores tiene el primer piso?", ["IfcDoor"], "conteo", r_contar, "IfcDoor", "primer piso", "IsExternal", True)
pregunta("smiley_west", 2, "¿Cuántas placas o muros portantes tiene el edificio?", ["IfcWall"], "conteo", r_contar, "IfcWall", None, "LoadBearing", True)
pregunta("smiley_west", 2, "¿Cuál es el metrado de muros del sótano, como área lateral neta en m²?", ["IfcWall"], "suma (m²)", r_suma, "IfcWall", "sótano", "NetSideArea", "m²")
pregunta("smiley_west", 2, "¿Cuántos ambientes tiene el tercer piso?", ["IfcSpace"], "conteo + lista", r_ambientes, "tercer piso")
pregunta("smiley_west", 3, "¿Cuál es la altura de entrepiso entre el primer y el segundo piso?", ["IfcBuildingStorey"], C, r_entrepiso, "primer piso", "segundo piso")
pregunta("smiley_west", None, "¿Cuál es el volumen de las losas del segundo piso?", ["IfcSlab"], "suma (m³)", r_volumen, "IfcSlab", "segundo piso")
pregunta("smiley_west", 4, "¿Quién fabricó las puertas?", ["IfcDoor"], "texto", r_valores, "IfcDoor", "Manufacturer")
pregunta("smiley_west", 4, "¿Qué resistencia al fuego tienen las puertas?", ["IfcDoor"], "texto", r_valores, "IfcDoor", "FireRating")
# City House Munich: vivienda urbana, IFC4X3, Revit 2025; niveles repetidos y sin cantidades.
pregunta("city_house_munich", 1, "¿A qué cota está el tercer piso?", ["IfcBuildingStorey"], C, r_cota, "tercer piso")
pregunta("city_house_munich", 2, "¿Cuántas puertas hay en el primer piso?", ["IfcDoor"], "conteo", r_contar, "IfcDoor", "primer piso")
pregunta("city_house_munich", 2, "¿Cuántos ambientes tiene el sótano y cuáles son?", ["IfcSpace"], "conteo + lista", r_ambientes, "sótano")
pregunta("city_house_munich", 2, "¿Cuántas placas o muros portantes hay en la vivienda?", ["IfcWall"], "conteo", r_contar, "IfcWall", None, "LoadBearing", True)
pregunta("city_house_munich", 1, "¿Quién fabricó las ventanas?", ["IfcWindow"], "texto", r_valores, "IfcWindow", "Manufacturer")
pregunta("city_house_munich", None, "¿Cuál es el área del ambiente más grande del primer piso?", ["IfcSpace"], "valor numérico (m²)", r_mayor_ambiente, "primer piso")
pregunta("city_house_munich", 3, "¿Cuál es la altura de entrepiso entre el primer y el segundo piso?", ["IfcBuildingStorey"], C, r_entrepiso, "primer piso", "segundo piso")
pregunta("city_house_munich", 4, "¿Qué resistencia al fuego tienen las puertas?", ["IfcDoor"], "texto", r_valores, "IfcDoor", "FireRating")
pregunta("city_house_munich", None, "¿Cuál es el volumen de las losas del segundo piso?", ["IfcSlab"], "suma (m³)", r_volumen, "IfcSlab", "segundo piso")
# Fantasy Hotel 2: hotel de 5 niveles, IFC4, Revit 2024, unidades en mm; zapatas modeladas como losas.
pregunta("fantasy_hotel_2", 1, "¿A qué cota está el segundo piso del hotel?", ["IfcBuildingStorey"], C, r_cota, "segundo piso")
pregunta("fantasy_hotel_2", 2, "¿Cuántas puertas tiene el segundo piso?", ["IfcDoor"], "conteo", r_contar, "IfcDoor", "segundo piso")
pregunta("fantasy_hotel_2", 2, "¿Cuántas columnas hay en el tercer piso?", ["IfcColumn"], "conteo", r_contar, "IfcColumn", "tercer piso")
pregunta("fantasy_hotel_2", 2, "¿Cuántos muros de tabiquería (no portantes) tiene el hotel?", ["IfcWall"], "conteo", r_contar, "IfcWall", None, "LoadBearing", False)
pregunta("fantasy_hotel_2", 1, "¿Qué resistencia al fuego tienen las ventanas?", ["IfcWindow"], "texto", r_valores, "IfcWindow", "FireRating")
pregunta("fantasy_hotel_2", 2, "¿Cuántos muros tienen una resistencia al fuego de 1 hora?", ["IfcWall"], "conteo", r_contar, "IfcWall", None, "FireRating", "1 HR")
pregunta("fantasy_hotel_2", 3, "¿Cuál es el volumen total de las zapatas?", ["IfcFooting", "IfcSlab"], "suma (m³)", r_volumen_zapatas)
pregunta("fantasy_hotel_2", 3, "¿Cuál es la altura de entrepiso entre el segundo y el tercer piso?", ["IfcBuildingStorey"], C, r_entrepiso, "segundo piso", "tercer piso")
pregunta("fantasy_hotel_2", 4, "¿Cuál es el valor U de las ventanas?", ["IfcWindow"], "valor numérico (W/m²K)", r_valores, "IfcWindow", "ThermalTransmittance")


def main():
    cache, filas = {}, []
    for i, p in enumerate(P, 1):
        if p["modelo"] not in cache:
            cache[p["modelo"]] = Modelo(p["modelo"])
        M = cache[p["modelo"]]
        r = p["funcion"](M, *p["args"], **p["kw"])
        respondible = r.get("respondible", "sí")
        cat = 4 if respondible == "no" else (p["categoria"] or r.get("categoria"))
        if p["categoria"] == 4 and respondible == "sí":
            raise ValueError(f"{p['modelo']}: «{p['texto']}» tiene respuesta; no es de información incompleta")
        pisos = [a for a in p["args"] if isinstance(a, str) and a in M.pisos]
        argumentos = ", ".join([repr(a) for a in p["args"]] + [f"{k}={v!r}" for k, v in p["kw"].items()])
        filas.append({
            "id": f"P{i:03d}", "proyecto": p["modelo"], "modelo": "arc", "ifc": M.ruta, "esquema": M.m.schema,
            "categoria": cat, "categoria_nombre": CATEGORIAS[cat],
            "pregunta": p["texto"], "pregunta_es": p["texto"],
            "referencia": "ABSTENCION" if respondible == "no" else r["valor"],
            "unidad": r.get("unidad") or "", "respuesta_es": r["respuesta_es"],
            "global_ids": r["global_ids"], "respondible": respondible,
            "niveles_ifc": [n for piso in pisos for n in M.pisos[piso]],
            "clases_ifc": p["clases"], "tipo_respuesta": p["tipo"],
            "terminos_locales": [t for t in TERMINOS_LOCALES if t in p["texto"].lower()],
            "criterio": r["criterio"], "codigo": f"{p['funcion'].__name__}({argumentos})",
            "origen": "propia (respuesta calculada por código)",
        })
    SALIDAS.mkdir(exist_ok=True)
    with open(SALIDAS / "preguntas_propias_v1.jsonl", "w", encoding="utf-8") as f:
        for fila in filas:
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")
    with open(SALIDAS / "preguntas_propias_v1.csv", "w", newline="", encoding="utf-8-sig") as f:
        campos = [k for k in filas[0] if k not in ("pregunta", "global_ids")] + ["n_global_ids"]
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        for fila in filas:
            w.writerow({**fila, "n_global_ids": len(fila["global_ids"]),
                        **{k: "; ".join(map(str, fila[k])) for k in ("niveles_ifc", "clases_ifc", "terminos_locales")}})
    por_cat = Counter(f["categoria_nombre"] for f in filas)
    print(f"{len(filas)} preguntas en {len(cache)} modelos: {dict(por_cat)}")
    print(f"Respondibles: {sum(f['respondible'] == 'sí' for f in filas)}; abstención: "
          f"{sum(f['respondible'] == 'no' for f in filas)}")


if __name__ == "__main__":
    main()
