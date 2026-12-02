@echo off
setlocal
cd /d "%~dp0"
py -3 -m venv .venv-build || goto :fail
call .venv-build\Scripts\activate.bat
python -m pip install --upgrade pip || goto :fail
pip install ".[desktop]" pyinstaller || goto :fail
pyinstaller --noconfirm --clean --windowed --name anyconvert run_desktop.py || goto :fail
echo.
echo App built: dist\anyconvert\anyconvert.exe

set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
  echo Inno Setup 6 not found, so no installer was made. Install it and run again:
  echo     winget install JRSoftware.InnoSetup
  exit /b 0
)
"%ISCC%" installer.iss || goto :fail
echo Installer built: Output\anyconvert-setup.exe
exit /b 0
:fail
echo BUILD FAILED
exit /b 1
