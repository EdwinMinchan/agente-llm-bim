"""Paso 5. Comprueba que cada modelo con preguntas abre con IfcOpenShell y mide cuánto tarda.

Cada modelo se abre en un proceso aparte con límite de tiempo. Además de la carga, registra
qué proporción de los conjuntos de propiedades usa nombres estándar (Pset_/Qto_), que es
una medida directa de la heterogeneidad que debe tolerar el agente.

Salida: salidas/diagnostico_carga.csv

    python datos_pipeline/05_diagnostico_carga.py [--limite-s 300]
"""
import argparse
import json
import subprocess
import sys
import time

import pandas as pd

from config import DATOS, SALIDAS

SONDA = r"""
import json, sys, time, collections
import ifcopenshell, ifcopenshell.util.element as ue
t0 = time.time(); m = ifcopenshell.open(sys.argv[1]); carga = time.time() - t0
nombres = collections.Counter(p.Name or "" for p in m.by_type("IfcPropertySet"))
estandar = sum(n for k, n in nombres.items() if k.startswith(("Pset_", "Qto_")))
elementos = m.by_type("IfcElement")
sin_nivel = sum(1 for e in elementos[:2000] if ue.get_container(e) is None)
espacios = m.by_type("IfcSpace")
try:
    import resource; pico = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
except ImportError:
    pico = None
print(json.dumps({
    "carga_s": round(carga, 1), "memoria_pico_mb": pico and round(pico),
    "elementos": len(elementos), "nombres_pset_distintos": len(nombres),
    "pct_psets_estandar": round(100 * estandar / max(sum(nombres.values()), 1), 1),
    "pct_elementos_sin_contenedor": round(100 * sin_nivel / max(min(len(elementos), 2000), 1), 1),
    "espacios_con_contenedor": sum(1 for e in espacios if ue.get_container(e) is not None),
    "espacios": len(espacios),
}))
"""

ap = argparse.ArgumentParser()
ap.add_argument("--limite-s", type=int, default=300)
a = ap.parse_args()

inv = pd.read_csv(SALIDAS / "inventario_modelos.csv")
inv = inv[inv["preguntas"] > 0].sort_values("tamano_mb")
filas = []
for r in inv.itertuples():
    ruta = DATOS / "projects" / r.proyecto / f"{r.modelo}.ifc"
    fila = {"proyecto": r.proyecto, "modelo": r.modelo, "tamano_mb": r.tamano_mb, "abre": False}
    t0 = time.time()
    try:
        p = subprocess.run([sys.executable, "-c", SONDA, str(ruta)], capture_output=True,
                           text=True, timeout=a.limite_s)
        if p.returncode == 0:
            fila.update(json.loads(p.stdout.strip().splitlines()[-1]), abre=True)
        else:
            fila["error"] = p.stderr.strip().splitlines()[-1][:120] if p.stderr.strip() else f"código {p.returncode}"
    except subprocess.TimeoutExpired:
        fila["error"] = f"tiempo agotado ({a.limite_s} s)"
    fila["total_s"] = round(time.time() - t0, 1)
    filas.append(fila)
    print(fila, flush=True)

d = pd.DataFrame(filas)
d.to_csv(SALIDAS / "diagnostico_carga.csv", index=False)
ok = d[d["abre"]]
print(f"\nAbren {len(ok)} de {len(d)} modelos; carga mediana {ok['carga_s'].median()} s, máxima {ok['carga_s'].max()} s")
