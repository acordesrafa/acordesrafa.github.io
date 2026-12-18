@echo off
setlocal
cd /d "%~dp0"
echo === Dashboard Interferencias: generar EXE ===
echo.
py -3.12 -m pip install -r requirements.txt
if errorlevel 1 goto :error
py -3.12 build_exe.py
if errorlevel 1 goto :error
echo.
echo Listo. El ejecutable esta en dist\Dashboard_Interferencias.exe
pause
exit /b 0
:error
echo.
echo Hubo un error. Revisa los mensajes de arriba.
pause
exit /b 1
