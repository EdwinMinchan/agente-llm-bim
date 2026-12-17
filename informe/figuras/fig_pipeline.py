"""Figura 1: pipeline actualizado al cierre de la semana 14 (mismo estilo que la Figura 2 de la semana 13)."""
import textwrap
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon

AZUL = ("#1f3a68", "#e8eef8")
VERDE = ("#3b7a3b", "#e2efda")
NARANJA = ("#b8781d", "#fff3d6")
TINTA = "#222222"

etapas = [
    ("1. Fuentes", AZUL, [
        ("•", "ifc-bench v2.1.0: 1\u00a0026 preguntas y 50\u00a0modelos IFC"),
        ("•", "API bSDD (nombres en español)"),
        ("○", "Modelos de proyectos reales, con autorización"),
    ]),
    ("2. Adquisición", VERDE, [
        ("✔", "Descarga reanudable"),
        ("✔", "SHA-256 contra el índice: 152\u00a0de\u00a0152"),
        ("✔", "Manifiesto de descarga"),
        ("✔", "Caché de bSDD"),
    ]),
    ("3. Preparación", NARANJA, [
        ("✔", "Validación y partición"),
        ("✔", "Inventario y carga: 31\u00a0de\u00a031"),
        ("✔", "109 preguntas en español"),
        ("✔", "63 preguntas propias"),
        ("✔", "Glosario v2 (921 entradas)"),
        ("○", "Revisión de la traducción"),
        ("○", "Embeddings del glosario"),
    ]),
    ("4. Salidas utilizables", VERDE, [
        ("✔", "Consultas JSONL (1\u00a0026)"),
        ("✔", "Preguntas en español (109)"),
        ("✔", "Preguntas propias (63)"),
        ("✔", "Glosario v2 y nombres por software"),
        ("✔", "Diagnósticos y registro"),
    ]),
    ("5. Uso en el agente", NARANJA, [
        ("✔", "6 herramientas por MCP: 5\u00a0de\u00a05"),
        ("✔", "26 pruebas automáticas"),
        ("○", "LLM de pesos abiertos (≤14B)"),
        ("○", "RAG sobre el glosario"),
        ("○", "Evaluación: exactitud, abstención y latencia"),
    ]),
]

W, H = 10.2, 4.15
fig = plt.figure(figsize=(W, H), dpi=200)
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
n = len(etapas); margen, hueco = 0.08, 0.18
ancho = (W - 2 * margen - (n - 1) * hueco) / n
y0, alto = 0.36, H - 0.46
TAM = 9.2
renderer = fig.canvas.get_renderer()
def envolver(texto, ancho_datos):
    """Parte el texto en líneas que caben en ancho_datos (unidades del eje)."""
    def ancho(t):
        h = ax.text(0, 0, t, fontsize=TAM); bb = h.get_window_extent(renderer=renderer); h.remove()
        return bb.width / fig.dpi  # pulgadas = unidades del eje
    lineas, actual = [], ""
    for palabra in texto.split(" "):
        prueba = (actual + " " + palabra).strip()
        if ancho(prueba) <= ancho_datos or not actual:
            actual = prueba
        else:
            lineas.append(actual); actual = palabra
    lineas.append(actual)
    return lineas
for i, (titulo, (borde, fondo), items) in enumerate(etapas):
    x = margen + i * (ancho + hueco)
    ax.add_patch(FancyBboxPatch((x, y0), ancho, alto, boxstyle="round,pad=0,rounding_size=0.09",
                                linewidth=1.6, edgecolor=borde, facecolor=fondo))
    ax.text(x + 0.12, y0 + alto - 0.2, titulo, fontsize=11.5, fontweight="bold", color=borde, va="top")
    y = y0 + alto - 0.6
    for marca, texto in items:
        lineas = envolver(texto, ancho - 0.44)
        ax.text(x + 0.12, y, marca, fontsize=TAM, color=TINTA, va="top")
        for k, l in enumerate(lineas):
            ax.text(x + 0.31, y - k * 0.205, l, fontsize=TAM, color=TINTA, va="top")
        y -= 0.205 * len(lineas) + 0.1
    if i < n - 1:
        xa = x + ancho + 0.03; ym = y0 + alto / 2
        ax.add_patch(Polygon([[xa, ym - 0.09], [xa, ym + 0.09], [xa + 0.14, ym]], closed=True, color="#444444"))
ax.text(margen, 0.15, "✔ implementado al cierre de la semana 14      ○ pendiente      • fuente disponible",
        fontsize=9.2, color="#444444", va="center")
fig.savefig("figura1_pipeline.png", dpi=200, facecolor="white")
print("ok")
