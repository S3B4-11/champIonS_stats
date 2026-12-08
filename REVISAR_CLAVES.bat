@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
title Champions Stats - Revisar claves sin mostrarlas

if not exist ".venv\Scripts\python.exe" goto falta_configuracion
echo Esta revision NO consulta las APIs ni muestra tus claves.
echo.
".venv\Scripts\python.exe" -m champions diagnose
echo.
echo Si alguna clave no se lee, abre el archivo .env de ESTA carpeta.
echo No edites .env.example. Reemplaza todo el texto de ejemplo entre comillas.
echo Guarda con Ctrl+S antes de cerrar el editor.
echo Puedes compartir este diagnostico: no incluye el contenido de las claves.
pause
exit /b

:falta_configuracion
echo Coloca este archivo en la misma carpeta que ACTUALIZAR_DATOS.bat y .venv.
pause
exit /b 1
