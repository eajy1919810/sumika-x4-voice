@echo off
setlocal
set "ROOT=%~dp0"
set "RUNTIME=%ROOT%GPT-SoVITS-v2pro-20250604-nvidia50\runtime"
set "PATH=%RUNTIME%;%PATH%"
"%RUNTIME%\python.exe" -X utf8 -u "%ROOT%batch_tts.py" %*
exit /b %errorlevel%
