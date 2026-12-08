@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
title Champions Stats - Actualizar datos

if not exist ".venv\Scripts\python.exe" goto falta_configuracion
if not exist ".env" goto falta_configuracion
echo Esta operacion consulta tus APIs y consume su cuota gratuita.
echo Las claves se leen desde el archivo privado .env y no se muestran.
echo.
".venv\Scripts\python.exe" -m champions diagnose
if errorlevel 1 goto error
".venv\Scripts\python.exe" -m champions audit
if errorlevel 1 goto error
".venv\Scripts\python.exe" -m champions sync --provider both --context-matches 10
if errorlevel 1 goto error
".venv\Scripts\python.exe" -m champions train
if errorlevel 1 goto error
echo.
echo Datos y modelo actualizados. Ejecuta ABRIR_APP.bat.
pause
exit /b 0

:falta_configuracion
echo Ejecuta primero CONFIGURAR_WINDOWS.bat y completa las claves en .env.
pause
exit /b 1

:error
echo.
echo No se completo la actualizacion. Revisa el error anterior.
echo Puedes seguir viendo el ejemplo abierto con ABRIR_APP.bat.
pause
exit /b 1
