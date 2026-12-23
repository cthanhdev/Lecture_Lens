@echo off
chcp 65001 > nul
echo =========================================================================
echo LectureLens Core Backend + TEST Studio - Docker Compose Launcher
echo =========================================================================

cd /d "%~dp0\.."

echo [1/2] Starting Docker Compose (db + api + web)...
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build -d

if %errorlevel% neq 0 (
    echo.
    echo [WARN] GPU overlay failed or unavailable; retrying portable CPU/auto stack...
    docker compose up --build -d
)

if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Could not start Docker Compose. Make sure Docker Desktop is running.
    pause
    exit /b %errorlevel%
)

echo [2/2] Opening browser at http://127.0.0.1:8088 ...
start "" "http://127.0.0.1:8088"

echo.
echo [OK] LectureLens is running in Docker!
echo - Web Demo UI: http://127.0.0.1:8088
echo - Core API / Swagger: http://127.0.0.1:8000/docs
echo - Stop stack: docker compose down
echo.
pause
