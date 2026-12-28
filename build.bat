@echo off
setlocal
cd /d "%~dp0"

echo ========================================
echo DL - BUILD
echo ========================================

echo.
echo [1/3] Checking Python...
py --version
if errorlevel 1 goto failed

echo.
echo [2/3] Checking PyInstaller...
py -m PyInstaller --version
if errorlevel 1 goto failed

echo.
echo [3/3] Building DL...
py -m PyInstaller --clean --noconfirm DL.spec
if errorlevel 1 goto failed

if not exist "dist\DL\DL.exe" goto failed

echo.
echo ========================================
echo BUILD SUCCESSFUL
echo Output: dist\DL\DL.exe
echo ========================================
exit /b 0

:failed
echo.
echo ========================================
echo BUILD FAILED
echo ========================================
exit /b 1