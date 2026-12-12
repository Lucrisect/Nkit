@echo off
setlocal
cd /d "%~dp0"

set "APPVER="
for /f "tokens=2 delims==" %%a in ('findstr /r /c:"APP_VERSION *=" ..\src\core\config.py') do set "APPVER=%%a"
set APPVER=%APPVER: =%
set APPVER=%APPVER:"=%
if "%APPVER%"=="" set "APPVER=1.0.0.0"

set "ICON_ARGS="
if exist "..\icon.ico" set "ICON_ARGS=--windows-icon-from-ico=..\icon.ico --include-data-file=..\icon.ico=icon.ico"

echo [Nkit] Building with Nuitka, version %APPVER% ...
python -u -m nuitka --standalone --assume-yes-for-downloads --windows-console-mode=disable --noinclude-pytest-mode=nofollow --noinclude-setuptools-mode=nofollow --noinclude-unittest-mode=nofollow --enable-plugin=pyside6 --include-package=winrt --include-package-data=winrt --output-dir=".\dist" %ICON_ARGS% --product-name="Nkit" --file-description="Nkit" --product-version="%APPVER%" --file-version="%APPVER%" --remove-output --show-progress --show-memory --jobs=4 --zig "..\Nkit.py"

if errorlevel 1 (
  echo [ERROR] Nuitka build failed.
  if "%~1"=="" pause
  exit /b 1
)

echo [Nkit] Build finished. Output: %~dp0dist
if "%~1"=="" pause
