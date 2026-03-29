# 🗳️ VoteChain — Decentralized Voting System

**VoteChain** is a modern, blockchain-powered voting platform that combines the transparent and immutable nature of **Ethereum Smart Contracts** with a user-friendly **Python Desktop GUI**. 

By leveraging decentralized ledger technology, VoteChain ensures that once a vote is cast, it can never be altered or deleted, while a centralized **FastAPI** backend provides secure, traditional voter registration and authentication.

---

## 🏗️ Architecture & How It Works

VoteChain uses a hybrid architecture to balance security with ease of use:

1.  **Ethereum Smart Contract (Solidity)**: 
    -   The "Source of Truth" for the election.
    -   Stores candidates and their immutable vote counts.
    -   Enforces voting logic: prevents double voting and ensures only registered addresses can participate.
2.  **FastAPI Backend (Python)**:
    -   Manages a secure **SQLite** database for voter accounts.
    -   Handles identity verification (Voter ID + bcrypt-hashed passwords).
    -   Communicates with the blockchain via **Web3.py**.
3.  **Modern Desktop GUI (CustomTkinter)**:
    -   An elegant, dark-themed interface for voters and admins.
    -   Admins can manage candidates, set voting periods, and whitelist Ethereum addresses.
    -   Voters can cast ballots and view live election results directly from the blockchain.

---

## 🛠️ Prerequisites & Requirements

To run this project, you need the following installed:

-   **Python 3.10+**: Core logic and GUI.
-   **Node.js & npm**: Required for **Truffle** (Smart Contract management).
-   **Ganache**: A local Ethereum blockchain simulator (UI or CLI).

---

## 🚀 Step-by-Step Setup Guide

Follow these steps to get VoteChain running on your local machine:

### 1. Install Dependencies
```bash
# Python Requirements
pip install customtkinter requests fastapi uvicorn web3 bcrypt PyJWT python-dotenv rich

# Truffle (Global install)
npm install -g truffle
```

### 2. Prepare the Blockchain
1.  Launch **Ganache**.
2.  Create a "Quickstart" workspace or a new workspace.
3.  Ensure it is running on **Port 7545** (default for development).
4.  Note the **Network ID** (usually `1337` or `5777`).

### 3. Deploy the Smart Contract
From the project root directory:
```bash
npx truffle migrate --reset
```
*This compiles the Solidity contract and deploys it to your active Ganache instance.*

### 4. Start the Application

#### **The "One-Click" Method** (Recommended)
-   **Windows**: Simply double-click `run_app.bat`.
-   **Linux/macOS**: Run `bash run_app.sh`.

#### **Manual Method**
1.  **Terminal 1 (Backend)**:
    ```bash
    cd Database_API
    uvicorn main:app --host 127.0.0.1 --port 8000
    ```
2.  **Terminal 2 (GUI)**:
    ```bash
    python gui_app.py
    ```

---

## 🗳️ Usage Guide

### Admin Flow
-   **Login**: Use Voter ID `admin-001` and Password `admin123`.
-   **Managed Candidates**: Add your candidates (e.g., Party Name, Candidate Name).
-   **Whitelisting**: Copy an address from **Ganache** and register it in the "Register Voter" panel. Only whitelisted addresses can cast votes!
-   **Set Timing**: Define the election start and end times to open the polls.

### Voter Flow
1.  **Register**: Create a new account and save your unique **Voter ID**.
2.  **Sign In**: Login with your Voter ID and password.
3.  **Set Address**: Paste your whitelisted Ethereum address and click "Set".
4.  **Vote**: Select your candidate and confirm. Your vote is now permanent on the blockchain!

---

## 🧪 Testing & Verification

For developers, VoteChain includes two headless test suites:
-   `test_app.py`: Logic-based testing for the full API-to-Blockchain flow.
-   `test_gui.py`: Functional testing of GUI components and client-side logic.

---

## ✨ Credits

This project was developed and refined with significant contributions from:
**Jeet Biswas (JEETB03)**

> [!TIP]
> **VoteChain** is designed for educational and local development purposes. For production use, always use secure private key management and a public Ethereum testnet or mainnet.
