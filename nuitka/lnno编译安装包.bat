@echo off
title Build Nkit Setup
setlocal
cd /d "%~dp0"

set "APPVER="
for /f "tokens=2 delims==" %%a in ('findstr /r /c:"APP_VERSION *=" ..\src\core\config.py') do set "APPVER=%%a"
set APPVER=%APPVER: =%
set APPVER=%APPVER:"=%
if "%APPVER%"=="" set "APPVER=1.0.0.0"

set "ISCC="
for %%P in (
  "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
  "C:\Program Files\Inno Setup 6\ISCC.exe"
) do (
  if exist %%P set "ISCC=%%~fP"
)

if "%ISCC%"=="" (
  echo [ERROR] Inno Setup ISCC.exe not found.
  pause
  exit /b 1
)

echo [Nkit] Compiling installer, version %APPVER% ...
"%ISCC%" /Qp /DMyAppVersion=%APPVER% nkit_setup.iss

if errorlevel 1 (
  echo [ERROR] Compilation failed.
  pause
  exit /b 1
)

echo Done. Setup saved to: %~dp0dist
pause
