"""Base de conocimiento: glosario BIM español–inglés y notas de IFC, con
recuperación léxica BM25.

La recuperación es léxica a propósito: no requiere un modelo de embeddings y es
reproducible. Para búsqueda semántica o híbrida, reemplace `BaseConocimiento.buscar`.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

DIR = Path(__file__).parent / "conocimiento"

VACIAS = {
    "a", "al", "con", "cual", "cuales", "cuanta", "cuantas", "cuanto", "cuantos", "de",
    "del", "el", "en", "es", "esta", "estan", "hay", "la", "las", "lo", "los", "o", "para",
    "por", "que", "se", "son", "su", "sus", "tiene", "tienen", "un", "una", "y", "modelo",
}


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _raiz(palabra: str) -> str:
    """Reducción mínima de plurales: 'puertas' -> 'puerta', 'paredes' -> 'pared'."""
    if len(palabra) > 4 and palabra.endswith("es") and palabra[-3] not in "aeiou":
        return palabra[:-2]
    if len(palabra) > 3 and palabra.endswith("s"):
        return palabra[:-1]
    return palabra


def tokens(texto: str) -> list[str]:
    palabras = re.findall(r"[a-z0-9_]+", normalizar(texto))
    return [_raiz(p) for p in palabras if p not in VACIAS and len(p) > 1]


@dataclass
class Fragmento:
    titulo: str
    texto: str
    origen: str  # "glosario" o "notas"
    claves: list[str]  # tokens con peso doble (términos en español, título)

    def render(self) -> str:
        return f"- {self.titulo}: {self.texto}" if self.origen == "glosario" else f"- [{self.titulo}] {self.texto}"


class BaseConocimiento:
    def __init__(self, dir_conocimiento: Path = DIR, k1: float = 1.5, b: float = 0.75):
        self.fragmentos: list[Fragmento] = []
        self._cargar_glosario(dir_conocimiento / "glosario.json")
        self._cargar_notas(dir_conocimiento / "notas_ifc.md")
        self.k1, self.b = k1, b
        self._docs = [Counter(tokens(f.texto) + 2 * f.claves) for f in self.fragmentos]
        self._largos = [sum(d.values()) for d in self._docs]
        self._medio = sum(self._largos) / max(len(self._largos), 1)
        n = len(self._docs)
        df = Counter(t for d in self._docs for t in d)
        self._idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def _cargar_glosario(self, ruta: Path) -> None:
        for e in json.loads(ruta.read_text(encoding="utf-8")):
            terminos = ", ".join(e["es"])
            texto = f"{e['ifc']} ({e['clase']}). {e['nota']}".strip()
            claves = [t for termino in e["es"] for t in tokens(termino)]
            self.fragmentos.append(Fragmento(terminos, texto, "glosario", claves))

    def _cargar_notas(self, ruta: Path) -> None:
        partes = re.split(r"^## +", ruta.read_text(encoding="utf-8"), flags=re.M)[1:]
        for parte in partes:
            titulo, _, cuerpo = parte.partition("\n")
            texto = " ".join(cuerpo.split())
            self.fragmentos.append(Fragmento(titulo.strip(), texto, "notas", tokens(titulo)))

    def buscar(self, consulta: str, k: int = 6) -> list[Fragmento]:
        q = set(tokens(consulta))
        puntajes = []
        for i, doc in enumerate(self._docs):
            s = 0.0
            for t in q:
                f = doc.get(t, 0)
                if f:
                    norma = 1 - self.b + self.b * self._largos[i] / self._medio
                    s += self._idf[t] * f * (self.k1 + 1) / (f + self.k1 * norma)
            if s > 0:
                puntajes.append((s, i))
        puntajes.sort(reverse=True)
        return [self.fragmentos[i] for _, i in puntajes[:k]]

    def contexto(self, consulta: str, k: int = 6) -> str:
        """Texto listo para insertar en el prompt, o cadena vacía si no hay coincidencias."""
        return "\n".join(f.render() for f in self.buscar(consulta, k))
