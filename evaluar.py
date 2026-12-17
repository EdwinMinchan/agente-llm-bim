"""Evalúa una o varias condiciones sobre un conjunto de preguntas.

El conjunto es un archivo JSONL con una pregunta por línea:
    {"id": "d1", "ifc": "datos/demo.ifc", "pregunta": "...", "referencia": 3, "categoria": "agregacion"}
Para las preguntas de información incompleta, use "referencia": "ABSTENCION".

Uso:
    python evaluar.py datos/preguntas_demo.jsonl --condiciones C0 C1 C2 C3 --salida resultados
Genera resultados/detalle.csv, resultados/trazas.jsonl y un resumen por condición.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from bim_agente.agente import AgenteBIM, Respuesta
from bim_agente.config import Config
from bim_agente.glosario import normalizar
from bim_agente.linea_base import LineaBase

ABSTENCION = "ABSTENCION"


def es_correcta(r: Respuesta, referencia) -> bool:
    """Compara con la respuesta de referencia. Los números admiten 1 % de tolerancia.

    Las respuestas de texto libre requieren un evaluador (LLM validado con una muestra
    manual); aquí solo se comprueba que la referencia aparezca en la respuesta.
    """
    if referencia == ABSTENCION:
        return r.abstencion
    if r.abstencion:
        return False
    if isinstance(referencia, bool):
        return r.valor is referencia
    if isinstance(referencia, (int, float)):
        try:
            return abs(float(r.valor) - referencia) <= 0.01 * max(1.0, abs(referencia))
        except (TypeError, ValueError):
            return False
    ref = normalizar(str(referencia))
    return ref == normalizar(str(r.valor)) or ref in normalizar(r.texto)


def construir(condicion: str, llm=None):
    if condicion == "C0":
        return LineaBase(Config(), llm=llm)
    return AgenteBIM(Config.condicion(condicion), llm=llm)


def evaluar(preguntas: list[dict], condiciones: list[str], salida: Path, fabrica=construir) -> dict:
    salida.mkdir(parents=True, exist_ok=True)
    filas, resumen = [], {}
    with (salida / "trazas.jsonl").open("w", encoding="utf-8") as trazas:
        for c in condiciones:
            sistema = fabrica(c)
            for p in preguntas:
                try:
                    r = sistema.consultar(p["pregunta"], p["ifc"])
                except Exception as e:  # un fallo del LLM no debe detener la corrida
                    r = Respuesta(texto=f"Error: {e}", motivos=[repr(e)])
                ok = es_correcta(r, p["referencia"])
                filas.append({
                    "condicion": c, "id": p["id"], "categoria": p.get("categoria", ""),
                    "correcta": int(ok), "abstencion": int(r.abstencion),
                    "incorrecta_entregada": int(not ok and not r.abstencion),
                    "con_global_ids": int(bool(r.global_ids)), "verificada": int(r.verificada),
                    "llamadas_llm": r.llamadas_llm, "tokens": r.tokens, "segundos": r.segundos,
                    "valor": r.valor, "referencia": p["referencia"],
                })
                trazas.write(json.dumps({"condicion": c, "id": p["id"], **r.como_dict()},
                                        ensure_ascii=False, default=str) + "\n")
    with (salida / "detalle.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)

    por_cond = defaultdict(list)
    for fila in filas:
        por_cond[fila["condicion"]].append(fila)
    for c, fs in por_cond.items():
        n = len(fs)
        resumen[c] = {
            "n": n,
            "exactitud": round(sum(f["correcta"] for f in fs) / n, 4),
            "tasa_abstencion": round(sum(f["abstencion"] for f in fs) / n, 4),
            "incorrectas_entregadas": round(sum(f["incorrecta_entregada"] for f in fs) / n, 4),
            "tokens_promedio": round(sum(f["tokens"] for f in fs) / n, 1),
            "segundos_promedio": round(sum(f["segundos"] for f in fs) / n, 2),
        }
    (salida / "resumen.json").write_text(json.dumps(resumen, indent=2), encoding="utf-8")
    return resumen


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("preguntas", help="archivo JSONL con las preguntas")
    ap.add_argument("--condiciones", nargs="+", default=["C3"], choices=["C0", "C1", "C2", "C3"])
    ap.add_argument("--salida", default="resultados")
    a = ap.parse_args()
    preguntas = [json.loads(l) for l in Path(a.preguntas).read_text(encoding="utf-8").splitlines() if l.strip()]
    resumen = evaluar(preguntas, a.condiciones, Path(a.salida))
    print(f"{'cond':<5}{'n':>4}{'exactitud':>11}{'abstención':>12}{'incorr.':>9}{'tokens':>9}{'seg':>7}")
    for c, r in resumen.items():
        print(f"{c:<5}{r['n']:>4}{r['exactitud']:>11.1%}{r['tasa_abstencion']:>12.1%}"
              f"{r['incorrectas_entregadas']:>9.1%}{r['tokens_promedio']:>9.0f}{r['segundos_promedio']:>7.1f}")


if __name__ == "__main__":
    main()
