"""Mide un LLM servido con una API compatible con OpenAI: tiempo hasta la primera respuesta,
tiempo total y tokens por segundo en tres consultas de prueba del dominio BIM.

Configuración (las mismas variables de entorno del prototipo):
    LLM_BASE_URL   URL del servidor, terminada en /v1
    LLM_API_KEY    clave del servidor

Uso, desde la carpeta del proyecto:
    python medir_llm.py --modelos <modelo-7b> <modelo-14b> [--repeticiones 3]

Salida: salidas/medicion_llm.csv (una fila por modelo, consulta y repetición) y un resumen en
pantalla. Si nvidia-smi está disponible, registra también la memoria de GPU en uso.
"""
import argparse
import csv
import os
import shutil
import statistics
import subprocess
import time
from pathlib import Path

from openai import OpenAI

SALIDAS = Path(__file__).resolve().parent / "salidas"
CONSULTAS = [
    "Escribe código Python con IfcOpenShell que cuente las puertas (IfcDoor) de cada nivel "
    "(IfcBuildingStorey) de un modelo IFC abierto en la variable model. Responde solo con el código.",
    "Explica en dos frases qué indica la propiedad LoadBearing de Pset_WallCommon en un modelo IFC.",
    'Responde solo con un JSON con las claves "respuesta" y "valor" para este dato: '
    "hay 7 puertas en el segundo piso.",
]


def memoria_gpu_gb():
    if not shutil.which("nvidia-smi"):
        return None
    try:
        salida = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                capture_output=True, text=True, timeout=10).stdout
        return round(sum(float(x) for x in salida.split()) / 1024, 2)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def medir(cliente, modelo, consulta):
    t0 = time.perf_counter()
    primera, partes, uso = None, [], None
    argumentos = dict(model=modelo, messages=[{"role": "user", "content": consulta}], temperature=0, stream=True)
    try:
        flujo = cliente.chat.completions.create(stream_options={"include_usage": True}, **argumentos)
    except Exception:  # algunos servidores no aceptan stream_options
        flujo = cliente.chat.completions.create(**argumentos)
    for trozo in flujo:
        if trozo.choices and trozo.choices[0].delta.content:
            if primera is None:
                primera = time.perf_counter() - t0
            partes.append(trozo.choices[0].delta.content)
        if getattr(trozo, "usage", None):
            uso = trozo.usage
    total = time.perf_counter() - t0
    texto = "".join(partes)
    tokens, estimado = (uso.completion_tokens, False) if uso else (max(1, len(texto) // 4), True)
    generacion = total - (primera or 0)
    return dict(primera_respuesta_s=round(primera or total, 2), total_s=round(total, 2), tokens_salida=tokens,
                tokens_estimados=estimado,
                tokens_por_segundo=round(tokens / generacion, 1) if generacion > 0 else None)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--modelos", nargs="+", required=True)
    ap.add_argument("--repeticiones", type=int, default=3)
    a = ap.parse_args()
    cliente = OpenAI(base_url=os.environ["LLM_BASE_URL"], api_key=os.environ.get("LLM_API_KEY", "sin-clave"))
    filas = []
    for modelo in a.modelos:
        for i, consulta in enumerate(CONSULTAS, 1):
            for r in range(1, a.repeticiones + 1):
                fila = dict(modelo=modelo, consulta=i, repeticion=r, **medir(cliente, modelo, consulta),
                            memoria_gpu_gb=memoria_gpu_gb())
                filas.append(fila)
                print(f"{modelo} | consulta {i} | repetición {r} | primera respuesta {fila['primera_respuesta_s']} s | "
                      f"{fila['tokens_por_segundo']} tokens/s")
    SALIDAS.mkdir(exist_ok=True)
    with open(SALIDAS / "medicion_llm.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    print("\nResumen (medianas):")
    for modelo in a.modelos:
        xs = [x for x in filas if x["modelo"] == modelo]
        tps = [x["tokens_por_segundo"] for x in xs if x["tokens_por_segundo"]]
        print(f"  {modelo}: primera respuesta {statistics.median(x['primera_respuesta_s'] for x in xs):.2f} s; "
              f"{statistics.median(tps) if tps else 'sin dato'} tokens/s")


if __name__ == "__main__":
    main()
