"""Paso 3. Inventario de los modelos IFC sin cargarlos en memoria.

Lee la cabecera STEP y cuenta las entidades por clase con una pasada sobre el texto,
de modo que también funciona con los archivos de más de 300 MB.

Salida: salidas/inventario_modelos.csv

    python datos_pipeline/03_inventario_ifc.py
"""
import re
from collections import Counter
from multiprocessing import Pool

import pandas as pd

from config import DATOS, SALIDAS

ENTIDAD = re.compile(rb"^#\d+\s*=\s*(IFC[A-Z0-9]+)", re.M)
CLASES = {
    "niveles": ("IFCBUILDINGSTOREY",), "espacios": ("IFCSPACE",),
    "muros": ("IFCWALL", "IFCWALLSTANDARDCASE"), "losas": ("IFCSLAB",),
    "vigas": ("IFCBEAM",), "columnas": ("IFCCOLUMN",),
    "puertas": ("IFCDOOR",), "ventanas": ("IFCWINDOW",),
    "proxies": ("IFCBUILDINGELEMENTPROXY",),
    "conjuntos_propiedades": ("IFCPROPERTYSET",), "conjuntos_cantidades": ("IFCELEMENTQUANTITY",),
}


def licencia(texto: str) -> str:
    t = texto.lower()
    if "gnu general public" in t:
        return "GPLv3"
    if t.lstrip().startswith("mit license"):
        return "MIT"
    if "kit ifc examples" in t:
        return "KIT, uso sin restricciones"
    if "common building information model" in t:
        return "Términos de reutilización de buildingSMART alliance"
    if "licenses/by/3.0" in t or "attribution 3.0" in t:
        return "CC BY 3.0"
    if "creative commons" in t or "creativecommons" in t:
        return "CC BY 4.0"
    return "Otra (ver license.txt)"


def inventariar(ruta):
    conteo, cola = Counter(), b""
    with open(ruta, "rb") as f:
        cabecera = f.read(4000).decode("latin-1")
        f.seek(0)
        while bloque := f.read(8 << 20):
            bloque = cola + bloque
            corte = bloque.rfind(b"\n") + 1          # no partir una línea entre bloques
            conteo.update(ENTIDAD.findall(bloque[:corte]))
            cola = bloque[corte:]
        conteo.update(ENTIDAD.findall(cola))
    esquema = re.search(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']+)'", cabecera)
    nombre = re.search(r"FILE_NAME\s*\((.*?)\);", cabecera, re.S)
    campos = re.findall(r"'((?:[^']|'')*)'", nombre.group(1)) if nombre else []
    lic = ruta.parent / "license.txt"
    fila = {
        "proyecto": ruta.parent.name, "modelo": ruta.stem,
        "tamano_mb": round(ruta.stat().st_size / 1e6, 1),
        "esquema": esquema.group(1) if esquema else None,
        "aplicacion": (campos[-2] if len(campos) >= 2 else "")[:60],
        "entidades": sum(conteo.values()), "clases_distintas": len(conteo),
        "licencia": licencia(lic.read_text(encoding="utf-8", errors="replace")) if lic.exists() else "sin archivo",
    }
    for columna, clases in CLASES.items():
        fila[columna] = sum(conteo[c.encode()] for c in clases)
    return fila


if __name__ == "__main__":
    rutas = sorted(DATOS.glob("projects/*/*.ifc"))
    with Pool(2) as pool:
        filas = pool.map(inventariar, rutas, chunksize=1)
    inv = pd.DataFrame(filas)
    preguntas = pd.read_csv(DATOS / "QA" / "ifc-bench-v2.csv")
    n = preguntas.groupby(["project", "ifc_model"]).size().rename("preguntas")
    inv = inv.merge(n, left_on=["proyecto", "modelo"], right_index=True, how="left")
    inv["preguntas"] = inv["preguntas"].fillna(0).astype(int)
    SALIDAS.mkdir(exist_ok=True)
    inv.to_csv(SALIDAS / "inventario_modelos.csv", index=False)
    con = inv[inv["preguntas"] > 0]
    print(f"Modelos: {len(inv)} ({inv['tamano_mb'].sum():.0f} MB); con preguntas: {len(con)} ({con['tamano_mb'].sum():.0f} MB)")
    print("Esquemas (con preguntas):", con["esquema"].value_counts().to_dict())
    print("Licencias (con preguntas):", con["licencia"].value_counts().to_dict())
    print("Sin niveles:", con.loc[con["niveles"] == 0, ["proyecto", "modelo"]].values.tolist())
    print("Sin cantidades (Qto):", int((con["conjuntos_cantidades"] == 0).sum()), "de", len(con))
    print("Sin espacios:", int((con["espacios"] == 0).sum()), "de", len(con))
