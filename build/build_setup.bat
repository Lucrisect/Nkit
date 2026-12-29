@echo off
title Build Nkit Setup
setlocal
cd /d "%~dp0.."

set "APPVER="
set "APPAUTHOR=Lucrisect"
set "APPCOPYRIGHT=Copyright (c) 2026 Lucrisect"
for /f "delims=" %%a in ('python -c "from src.core.config import Config;print(Config.APP_VERSION)"') do set "APPVER=%%a"
for /f "delims=" %%a in ('python -c "from src.core.config import Config;print(Config.APP_AUTHOR)"') do set "APPAUTHOR=%%a"
for /f "delims=" %%a in ('python -c "from src.core.config import Config;print(Config.APP_COPYRIGHT)"') do set "APPCOPYRIGHT=%%a"
set "APPVER=%APPVER:R=%"
if "%APPVER%"=="" (
  echo [ERROR] APP_VERSION not found in src\core\config.py
  exit /b 1
)
if "%APPAUTHOR%"=="" set "APPAUTHOR=Lucrisect"
if "%APPCOPYRIGHT%"=="" set "APPCOPYRIGHT=Copyright (c) 2026 Lucrisect"

if not exist "build\dist\Nkit.dist\Nkit.exe" (
  echo [ERROR] build\dist\Nkit.dist\Nkit.exe not found, run build.bat first
  exit /b 1
)

set "ISCC="
for %%P in (
  "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
  "%LOCALAPPDATA%\Programs\Inno Setup 5\ISCC.exe"
  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
  "C:\Program Files\Inno Setup 6\ISCC.exe"
  "C:\Program Files (x86)\Inno Setup 5\ISCC.exe"
  "C:\Program Files\Inno Setup 5\ISCC.exe"
) do (
  if exist %%P set "ISCC=%%~fP"
)

if "%ISCC%"=="" (
  echo [ERROR] Inno Setup ISCC.exe not found.
  echo         If you installed it elsewhere, compile manually:
  echo         "path\to\ISCC.exe" /DMyAppVersion=%APPVER% build\nkit_setup.iss
  exit /b 1
)

echo Version   : %APPVER%
echo Publisher : %APPAUTHOR% (%APPCOPYRIGHT%)
echo Compiler  : %ISCC%
echo Compiling nkit_setup.iss ...
"%ISCC%" /Qp "/DMyAppVersion=%APPVER%" "/DMyAppPublisher=%APPAUTHOR%" "/DMyAppCopyright=%APPCOPYRIGHT%" build\nkit_setup.iss
if errorlevel 1 (
  echo [ERROR] Inno Setup compilation failed
  exit /b 1
)

echo.
echo [OK] build\dist\Nkit_Setup.exe
if "%~1"=="" pause
