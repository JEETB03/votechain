@echo off
setlocal enabledelayedexpansion

echo ##########################################
echo #    VoteChain -- One Click Runner       #
echo ##########################################
echo.

:: 1. Check if backend is already running
netstat -ano | findstr :8000 > nul
if %errorlevel% equ 0 (
    echo [!] Backend already seems to be running on port 8000.
) else (
    echo [+] Starting FastAPI Backend (Background)...
    start /b cmd /c "cd Database_API && uvicorn main:app --host 127.0.0.1 --port 8000"
    
    :: Wait for backend to initialize
    echo [+] Waiting for API to start...
    timeout /t 5 /nobreak > nul
)

:: 2. Launch GUI
echo [+] Launching VoteChain GUI...
python gui_app.py

if %errorlevel% neq 0 (
    echo.
    echo [!] Error: GUI failed to start.
    echo Please ensure you have installed the requirements:
    echo pip install customtkinter requests fastapi uvicorn web3 bcrypt PyJWT python-dotenv
    pause
)

endlocal
