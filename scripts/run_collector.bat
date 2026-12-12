@echo off
REM AOI Capacity - start the collector window (main.py) by double-click, instead of typing "python main.py".
REM Keep this file ASCII only: Korean text breaks on cp949 consoles. Korean folder names in the path are fine.
REM
REM Usage:  double-click            -> collector window opens, no console window stays behind
REM         run_collector.bat debug -> keeps a console open so a traceback stays visible
REM
REM Which Python: exe-lite install (..\..\python) -> .venv / venv in this folder -> py launcher -> python on PATH.
REM Before opening the window it checks that this Python can import PyQt6; if not, it says so and waits (pause).
REM It never installs anything by itself. Errors after the window opened go to %LOCALAPPDATA%\AOI_Capacity\app.log.
setlocal
cd /d "%~dp0.."
set "MAIN=%CD%\main.py"
if not exist "%MAIN%" goto no_main

if exist "%~dp0..\..\python\python.exe" goto bundled

set "PY=%CD%\.venv\Scripts\python.exe"
set "PYW=%CD%\.venv\Scripts\pythonw.exe"
if exist "%PY%" goto found
set "PY=%CD%\venv\Scripts\python.exe"
set "PYW=%CD%\venv\Scripts\pythonw.exe"
if exist "%PY%" goto found
where py >nul 2>&1
if errorlevel 1 goto try_python
set "PY=py"
set "PYW=pyw"
goto found
:try_python
where python >nul 2>&1
if errorlevel 1 goto no_python
set "PY=python"
set "PYW=pythonw"
goto found

:bundled
REM exe-lite layout: <install>\python\ next to <install>\app\ (this file is app\scripts\). Same as run_aoi.bat.
set "PYTHONNOUSERSITE=1"
set "PY=%~dp0..\..\python\python.exe"
set "PYW=%~dp0..\..\python\pythonw.exe"
if exist "%~dp0..\..\.deps_installed" goto found
echo [INFO] First run: installing packages. This may take a few minutes...
"%PY%" "%MAIN%"
exit /b %errorlevel%

:found
if /i "%~1"=="debug" goto debug
"%PY%" -c "import PyQt6.QtWidgets" >nul 2>&1
if errorlevel 1 goto no_pyqt
REM Start the same runtime that passed the check: "py" and "pyw" (or python and pythonw on PATH) can be different installs.
set "PYEXE="
for /f "usebackq delims=" %%I in (`call "%PY%" -c "import sys;print(sys.executable)"`) do set "PYEXE=%%I"
if not defined PYEXE goto launch_console
for %%I in ("%PYEXE%") do set "PYW=%%~dpIpythonw.exe"
if not exist "%PYW%" goto launch_console
start "" "%PYW%" "%MAIN%"
exit /b 0

:launch_console
REM No pythonw.exe next to the checked Python: run the checked one itself (a console window stays open).
start "" "%PY%" "%MAIN%"
exit /b 0

:debug
echo [DEBUG] %PY% "%MAIN%"
"%PY%" "%MAIN%"
echo.
echo [EXITED] code %errorlevel%. If there is an error (traceback) above, please report it.
pause
exit /b

:no_pyqt
echo [ERROR] This Python cannot start the collector (PyQt6 missing or Python broken): %PY%
echo.
"%PY%" -c "import PyQt6.QtWidgets"
echo.
echo Install the packages once, then double-click again:
echo     "%PY%" -m pip install -r requirements.txt
echo.
pause
exit /b 1

:no_python
echo [ERROR] Python was not found. Install Python 3 (check "Add to PATH"), or make a .venv in this folder.
echo.
pause
exit /b 1

:no_main
echo [ERROR] main.py not found next to the scripts folder: %MAIN%
echo.
pause
exit /b 1
