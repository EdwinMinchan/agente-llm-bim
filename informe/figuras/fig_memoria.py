"""Figura 2: memoria pico al cargar cada modelo frente al tamaño del archivo (31 modelos, ejecución del 17/12/2026)."""
import sys
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

SERIE, TEXTO, TEXTO2, REJILLA = "#257de0", "#191919", "#666666", "#e6e6e6"
c = pd.read_csv(sys.argv[1])
x, y = c.tamano_mb.values, c.memoria_pico_mb.values
m, b = np.polyfit(x, y, 1); r = np.corrcoef(x, y)[0, 1]

fig, ax = plt.subplots(figsize=(5.4, 2.9), dpi=220)
for lado in ("top", "right"): ax.spines[lado].set_visible(False)
for lado in ("left", "bottom"): ax.spines[lado].set_color("#bbbbbb")
ax.grid(True, color=REJILLA, linewidth=0.6); ax.set_axisbelow(True)
xx = np.linspace(0, 360, 50)
ax.plot(xx, m * xx + b, color=TEXTO2, linewidth=1, linestyle=(0, (4, 3)), zorder=2)
ax.scatter(x, y, s=22, color=SERIE, edgecolor="white", linewidth=0.8, zorder=3)
ax.set_xlim(0, 360); ax.set_ylim(0, 2100)
ax.set_xlabel("Tamaño del archivo IFC (MB)", fontsize=8.5, color=TEXTO2)
ax.set_ylabel("Memoria pico al cargar (MB)", fontsize=8.5, color=TEXTO2)
ax.tick_params(labelsize=8, colors=TEXTO2, length=0)
i = int(np.argmax(x))
ax.annotate(f"sixty5/arc: {x[i]:.1f} MB → {y[i]:,.0f} MB".replace(",", " "), (x[i], y[i]), xytext=(2, 7),
            textcoords="offset points", ha="right", va="bottom", fontsize=8, color=TEXTO)
ax.text(12, 1600, f"Recta ajustada: memoria ≈ {m:.2f} × tamaño + {b:.0f} MB\n(r = {r:.3f}; n = {len(x)} modelos)",
        fontsize=8, color=TEXTO, va="top")
fig.tight_layout(pad=0.4)
fig.savefig("figura2_memoria.png", dpi=220, facecolor="white")
print(f"m={m:.3f} b={b:.1f} r={r:.4f}")
