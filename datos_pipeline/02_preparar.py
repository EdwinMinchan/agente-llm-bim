"""Paso 2. Valida las preguntas, las une con la partición oficial y las exporta a JSONL.

Entradas:  datos/ifc-bench/QA/ifc-bench-v2.csv, QA/eval-split-hellin2026.csv,
           datos_pipeline/traducciones_es.csv (opcional: id, pregunta_es, estado)
Salidas:   salidas/consultas_desarrollo.jsonl, salidas/consultas_prueba.jsonl,
           salidas/diagnostico_preguntas.json

    python datos_pipeline/02_preparar.py
"""
import hashlib
import json
import re

import pandas as pd

from config import CATEGORIAS, DATOS, RAIZ, REVISION, SALIDAS

SALIDAS.mkdir(exist_ok=True)
csv = DATOS / "QA" / "ifc-bench-v2.csv"
q = pd.read_csv(csv)
s = pd.read_csv(DATOS / "QA" / "eval-split-hellin2026.csv")

# --- Reglas de validación: el pipeline se detiene si alguna falla -------------
assert list(q.columns) == ["id", "question", "ground_truth", "ifc_model", "project", "category"], q.columns
assert q["id"].is_unique and s["id"].is_unique, "id duplicado"
assert set(q["id"]) == set(s["id"]), "preguntas sin partición o partición sin pregunta"
assert set(q["category"]) <= set(CATEGORIAS), "categoría desconocida"
assert set(s["split"]) == {"train", "test"}, "partición desconocida"
nulos = int(q.isna().sum().sum())
assert nulos == 0, f"{nulos} celdas vacías"

d = q.merge(s, on="id")
d["ifc"] = "datos/ifc-bench/projects/" + d["project"] + "/" + d["ifc_model"] + ".ifc"
d["ifc_existe"] = [(RAIZ / r).exists() for r in d["ifc"]]
d["categoria"] = d["category"].map(CATEGORIAS)
d["particion"] = d["split"].map({"train": "desarrollo", "test": "prueba"})

# Texto normalizado para detectar preguntas repetidas dentro de un mismo modelo.
norm = d["question"].str.lower().str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip()
clave = d["project"] + "/" + d["ifc_model"] + "|" + norm
dup = d[clave.duplicated(keep=False)]
fuga = dup.groupby(clave[dup.index])["particion"].nunique().gt(1).sum()

# Traducciones al español, si existen.
ruta_es = RAIZ / "datos_pipeline" / "traducciones_es.csv"
if ruta_es.exists():
    es = pd.read_csv(ruta_es)
    assert es["id"].is_unique and set(es["id"]) <= set(d["id"]), "traducción con id inválido"
    d = d.merge(es, on="id", how="left")
else:
    d["pregunta_es"], d["estado"] = None, None

def filas(df):
    for r in df.itertuples():
        tiene_es = isinstance(r.pregunta_es, str)
        yield {
            "id": f"q{r.id:04d}", "ifc": r.ifc,
            "pregunta": r.pregunta_es if tiene_es else r.question,
            "idioma": "es" if tiene_es else "en",
            "pregunta_en": r.question, "referencia": r.ground_truth,
            "categoria": r.categoria, "particion": r.particion,
            "proyecto": r.project, "modelo": r.ifc_model,
            "traduccion": r.estado if tiene_es else "pendiente",
            "origen": f"ifc-bench@{REVISION[:8]}",
        }

for nombre in ("desarrollo", "prueba"):
    with (SALIDAS / f"consultas_{nombre}.jsonl").open("w", encoding="utf-8") as f:
        for fila in filas(d[d["particion"] == nombre]):
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")

largo = d["ground_truth"].str.len()
diag = {
    "revision": REVISION,
    "sha256_csv": hashlib.sha256(csv.read_bytes()).hexdigest(),
    "preguntas": len(d), "celdas_vacias": nulos,
    "proyectos": int(d["project"].nunique()),
    "modelos_con_preguntas": int(d.groupby(["project", "ifc_model"]).ngroups),
    "modelos_faltantes_en_disco": sorted(d.loc[~d["ifc_existe"], "ifc"].unique()),
    "por_particion": d["particion"].value_counts().to_dict(),
    "por_categoria": d["categoria"].value_counts().to_dict(),
    "categoria_x_particion": {c: g["particion"].value_counts().to_dict() for c, g in d.groupby("categoria")},
    "por_disciplina": d["ifc_model"].value_counts().to_dict(),
    "preguntas_por_proyecto": d["project"].value_counts().to_dict(),
    "preguntas_repetidas_en_un_modelo": int(len(dup)),
    "grupos_repetidos_en_ambas_particiones": int(fuga),
    "referencia_caracteres": {"mediana": int(largo.median()), "p90": int(largo.quantile(0.9)), "max": int(largo.max())},
    "referencias_de_varias_lineas": int(d["ground_truth"].str.contains("\n").sum()),
    "referencias_de_un_solo_numero": int(d["ground_truth"].str.fullmatch(r"\s*-?[\d.,]+\s*").sum()),
    "referencias_con_algun_numero": int(d["ground_truth"].str.contains(r"\d").sum()),
    "preguntas_mojibake": int(d["question"].str.contains("Ã|Ö|�").sum()),
    "referencias_mojibake": int(d["ground_truth"].str.contains("Ã|�").sum()),
    "traducidas_al_espanol": int(d["pregunta_es"].notna().sum()),
}
(SALIDAS / "diagnostico_preguntas.json").write_text(json.dumps(diag, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(diag, ensure_ascii=False, indent=2))
