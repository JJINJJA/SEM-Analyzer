@echo off
REM ============================================================
REM  SEM analyzer - Windows build script (run once on Windows)
REM  Produces dist\SEM-analyzer\SEM-analyzer.exe
REM ============================================================
setlocal

echo [1/4] Creating build environment...
python -m venv build_venv || goto :err

echo [2/4] Installing dependencies...
build_venv\Scripts\python -m pip install --upgrade pip || goto :err
build_venv\Scripts\pip install -r requirements.txt pyinstaller || goto :err

echo [3/4] Building executable (this takes a few minutes)...
build_venv\Scripts\pyinstaller SEM-analyzer.spec --noconfirm || goto :err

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
