# Agente basado en LLM para consultas en lenguaje natural sobre modelos BIM

Prototipo de la tesis. Responde consultas en español sobre un archivo IFC: un LLM
orquestador explora el modelo con código, se apoya en un glosario BIM español–inglés
y un verificador contrasta cada respuesta con lo ejecutado antes de entregarla.

```
usuario ──> orquestador (LLM, ciclo CodeAct con LangGraph)
               │  ├─ código Python ──> entorno aislado (IfcOpenShell, solo lectura)
               │  └─ términos ──────> glosario y notas de IFC (recuperación BM25)
               └─ respuesta propuesta ──> verificador ──> entregar / reintentar / abstenerse
```

La respuesta incluye el texto, el valor, los GlobalId de los elementos citados y el
código ejecutado.

## Instalación

Requiere Python 3.10 o superior.

```bash
python -m venv .venv
source .venv/bin/activate          # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/crear_modelo_demo.py   # genera datos/demo.ifc
python -m pytest -q                   # 26 pruebas; no necesitan un LLM
```

## Conectar un LLM

El agente habla con cualquier servidor que ofrezca la API de chat de OpenAI. Se
configura con tres variables de entorno.

**Modelo de pesos abiertos con Ollama.** Instale Ollama, descargue un modelo de código
de hasta 14B parámetros y deje el servidor en marcha:

```bash
ollama pull qwen2.5-coder:14b      # ejemplo; verifique el nombre en el catálogo de Ollama
export LLM_BASE_URL=http://localhost:11434/v1
export LLM_API_KEY=ollama
export LLM_MODEL=qwen2.5-coder:14b
```

**Modelo comercial de referencia.** Use la URL, la clave y el nombre de modelo del
proveedor, siempre que exponga una API compatible con OpenAI.

En Windows (PowerShell) las variables se definen con `$env:LLM_MODEL = "..."`.

## Uso

```bash
# Terminal
python -m bim_agente datos/demo.ifc "¿Cuántas puertas cortafuego hay en el piso 2?" --pasos

# Interfaz de chat
streamlit run app.py
```

En el modelo de demostración la respuesta correcta es 3: dos puertas guardan la
resistencia al fuego en `Pset_DoorCommon.FireRating` y una, en un conjunto
personalizado (`Datos_Puerta."Resistencia al fuego"`). Un sistema que asume el nombre
estándar responde 2.

## Condiciones experimentales

| Condición | Sistema | Cómo se ejecuta |
|---|---|---|
| C0 | Línea base estática: código en una sola pasada | `--condicion C0` |
| C1 | Agente sin glosario ni verificador | `--condicion C1` |
| C2 | Agente con glosario y recuperación | `--condicion C2` |
| C3 | Agente completo, con verificador | `--condicion C3` (por defecto) |

```bash
python evaluar.py datos/preguntas_demo.jsonl --condiciones C0 C1 C2 C3 --salida resultados
```

Genera `resultados/detalle.csv` (una fila por pregunta y condición),
`resultados/trazas.jsonl` (código, salidas, GlobalId, tokens y tiempo de cada consulta)
y `resultados/resumen.json` (exactitud, tasa de abstención, respuestas incorrectas
entregadas y costo promedio).

El formato del conjunto de preguntas es una línea JSON por pregunta:

```json
{"id": "d02", "ifc": "datos/demo.ifc", "pregunta": "...", "referencia": 3, "categoria": "agregacion"}
```

Para las preguntas de información incompleta, la referencia es `"ABSTENCION"`.

## Estructura

| Archivo | Contenido |
|---|---|
| `bim_agente/agente.py` | Orquestador: grafo de LangGraph con los nodos preparar, orquestar, ejecutar y verificar |
| `bim_agente/entorno.py` | Ejecución del código en un proceso aparte, con validación de solo lectura y límite de tiempo |
| `bim_agente/herramientas.py` | Resumen del modelo, búsqueda de elementos, lectura y listado de propiedades |
| `bim_agente/glosario.py` | Base de conocimiento y recuperación BM25 |
| `bim_agente/conocimiento/` | `glosario.json` (44 entradas) y `notas_ifc.md`; ambos se amplían editando el archivo |
| `bim_agente/verificador.py` | Reglas de evidencia y segunda opinión opcional de un LLM |
| `bim_agente/linea_base.py` | Línea base estática (C0) |
| `bim_agente/config.py` | Parámetros y condiciones C1–C3 |
| `mcp_server.py` | Servidor MCP con las seis herramientas |
| `evaluar.py` | Corrida de condiciones y métricas |
| `app.py` | Interfaz de chat |
| `scripts/crear_modelo_demo.py` | Modelo IFC de demostración |
| `tests/` | Pruebas con un LLM guionado |

## Reglas del verificador

1. Debe existir al menos una ejecución exitosa sobre el modelo, también para abstenerse.
2. Los GlobalId citados deben existir en el modelo.
3. Los GlobalId citados deben aparecer en alguna salida ejecutada.
4. El valor de la respuesta debe aparecer en alguna salida ejecutada.
5. Una respuesta sin valor y sin GlobalId no es comprobable.

Si una regla falla, la respuesta vuelve al orquestador con los motivos. Tras
`max_reintentos` devoluciones, el agente se abstiene. Con `verificador_llm=True` un LLM
revisa además si la respuesta se sustenta en la evidencia.

## Estado y pendientes

Probado con un LLM guionado y con un servidor de prueba; **aún no se ha medido con un
LLM real**. Los resultados de exactitud saldrán de las corridas con Ollama y con el
modelo comercial.

Pendientes respecto del plan de tesis:

- **Conjunto de evaluación.** Traducir ifc-bench v2 al español y convertirlo al formato
  JSONL de `evaluar.py`. Las diez preguntas de `datos/preguntas_demo.jsonl` solo sirven
  para comprobar que todo funciona.
- **Cliente MCP.** El agente llama a las herramientas en el mismo proceso. El servidor
  MCP ya las expone; falta que el orquestador las consuma por ese protocolo.
- **Recuperación.** Es léxica (BM25). Falta la documentación completa de IFC y, si se
  justifica, la búsqueda híbrida con embeddings.
- **Evaluador de texto libre.** `evaluar.py` compara números con 1 % de tolerancia y
  texto por coincidencia. Falta el LLM evaluador validado con una muestra manual.
- **Análisis estadístico.** Intervalos de confianza por remuestreo y prueba de McNemar
  sobre `detalle.csv`.
- **Entorno de ejecución.** Cada bloque abre el modelo de nuevo, lo que es lento en
  archivos grandes; conviene un intérprete persistente. La validación impide escrituras
  y accesos al sistema, pero no es un sandbox de seguridad.
