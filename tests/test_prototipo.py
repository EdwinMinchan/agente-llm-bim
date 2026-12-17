"""Pruebas del prototipo. No requieren un LLM real: usan respuestas guionadas."""
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts"))

from bim_agente import AgenteBIM, Config, entorno, herramientas  # noqa: E402
from bim_agente.agente import interpretar  # noqa: E402
from bim_agente.glosario import BaseConocimiento  # noqa: E402
from bim_agente.linea_base import LineaBase  # noqa: E402
from bim_agente.llm import LLMGuionado  # noqa: E402
from bim_agente.verificador import verificar  # noqa: E402
from crear_modelo_demo import crear_modelo  # noqa: E402


@pytest.fixture(scope="session")
def ifc(tmp_path_factory):
    return str(crear_modelo(tmp_path_factory.mktemp("datos") / "demo.ifc"))


def _json(d):
    return "```json\n" + json.dumps(d, ensure_ascii=False) + "\n```"


CODIGO_PUERTAS = '''```python
ids = []
for p in model.by_type("IfcDoor"):
    if nivel_de(p) != "Nivel 02":
        continue
    valores = [v for c in psets(p).values() for k, v in c.items()
               if k in ("FireRating", "Resistencia al fuego") and v]
    if valores:
        ids.append(p.GlobalId)
print(len(ids), ids)
```'''


# ------------------------------------------------------------ herramientas
def test_resumen_modelo(ifc):
    r = herramientas.resumen_modelo(ifc)
    assert r["esquema"] == "IFC4"
    assert [n["nombre"] for n in r["niveles"]] == ["Nivel 01", "Nivel 02"]
    assert r["elementos_por_tipo"]["IfcDoor"] == 7


def test_buscar_por_nivel_ignora_mayusculas_y_tildes(ifc):
    assert herramientas.buscar_elementos(ifc, "IfcDoor", nivel="nivel 02")["total"] == 4
    assert "error" in herramientas.buscar_elementos(ifc, "IfcNoExiste")


def test_listar_propiedades_muestra_la_heterogeneidad(ifc):
    conjuntos = herramientas.listar_propiedades(ifc, "IfcDoor")["conjuntos"]
    assert conjuntos["Pset_DoorCommon"]["FireRating"] == 3
    assert conjuntos["Datos_Puerta"]["Resistencia al fuego"] == 1


def test_leer_propiedades(ifc):
    gid = herramientas.buscar_elementos(ifc, "IfcDoor", nombre_contiene="02-3")["elementos"][0]["global_id"]
    p = herramientas.leer_propiedades(ifc, gid)
    assert p["nivel"] == "Nivel 02"
    assert p["conjuntos"]["Datos_Puerta"]["Resistencia al fuego"] == "RF-60"
    assert "error" in herramientas.leer_propiedades(ifc, "noexiste")


# ------------------------------------------------------------ entorno
def test_entorno_ejecuta_y_reporta_errores(ifc):
    assert entorno.ejecutar("print(len(model.by_type('IfcWall')))", ifc).salida.strip() == "8"
    r = entorno.ejecutar("print(1/0)", ifc)
    assert not r.ok and "ZeroDivisionError" in r.error


@pytest.mark.parametrize("codigo", [
    "import os", "import subprocess", "open('x', 'w')", "model.write('x.ifc')",
    "import ifcopenshell.api", "eval('1')", "from pathlib import Path",
])
def test_entorno_rechaza_escrituras_y_sistema(ifc, codigo):
    r = entorno.ejecutar(codigo, ifc)
    assert not r.ok and "No se permite" in r.error


def test_entorno_no_modifica_el_archivo(ifc):
    antes = Path(ifc).read_bytes()
    entorno.ejecutar("model.by_type('IfcDoor')[0].Name = 'cambiada'\nprint('ok')", ifc)
    assert Path(ifc).read_bytes() == antes


# ------------------------------------------------------------ glosario
def test_glosario_recupera_terminos_locales():
    kb = BaseConocimiento()
    def primeros(q):
        return " | ".join(f.texto for f in kb.buscar(q, 4))
    assert "FireRating" in primeros("¿Cuántas puertas cortafuego hay en el piso 2?")
    assert "IfcDoor" in primeros("¿Cuántas puertas cortafuego hay en el piso 2?")
    assert "IfcWall" in primeros("área de tabiquería")
    assert "IfcSlab" in primeros("losas aligeradas del segundo nivel")
    assert kb.buscar("xyzzy") == []


# ------------------------------------------------------------ interpretación
def test_interpretar_turnos():
    assert interpretar("```python\nprint(1)\n```")[0] == "codigo"
    assert interpretar("```glosario\ncortafuego\n```") == ("glosario", "cortafuego")
    accion, obj = interpretar(_json({"respuesta": "3", "valor": 3}))
    assert accion == "final" and obj["global_ids"] == [] and obj["abstencion"] is False
    assert interpretar("no sé qué hacer")[0] == "invalida"
    # Código y respuesta en el mismo turno: se ejecuta el código primero.
    assert interpretar("```python\nprint(1)\n```\n" + _json({"respuesta": "x"}))[0] == "codigo"


# ------------------------------------------------------------ verificador
def test_verificador_reglas(ifc):
    gid = herramientas.buscar_elementos(ifc, "IfcDoor")["elementos"][0]["global_id"]
    ev = [{"ok": True, "salida": f"3 ['{gid}']"}]
    ok = {"respuesta": "Hay 3", "valor": 3, "global_ids": [gid], "abstencion": False}
    assert verificar(ok, ev, ifc).aprobado
    assert not verificar(ok, [], ifc).aprobado                                   # R1
    assert not verificar({**ok, "global_ids": ["falso"]}, ev, ifc).aprobado      # R2
    otro = herramientas.buscar_elementos(ifc, "IfcDoor")["elementos"][1]["global_id"]
    assert not verificar({**ok, "global_ids": [otro]}, ev, ifc).aprobado         # R3
    assert not verificar({**ok, "valor": 5}, ev, ifc).aprobado                   # R4
    assert not verificar({"respuesta": "Sí"}, ev, ifc).aprobado                  # R5
    abst = {"respuesta": "No está", "valor": None, "abstencion": True}
    assert verificar(abst, ev, ifc).aprobado
    assert not verificar(abst, [], ifc).aprobado


# ------------------------------------------------------------ agente
def test_agente_responde_con_evidencia(ifc):
    def final(ids):
        return _json({"respuesta": "Hay 3 puertas cortafuego en el Nivel 02.", "valor": 3,
                      "global_ids": ids, "abstencion": False})
    # El LLM guionado necesita los GlobalId reales: se calculan con el mismo código.
    salida = entorno.ejecutar(CODIGO_PUERTAS.strip("`").removeprefix("python"), ifc).salida
    ids = json.loads(salida[salida.index("["):].replace("'", '"'))
    llm = LLMGuionado([CODIGO_PUERTAS, final(ids)])
    r = AgenteBIM(Config.condicion("C3"), llm=llm).consultar("¿Cuántas puertas cortafuego hay en el piso 2?", ifc)
    assert r.valor == 3 and len(r.global_ids) == 3 and r.verificada and not r.abstencion
    assert r.llamadas_llm == 2 and r.pasos[0]["ok"]
    # El glosario llegó al prompt.
    assert "FireRating" in llm.llamadas[0][1]["content"]


def test_verificador_devuelve_respuesta_sin_sustento_y_el_agente_corrige(ifc):
    sin_sustento = _json({"respuesta": "Hay 5 puertas.", "valor": 5, "global_ids": [], "abstencion": False})
    correcta = _json({"respuesta": "Hay 7 puertas.", "valor": 7, "global_ids": [], "abstencion": False})
    llm = LLMGuionado([sin_sustento, "```python\nprint(len(model.by_type('IfcDoor')))\n```", correcta])
    r = AgenteBIM(Config.condicion("C3"), llm=llm).consultar("¿Cuántas puertas hay?", ifc)
    assert r.valor == 7 and r.verificada
    assert "verificador no aprobó" in llm.llamadas[1][-1]["content"]


def test_agente_se_abstiene_si_no_logra_sustentar(ifc):
    inventada = _json({"respuesta": "U = 1.8 W/m²K", "valor": 1.8, "global_ids": [], "abstencion": False})
    cfg = Config.condicion("C3", max_reintentos=1)
    r = AgenteBIM(cfg, llm=LLMGuionado([inventada, inventada])).consultar("¿Transmitancia de las ventanas?", ifc)
    assert r.abstencion and r.valor is None and r.motivos


def test_sin_verificador_la_respuesta_inventada_pasa(ifc):
    inventada = _json({"respuesta": "U = 1.8 W/m²K", "valor": 1.8, "global_ids": [], "abstencion": False})
    r = AgenteBIM(Config.condicion("C2"), llm=LLMGuionado([inventada])).consultar("¿Transmitancia?", ifc)
    assert r.valor == 1.8 and not r.verificada and not r.abstencion


def test_c1_no_recibe_glosario(ifc):
    llm = LLMGuionado([_json({"respuesta": "x", "valor": "x"})])
    AgenteBIM(Config.condicion("C1"), llm=llm).consultar("¿Cuántas puertas cortafuego hay?", ifc)
    assert "FireRating" not in llm.llamadas[0][1]["content"]
    assert "glosario" not in llm.llamadas[0][0]["content"]


def test_consulta_al_glosario_y_error_de_codigo(ifc):
    llm = LLMGuionado([
        "```glosario\ntabiquería\n```",
        "```python\nprint(model.by_type('IfcMuro'))\n```",
        "```python\nprint(len(model.by_type('IfcWall')))\n```",
        _json({"respuesta": "Hay 8 muros.", "valor": 8}),
    ])
    r = AgenteBIM(Config.condicion("C3"), llm=llm).consultar("¿Cuántos tabiques hay?", ifc)
    assert r.valor == 8 and r.verificada
    assert [p["tipo"] for p in r.pasos] == ["glosario", "codigo", "codigo"]
    assert "IfcWall" in r.pasos[0]["salida"] and not r.pasos[1]["ok"]


def test_limite_de_pasos(ifc):
    cfg = Config.condicion("C3", max_pasos=3)
    r = AgenteBIM(cfg, llm=LLMGuionado(["```python\nprint(1)\n```"] * 3)).consultar("¿?", ifc)
    assert r.abstencion and "3 pasos" in r.texto


# ------------------------------------------------------------ línea base
def test_linea_base_una_sola_pasada(ifc):
    script = ('```python\nimport json\nn = len(model.by_type("IfcDoor"))\n'
              'print(json.dumps({"respuesta": f"Hay {n} puertas", "valor": n}))\n```')
    r = LineaBase(Config(), llm=LLMGuionado([script])).consultar("¿Cuántas puertas hay?", ifc)
    assert r.valor == 7 and r.llamadas_llm == 1 and not r.verificada
    malo = LineaBase(Config(), llm=LLMGuionado(["```python\nprint(model.by_type('IfcPuerta'))\n```"]))
    assert malo.consultar("¿?", ifc).valor is None


# ------------------------------------------------------------ evaluación y MCP
def test_evaluar_calcula_metricas(ifc, tmp_path):
    import evaluar

    preguntas = [
        {"id": "a", "ifc": ifc, "pregunta": "¿Cuántas puertas hay?", "referencia": 7, "categoria": "agregacion"},
        {"id": "b", "ifc": ifc, "pregunta": "¿Transmitancia?", "referencia": "ABSTENCION",
         "categoria": "informacion_incompleta"},
    ]
    guion = [
        "```python\nprint(len(model.by_type('IfcDoor')))\n```", _json({"respuesta": "Hay 7.", "valor": 7}),
        "```python\nprint([psets(v) for v in model.by_type('IfcWindow')][:1])\n```",
        _json({"respuesta": "El modelo no tiene ese dato.", "valor": None, "abstencion": True}),
    ]
    llm = LLMGuionado(guion)
    resumen = evaluar.evaluar(preguntas, ["C3"], tmp_path, fabrica=lambda c: evaluar.construir(c, llm))
    assert resumen["C3"] == {**resumen["C3"], "n": 2, "exactitud": 1.0, "tasa_abstencion": 0.5,
                             "incorrectas_entregadas": 0.0}
    assert (tmp_path / "detalle.csv").exists() and (tmp_path / "trazas.jsonl").exists()


def test_servidor_mcp_expone_las_herramientas(ifc):
    import asyncio

    import mcp_server

    nombres = {t.name for t in asyncio.run(mcp_server.servidor.list_tools())}
    assert nombres == {"resumen_modelo", "buscar_elementos", "leer_propiedades",
                       "listar_propiedades", "ejecutar_codigo", "consultar_glosario"}
