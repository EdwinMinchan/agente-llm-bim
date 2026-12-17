"""Paso 9. Prueba del servidor MCP con 5 preguntas propias, con registro de cada llamada.

Un cliente MCP inicia mcp_server.py como proceso aparte (transporte stdio), lista sus
herramientas y, para cada pregunta, llama en orden a consultar_glosario, resumen_modelo,
listar_propiedades y ejecutar_codigo. Las llamadas están guionadas: no interviene ningún
LLM. La prueba comprueba que las herramientas responden por el protocolo y que el código
ejecutado reproduce la respuesta de referencia de preguntas_propias_v1.jsonl.

Salidas: salidas/registro_mcp.jsonl y salidas/resumen_prueba_mcp.json

    python datos_pipeline/09_prueba_mcp.py
"""
import asyncio
import json
import re
import sys
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from config import RAIZ, SALIDAS

CASOS = [
    dict(proyecto="fzk_house", pregunta="¿Cuántas puertas tiene el primer piso?", clase="IfcDoor",
         glosario="puerta primer piso",
         codigo='ids = [p.GlobalId for p in model.by_type("IfcDoor") if nivel_de(p) == "Erdgeschoss"]\n'
                'print("VALOR", len(ids))\nprint("IDS", ids)'),
    dict(proyecto="duplex", pregunta="¿Cuántos muros de tabiquería (no portantes) tiene el edificio?", clase="IfcWall",
         glosario="tabiquería muro no portante",
         codigo='ids = [m.GlobalId for m in model.by_type("IfcWall")\n'
                '       if psets(m).get("Pset_WallCommon", {}).get("LoadBearing") is False]\n'
                'print("VALOR", len(ids))\nprint("IDS", ids)'),
    dict(proyecto="wbdg_office", pregunta="¿Cuántos muros tienen una resistencia al fuego de 2 horas?", clase="IfcWall",
         glosario="resistencia al fuego muro",
         codigo='ids = [m.GlobalId for m in model.by_type("IfcWall")\n'
                '       if psets(m).get("Pset_WallCommon", {}).get("FireRating") == "2 HR"]\n'
                'print("VALOR", len(ids))\nprint("IDS", ids)'),
    dict(proyecto="city_house_munich", pregunta="¿Quién fabricó las ventanas?", clase="IfcWindow",
         glosario="fabricante ventana",
         codigo='c = collections.Counter(psets(v).get("Pset_ManufacturerTypeInformation", {}).get("Manufacturer")\n'
                '                        for v in model.by_type("IfcWindow"))\n'
                'genericos = {"", "Manufacturer", "Please Use Type Catalog"}  # textos por defecto de Revit\n'
                'print("VALOR", "; ".join(sorted(k for k in c if k and k not in genericos)))\nprint("CONTEO", dict(c))'),
    dict(proyecto="fantasy_hotel_2", pregunta="¿Cuántas puertas tiene el segundo piso?", clase="IfcDoor",
         glosario="puerta segundo piso",
         codigo='print([(n.Name, n.Elevation) for n in model.by_type("IfcBuildingStorey")])\n'
                'ids = [p.GlobalId for p in model.by_type("IfcDoor") if nivel_de(p) == "FIRST FLOOR"]\n'
                'print("VALOR", len(ids))\nprint("IDS", ids)'),
]


def campo(resultado, *nombres):
    """Compatibilidad entre el SDK de MCP 1.x (camelCase) y 2.x (snake_case)."""
    for n in nombres:
        v = getattr(resultado, n, None)
        if v is not None:
            return v
    return None


def contenido(resultado):
    estructurado = campo(resultado, "structured_content", "structuredContent")
    if estructurado:
        return estructurado
    textos = [c.text for c in resultado.content if getattr(c, "type", "") == "text"]
    return "\n".join(textos)


async def main():
    referencias = {}
    for linea in (SALIDAS / "preguntas_propias_v1.jsonl").read_text(encoding="utf-8").splitlines():
        d = json.loads(linea)
        referencias[(d["proyecto"], d["pregunta"])] = d
    parametros = StdioServerParameters(command=sys.executable, args=[str(RAIZ / "mcp_server.py")], cwd=str(RAIZ))
    registro, resumen = [], []
    async with stdio_client(parametros) as (lectura, escritura):
        async with ClientSession(lectura, escritura) as sesion:
            await sesion.initialize()
            herramientas = [h.name for h in (await sesion.list_tools()).tools]
            print("Herramientas expuestas por el servidor:", herramientas)
            for n, caso in enumerate(CASOS, 1):
                ref = referencias[(caso["proyecto"], caso["pregunta"])]
                ruta = str(RAIZ / ref["ifc"])
                pasos = [("consultar_glosario", {"terminos": caso["glosario"], "k": 3}),
                         ("resumen_modelo", {"ruta_ifc": ruta}),
                         ("listar_propiedades", {"ruta_ifc": ruta, "tipo": caso["clase"]}),
                         ("ejecutar_codigo", {"ruta_ifc": ruta, "codigo": caso["codigo"]})]
                salida_codigo = ""
                for herramienta, argumentos in pasos:
                    t0 = time.time()
                    r = await sesion.call_tool(herramienta, argumentos)
                    datos = contenido(r)
                    if herramienta == "ejecutar_codigo":
                        salida_codigo = datos.get("salida", "") if isinstance(datos, dict) else str(datos)
                    texto = json.dumps(datos, ensure_ascii=False) if not isinstance(datos, str) else datos
                    registro.append({
                        "caso": n, "id_pregunta": ref["id"], "proyecto": caso["proyecto"], "pregunta": caso["pregunta"],
                        "herramienta": herramienta,
                        "argumentos": {k: (ref["ifc"] if k == "ruta_ifc" else v) for k, v in argumentos.items()},
                        "segundos": round(time.time() - t0, 3), "error": bool(campo(r, "is_error", "isError")),
                        "respuesta": texto[:2000] + (" […]" if len(texto) > 2000 else ""),
                    })
                m = re.search(r"^VALOR (.*)$", salida_codigo, re.M)
                obtenido = m.group(1).strip() if m else None
                esperado = ref["referencia"]
                coincide = obtenido is not None and (
                    str(esperado) == obtenido or
                    (isinstance(esperado, str) and set(esperado.split("; ")) == set(obtenido.split("; "))))
                resumen.append({"caso": n, "id_pregunta": ref["id"], "proyecto": caso["proyecto"],
                                "pregunta": caso["pregunta"], "referencia": esperado, "obtenido": obtenido,
                                "coincide": coincide, "llamadas": len(pasos),
                                "segundos": round(sum(x["segundos"] for x in registro if x["caso"] == n), 2)})
                print(f"Caso {n} ({ref['id']}, {caso['proyecto']}): referencia {esperado!r}, obtenido {obtenido!r}, "
                      f"{'coincide' if coincide else 'NO coincide'}")
    with open(SALIDAS / "registro_mcp.jsonl", "w", encoding="utf-8") as f:
        for x in registro:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    total = {"herramientas_expuestas": herramientas, "llamadas": len(registro),
             "llamadas_con_error": sum(x["error"] for x in registro),
             "casos": resumen, "coinciden": sum(c["coincide"] for c in resumen)}
    (SALIDAS / "resumen_prueba_mcp.json").write_text(json.dumps(total, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(registro)} llamadas MCP, {total['llamadas_con_error']} con error; "
          f"{total['coinciden']} de {len(resumen)} respuestas coinciden con la referencia.")


if __name__ == "__main__":
    asyncio.run(main())
