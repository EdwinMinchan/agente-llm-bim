"""Consulta desde la terminal.

    python -m bim_agente datos/demo.ifc "¿Cuántas puertas cortafuego hay en el piso 2?"
    python -m bim_agente datos/demo.ifc "..." --condicion C0 --pasos
"""
from __future__ import annotations

import argparse

from .agente import AgenteBIM
from .config import Config
from .linea_base import LineaBase


def main() -> None:
    ap = argparse.ArgumentParser(prog="bim_agente", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ifc", help="ruta del archivo IFC")
    ap.add_argument("pregunta", help="consulta en español")
    ap.add_argument("--condicion", choices=["C0", "C1", "C2", "C3"], default="C3",
                    help="C0 línea base; C1 agente; C2 + glosario; C3 + verificador (por defecto)")
    ap.add_argument("--pasos", action="store_true", help="muestra el código ejecutado y sus salidas")
    a = ap.parse_args()

    sistema = LineaBase(Config()) if a.condicion == "C0" else AgenteBIM(Config.condicion(a.condicion))
    r = sistema.consultar(a.pregunta, a.ifc)

    if a.pasos:
        for i, p in enumerate(r.pasos, 1):
            estado = "" if p["tipo"] == "glosario" or p["ok"] else "  [ERROR]"
            print(f"--- paso {i}: {p['tipo']}{estado}\n{p['entrada']}\n>>> {p['salida'].strip()}\n")
    etiqueta = "ABSTENCIÓN" if r.abstencion else "RESPUESTA"
    print(f"{etiqueta}: {r.texto}")
    if r.global_ids:
        print(f"GlobalId ({len(r.global_ids)}): {', '.join(r.global_ids)}")
    for m in r.motivos:
        print(f"  motivo: {m}")
    print(f"[{a.condicion}] verificada={r.verificada}  llamadas={r.llamadas_llm}  "
          f"tokens={r.tokens}  {r.segundos} s")


if __name__ == "__main__":
    main()
