"""Línea base estática (condición C0): el LLM genera el código en una sola pasada.

No observa resultados intermedios, no consulta el glosario y no verifica: escribe
un script, se ejecuta una vez y lo que imprima es la respuesta.
"""
from __future__ import annotations

import json
import time

from . import entorno, herramientas
from .agente import Respuesta, _BLOQUE, _json_final
from .config import Config
from .llm import LLM, ClienteLLM

PROMPT = """Escribe un único script de Python que responda una consulta sobre un modelo BIM en formato IFC.
Ya están definidos: model (archivo IFC abierto con IfcOpenShell), ue (ifcopenshell.util.element), \
nivel_de(elemento) y psets(elemento).
El script debe terminar imprimiendo una sola línea con este JSON:
{{"respuesta": "texto en español", "valor": <número, texto o null>, "global_ids": ["..."], "abstencion": false}}
Si el dato no existe en el modelo, usa "abstencion": true y "valor": null.
Responde solo con el bloque ```python.

Resumen del modelo:
{resumen}

Consulta: {pregunta}"""


class LineaBase:
    def __init__(self, cfg: Config | None = None, llm: LLM | None = None):
        self.cfg = cfg or Config()
        self.llm = llm or ClienteLLM(self.cfg)

    def consultar(self, pregunta: str, ruta_ifc: str) -> Respuesta:
        inicio = time.time()
        resumen = json.dumps(herramientas.resumen_modelo(ruta_ifc), ensure_ascii=False, indent=1)
        texto, tokens = self.llm.chat(
            [{"role": "user", "content": PROMPT.format(resumen=resumen, pregunta=pregunta)}]
        )
        bloques = [c for lang, c in _BLOQUE.findall(texto) if lang.lower() in ("python", "py", "")]
        codigo = bloques[0].strip() if bloques else texto.strip()
        r = entorno.ejecutar(codigo, ruta_ifc, self.cfg.timeout_codigo, self.cfg.max_salida)
        paso = {"tipo": "codigo", "entrada": codigo, "ok": r.ok,
                "salida": r.salida if r.ok else r.error, "truncado": r.truncado}
        comun = dict(pasos=[paso], llamadas_llm=1, tokens=tokens)

        final = None
        if r.ok:
            for linea in reversed(r.salida.strip().splitlines()):
                final = _json_final(linea)
                if final:
                    break
        seg = round(time.time() - inicio, 2)
        if final is None:
            # La línea base no reintenta: un fallo de ejecución es una respuesta fallida.
            motivo = r.error if not r.ok else "El script no imprimió el JSON final."
            return Respuesta(texto="Sin respuesta: el código generado falló.", motivos=[motivo],
                             segundos=seg, **comun)
        return Respuesta(texto=str(final["respuesta"]), valor=final["valor"],
                         global_ids=final["global_ids"], abstencion=bool(final["abstencion"]),
                         segundos=seg, **comun)
