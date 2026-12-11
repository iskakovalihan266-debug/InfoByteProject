@echo off
setlocal
cd /d "%~dp0"
set "VENV_PY=..\..\.venv\Scripts\python.exe"
if not defined INFOBYTE_PORT set "INFOBYTE_PORT=8011"
if not exist "..\Frontend\welcome.html" (
  echo Extract welcome.html into main\Frontend first.
  pause
  exit /b 1
)
where node >nul 2>&1
if errorlevel 1 (
  echo Node.js was not found. Install it from https://nodejs.org/ so Python Practice can check code with Pyodide.
  pause
  exit /b 1
)
set "NEED_NPM="
if not exist "..\Frontend\node_modules\monaco-editor\min\vs\loader.js" set "NEED_NPM=1"
if not exist "..\Frontend\node_modules\pyodide\pyodide.asm.wasm" set "NEED_NPM=1"
if not exist "..\Frontend\node_modules\playwright-core\package.json" set "NEED_NPM=1"
if defined NEED_NPM (
  call npm.cmd --prefix "..\Frontend" ci --ignore-scripts
  if errorlevel 1 goto failed
)
call :venv_works
if not errorlevel 1 goto venv_ready
echo The project virtual environment is missing, broken, or uses Python older than 3.11.
for /d %%D in ("..\..\tmp\python-runtime-*") do (
  if exist "%%~fD\python312.dll" if exist "..\..\.venv\Lib\site-packages\fastapi\__init__.py" (
    "%%~fD\python.exe" run_bundled.py
    if errorlevel 1 goto failed
    exit /b 0
  )
)
call :find_python
if errorlevel 1 goto missing_python
echo Rebuilding InfoByte\.venv...
%PYTHON_CMD% -m venv --clear "..\..\.venv"
if errorlevel 1 goto failed
:venv_ready
"%VENV_PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
"%VENV_PY%" -c "from backend.main import app"
if errorlevel 1 goto failed
"%VENV_PY%" -m alembic upgrade head
if errorlevel 1 goto failed
"%VENV_PY%" -m backend.practice.seed
if errorlevel 1 goto failed
echo Open http://127.0.0.1:%INFOBYTE_PORT%/ in your browser.
"%VENV_PY%" -m uvicorn backend.main:app --host 127.0.0.1 --port "%INFOBYTE_PORT%"
if errorlevel 1 goto failed
exit /b 0
:missing_python
echo Python 3.11 or newer was not found.
echo Install Python from https://www.python.org/downloads/windows/ and enable "Add python.exe to PATH".
pause
exit /b 1
:failed
echo Startup failed. Check the error above. Python 3.11+ is required.
pause
exit /b 1

:venv_works
if not exist "%VENV_PY%" exit /b 1
"%VENV_PY%" -c "import sys; raise SystemExit(sys.version_info < (3, 11))" >nul 2>&1
exit /b %errorlevel%

:find_python
where py >nul 2>&1
if not errorlevel 1 (
  py -3 -c "import sys; raise SystemExit(sys.version_info < (3, 11))" >nul 2>&1
  if not errorlevel 1 (
    set "PYTHON_CMD=py -3"
    exit /b 0
  )
)
where python >nul 2>&1
if not errorlevel 1 (
  python -c "import sys; raise SystemExit(sys.version_info < (3, 11))" >nul 2>&1
  if not errorlevel 1 (
    set "PYTHON_CMD=python"
    exit /b 0
  )
)
exit /b 1

