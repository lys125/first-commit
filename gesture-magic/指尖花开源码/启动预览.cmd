@echo off
setlocal
set "NODE_EXE=D:\OpenClawRequiredSoftware\node.exe"
if not exist "%NODE_EXE%" set "NODE_EXE=node"
set "PREVIEW=%USERPROFILE%\.codex\local-preview\local-preview.mjs"
if not exist "%PREVIEW%" (
  echo Preview launcher not found: %PREVIEW%
  pause
  exit /b 1
)
"%NODE_EXE%" "%PREVIEW%" "%~dp0dist" %*
if errorlevel 1 pause
endlocal
