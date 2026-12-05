@echo off
setlocal
chcp 65001 >nul
title Cursor Multi-Agent Studio (FastAPI + Web UI)

set "PATH=%LOCALAPPDATA%\agy\bin;%PATH%"
set "ROOT_DIR=%~dp0"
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

:: 1. Optional: Start CLI_to_API on port 8787 if installed and not already listening
netstat -ano | findstr ":8787 " | findstr "LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo [OK] CLI_to_API is already running on http://localhost:8787
) else (
    python -c "import cli2api" >nul 2>&1
    if %errorlevel%==0 (
        echo [1/3] Starting CLI_to_API on http://localhost:8787 ...
        start "CLI_to_API Server" cmd /k "python -m cli2api serve --port 8787"
        timeout /t 2 /nobreak >nul
    ) else (
        echo [INFO] CLI_to_API not installed ^(optional^). You can use Ollama, llama.cpp, or OpenAI API directly in the UI.
    )
)

:: 2. Start FastAPI Uvicorn server on port 8020 (localhost only) in a separate window if not already listening
netstat -ano | findstr ":8020 " | findstr "LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo [OK] FastAPI server is already running on http://localhost:8020
) else (
    echo [2/3] Starting FastAPI Uvicorn server on http://127.0.0.1:8020 ...
    start "Cursor Multi-Agent Studio Server" cmd /k "cd /d "%ROOT_DIR%" && python -m uvicorn server:app --host 127.0.0.1 --port 8020"
    timeout /t 3 /nobreak >nul
)

:: 3. Open Web UI in default browser after Uvicorn has started
echo [3/3] Opening http://localhost:8020 in browser ...
start "" "http://localhost:8020"

echo [OK] Cursor Multi-Agent Studio is ready!
endlocal
