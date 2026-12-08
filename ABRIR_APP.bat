@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
title Champions Stats

if not exist ".venv\Scripts\python.exe" goto falta_configuracion
if not exist "streamlit_app.py" goto falta_configuracion
echo Abriendo la aplicacion local. Conserva esta ventana abierta mientras la utilizas.
echo Si el navegador no abre, visita http://localhost:8501
".venv\Scripts\python.exe" -m streamlit run streamlit_app.py --server.address 127.0.0.1 --server.headless false
if errorlevel 1 pause
exit /b

:falta_configuracion
echo Ejecuta CONFIGURAR_WINDOWS.bat desde la carpeta del proyecto ya extraida.
pause
exit /b 1
