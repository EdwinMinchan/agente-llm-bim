"""Configuración del agente. Cada interruptor corresponde a una condición experimental.

    C0  línea base estática            -> bim_agente.linea_base
    C1  agente sin glosario ni verificador   usar_glosario=False, usar_verificador=False
    C2  agente con glosario y RAG            usar_glosario=True,  usar_verificador=False
    C3  agente completo                      usar_glosario=True,  usar_verificador=True
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(nombre: str, defecto: str) -> str:
    return os.getenv(nombre, defecto)


@dataclass
class Config:
    # Cualquier servidor compatible con la API de OpenAI (por ejemplo, vLLM o LM Studio)
    # o un proveedor comercial. Se configura con variables de entorno.
    base_url: str = field(default_factory=lambda: _env("LLM_BASE_URL", "http://localhost:8000/v1"))
    api_key: str = field(default_factory=lambda: _env("LLM_API_KEY", "sin-clave"))
    modelo: str = field(default_factory=lambda: _env("LLM_MODEL", "qwen2.5-coder-14b-instruct"))
    temperatura: float = 0.0

    usar_glosario: bool = True
    usar_verificador: bool = True
    # Segunda opinión de un LLM sobre la evidencia, además de las reglas.
    verificador_llm: bool = False

    max_pasos: int = 8          # llamadas al orquestador por consulta
    max_reintentos: int = 2     # veces que el verificador puede devolver la respuesta
    timeout_codigo: int = 60    # segundos por ejecución de código
    max_salida: int = 6000      # caracteres de salida que se devuelven al LLM
    k_glosario: int = 6         # entradas de conocimiento recuperadas

    @classmethod
    def condicion(cls, nombre: str, **kw) -> "Config":
        """Devuelve la configuración de una condición experimental (C1, C2 o C3)."""
        tabla = {
            "C1": dict(usar_glosario=False, usar_verificador=False),
            "C2": dict(usar_glosario=True, usar_verificador=False),
            "C3": dict(usar_glosario=True, usar_verificador=True),
        }
        if nombre not in tabla:
            raise ValueError(f"Condición desconocida: {nombre}. Use C1, C2 o C3.")
        return cls(**tabla[nombre], **kw)
