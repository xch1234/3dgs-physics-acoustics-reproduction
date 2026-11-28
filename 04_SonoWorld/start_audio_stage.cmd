@echo off
setlocal
pushd "%~dp0"
set "SONOWORLD_PY=C:\ProgramData\anaconda3\python.exe"
if not exist "%SONOWORLD_PY%" set "SONOWORLD_PY=python"
"%SONOWORLD_PY%" scripts\launch.py --page fall-stage.html %*
if errorlevel 1 pause
popd
endlocal
