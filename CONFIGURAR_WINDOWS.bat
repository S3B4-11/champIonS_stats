@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
title Champions Stats - Configuracion privada

if not exist "pyproject.toml" goto carpeta_incorrecta
echo Configurando Champions Stats en esta carpeta:
echo "%CD%"
echo.

if exist ".venv\Scripts\python.exe" goto instalar
py -3.12 --version >nul 2>&1
if not errorlevel 1 goto crear_con_py
python -c "import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] < (3,14) else 1)" >nul 2>&1
if errorlevel 1 goto falta_python
python -m venv .venv
if errorlevel 1 goto error
goto instalar

:crear_con_py
py -3.12 -m venv .venv
if errorlevel 1 goto error

:instalar
".venv\Scripts\python.exe" -m pip install -e "."
if errorlevel 1 goto error
".venv\Scripts\python.exe" -m champions setup
if errorlevel 1 goto error
if not exist "reports\local" mkdir "reports\local"
echo Preparando el ejemplo con historicos abiertos, sin consultar las APIs...
".venv\Scripts\python.exe" -m champions demo > "reports\local\demo_setup.json"
if errorlevel 1 goto error
echo.
echo Instalacion terminada. Se abrira el archivo PRIVADO .env.
echo Completa SOCCERS_API_KEY y FOOTBALL_DATA_TOKEN, guarda y cierra el editor.
echo No copies las claves a .env.example ni a GitHub.
echo.
start /wait "" notepad.exe ".env"
echo Despues ejecuta ACTUALIZAR_DATOS.bat para consultar tus APIs.
echo Para ver la app, ejecuta ABRIR_APP.bat.
pause
exit /b 0

:carpeta_incorrecta
echo Extrae el ZIP completo antes de ejecutar este archivo.
goto error

:falta_python
echo No se encontro Python 3.11, 3.12 o 3.13. Se recomienda Python 3.12.
echo Instala Python desde su sitio oficial y vuelve a abrir este archivo.
goto error

:error
echo.
echo No se completo la configuracion. Revisa el error anterior.
echo Las claves no deben aparecer en capturas ni mensajes.
pause
exit /b 1
