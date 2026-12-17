# Evidencias – Semana 14 (Sprint 1)

**Tesis:** Agente basado en LLM para consultas en lenguaje natural sobre modelos BIM
**Autor:** Edwin Jhon Minchán Ramos – Maestría en Inteligencia Artificial, FIIS UNI

Esta carpeta contiene todo lo que cita el informe de la semana 14: los datos descargados,
las preguntas en español, el código del pipeline y del prototipo, y las salidas de la
ejecución en la PC del autor. Continúa la carpeta `Evidencias_Semana13_Minchan`.

## Ejecución

En Windows, doble clic en `ejecutar_pipeline.bat` (o la tarea de VS Code «Semana 14:
ejecutar pipeline completo»). Equivale a:

```
pip install -r requirements.txt
python datos_pipeline/01_descargar.py        # 2.07 GB; se reanuda si se interrumpe
python datos_pipeline/02_preparar.py
python datos_pipeline/03_inventario_ifc.py
python datos_pipeline/04_traza_herramientas.py
python datos_pipeline/05_diagnostico_carga.py
python datos_pipeline/06_preguntas_es.py
python datos_pipeline/07_preguntas_propias.py
python datos_pipeline/08_glosario_v2.py
python datos_pipeline/09_prueba_mcp.py
python -m pytest -q tests
```

Requiere Python 3.10 o superior. Con los datos ya descargados, los nueve pasos tardan
alrededor de un minuto (56 s en la ejecución del 17/12/2026, registrada en
`salidas/registro_ejecucion.txt`).

## Pasos y salidas

| Paso | Qué hace | Salida en `salidas/` |
|---|---|---|
| 01 | Descarga ifc-bench v2.1.0 (revisión fijada) y verifica cada archivo contra el índice del repositorio | `manifiesto_descarga.csv` |
| 02 | Valida las 1 026 preguntas, las une con la partición oficial y las exporta | `consultas_desarrollo.jsonl`, `consultas_prueba.jsonl`, `diagnostico_preguntas.json` |
| 03 | Inventario de los 50 modelos: esquema, tamaño, entidades, licencia | `inventario_modelos.csv` |
| 04 | Caso q0240 resuelto con las herramientas del agente, sin LLM | `traza_q0240.json` |
| 05 | Carga de los 31 modelos con preguntas en IfcOpenShell | `diagnostico_carga.csv` |
| 06 | 109 preguntas de prueba de los 5 modelos piloto en español, anotadas | `preguntas_es_v1.jsonl` |
| 07 | 63 preguntas propias con respuesta calculada por código y GlobalId | `preguntas_propias_v1.jsonl`, `preguntas_propias_v1.csv` |
| 08 | Glosario v2 (bSDD + uso peruano + nombres propios de cada software) | `glosario_v2.csv`, `nombres_por_software.csv` |
| 09 | Prueba del servidor MCP con 5 preguntas (llamadas guionadas, sin LLM) | `registro_mcp.jsonl`, `resumen_prueba_mcp.json` |
| — | Medición de un LLM de pesos abiertos (pendiente) | `medicion_llm.csv` |

## Contenido

| Carpeta o archivo | Contenido |
|---|---|
| `datos/ifc-bench/` | Conjunto ifc-bench completo: `QA/` (preguntas y partición), `projects/` (50 modelos IFC con `license.txt` y `model_card.md`), `docs/` |
| `datos_pipeline/` | Pasos 01 a 09, `config.py` y `traducciones_es.csv` (153 preguntas en español) |
| `datos_pipeline/semana13/` | Insumos de la semana 13: muestra anotada y glosario bSDD |
| `bim_agente/` | Prototipo: orquestador (LangGraph), herramientas, entorno de ejecución, glosario, verificador y línea base |
| `mcp_server.py` | Servidor MCP con las 6 herramientas |
| `evaluar.py`, `app.py` | Evaluación por condiciones (C0–C3) e interfaz de chat |
| `tests/` | 26 pruebas del prototipo con un LLM guionado |
| `medir_llm.py` | Medición de latencia y tokens por segundo de un LLM servido con una API compatible con OpenAI |
| `informe/` | Informe de la semana 14 (Word y PDF) y sus figuras, con los scripts que las generan |

El archivo `Evidencias_Semana14_Minchan.zip`, en la carpeta superior, contiene esta carpeta sin
`datos/ifc-bench/` (los modelos se descargan con el paso 01).

## Estado de las traducciones

`traducciones_es.csv` indica el estado de cada pregunta: `propia_provisional` (16, de la
semana 13) o `asistida_sin_revisar` (137, traducidas con asistencia de un LLM). Al revisar
una fila, cambie su estado a `revisada` y vuelva a ejecutar los pasos 02 y 06.

## Fuentes y licencias

- ifc-bench v2.1.0, https://huggingface.co/datasets/ifc-bench/ifc-bench (preguntas: CC BY 4.0;
  cada modelo conserva su licencia en `license.txt`: CC BY 4.0, CC BY 3.0, MIT, GPLv3, KIT o
  términos de buildingSMART alliance). Los modelos no se redistribuyen: se descargan con el paso 01.
- bSDD de buildingSMART (glosario de la semana 13), https://api.bsdd.buildingsmart.org.
- No hay datos personales ni modelos de proyectos privados.
