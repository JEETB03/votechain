"""
VoteChain — Unified Python Backend
Serves: Auth (JWT/SQLite) + Blockchain (web3.py) + Static files
"""

from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
import sqlite3, jwt, bcrypt, os, uuid, json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from dotenv import load_dotenv
from web3 import Web3

load_dotenv()

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR     = Path(__file__).parent.parent          # decentralized-voting/
ARTIFACT     = BASE_DIR / "build" / "contracts" / "Voting.json"
STATIC_DIR   = BASE_DIR / "src"
HTML_DIR     = STATIC_DIR / "html"

# ── Config ────────────────────────────────────────────────────────────────────
DB_PATH          = os.getenv("DB_PATH", str(Path(__file__).parent / "voter.db"))
JWT_SECRET       = os.getenv("JWT_SECRET", "change-this-to-a-strong-secret")
JWT_EXPIRY_HOURS = 24
GANACHE_URL      = os.getenv("GANACHE_URL", "http://127.0.0.1:7545")

# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(title="VoteChain API")
security = HTTPBearer(auto_error=False)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Serve static assets ───────────────────────────────────────────────────────
app.mount("/src", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/build", StaticFiles(directory=str(BASE_DIR / "build")), name="build")

# ── Web3 / Contract ───────────────────────────────────────────────────────────
_w3: Web3 | None = None
_contract = None

def get_web3() -> Web3:
    global _w3
    if _w3 is None or not _w3.is_connected():
        _w3 = Web3(Web3.HTTPProvider(GANACHE_URL))
    return _w3

def get_contract():
    global _contract
    # Always re-resolve if not cached or if web3 reconnected
    if _contract is not None:
        try:
            # Quick liveness check
            _contract.functions.candidatesCount().call()
            return _contract
        except Exception:
            _contract = None  # stale — re-resolve below

    if not ARTIFACT.exists():
        raise HTTPException(503, "Contract artifact not found. Run: npm run migrate")
    artifact = json.loads(ARTIFACT.read_text())
    w3 = get_web3()
    if not w3.is_connected():
        raise HTTPException(503, "Cannot connect to Ganache. Is it running?")
    network_id = str(w3.eth.chain_id)
    networks = artifact.get("networks", {})
    if network_id not in networks:
        if not networks:
            raise HTTPException(503, "Contract not deployed. Run: npm run migrate")
        network_id = list(networks.keys())[0]
    address = networks[network_id]["address"]
    _contract = w3.eth.contract(address=address, abi=artifact["abi"])
    return _contract

# ── Database ──────────────────────────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS voters (
            voter_id TEXT PRIMARY KEY NOT NULL,
            role     TEXT NOT NULL DEFAULT 'user',
            password TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()

# ── Auth helpers ──────────────────────────────────────────────────────────────
def create_token(voter_id: str, role: str) -> str:
    payload = {
        "voter_id": voter_id,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRY_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")

def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if not credentials:
        raise HTTPException(403, "Not authenticated")
    try:
        return jwt.decode(credentials.credentials, JWT_SECRET, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Invalid token")

def require_admin(payload=Depends(verify_token)):
    if payload["role"] != "admin":
        raise HTTPException(403, "Admin only")
    return payload

# ── Models ────────────────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    voter_id: str
    password: str

class RegisterRequest(BaseModel):
    password: str
    role: str = "user"

class CandidateRequest(BaseModel):
    name: str
    party: str

class VotingPeriodRequest(BaseModel):
    start: int   # unix timestamp
    end: int

class RegisterVoterRequest(BaseModel):
    address: str  # Ethereum address

class VoteRequest(BaseModel):
    candidate_id: int
    voter_address: str

# ── Startup ───────────────────────────────────────────────────────────────────
@app.on_event("startup")
def startup():
    init_db()
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT * FROM voters WHERE role='admin'").fetchone()
    if not row:
        hashed = bcrypt.hashpw(b"admin123", bcrypt.gensalt()).decode()
        conn.execute(
            "INSERT INTO voters (voter_id, role, password) VALUES (?, ?, ?)",
            ("admin-001", "admin", hashed),
        )
        conn.commit()
        print("Default admin created — voter_id: admin-001 / password: admin123")
    conn.close()

# ── Serve static assets (DEPRECATED: Web interface removed) ─────────────────────
# app.mount("/src", StaticFiles(directory=str(STATIC_DIR)), name="static")
# app.mount("/build", StaticFiles(directory=str(BASE_DIR / "build")), name="build")

# ── API Root ──────────────────────────────────────────────────────────────────
@app.get("/api")
@app.get("/")
def api_root():
    return {"message": "VoteChain API running (Python GUI only)"}

@app.post("/api/register")
def register(req: RegisterRequest, db=Depends(get_db)):
    voter_id = str(uuid.uuid4())
    hashed   = bcrypt.hashpw(req.password.encode(), bcrypt.gensalt()).decode()
    try:
        db.execute(
            "INSERT INTO voters (voter_id, role, password) VALUES (?, ?, ?)",
            (voter_id, req.role, hashed),
        )
        db.commit()
        return {"voter_id": voter_id, "message": "Registered successfully"}
    except Exception as e:
        raise HTTPException(500, str(e))

@app.post("/api/login")
def login(req: LoginRequest, db=Depends(get_db)):
    row = db.execute("SELECT * FROM voters WHERE voter_id=?", (req.voter_id,)).fetchone()
    if not row or not bcrypt.checkpw(req.password.encode(), row["password"].encode()):
        raise HTTPException(401, "Invalid credentials")
    token = create_token(row["voter_id"], row["role"])
    return {"token": token, "role": row["role"], "voter_id": row["voter_id"]}

@app.get("/api/voter/me")
def get_me(payload=Depends(verify_token)):
    return {"voter_id": payload["voter_id"], "role": payload["role"]}

@app.get("/api/voters")
def list_voters(payload=Depends(require_admin), db=Depends(get_db)):
    rows = db.execute("SELECT voter_id, role FROM voters").fetchall()
    return [dict(r) for r in rows]

# ══════════════════════════════════════════════════════════════════════════════
# BLOCKCHAIN API — read (no auth needed)
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/election")
def get_election():
    """Election name, voting period, open/closed status."""
    c = get_contract()
    w3 = get_web3()
    return {
        "name":         c.functions.electionName().call(),
        "voting_start": c.functions.votingStart().call(),
        "voting_end":   c.functions.votingEnd().call(),
        "is_open":      c.functions.isVotingOpen().call(),
        "admin":        c.functions.admin().call(),
        "network_id":   w3.eth.chain_id,
    }

@app.get("/api/candidates")
def get_candidates():
    """All candidates with vote counts."""
    c     = get_contract()
    count = c.functions.candidatesCount().call()
    out   = []
    for i in range(1, count + 1):
        cid, name, party, votes = c.functions.getCandidate(i).call()
        out.append({"id": cid, "name": name, "party": party, "votes": votes})
    return out

@app.get("/api/candidates/{candidate_id}")
def get_candidate(candidate_id: int):
    c = get_contract()
    count = c.functions.candidatesCount().call()
    if candidate_id < 1 or candidate_id > count:
        raise HTTPException(404, "Candidate not found")
    cid, name, party, votes = c.functions.getCandidate(candidate_id).call()
    return {"id": cid, "name": name, "party": party, "votes": votes}

@app.get("/api/results")
def get_results():
    """Sorted results with percentages."""
    c     = get_contract()
    count = c.functions.candidatesCount().call()
    items = []
    total = 0
    for i in range(1, count + 1):
        cid, name, party, votes = c.functions.getCandidate(i).call()
        items.append({"id": cid, "name": name, "party": party, "votes": votes})
        total += votes
    for item in items:
        item["percentage"] = round(item["votes"] / total * 100, 1) if total > 0 else 0
    items.sort(key=lambda x: x["votes"], reverse=True)
    return {"candidates": items, "total_votes": total}

@app.get("/api/voter/{address}/status")
def get_voter_status(address: str):
    """Blockchain registration & vote status for an Ethereum address."""
    c  = get_contract()
    w3 = get_web3()
    if not w3.is_address(address):
        raise HTTPException(400, "Invalid Ethereum address")
    registered, has_voted, voted_id = c.functions.getVoterStatus(
        w3.to_checksum_address(address)
    ).call()
    return {
        "address":    address,
        "registered": registered,
        "has_voted":  has_voted,
        "voted_for":  voted_id if has_voted else None,
    }

# ══════════════════════════════════════════════════════════════════════════════
# BLOCKCHAIN API — write (admin only, uses Ganache accounts)
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/api/admin/candidates")
def add_candidate(req: CandidateRequest, payload=Depends(require_admin)):
    c  = get_contract()
    w3 = get_web3()
    admin_addr = c.functions.admin().call()
    tx = c.functions.addCandidate(req.name, req.party).transact({"from": admin_addr})
    receipt = w3.eth.get_transaction_receipt(tx)
    if receipt["status"] != 1:
        raise HTTPException(500, "Transaction failed")
    count = c.functions.candidatesCount().call()
    cid, name, party, votes = c.functions.getCandidate(count).call()
    return {"id": cid, "name": name, "party": party, "votes": votes}

@app.post("/api/admin/period")
def set_voting_period(req: VotingPeriodRequest, payload=Depends(require_admin)):
    if req.end <= req.start:
        raise HTTPException(400, "End must be after start")
    c  = get_contract()
    w3 = get_web3()
    admin_addr = c.functions.admin().call()
    tx = c.functions.setVotingPeriod(req.start, req.end).transact({"from": admin_addr})
    receipt = w3.eth.get_transaction_receipt(tx)
    if receipt["status"] != 1:
        raise HTTPException(500, "Transaction failed")
    return {
        "voting_start": c.functions.votingStart().call(),
        "voting_end":   c.functions.votingEnd().call(),
        "is_open":      c.functions.isVotingOpen().call(),
    }

@app.post("/api/admin/register-voter")
def register_voter_onchain(req: RegisterVoterRequest, payload=Depends(require_admin)):
    c  = get_contract()
    w3 = get_web3()
    if not w3.is_address(req.address):
        raise HTTPException(400, "Invalid Ethereum address")
    addr = w3.to_checksum_address(req.address)
    reg, _, _ = c.functions.getVoterStatus(addr).call()
    if reg:
        raise HTTPException(409, "Voter already registered on blockchain")
    admin_addr = c.functions.admin().call()
    try:
        tx = c.functions.registerVoter(addr).transact({"from": admin_addr})
        receipt = w3.eth.get_transaction_receipt(tx)
        if receipt["status"] != 1:
            raise HTTPException(500, "Transaction failed")
    except Exception as e:
        if "sender account not recognized" in str(e):
            raise HTTPException(400, "Ethereum account not found in Ganache. Please use one of the 10 accounts from your Ganache UI.")
        raise HTTPException(500, f"Blockchain error: {str(e)}")
    return {"address": addr, "registered": True}

@app.post("/api/vote")
def cast_vote(req: VoteRequest, payload=Depends(verify_token)):
    """Cast a vote. voter_address must be a Ganache account."""
    c  = get_contract()
    w3 = get_web3()
    if not w3.is_address(req.voter_address):
        raise HTTPException(400, "Invalid Ethereum address")
    addr = w3.to_checksum_address(req.voter_address)

    # Pre-flight checks
    reg, has_voted, _ = c.functions.getVoterStatus(addr).call()
    if not reg:
        raise HTTPException(403, "Address not registered to vote")
    if has_voted:
        raise HTTPException(409, "Already voted")
    if not c.functions.isVotingOpen().call():
        raise HTTPException(403, "Voting is not open")
    count = c.functions.candidatesCount().call()
    if req.candidate_id < 1 or req.candidate_id > count:
        raise HTTPException(400, "Invalid candidate ID")

    try:
        tx = c.functions.vote(req.candidate_id).transact({"from": addr})
        receipt = w3.eth.get_transaction_receipt(tx)
        if receipt["status"] != 1:
            raise HTTPException(500, "Transaction failed")
    except Exception as e:
        if "sender account not recognized" in str(e):
            raise HTTPException(400, "Ethereum account not found in Ganache. Please use one of the 10 accounts from your Ganache UI.")
        raise HTTPException(500, f"Blockchain error: {str(e)}")

    _, _, voted_id = c.functions.getVoterStatus(addr).call()
    _, name, party, votes = c.functions.getCandidate(req.candidate_id).call()
    return {
        "success":      True,
        "voted_for":    voted_id,
        "candidate":    name,
        "tx_hash":      receipt["transactionHash"].hex(),
    }

# ══════════════════════════════════════════════════════════════════════════════
# BLOCKCHAIN STATUS
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/blockchain/status")
def blockchain_status():
    try:
        w3 = get_web3()
        connected = w3.is_connected()
        return {
            "connected":   connected,
            "ganache_url": GANACHE_URL,
            "chain_id":    w3.eth.chain_id if connected else None,
            "block":       w3.eth.block_number if connected else None,
            "accounts":    len(w3.eth.accounts) if connected else 0,
        }
    except Exception as e:
        return {"connected": False, "error": str(e)}
