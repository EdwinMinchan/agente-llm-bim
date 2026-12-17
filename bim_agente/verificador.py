"""Verificador de evidencia.

Contrasta la respuesta propuesta con lo que el agente ejecutó realmente y decide:

    entregar    la respuesta se sustenta en los resultados ejecutados
    reintentar  falta sustento; se devuelve al orquestador con los motivos
    abstener    no se logró sustentar tras los reintentos (lo decide el agente)

Las reglas son deterministas. Opcionalmente, un LLM da una segunda opinión.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from . import herramientas
from .llm import LLM

# Números sueltos: no cuenta los dígitos dentro de un GlobalId o de un nombre.
_NUMERO = re.compile(r"(?<![\w.])-?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?(?!\w)")


@dataclass
class Veredicto:
    decision: str  # "entregar" | "reintentar"
    motivos: list[str] = field(default_factory=list)

    @property
    def aprobado(self) -> bool:
        return self.decision == "entregar"


def _numeros(texto: str) -> list[float]:
    salida = []
    for n in _NUMERO.findall(texto):
        try:
            salida.append(float(n.replace(",", ".")))
        except ValueError:
            pass
    return salida


def _coincide(valor: float, candidatos: list[float]) -> bool:
    for c in candidatos:
        if abs(c - valor) <= 1e-6 * max(1.0, abs(valor)) or round(c, 2) == round(valor, 2):
            return True
    return False


def verificar(
    propuesta: dict[str, Any],
    evidencias: list[dict[str, Any]],
    ruta_ifc: str,
    pregunta: str = "",
    llm: LLM | None = None,
) -> Veredicto:
    motivos: list[str] = []
    exitosas = [e for e in evidencias if e.get("ok")]
    salidas = "\n".join(e.get("salida", "") for e in exitosas)
    hubo_truncado = any(e.get("truncado") for e in exitosas)

    # R1. Sin ejecución no hay evidencia: vale también para abstenerse.
    if not exitosas:
        return Veredicto(
            "reintentar",
            ["No hay ninguna ejecución exitosa sobre el modelo. Explore el modelo con código antes de responder."],
        )

    if propuesta.get("abstencion"):
        # Una abstención con exploración previa se entrega tal cual.
        return Veredicto("entregar")

    ids = [str(g) for g in (propuesta.get("global_ids") or [])]
    valor = propuesta.get("valor")

    # R2. Los GlobalId citados deben existir en el modelo.
    inexistentes = [g for g in ids if not herramientas.existe_global_id(ruta_ifc, g)]
    if inexistentes:
        motivos.append(f"GlobalId que no existen en el modelo: {inexistentes[:5]}.")

    # R3. Los GlobalId citados deben haber aparecido en los resultados ejecutados.
    if ids and not hubo_truncado:
        ausentes = [g for g in ids if g not in salidas and g not in inexistentes]
        if ausentes:
            motivos.append(
                f"{len(ausentes)} GlobalId citados no aparecen en ninguna salida ejecutada. "
                "Imprima con print los GlobalId de los elementos que sustentan la respuesta."
            )

    # R4. El valor de la respuesta debe aparecer en los resultados ejecutados.
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        if not _coincide(float(valor), _numeros(salidas)):
            motivos.append(
                f"El valor {valor} no aparece en ninguna salida ejecutada. "
                "Calcule el valor con código e imprímalo."
            )
    elif isinstance(valor, str) and 0 < len(valor) <= 40:
        if valor.lower() not in salidas.lower():
            motivos.append(f"El valor '{valor}' no aparece en ninguna salida ejecutada.")

    # R5. Una respuesta sin valor y sin elementos citados no es comprobable.
    if valor is None and not ids:
        motivos.append(
            "La respuesta no indica un valor ni cita GlobalId. Indique el valor y los elementos que lo sustentan."
        )

    if not motivos and llm is not None:
        opinion = _segunda_opinion(llm, pregunta, propuesta, salidas)
        if opinion:
            motivos.append(opinion)

    return Veredicto("reintentar" if motivos else "entregar", motivos)


_PROMPT_JUEZ = """Eres un revisor estricto. Decide si la RESPUESTA a la PREGUNTA se sustenta \
únicamente en la EVIDENCIA (salidas de código ejecutado sobre un modelo IFC).
Responde con una sola línea que empiece por SUSTENTADA o por NO_SUSTENTADA, seguida de un motivo breve.

PREGUNTA: {pregunta}
RESPUESTA: {respuesta}
EVIDENCIA:
{evidencia}"""


def _segunda_opinion(llm: LLM, pregunta: str, propuesta: dict, salidas: str) -> str | None:
    texto, _ = llm.chat(
        [{
            "role": "user",
            "content": _PROMPT_JUEZ.format(
                pregunta=pregunta, respuesta=propuesta.get("respuesta", ""), evidencia=salidas[-4000:]
            ),
        }]
    )
    primera = texto.strip().splitlines()[0] if texto.strip() else ""
    if primera.upper().startswith("NO_SUSTENTADA"):
        return "El revisor considera que la respuesta no se sustenta en la evidencia: " + primera[13:].strip(" :.-")
    return None
