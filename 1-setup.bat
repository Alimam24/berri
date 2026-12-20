@echo off
REM Berri - run ONCE (and again after pulling new packages). Needs Python, Node.js LTS and internet.
cd /d "%~dp0"
echo.
echo ===== Berri setup =====

where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python or Anaconda, then open this file again.
  pause
  exit /b 1
)
where node >nul 2>nul
if errorlevel 1 (
  echo Node.js was not found. Install Node.js LTS from nodejs.org, then open this file again.
  pause
  exit /b 1
)

echo.
echo --- 1/3 Central Backend (Python) ---
cd berri-central-backend
if not exist .venv (
  python -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo Central Backend install failed. Read the red text above.
  pause
  exit /b 1
)
REM .env with new secrets and a SQLite database (kept if it already exists)
python -m app.cli local-env
python -m alembic upgrade head
python -m app.cli seed-challenges
call deactivate
cd ..

echo.
echo --- 2/3 Stand-in Path services (Python) ---
cd path-standins
if not exist .venv (
  python -m venv .venv
)
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
  echo Stand-in Path services install failed. Read the red text above.
  pause
  exit /b 1
)
cd ..

echo.
echo --- 3/3 App (Expo) ---
cd mobile
call npm install
if errorlevel 1 (
  echo npm install failed. Read the text above.
  pause
  exit /b 1
)
REM "expo install" picks the versions that match the Expo SDK (and the Expo Go app on your phone).
call npx expo install react react-native expo-router react-native-safe-area-context react-native-screens expo-linking expo-constants expo-status-bar expo-font @expo-google-fonts/nunito @expo/vector-icons react-native-svg @react-native-async-storage/async-storage expo-speech
if errorlevel 1 (
  echo expo install failed. Read the text above.
  pause
  exit /b 1
)
cd ..

echo.
echo ===== Setup finished. Now open 2-start.bat =====
pause
