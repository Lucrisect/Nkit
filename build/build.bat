@echo off
setlocal
cd /d "%~dp0.."

set "APPNAME=Nkit"
set "APPVER="
set "APPAUTHOR=Lucrisect"
set "APPCOPYRIGHT=Copyright (c) 2026 Lucrisect"
for /f "delims=" %%a in ('python -c "from src.core.config import Config;print(Config.APP_NAME)"') do set "APPNAME=%%a"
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

echo Version   : %APPVER%
echo Publisher : %APPAUTHOR% (%APPCOPYRIGHT%)
echo Icon      : icon.ico

REM Use the MSVC toolchain (cl); zig is no longer used.
REM Local builds and CI both use the newest installed MSVC.
set "MSVC_OPT=--msvc=latest"

python -u -m nuitka --standalone --assume-yes-for-downloads --windows-console-mode=disable --noinclude-pytest-mode=nofollow --noinclude-setuptools-mode=nofollow --noinclude-unittest-mode=nofollow --enable-plugin=pyside6 --include-package=winrt --include-package-data=winrt --windows-icon-from-ico="icon.ico" --company-name="%APPAUTHOR%" --product-name="%APPNAME%" --file-description="%APPNAME%" --product-version="%APPVER%" --file-version="%APPVER%" --copyright="%APPCOPYRIGHT%" --include-data-file="icon.ico"="icon.ico" --output-dir="build\dist" --remove-output --show-progress --jobs=4 %MSVC_OPT% Nkit.py
if errorlevel 1 (
  echo [ERROR] build failed
  exit /b 1
)

echo [OK] build\dist\Nkit.dist\%APPNAME%.exe
if "%~1"=="" pause
