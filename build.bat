@echo off
REM ============================================================
REM  SEM analyzer - Windows build script (run once on Windows)
REM  Produces dist\SEM-analyzer\SEM-analyzer.exe
REM  Requires Python 3.10 or newer.
REM ============================================================
setlocal enabledelayedexpansion

REM --- Find a suitable Python (3.10+) ---------------------------------------
REM Some machines have an old "python"/"py" on PATH, so search install dirs too.
set "PYEXE="

for %%V in (313 312 311 310) do (
  if not defined PYEXE if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" (
    set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
  )
)
for %%V in (313 312 311 310) do (
  if not defined PYEXE if exist "%ProgramFiles%\Python%%V\python.exe" (
    set "PYEXE=%ProgramFiles%\Python%%V\python.exe"
  )
)
set "PYLAUNCHER="
if not defined PYEXE (
  for %%V in (3.13 3.12 3.11 3.10) do (
    if not defined PYEXE ( py -%%V -c "import sys" >nul 2>&1 && ( set "PYEXE=py -%%V" & set "PYLAUNCHER=1" ) )
  )
)
if not defined PYEXE (
  python -c "import sys; raise SystemExit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1 && ( set "PYEXE=python" & set "PYLAUNCHER=1" )
)
if not defined PYEXE (
  echo ERROR: Python 3.10+ not found.
  echo Install it from https://www.python.org/downloads/ and run build.bat again.
  exit /b 1
)
echo Using Python: !PYEXE!

echo [1/4] Creating build environment...
if defined PYLAUNCHER (
  !PYEXE! -m venv build_venv || goto :err
) else (
  "!PYEXE!" -m venv build_venv || goto :err
)

echo [2/4] Installing dependencies...
build_venv\Scripts\python -m pip install --upgrade pip || goto :err
build_venv\Scripts\python -m pip install -r requirements.txt pyinstaller || goto :err

echo [3/4] Building executable (this takes a few minutes)...
build_venv\Scripts\python -m PyInstaller SEM-analyzer.spec --noconfirm || goto :err

echo [4/4] Done.
echo.
echo   Built: dist\SEM-analyzer\SEM-analyzer.exe
echo   Zip the whole dist\SEM-analyzer folder to share it.
echo.
goto :eof

:err
echo.
echo   BUILD FAILED - see the error above.
exit /b 1
