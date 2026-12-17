"""Mide un LLM local servido con Ollama: tiempo de carga, latencia, tokens por segundo y
memoria de video ocupada. Se ejecuta en la PC con la GPU (RTX 5070 Ti, 12 GB), no en el
pipeline de datos.

Antes de ejecutarlo:
    1. Instale Ollama (https://ollama.com) y deje el servicio en marcha.
    2. Descargue los modelos:
           ollama pull qwen2.5-coder:7b
           ollama pull qwen2.5-coder:14b

Uso, desde la carpeta de evidencias:
    python medir_llm.py --modelos qwen2.5-coder:7b qwen2.5-coder:14b

Salida: salidas/medicion_llm.csv (una fila por modelo y consulta) y un resumen en pantalla.
"""
import argparse
import csv
import json
import statistics
import subprocess
import time
import urllib.request
from pathlib import Path

URL = "http://localhost:11434"
SALIDAS = Path(__file__).resolve().parent / "salidas"
CONSULTAS = [
    "Escribe código Python con IfcOpenShell que cuente las puertas (IfcDoor) de cada nivel "
    "(IfcBuildingStorey) de un modelo IFC abierto en la variable model. Responde solo con el código.",
    "Explica en dos frases qué indica la propiedad LoadBearing de Pset_WallCommon en un modelo IFC.",
    'Responde solo con un JSON con las claves "respuesta" y "valor" para este dato: '
    "hay 7 puertas en el segundo piso.",
]


def llamar(ruta, datos=None, timeout=900):
    pedido = urllib.request.Request(URL + ruta, data=json.dumps(datos).encode() if datos else None,
                                    headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(pedido, timeout=timeout) as r:
        return json.load(r)


def gpu():
    try:
        salida = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used",
                                 "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10).stdout
        nombre, total, usada = [x.strip() for x in salida.splitlines()[0].split(",")]
        return nombre, round(float(total) / 1024, 1), round(float(usada) / 1024, 1)
    except Exception:
        return None, None, None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modelos", nargs="+", default=["qwen2.5-coder:7b", "qwen2.5-coder:14b"])
    ap.add_argument("--contexto", type=int, default=8192, help="tamaño de contexto (num_ctx)")
    a = ap.parse_args()
    version = llamar("/api/version").get("version")
    nombre_gpu, vram_total, _ = gpu()
    print(f"Ollama {version}; GPU: {nombre_gpu} ({vram_total} GB)")
    filas = []
    for modelo in a.modelos:
        for i, consulta in enumerate(CONSULTAS, 1):
            t0 = time.time()
            r = llamar("/api/generate", {"model": modelo, "prompt": consulta, "stream": False,
                                         "options": {"temperature": 0, "num_ctx": a.contexto}})
            latencia = time.time() - t0
            cargados = llamar("/api/ps").get("models", [])
            vram = next((m.get("size_vram") for m in cargados if modelo in (m.get("name"), m.get("model"))), None)
            _, _, usada = gpu()
            filas.append({
                "modelo": modelo, "consulta": i, "num_ctx": a.contexto,
                "carga_s": round(r.get("load_duration", 0) / 1e9, 2),
                "tokens_entrada": r.get("prompt_eval_count"), "tokens_salida": r.get("eval_count"),
                "tokens_por_s": round(r["eval_count"] / (r["eval_duration"] / 1e9), 1) if r.get("eval_duration") else None,
                "latencia_s": round(latencia, 2),
                "vram_modelo_gb": round(vram / 1e9, 2) if vram else None,
                "vram_gpu_usada_gb": usada, "gpu": nombre_gpu, "ollama": version,
                "respuesta_inicio": (r.get("response") or "")[:120].replace("\n", " "),
            })
            print(f"{modelo} consulta {i}: {filas[-1]['tokens_por_s']} tokens/s, {filas[-1]['latencia_s']} s, "
                  f"VRAM {filas[-1]['vram_modelo_gb']} GB")
    SALIDAS.mkdir(exist_ok=True)
    with open(SALIDAS / "medicion_llm.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    for modelo in a.modelos:
        fs = [f for f in filas if f["modelo"] == modelo]
        print(f"Resumen {modelo}: mediana {statistics.median(f['tokens_por_s'] for f in fs)} tokens/s, "
              f"latencia mediana {statistics.median(f['latencia_s'] for f in fs)} s, VRAM {fs[-1]['vram_modelo_gb']} GB")


if __name__ == "__main__":
    main()
