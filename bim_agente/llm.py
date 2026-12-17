"""Clientes de LLM: uno real (API compatible con OpenAI) y uno guionado para pruebas."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from .config import Config

Mensajes = list[dict[str, str]]


class LLM(Protocol):
    def chat(self, mensajes: Mensajes) -> tuple[str, int]:
        """Devuelve (texto de la respuesta, tokens consumidos)."""


class ClienteLLM:
    """Cliente para cualquier servidor con la API de chat de OpenAI."""

    def __init__(self, cfg: Config):
        from openai import OpenAI

        self.cfg = cfg
        self._cli = OpenAI(base_url=cfg.base_url, api_key=cfg.api_key)

    def chat(self, mensajes: Mensajes) -> tuple[str, int]:
        r = self._cli.chat.completions.create(
            model=self.cfg.modelo, messages=mensajes, temperature=self.cfg.temperatura
        )
        tokens = r.usage.total_tokens if r.usage else 0
        return r.choices[0].message.content or "", tokens


@dataclass
class LLMGuionado:
    """LLM simulado: devuelve respuestas fijas en orden. Sirve para probar el
    ciclo del agente sin un modelo real."""

    respuestas: list[str]
    llamadas: list[Mensajes] = field(default_factory=list)

    def chat(self, mensajes: Mensajes) -> tuple[str, int]:
        self.llamadas.append([dict(m) for m in mensajes])
        if not self.respuestas:
            raise RuntimeError("El LLM guionado se quedó sin respuestas.")
        return self.respuestas.pop(0), 0
