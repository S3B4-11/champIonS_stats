@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
title Champions Stats - Actualizar con football-data.org

if not exist ".venv\Scripts\python.exe" goto falta_configuracion
echo Se actualizara calendario y resultados usando solo football-data.org.
echo Esta operacion consume la cuota de esa API. Las claves no se muestran.
".venv\Scripts\python.exe" -m champions sync --provider football-data
if errorlevel 1 goto error
".venv\Scripts\python.exe" -m champions train
if errorlevel 1 goto error
echo.
echo Resultados y calendario actualizados. Ejecuta ABRIR_APP.bat.
echo Corners, tarjetas y remates siguen dependiendo de historicos detallados suficientes.
pause
exit /b 0

:falta_configuracion
echo Coloca este archivo junto a ACTUALIZAR_DATOS.bat y la carpeta .venv.
pause
exit /b 1

:error
echo No se completo la actualizacion. Revisa el error anterior.
pause
exit /b 1
