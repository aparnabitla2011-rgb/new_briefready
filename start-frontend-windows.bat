@echo off
setlocal
cd /d "%~dp0frontend"
where node >nul 2>nul
if errorlevel 1 (
  echo Node.js is not installed or not on PATH. Install the current Node.js LTS release first.
  pause
  exit /b 1
)
if not exist "node_modules" (
  echo Installing frontend dependencies...
  npm install
  if errorlevel 1 goto :error
)
npm run dev
exit /b 0
:error
echo Frontend startup failed. Check the error above.
pause
exit /b 1
