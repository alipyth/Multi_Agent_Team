@echo off
setlocal
chcp 65001 >nul
title Cursor Multi-Agent Studio (CLI + UI)

set "PATH=%LOCALAPPDATA%\agy\bin;%PATH%"
cd /d "%~dp0"

python -c "import fastapi, uvicorn, httpx, pydantic" >nul 2>&1
if errorlevel 1 (
    echo [SETUP] Installing dependencies from requirements.txt ...
    python -m pip install -r requirements.txt
)

netstat -ano | findstr ":8787 " | findstr "LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo [OK] CLI_to_API is already running on http://localhost:8787
) else (
    python -c "import cli2api" >nul 2>&1
    if %errorlevel%==0 (
        echo Starting CLI_to_API on http://localhost:8787 ...
        start "CLI_to_API Server" cmd /k "python -m cli2api serve --port 8787"
        timeout /t 2 /nobreak >nul
    )
)

echo Starting Cursor Multi-Agent Studio on http://localhost:8020 ...
start "" "http://localhost:8020"
python -m uvicorn server:app --host 127.0.0.1 --port 8020
endlocal
