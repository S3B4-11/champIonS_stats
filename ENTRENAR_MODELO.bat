@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
title Champions Stats - Entrenar y evaluar

if not exist ".venv\Scripts\python.exe" goto falta_configuracion
echo Entrenando con la base ya descargada, sin consultar APIs.
echo El informe completo se guarda en reports\local\evaluation.json.
".venv\Scripts\python.exe" -m champions train
if errorlevel 1 goto error
echo.
echo Entrenamiento y evaluacion completados. Abre ABRIR_APP.bat y entra en Evaluacion.
pause
exit /b 0

:falta_configuracion
echo Coloca este archivo en la carpeta del proyecto donde esta .venv.
pause
exit /b 1

:error
echo No se completo el entrenamiento. Revisa el error anterior.
pause
exit /b 1
