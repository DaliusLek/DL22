
@echo off
setlocal
cd /d "%~dp0"

echo ==========================
echo DL - ONEFILE BUILD
echo ==========================

py --version
if errorlevel 1 goto failed

py -m PyInstaller --version
if errorlevel 1 goto failed

py -m PyInstaller --clean --noconfirm DL.spec
if errorlevel 1 goto failed

if not exist "dist\DL.exe" goto failed

echo.
echo BUILD SUCCESSFUL
echo Output: dist\DL.exe
exit /b 0

:failed
echo.
echo BUILD FAILED
exit /b 1
