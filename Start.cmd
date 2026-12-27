@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYEXE=.venv\Scripts\python.exe"
if exist "%PYEXE%" goto check
where py >nul 2>nul
if errorlevel 1 goto pythonpath
py -3 -m venv .venv
if exist "%PYEXE%" goto check
:pythonpath
python -m venv .venv
if not exist "%PYEXE%" goto failure
:check
"%PYEXE%" -c "import sys, tkinter; assert sys.version_info >= (3,10)"
if errorlevel 1 goto failure
"%PYEXE%" -c "from importlib.metadata import version; import flet, flet_desktop; assert version('flet') == version('flet-desktop') == '1.2.1'" >nul 2>nul
if not errorlevel 1 goto startapp
echo Installing File Linker dependencies...
"%PYEXE%" -m pip install -r requirements.txt
if errorlevel 1 goto failure
:startapp
"%PYEXE%" main.py
if errorlevel 1 goto failure
popd
exit /b 0
:failure
echo File Linker could not start. Check Python 3.10+ with Tk and your internet connection.
echo See README.md for manual setup.
pause
popd
exit /b 1
