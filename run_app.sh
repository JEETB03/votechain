#!/bin/bash

# Navigate to the script directory
cd "$(dirname "$0")"

echo "##########################################"
echo "#    VoteChain -- One Click Runner       #"
echo "##########################################"
echo ""

# Check if backend is already running on port 8000
if lsof -Pi :8000 -sTCP:LISTEN -t >/dev/null ; then
    echo "[!] Backend already seems to be running on port 8000."
else
    echo "[+] Starting FastAPI Backend (Background)..."
    cd Database_API && uvicorn main:app --host 127.0.0.1 --port 8000 &
    cd ..
    
    # Wait for backend to initialize
    echo "[+] Waiting for API to start..."
    sleep 5
fi

# Launch GUI
echo "[+] Launching VoteChain GUI..."
python3 gui_app.py

if [ $? -ne 0 ]; then
    echo ""
    echo "[!] Error: GUI failed to start."
    echo "Please ensure you have installed the requirements:"
    echo "pip install customtkinter requests fastapi uvicorn web3 bcrypt PyJWT python-dotenv"
fi
