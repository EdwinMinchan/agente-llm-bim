"""Descarga ifc-bench (preguntas, documentación y modelos IFC) en datos/ifc-bench.

Usa solo la biblioteca estándar de Python. Reanuda los archivos incompletos (.parcial),
verifica cada archivo contra el índice del repositorio (SHA-256 para los archivos LFS y
SHA-1 de git para los demás) y escribe salidas/manifiesto_descarga.csv.

    python descargar_modelos.py                  # todo (~2.1 GB)
    python descargar_modelos.py --max-mb 50      # solo archivos de hasta 50 MB
    python descargar_modelos.py --segundos 160   # se detiene a los 160 s; se reanuda con la misma orden
"""
import argparse
import csv
import hashlib
import json
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = "ifc-bench/ifc-bench"
REVISION = "2ae12a0010e7bf77935346a7f3dd14f03243e5a4"   # v2.1.0 del 15/12/2026
RAIZ = Path(__file__).resolve().parent
DESTINO = RAIZ / "datos" / "ifc-bench"
SALIDAS = RAIZ / "salidas"
API = f"https://huggingface.co/api/datasets/{REPO}/tree/{REVISION}?recursive=true"
BASE = f"https://huggingface.co/datasets/{REPO}/resolve/{REVISION}/"

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--max-mb", type=float, help="omitir archivos más grandes que este tamaño")
ap.add_argument("--segundos", type=float, help="tiempo máximo; lo pendiente se reanuda después")
ap.add_argument("--hilos", type=int, default=6)
a = ap.parse_args()
LIMITE = time.time() + a.segundos if a.segundos else None


def vencido():
    return LIMITE is not None and time.time() > LIMITE


indice = json.load(urllib.request.urlopen(API, timeout=60))
archivos = [x for x in indice if x["type"] == "file" and not x["path"].endswith(".png")]
if a.max_mb:
    archivos = [x for x in archivos if x.get("size", 0) <= a.max_mb * 1e6]
archivos.sort(key=lambda x: x.get("size", 0))


def bajar(x):
    ruta, tam = x["path"], x.get("size", 0)
    destino = DESTINO / ruta
    if destino.exists() and destino.stat().st_size == tam:
        return "completo"
    if vencido():
        return "pendiente"
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_name(destino.name + ".parcial")
    inicio = parcial.stat().st_size if parcial.exists() else 0
    if inicio > tam:
        inicio = 0
    if inicio < tam:
        cabeceras = {"Range": f"bytes={inicio}-"} if inicio else {}
        pedido = urllib.request.Request(BASE + urllib.parse.quote(ruta), headers=cabeceras)
        try:
            with urllib.request.urlopen(pedido, timeout=120) as r:
                if inicio and r.status != 206:      # el servidor ignoró el rango: empezar de cero
                    inicio = 0
                with open(parcial, "ab" if inicio else "wb") as f:
                    while bloque := r.read(1 << 20):
                        f.write(bloque)
                        if vencido():
                            return "pendiente"
        except Exception as e:
            return f"error: {e}"
    if parcial.stat().st_size != tam:
        return "incompleto"
    parcial.replace(destino)
    return "descargado"


def huella(x):
    """Comprueba el archivo contra el índice: SHA-256 (LFS) o SHA-1 de blob git."""
    ruta = DESTINO / x["path"]
    if "lfs" in x:
        h = hashlib.sha256()
        with open(ruta, "rb") as f:
            while b := f.read(1 << 22):
                h.update(b)
        return h.hexdigest(), h.hexdigest() == x["lfs"]["oid"]
    contenido = ruta.read_bytes()
    git = hashlib.sha1(f"blob {len(contenido)}\0".encode() + contenido).hexdigest()
    return hashlib.sha256(contenido).hexdigest(), git == x["oid"]


with ThreadPoolExecutor(a.hilos) as pool:
    estados = list(pool.map(bajar, archivos))
completos = [x for x, e in zip(archivos, estados) if e in ("completo", "descargado")]
mb = sum(x.get("size", 0) for x in completos) / 1e6
print(f"{len(completos)} de {len(archivos)} archivos completos ({mb:.0f} MB); "
      f"nuevos en esta ejecución: {estados.count('descargado')}")
for x, e in zip(archivos, estados):
    if e not in ("completo", "descargado"):
        print(f"   {e}: {x['path']}")
if len(completos) < len(archivos):
    print("Vuelva a ejecutar la misma orden para continuar.")
    sys.exit(1)

# Verificación de integridad; los resultados se guardan para no recalcular.
SALIDAS.mkdir(exist_ok=True)
cache_ruta = SALIDAS / ".verificacion_cache.json"
cache = json.loads(cache_ruta.read_text(encoding="utf-8")) if cache_ruta.exists() else {}
filas = []
for x in archivos:
    clave = f"{x['path']}|{x.get('size', 0)}"
    if clave not in cache:
        if vencido():
            cache_ruta.write_text(json.dumps(cache), encoding="utf-8")
            print("Verificación incompleta por tiempo; vuelva a ejecutar la misma orden.")
            sys.exit(1)
        cache[clave] = huella(x)
    sha, ok = cache[clave]
    filas.append({"archivo": x["path"], "bytes": x.get("size", 0), "sha256": sha,
                  "verificado_contra_indice": "sí" if ok else "NO",
                  "fuente": BASE + x["path"], "revision": REVISION})
cache_ruta.write_text(json.dumps(cache), encoding="utf-8")
with open(SALIDAS / "manifiesto_descarga.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(filas[0]))
    w.writeheader()
    w.writerows(filas)
malos = [f["archivo"] for f in filas if f["verificado_contra_indice"] != "sí"]
print(f"Verificados {len(filas) - len(malos)} de {len(filas)} archivos contra el índice del repositorio.")
for m in malos:
    print("   NO coincide:", m)
sys.exit(1 if malos else 0)
