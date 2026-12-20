@echo off
REM Berri - run EVERY time. Opens four windows: the Central Backend, the two stand-in Path services, and the app.
REM The phone talks only to the Central Backend (port 8000). The Path services listen on this computer only.
cd /d "%~dp0"

if not exist berri-central-backend\.env (
  echo The Central Backend is not set up yet. Run 1-setup.bat first.
  pause
  exit /b 1
)

for /f "usebackq delims=" %%i in (`powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\get-ip.ps1"`) do set BERRI_IP=%%i
if "%BERRI_IP%"=="" set BERRI_IP=127.0.0.1

(echo EXPO_PUBLIC_API_URL=http://%BERRI_IP%:8000)> mobile\.env

REM The service tokens the Central Backend uses to call each Path
for /f "usebackq eol=# tokens=1,* delims==" %%a in ("%~dp0berri-central-backend\.env") do set "%%a=%%b"

REM Apply database changes and the challenge catalog (safe to repeat)
pushd berri-central-backend
call .venv\Scripts\python.exe -m alembic upgrade head >nul 2>nul
call .venv\Scripts\python.exe -m app.cli seed-challenges
popd

echo.
echo ===== Berri =====
echo Laptop address: %BERRI_IP%
echo API docs:       http://localhost:8000/docs
echo Phone check:    open http://%BERRI_IP%:8000/api/v1/health in the phone's browser
echo.
echo Scan the QR code in the "Berri app" window with Expo Go (phone on the same Wi-Fi).
echo.

set "BERRI_PATH=path_1"
set "BERRI_DB=path1.db"
set "BERRI_SERVICE_TOKEN=%PATH_1_SERVICE_TOKEN%"
start "Berri Path 1 (stand-in)" cmd /k "cd /d "%~dp0path-standins" && .venv\Scripts\python.exe -m uvicorn app.path_service:app --host 127.0.0.1 --port 8001"

set "BERRI_PATH=path_2"
set "BERRI_DB=path2.db"
set "BERRI_SERVICE_TOKEN=%PATH_2_SERVICE_TOKEN%"
start "Berri Path 2 (stand-in)" cmd /k "cd /d "%~dp0path-standins" && .venv\Scripts\python.exe -m uvicorn app.path_service:app --host 127.0.0.1 --port 8002"

start "Berri Central Backend" cmd /k "cd /d "%~dp0berri-central-backend" && .venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000"
start "Berri app" cmd /k "cd /d "%~dp0mobile" && npx expo start -c"
