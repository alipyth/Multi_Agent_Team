@echo off
setlocal
chcp 65001 >nul
title Cursor Multi-Agent Studio (CLI_to_API + FastAPI + Web UI)

set "PATH=%LOCALAPPDATA%\agy\bin;%PATH%"
set "CLI2API_TIMEOUT=3600"
set "ROOT_DIR=%~dp0"
set "CLI2API_ZIP=https://github.com/alipyth/CLI_to_API/archive/refs/heads/main.zip"
cd /d "%ROOT_DIR%"

echo ================================================================
echo   Cursor Multi-Agent Studio - One-Click Launcher
echo ================================================================

:: 0. Check Python & auto-install dependencies if needed
where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.10+ was not found in PATH.
    echo Please install Python from https://www.python.org/downloads/
    pause
    exit /b 1
)

python -c "import fastapi, uvicorn, httpx, pydantic" >nul 2>&1
if errorlevel 1 (
    echo [SETUP] Installing Python dependencies from requirements.txt ...
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies.
        pause
        exit /b 1
    )
)

:: 1. Ensure CLI_to_API is installed (auto-install from GitHub if missing)
python -c "import cli2api" >nul 2>&1
if errorlevel 1 (
    echo [SETUP] CLI_to_API not found. Installing from GitHub ^(alipyth/CLI_to_API^)...
    python -m pip install "%CLI2API_ZIP%"
    if errorlevel 1 (
        echo [WARN] Direct ZIP install failed, trying git+https ...
        python -m pip install "git+https://github.com/alipyth/CLI_to_API.git"
    )
)

:: 2. Start CLI_to_API on port 8787 if not already listening
netstat -ano | findstr ":8787 " | findstr "LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo [OK] CLI_to_API is already running on http://localhost:8787
) else (
    echo [1/3] Starting CLI_to_API on http://localhost:8787 ...
    start "CLI_to_API Server" cmd /k "python -m cli2api serve --port 8787"
    timeout /t 2 /nobreak >nul
)

:: 3. Start FastAPI Uvicorn server on port 8020 (localhost only) in a separate window if not already listening
netstat -ano | findstr ":8020 " | findstr "LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo [OK] FastAPI server is already running on http://localhost:8020
) else (
    echo [2/3] Starting FastAPI Uvicorn server on http://127.0.0.1:8020 ...
    start "Cursor Multi-Agent Studio Server" cmd /k "cd /d "%ROOT_DIR%" && python -m uvicorn server:app --host 127.0.0.1 --port 8020"
    timeout /t 3 /nobreak >nul
)

:: 4. Open Web UI in default browser after Uvicorn has started
echo [3/3] Opening http://localhost:8020 in browser ...
start "" "http://localhost:8020"

echo [OK] Cursor Multi-Agent Studio + CLI_to_API are ready!
endlocal
