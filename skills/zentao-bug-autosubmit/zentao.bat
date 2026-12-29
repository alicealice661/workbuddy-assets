@echo off
rem Zentao one-shot submit pipeline (token-free). Usage: zentao.bat [--from x.json] [--only CODE]
setlocal
set "PY=~/.workbuddy/binaries/python/envs/default/Scripts/python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" "%~dp0scripts\run_flow.py" %*
pause
