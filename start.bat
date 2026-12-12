@echo off
echo Starting Audible Backend (Port 8000)...
start "Audible Backend" cmd /k "cd /d %~dp0backend && .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000"
echo Starting Audible Frontend (Port 5173)...
start "Audible Frontend" cmd /k "set PATH=%LOCALAPPDATA%\Programs\nodejs;%PATH% && cd /d %~dp0frontend && npm run dev"
timeout /t 4 >nul
start http://localhost:5173
