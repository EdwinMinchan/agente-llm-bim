@echo off
REM Semana 14: descarga y verificacion de ifc-bench, preparacion de insumos,
REM preguntas en espanol, preguntas propias, glosario v2, prueba MCP y pruebas del prototipo.
chcp 65001 >nul
cd /d "%~dp0"
set "PY=python"
if exist "%USERPROFILE%\.venv\Scripts\python.exe" set "PY=%USERPROFILE%\.venv\Scripts\python.exe"
if exist "%USERPROFILE%\anaconda3\python.exe" set "PY=%USERPROFILE%\anaconda3\python.exe"
echo Usando Python: %PY%
"%PY%" --version
echo.
echo [0] Instalando dependencias...
"%PY%" -m pip install -q -r requirements.txt
for %%P in (01_descargar 02_preparar 03_inventario_ifc 04_traza_herramientas 05_diagnostico_carga 06_preguntas_es 07_preguntas_propias 08_glosario_v2 09_prueba_mcp) do (
  echo.
  echo === %%P ===
  "%PY%" -X utf8 datos_pipeline\%%P.py || (echo Fallo el paso %%P. & exit /b 1)
)
echo.
echo === Pruebas del prototipo ===
"%PY%" -X utf8 -m pytest -q tests
echo.
echo Listo. Resultados en la carpeta salidas\
