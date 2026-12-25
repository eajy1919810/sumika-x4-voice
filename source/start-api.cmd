@echo off
setlocal
chcp 65001 >nul
set "ROOT=%~dp0"
set "APP=%ROOT%GPT-SoVITS-v2pro-20250604-nvidia50"
if not defined GPT_SOVITS_API_HOST set "GPT_SOVITS_API_HOST=127.0.0.1"
if not defined GPT_SOVITS_API_PORT set "GPT_SOVITS_API_PORT=9880"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PATH=%APP%\runtime;%PATH%"
cd /d "%APP%"
echo Starting GPT-SoVITS v2Pro API at http://%GPT_SOVITS_API_HOST%:%GPT_SOVITS_API_PORT%
echo Interactive API docs: http://127.0.0.1:%GPT_SOVITS_API_PORT%/docs
"%APP%\runtime\python.exe" -u api_v2.py -a "%GPT_SOVITS_API_HOST%" -p "%GPT_SOVITS_API_PORT%" -c "%ROOT%config\sumika_tts.yaml"
if errorlevel 1 pause
endlocal
