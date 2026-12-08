@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
title Champions Stats - Exportar datos para comparar

if not exist ".venv\Scripts\python.exe" goto falta_configuracion
if not exist "scripts\export_evaluation_data.py" goto falta_configuracion
echo Exportando solo resultados y estadisticas de la base local.
echo No se consultan APIs ni se muestra el contenido de las claves.
".venv\Scripts\python.exe" scripts\export_evaluation_data.py
if errorlevel 1 goto error
echo.
echo Comparte solamente reports\local\datos_para_evaluar.csv para evaluar mejoras.
echo No compartas .env ni la base SQLite completa.
pause
exit /b 0

:falta_configuracion
echo Copia este archivo y la carpeta scripts a tu carpeta actual del proyecto.
echo Conserva .env, .venv y tu base de datos.
pause
exit /b 1

:error
echo No se pudo exportar. Revisa el error anterior.
pause
exit /b 1
