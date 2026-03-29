"""
VoteChain — Full Python Test Application
Tests every feature: voter registration, login, JWT auth, admin controls,
blockchain candidate management, voter whitelisting, voting, results, and
all error/edge cases.

Run:  python test_app.py
"""

import os, sys, json, time, uuid, sqlite3, tempfile, threading
import requests, bcrypt, jwt
from datetime import datetime, timedelta, timezone

def utcnow():
    return datetime.now(timezone.utc)
from pathlib import Path

# ── Rich console ──────────────────────────────────────────────────────────────
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich import box

console = Console()

PASS = "[bold green]✓ PASS[/]"
FAIL = "[bold red]✗ FAIL[/]"
SKIP = "[bold yellow]⚠ SKIP[/]"

results: list[dict] = []

def record(name: str, passed: bool, detail: str = ""):
    results.append({"name": name, "passed": passed, "detail": detail})
    icon = PASS if passed else FAIL
    console.print(f"  {icon}  {name}" + (f"  [dim]{detail}[/]" if detail else ""))

# ── Blockchain setup ──────────────────────────────────────────────────────────
from web3 import Web3
from web3.middleware import ExtraDataToPOAMiddleware
from eth_tester import EthereumTester, PyEVMBackend
import solcx

CONTRACT_SOURCE = Path(__file__).parent / "contracts" / "Voting.sol"

def compile_contract():
    src = CONTRACT_SOURCE.read_text()
    compiled = solcx.compile_source(
        src,
        output_values=["abi", "bin"],
        solc_version="0.8.0",
    )
    key = "<stdin>:Voting"
    return compiled[key]["abi"], compiled[key]["bin"]

def setup_web3():
    tester  = EthereumTester(PyEVMBackend())
    w3      = Web3(Web3.EthereumTesterProvider(tester))
    w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
    return w3, tester

# ── API helpers ───────────────────────────────────────────────────────────────
API_BASE = "http://127.0.0.1:8000/api"

def api(method, path, *, token=None, **kwargs):
    headers = kwargs.pop("headers", {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return requests.request(method, f"{API_BASE}{path}", headers=headers, timeout=5, **kwargs)

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 1 — API / Auth Tests (FastAPI + SQLite)
# ═══════════════════════════════════════════════════════════════════════════════

def run_api_tests():
    console.rule("[bold cyan]1. API & Authentication Tests[/]")

    # ── 1.1 Health check ──────────────────────────────────────────────────────
    try:
        r = api("GET", "")   # hits /api
        record("API health check", r.status_code == 200, r.json().get("message",""))
    except Exception as e:
        record("API health check", False, str(e))
        console.print("  [yellow]  → Is the FastAPI server running? Start it with:[/]")
        console.print("  [dim]    cd Database_API && uvicorn main:app --reload --host 127.0.0.1[/]")
        return None, None, None

    # ── 1.2 Register voter ────────────────────────────────────────────────────
    pw = "TestPass123"
    try:
        r = api("POST", "/register", json={"password": pw})
        ok = r.status_code == 200 and "voter_id" in r.json()
        voter_id = r.json().get("voter_id", "")
        record("Register new voter", ok, f"voter_id={voter_id[:8]}…")
    except Exception as e:
        record("Register new voter", False, str(e)); return None, None, None

    # ── 1.3 Login with correct credentials ───────────────────────────────────
    try:
        r = api("POST", "/login", json={"voter_id": voter_id, "password": pw})
        ok = r.status_code == 200 and "token" in r.json()
        voter_token = r.json().get("token", "")
        record("Voter login (correct creds)", ok, f"role={r.json().get('role')}")
    except Exception as e:
        record("Voter login (correct creds)", False, str(e)); return None, None, None

    # ── 1.4 Login with wrong password ────────────────────────────────────────
    try:
        r = api("POST", "/login", json={"voter_id": voter_id, "password": "wrongpass"})
        record("Login rejected (wrong password)", r.status_code == 401, f"status={r.status_code}")
    except Exception as e:
        record("Login rejected (wrong password)", False, str(e))

    # ── 1.5 Login with non-existent voter ────────────────────────────────────
    try:
        r = api("POST", "/login", json={"voter_id": "ghost-id", "password": pw})
        record("Login rejected (unknown voter)", r.status_code == 401)
    except Exception as e:
        record("Login rejected (unknown voter)", False, str(e))

    # ── 1.6 /voter/me with valid token ───────────────────────────────────────
    try:
        r = api("GET", "/voter/me", token=voter_token)
        ok = r.status_code == 200 and r.json().get("voter_id") == voter_id
        record("GET /voter/me (valid token)", ok)
    except Exception as e:
        record("GET /voter/me (valid token)", False, str(e))

    # ── 1.7 /voter/me with no token ──────────────────────────────────────────
    try:
        r = api("GET", "/voter/me")
        record("GET /voter/me (no token) → 403", r.status_code in (401, 403))
    except Exception as e:
        record("GET /voter/me (no token) → 403", False, str(e))

    # ── 1.8 /voter/me with tampered token ────────────────────────────────────
    try:
        r = api("GET", "/voter/me", token="eyJhbGciOiJIUzI1NiJ9.fake.sig")
        record("GET /voter/me (bad token) → 401", r.status_code == 401)
    except Exception as e:
        record("GET /voter/me (bad token) → 401", False, str(e))

    # ── 1.9 Admin login ───────────────────────────────────────────────────────
    try:
        r = api("POST", "/login", json={"voter_id": "admin-001", "password": "admin123"})
        ok = r.status_code == 200 and r.json().get("role") == "admin"
        admin_token = r.json().get("token", "")
        record("Admin login", ok, f"role={r.json().get('role')}")
    except Exception as e:
        record("Admin login", False, str(e)); return voter_token, None, voter_id

    # ── 1.10 List voters (admin) ──────────────────────────────────────────────
    try:
        r = api("GET", "/voters", token=admin_token)
        ok = r.status_code == 200 and isinstance(r.json(), list)
        record("GET /voters (admin)", ok, f"{len(r.json())} voters")
    except Exception as e:
        record("GET /voters (admin)", False, str(e))

    # ── 1.11 List voters (non-admin) → 403 ───────────────────────────────────
    try:
        r = api("GET", "/voters", token=voter_token)
        record("GET /voters (voter) → 403", r.status_code == 403)
    except Exception as e:
        record("GET /voters (voter)", False, str(e))

    # ── 1.12 Register admin-role voter ───────────────────────────────────────
    try:
        r = api("POST", "/register", json={"password": "adminpw99", "role": "admin"})
        ok = r.status_code == 200
        record("Register with admin role", ok)
    except Exception as e:
        record("Register with admin role", False, str(e))

    return voter_token, admin_token, voter_id

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 2 — Blockchain / Smart Contract Tests
# ═══════════════════════════════════════════════════════════════════════════════

def run_blockchain_tests():
    console.rule("[bold cyan]2. Blockchain & Smart Contract Tests[/]")

    # ── Setup ─────────────────────────────────────────────────────────────────
    try:
        with console.status("Compiling Voting.sol…"):
            abi, bytecode = compile_contract()
        record("Compile Voting.sol", True, "solc 0.8.0")
    except Exception as e:
        record("Compile Voting.sol", False, str(e)); return None, None, None

    try:
        w3, tester = setup_web3()
        accounts   = w3.eth.accounts
        admin      = accounts[0]
        voter1     = accounts[1]
        voter2     = accounts[2]
        voter3     = accounts[3]
        non_voter  = accounts[4]
        record("EthereumTester (in-process EVM)", True, f"{len(accounts)} accounts")
    except Exception as e:
        record("EthereumTester setup", False, str(e)); return None, None, None

    # ── Deploy ────────────────────────────────────────────────────────────────
    try:
        VotingContract = w3.eth.contract(abi=abi, bytecode=bytecode)
        tx_hash = VotingContract.constructor("General Election 2026").transact({"from": admin})
        receipt  = w3.eth.get_transaction_receipt(tx_hash)
        contract = w3.eth.contract(address=receipt["contractAddress"], abi=abi)
        record("Deploy Voting contract", receipt["status"] == 1, f"addr={receipt['contractAddress'][:10]}…")
    except Exception as e:
        record("Deploy Voting contract", False, str(e)); return None, None, None

    # ── 2.1 Election name ─────────────────────────────────────────────────────
    try:
        name = contract.functions.electionName().call()
        record("electionName()", name == "General Election 2026", f'"{name}"')
    except Exception as e:
        record("electionName()", False, str(e))

    # ── 2.2 Admin is deployer ─────────────────────────────────────────────────
    try:
        contract_admin = contract.functions.admin().call()
        record("admin == deployer", contract_admin.lower() == admin.lower())
    except Exception as e:
        record("admin == deployer", False, str(e))

    # ── 2.3 Voting closed by default ─────────────────────────────────────────
    try:
        is_open = contract.functions.isVotingOpen().call()
        record("Voting closed before period set", not is_open)
    except Exception as e:
        record("Voting closed before period set", False, str(e))

    # ── 2.4 Add candidates ────────────────────────────────────────────────────
    try:
        contract.functions.addCandidate("Alice Johnson", "Progressive Party").transact({"from": admin})
        contract.functions.addCandidate("Bob Smith", "Conservative Party").transact({"from": admin})
        contract.functions.addCandidate("Carol White", "Independent").transact({"from": admin})
        count = contract.functions.candidatesCount().call()
        record("Add 3 candidates", count == 3, f"count={count}")
    except Exception as e:
        record("Add 3 candidates", False, str(e))

    # ── 2.5 Non-admin cannot add candidate ───────────────────────────────────
    try:
        contract.functions.addCandidate("Hacker", "Evil Party").transact({"from": voter1})
        record("Non-admin add candidate → revert", False, "should have reverted")
    except Exception:
        record("Non-admin add candidate → revert", True)

    # ── 2.6 getCandidate returns correct data ────────────────────────────────
    try:
        cid, name, party, votes = contract.functions.getCandidate(1).call()
        ok = cid == 1 and name == "Alice Johnson" and party == "Progressive Party" and votes == 0
        record("getCandidate(1) correct data", ok, f'"{name}" / {party} / {votes} votes')
    except Exception as e:
        record("getCandidate(1) correct data", False, str(e))

    # ── 2.7 Register voters ───────────────────────────────────────────────────
    try:
        contract.functions.registerVoter(voter1).transact({"from": admin})
        contract.functions.registerVoter(voter2).transact({"from": admin})
        reg1, _, _ = contract.functions.getVoterStatus(voter1).call()
        reg2, _, _ = contract.functions.getVoterStatus(voter2).call()
        record("Register voter1 & voter2", reg1 and reg2)
    except Exception as e:
        record("Register voter1 & voter2", False, str(e))

    # ── 2.8 Cannot register same voter twice ─────────────────────────────────
    try:
        contract.functions.registerVoter(voter1).transact({"from": admin})
        record("Double-register voter → revert", False, "should have reverted")
    except Exception:
        record("Double-register voter → revert", True)

    # ── 2.9 Non-admin cannot register voter ──────────────────────────────────
    try:
        contract.functions.registerVoter(voter3).transact({"from": voter1})
        record("Non-admin register voter → revert", False, "should have reverted")
    except Exception:
        record("Non-admin register voter → revert", True)

    # ── 2.10 Cannot vote before period set ───────────────────────────────────
    try:
        contract.functions.vote(1).transact({"from": voter1})
        record("Vote before period → revert", False, "should have reverted")
    except Exception:
        record("Vote before period → revert", True)

    # ── 2.11 Set voting period ────────────────────────────────────────────────
    try:
        now   = int(time.time())
        start = now - 10        # already started
        end   = now + 3600      # 1 hour from now
        contract.functions.setVotingPeriod(start, end).transact({"from": admin})
        vs = contract.functions.votingStart().call()
        ve = contract.functions.votingEnd().call()
        record("setVotingPeriod()", vs == start and ve == end, f"start={start}, end={end}")
    except Exception as e:
        record("setVotingPeriod()", False, str(e))

    # ── 2.12 isVotingOpen() == True ──────────────────────────────────────────
    try:
        is_open = contract.functions.isVotingOpen().call()
        record("isVotingOpen() == True after period set", is_open)
    except Exception as e:
        record("isVotingOpen()", False, str(e))

    # ── 2.13 Invalid period (end <= start) ───────────────────────────────────
    try:
        now = int(time.time())
        contract.functions.setVotingPeriod(now + 100, now + 50).transact({"from": admin})
        record("Invalid period (end<start) → revert", False, "should have reverted")
    except Exception:
        record("Invalid period (end<start) → revert", True)

    # ── 2.14 Non-admin cannot set period ─────────────────────────────────────
    try:
        now = int(time.time())
        contract.functions.setVotingPeriod(now, now + 3600).transact({"from": voter1})
        record("Non-admin setVotingPeriod → revert", False, "should have reverted")
    except Exception:
        record("Non-admin setVotingPeriod → revert", True)

    # ── 2.15 Unregistered voter cannot vote ──────────────────────────────────
    try:
        contract.functions.vote(1).transact({"from": non_voter})
        record("Unregistered voter vote → revert", False, "should have reverted")
    except Exception:
        record("Unregistered voter vote → revert", True)

    # ── 2.16 Vote for invalid candidate ──────────────────────────────────────
    try:
        contract.functions.vote(99).transact({"from": voter1})
        record("Vote invalid candidate → revert", False, "should have reverted")
    except Exception:
        record("Vote invalid candidate → revert", True)

    # ── 2.17 Voter1 votes for candidate 1 ────────────────────────────────────
    try:
        contract.functions.vote(1).transact({"from": voter1})
        _, has_voted, voted_id = contract.functions.getVoterStatus(voter1).call()
        record("voter1 casts vote for candidate 1", has_voted and voted_id == 1)
    except Exception as e:
        record("voter1 casts vote", False, str(e))

    # ── 2.18 Cannot vote twice ────────────────────────────────────────────────
    try:
        contract.functions.vote(2).transact({"from": voter1})
        record("Double vote → revert", False, "should have reverted")
    except Exception:
        record("Double vote → revert", True)

    # ── 2.19 Voter2 votes for candidate 2 ────────────────────────────────────
    try:
        contract.functions.vote(2).transact({"from": voter2})
        _, has_voted, voted_id = contract.functions.getVoterStatus(voter2).call()
        record("voter2 casts vote for candidate 2", has_voted and voted_id == 2)
    except Exception as e:
        record("voter2 casts vote", False, str(e))

    # ── 2.20 Vote counts correct ──────────────────────────────────────────────
    try:
        _, _, _, v1 = contract.functions.getCandidate(1).call()
        _, _, _, v2 = contract.functions.getCandidate(2).call()
        _, _, _, v3 = contract.functions.getCandidate(3).call()
        record("Vote counts: c1=1, c2=1, c3=0", v1 == 1 and v2 == 1 and v3 == 0,
               f"c1={v1}, c2={v2}, c3={v3}")
    except Exception as e:
        record("Vote counts", False, str(e))

    # ── 2.21 getVoterStatus for unregistered ─────────────────────────────────
    try:
        reg, voted, cid = contract.functions.getVoterStatus(non_voter).call()
        record("getVoterStatus (unregistered) → all false", not reg and not voted and cid == 0)
    except Exception as e:
        record("getVoterStatus (unregistered)", False, str(e))

    # ── 2.22 Events emitted ───────────────────────────────────────────────────
    try:
        logs = contract.events.VoteCast.get_logs(from_block=0)
        record("VoteCast events emitted", len(logs) == 2, f"{len(logs)} events")
    except Exception as e:
        record("VoteCast events", False, str(e))

    try:
        logs = contract.events.CandidateAdded.get_logs(from_block=0)
        record("CandidateAdded events emitted", len(logs) == 3, f"{len(logs)} events")
    except Exception as e:
        record("CandidateAdded events", False, str(e))

    try:
        logs = contract.events.VoterRegistered.get_logs(from_block=0)
        record("VoterRegistered events emitted", len(logs) == 2, f"{len(logs)} events")
    except Exception as e:
        record("VoterRegistered events", False, str(e))

    return w3, contract, accounts

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 3 — Voting Period Edge Cases
# ═══════════════════════════════════════════════════════════════════════════════

def run_period_edge_cases(w3, contract, accounts):
    console.rule("[bold cyan]3. Voting Period Edge Cases[/]")
    if not contract:
        console.print("  [yellow]Skipped — no contract[/]"); return

    admin  = accounts[0]
    voter3 = accounts[3]

    # Register voter3 for these tests
    try:
        contract.functions.registerVoter(voter3).transact({"from": admin})
    except Exception:
        pass  # may already be registered

    # ── 3.1 Vote after period ends ────────────────────────────────────────────
    try:
        now = int(time.time())
        # Set a period that's already expired
        contract.functions.setVotingPeriod(now - 200, now - 100).transact({"from": admin})
        is_open = contract.functions.isVotingOpen().call()
        record("isVotingOpen() == False after period ends", not is_open)
    except Exception as e:
        record("Period expired check", False, str(e))

    try:
        contract.functions.vote(1).transact({"from": voter3})
        record("Vote after period ends → revert", False, "should have reverted")
    except Exception:
        record("Vote after period ends → revert", True)

    # ── 3.2 Vote before period starts ────────────────────────────────────────
    try:
        now = int(time.time())
        contract.functions.setVotingPeriod(now + 3600, now + 7200).transact({"from": admin})
        is_open = contract.functions.isVotingOpen().call()
        record("isVotingOpen() == False before period starts", not is_open)
    except Exception as e:
        record("Period not started check", False, str(e))

    try:
        contract.functions.vote(1).transact({"from": voter3})
        record("Vote before period starts → revert", False, "should have reverted")
    except Exception:
        record("Vote before period starts → revert", True)

    # ── 3.3 Admin can update period ───────────────────────────────────────────
    try:
        now = int(time.time())
        contract.functions.setVotingPeriod(now - 10, now + 3600).transact({"from": admin})
        is_open = contract.functions.isVotingOpen().call()
        record("Admin can re-open voting period", is_open)
    except Exception as e:
        record("Admin re-open period", False, str(e))

    # ── 3.4 voter3 can now vote ───────────────────────────────────────────────
    try:
        contract.functions.vote(3).transact({"from": voter3})
        _, voted, cid = contract.functions.getVoterStatus(voter3).call()
        record("voter3 votes after period re-opened", voted and cid == 3)
    except Exception as e:
        record("voter3 votes", False, str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 4 — JWT & Auth Unit Tests (no server needed)
# ═══════════════════════════════════════════════════════════════════════════════

def run_jwt_unit_tests():
    console.rule("[bold cyan]4. JWT & Auth Unit Tests[/]")

    SECRET = "test-secret-key"

    # ── 4.1 Token creation ────────────────────────────────────────────────────
    try:
        payload = {"voter_id": "v-001", "role": "user",
                   "exp": utcnow() + timedelta(hours=1)}
        token = jwt.encode(payload, SECRET, algorithm="HS256")
        record("JWT encode", bool(token))
    except Exception as e:
        record("JWT encode", False, str(e))

    # ── 4.2 Token decode ──────────────────────────────────────────────────────
    try:
        decoded = jwt.decode(token, SECRET, algorithms=["HS256"])
        record("JWT decode", decoded["voter_id"] == "v-001" and decoded["role"] == "user")
    except Exception as e:
        record("JWT decode", False, str(e))

    # ── 4.3 Expired token ─────────────────────────────────────────────────────
    try:
        exp_payload = {"voter_id": "v-001", "role": "user",
                       "exp": utcnow() - timedelta(seconds=1)}
        exp_token = jwt.encode(exp_payload, SECRET, algorithm="HS256")
        jwt.decode(exp_token, SECRET, algorithms=["HS256"])
        record("Expired token rejected", False, "should have raised")
    except jwt.ExpiredSignatureError:
        record("Expired token rejected", True)
    except Exception as e:
        record("Expired token rejected", False, str(e))

    # ── 4.4 Wrong secret ──────────────────────────────────────────────────────
    try:
        jwt.decode(token, "wrong-secret", algorithms=["HS256"])
        record("Wrong secret rejected", False, "should have raised")
    except jwt.InvalidSignatureError:
        record("Wrong secret rejected", True)
    except Exception as e:
        record("Wrong secret rejected", False, str(e))

    # ── 4.5 Tampered payload ──────────────────────────────────────────────────
    try:
        parts = token.split(".")
        tampered = parts[0] + ".tampered." + parts[2]
        jwt.decode(tampered, SECRET, algorithms=["HS256"])
        record("Tampered token rejected", False, "should have raised")
    except Exception:
        record("Tampered token rejected", True)

    # ── 4.6 bcrypt password hashing ───────────────────────────────────────────
    try:
        pw = "SecurePass!99"
        hashed = bcrypt.hashpw(pw.encode(), bcrypt.gensalt())
        ok = bcrypt.checkpw(pw.encode(), hashed)
        record("bcrypt hash & verify", ok)
    except Exception as e:
        record("bcrypt hash & verify", False, str(e))

    # ── 4.7 Wrong password fails bcrypt check ────────────────────────────────
    try:
        ok = bcrypt.checkpw(b"wrongpass", hashed)
        record("bcrypt rejects wrong password", not ok)
    except Exception as e:
        record("bcrypt rejects wrong password", False, str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 5 — Database Unit Tests (SQLite, no server)
# ═══════════════════════════════════════════════════════════════════════════════

def run_db_unit_tests():
    console.rule("[bold cyan]5. Database Unit Tests[/]")

    db_file = tempfile.mktemp(suffix=".db")
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row

    # ── 5.1 Create table ──────────────────────────────────────────────────────
    try:
        conn.execute("""
            CREATE TABLE voters (
                voter_id TEXT PRIMARY KEY NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                password TEXT NOT NULL
            )
        """)
        conn.commit()
        record("Create voters table", True)
    except Exception as e:
        record("Create voters table", False, str(e))

    # ── 5.2 Insert voter ──────────────────────────────────────────────────────
    try:
        vid = str(uuid.uuid4())
        hashed = bcrypt.hashpw(b"pass123", bcrypt.gensalt()).decode()
        conn.execute("INSERT INTO voters VALUES (?, ?, ?)", (vid, "user", hashed))
        conn.commit()
        record("Insert voter", True, f"id={vid[:8]}…")
    except Exception as e:
        record("Insert voter", False, str(e))

    # ── 5.3 Fetch voter ───────────────────────────────────────────────────────
    try:
        row = conn.execute("SELECT * FROM voters WHERE voter_id=?", (vid,)).fetchone()
        record("Fetch voter by id", row is not None and row["role"] == "user")
    except Exception as e:
        record("Fetch voter by id", False, str(e))

    # ── 5.4 Primary key uniqueness ────────────────────────────────────────────
    try:
        conn.execute("INSERT INTO voters VALUES (?, ?, ?)", (vid, "user", "x"))
        record("PK uniqueness enforced", False, "should have raised")
    except sqlite3.IntegrityError:
        record("PK uniqueness enforced", True)

    # ── 5.5 Insert admin ──────────────────────────────────────────────────────
    try:
        admin_id = "admin-001"
        hashed_a = bcrypt.hashpw(b"admin123", bcrypt.gensalt()).decode()
        conn.execute("INSERT INTO voters VALUES (?, ?, ?)", (admin_id, "admin", hashed_a))
        conn.commit()
        row = conn.execute("SELECT * FROM voters WHERE voter_id=?", (admin_id,)).fetchone()
        record("Insert & fetch admin", row["role"] == "admin")
    except Exception as e:
        record("Insert & fetch admin", False, str(e))

    # ── 5.6 List all voters ───────────────────────────────────────────────────
    try:
        rows = conn.execute("SELECT voter_id, role FROM voters").fetchall()
        record("List all voters", len(rows) == 2, f"{len(rows)} rows")
    except Exception as e:
        record("List all voters", False, str(e))

    # ── 5.7 Role filter ───────────────────────────────────────────────────────
    try:
        admins = conn.execute("SELECT * FROM voters WHERE role='admin'").fetchall()
        record("Filter by role=admin", len(admins) == 1)
    except Exception as e:
        record("Filter by role=admin", False, str(e))

    conn.close()
    os.unlink(db_file)

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 6 — Full End-to-End Simulation
# ═══════════════════════════════════════════════════════════════════════════════

def run_e2e_simulation():
    console.rule("[bold cyan]6. End-to-End Election Simulation[/]")

    # Deploy fresh contract
    try:
        abi, bytecode = compile_contract()
        w3, _  = setup_web3()
        accs   = w3.eth.accounts
        admin  = accs[0]
        voters = accs[1:6]   # 5 voters

        VotingContract = w3.eth.contract(abi=abi, bytecode=bytecode)
        tx   = VotingContract.constructor("E2E Test Election").transact({"from": admin})
        rcpt = w3.eth.get_transaction_receipt(tx)
        c    = w3.eth.contract(address=rcpt["contractAddress"], abi=abi)
        record("E2E: Deploy fresh contract", rcpt["status"] == 1)
    except Exception as e:
        record("E2E: Deploy", False, str(e)); return

    # Admin adds candidates
    try:
        candidates = [("Alice", "Party A"), ("Bob", "Party B"), ("Carol", "Party C")]
        for name, party in candidates:
            c.functions.addCandidate(name, party).transact({"from": admin})
        count = c.functions.candidatesCount().call()
        record("E2E: Admin adds 3 candidates", count == 3)
    except Exception as e:
        record("E2E: Add candidates", False, str(e))

    # Admin registers all voters
    try:
        for v in voters:
            c.functions.registerVoter(v).transact({"from": admin})
        all_reg = all(c.functions.getVoterStatus(v).call()[0] for v in voters)
        record("E2E: Admin registers 5 voters", all_reg)
    except Exception as e:
        record("E2E: Register voters", False, str(e))

    # Admin sets voting period
    try:
        now = int(time.time())
        c.functions.setVotingPeriod(now - 5, now + 3600).transact({"from": admin})
        record("E2E: Admin opens voting", c.functions.isVotingOpen().call())
    except Exception as e:
        record("E2E: Open voting", False, str(e))

    # Voters cast votes: 3 for Alice, 1 for Bob, 1 for Carol
    vote_map = {voters[0]: 1, voters[1]: 1, voters[2]: 1, voters[3]: 2, voters[4]: 3}
    try:
        for voter, cid in vote_map.items():
            c.functions.vote(cid).transact({"from": voter})
        record("E2E: All 5 voters cast votes", True)
    except Exception as e:
        record("E2E: Cast votes", False, str(e))

    # Verify results
    try:
        _, _, _, v1 = c.functions.getCandidate(1).call()
        _, _, _, v2 = c.functions.getCandidate(2).call()
        _, _, _, v3 = c.functions.getCandidate(3).call()
        total = v1 + v2 + v3
        record("E2E: Total votes == 5", total == 5, f"Alice={v1}, Bob={v2}, Carol={v3}")
        record("E2E: Alice leads with 3 votes", v1 == 3 and v1 > v2 and v1 > v3)
    except Exception as e:
        record("E2E: Verify results", False, str(e))

    # Verify no double voting
    try:
        c.functions.vote(2).transact({"from": voters[0]})
        record("E2E: Double vote blocked", False, "should have reverted")
    except Exception:
        record("E2E: Double vote blocked", True)

    # Admin closes election
    try:
        now = int(time.time())
        c.functions.setVotingPeriod(now - 200, now - 100).transact({"from": admin})
        record("E2E: Admin closes election", not c.functions.isVotingOpen().call())
    except Exception as e:
        record("E2E: Close election", False, str(e))

    # Results still readable after close
    try:
        _, _, _, v1 = c.functions.getCandidate(1).call()
        record("E2E: Results readable after close", v1 == 3)
    except Exception as e:
        record("E2E: Results after close", False, str(e))

    # Print final tally
    console.print()
    table = Table(title="Final Election Results", box=box.ROUNDED,
                  style="dim", header_style="bold cyan")
    table.add_column("Candidate", style="bold")
    table.add_column("Party")
    table.add_column("Votes", justify="right")
    table.add_column("Share", justify="right")

    total_votes = 5
    for i in range(1, 4):
        cid, name, party, votes = c.functions.getCandidate(i).call()
        pct = f"{votes/total_votes*100:.0f}%"
        bar = "█" * votes
        table.add_row(name, party, str(votes), f"{bar} {pct}")
    console.print(table)


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

def print_summary():
    console.print()
    total  = len(results)
    passed = sum(1 for r in results if r["passed"])
    failed = total - passed

    table = Table(title="Test Summary", box=box.ROUNDED, header_style="bold")
    table.add_column("Section / Test", style="white", no_wrap=False)
    table.add_column("Result", justify="center", width=8)

    for r in results:
        icon = "[green]PASS[/]" if r["passed"] else "[red]FAIL[/]"
        detail = f"  [dim]{r['detail']}[/]" if r["detail"] else ""
        table.add_row(r["name"] + detail, icon)

    console.print(table)

    color = "green" if failed == 0 else "red"
    console.print(Panel(
        f"[bold {color}]{passed}/{total} tests passed[/]"
        + (f"  ·  [red]{failed} failed[/]" if failed else "  ·  [green]All good![/]"),
        title="Results", border_style=color
    ))


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 7 — Blockchain REST API Tests (integrated Python backend)
# ═══════════════════════════════════════════════════════════════════════════════

def run_blockchain_api_tests(admin_token: str):
    console.rule("[bold cyan]7. Blockchain REST API Tests[/]")

    # ── Check Ganache first ───────────────────────────────────────────────────
    try:
        r = api("GET", "/../api/blockchain/status")
        status = r.json()
        ganache_up = status.get("connected", False)
        record("GET /api/blockchain/status", r.status_code == 200,
               f"connected={ganache_up}, chain_id={status.get('chain_id')}")
    except Exception as e:
        record("GET /api/blockchain/status", False, str(e))
        ganache_up = False

    if not ganache_up:
        console.print(Panel(
            "[yellow]Ganache not running — blockchain REST API tests skipped.[/]\n"
            "[dim]Open Ganache desktop and ensure the development workspace is active.[/]",
            title="Ganache Offline", border_style="yellow"
        ))
        # Still test the non-blockchain routes
        for path, label in [("/", "login"), ("/login", "login"), ("/vote", "vote"), ("/admin", "admin")]:
            try:
                r = requests.get(f"http://127.0.0.1:8000{path}", timeout=3)
                ok = r.status_code == 200 and "VoteChain" in r.text
                record(f"Page route {path} serves HTML", ok)
            except Exception as e:
                record(f"Page route {path}", False, str(e))
        return

    # ── 7.2 GET /api/election ─────────────────────────────────────────────────
    try:
        r = api("GET", "/election")
        ok = r.status_code == 200 and "name" in r.json()
        record("GET /api/election", ok, r.json().get("name", ""))
    except Exception as e:
        record("GET /api/election", False, str(e))

    # ── 7.3 GET /api/candidates ───────────────────────────────────────────────
    try:
        r = api("GET", "/candidates")
        ok = r.status_code == 200 and isinstance(r.json(), list)
        record("GET /api/candidates", ok, f"{len(r.json())} candidates")
    except Exception as e:
        record("GET /api/candidates", False, str(e))

    # ── 7.4 POST /api/admin/candidates ───────────────────────────────────────
    cand_id = None
    try:
        r = api("POST", "/admin/candidates",
                token=admin_token,
                json={"name": "Test Candidate A", "party": "Party Alpha"})
        ok = r.status_code == 200 and r.json().get("name") == "Test Candidate A"
        cand_id = r.json().get("id")
        record("POST /api/admin/candidates", ok, f"id={cand_id}")
    except Exception as e:
        record("POST /api/admin/candidates", False, str(e))

    try:
        r = api("POST", "/admin/candidates",
                token=admin_token,
                json={"name": "Test Candidate B", "party": "Party Beta"})
        record("POST /api/admin/candidates (2nd)", r.status_code == 200)
    except Exception as e:
        record("POST /api/admin/candidates (2nd)", False, str(e))

    # ── 7.5 Non-admin cannot add candidate ───────────────────────────────────
    try:
        r2 = api("POST", "/register", json={"password": "pw12345"})
        vid = r2.json()["voter_id"]
        r3  = api("POST", "/login", json={"voter_id": vid, "password": "pw12345"})
        voter_tok = r3.json()["token"]
        r4 = api("POST", "/admin/candidates",
                 token=voter_tok,
                 json={"name": "Hacker", "party": "Evil"})
        record("Non-admin add candidate → 403", r4.status_code == 403)
    except Exception as e:
        record("Non-admin add candidate → 403", False, str(e))
        voter_tok = None

    # ── 7.6 GET /api/candidates/{id} ─────────────────────────────────────────
    if cand_id:
        try:
            r = api("GET", f"/candidates/{cand_id}")
            ok = r.status_code == 200 and r.json()["name"] == "Test Candidate A"
            record(f"GET /api/candidates/{cand_id}", ok)
        except Exception as e:
            record(f"GET /api/candidates/{cand_id}", False, str(e))

        try:
            r = api("GET", "/candidates/9999")
            record("GET /api/candidates/9999 → 404", r.status_code == 404)
        except Exception as e:
            record("GET /api/candidates/9999 → 404", False, str(e))

    # ── 7.7 GET /api/results ─────────────────────────────────────────────────
    try:
        r = api("GET", "/results")
        ok = r.status_code == 200 and "candidates" in r.json() and "total_votes" in r.json()
        record("GET /api/results", ok, f"total={r.json().get('total_votes')}")
    except Exception as e:
        record("GET /api/results", False, str(e))

    # ── 7.8 POST /api/admin/period ────────────────────────────────────────────
    try:
        now   = int(time.time())
        r = api("POST", "/admin/period",
                token=admin_token,
                json={"start": now - 10, "end": now + 3600})
        ok = r.status_code == 200 and r.json().get("is_open") is True
        record("POST /api/admin/period (open)", ok)
    except Exception as e:
        record("POST /api/admin/period", False, str(e))

    # ── 7.9 Invalid period → 400 ─────────────────────────────────────────────
    try:
        now = int(time.time())
        r = api("POST", "/admin/period",
                token=admin_token,
                json={"start": now + 100, "end": now + 50})
        record("POST /api/admin/period (invalid) → 400", r.status_code == 400)
    except Exception as e:
        record("POST /api/admin/period (invalid) → 400", False, str(e))

    # ── 7.10–7.16 Voter registration & voting via API ─────────────────────────
    try:
        from web3 import Web3 as _W3
        _w3 = _W3(_W3.HTTPProvider("http://127.0.0.1:7545"))
        test_addr = _w3.eth.accounts[5]

        r = api("POST", "/admin/register-voter",
                token=admin_token,
                json={"address": test_addr})
        ok = r.status_code in (200, 409)
        record("POST /api/admin/register-voter", ok, f"addr={test_addr[:10]}…")

        r2 = api("GET", f"/voter/{test_addr}/status")
        ok2 = r2.status_code == 200 and r2.json().get("registered") is True
        record("GET /api/voter/{addr}/status (registered)", ok2)

        if cand_id and voter_tok:
            r3 = api("POST", "/vote",
                     token=voter_tok,
                     json={"candidate_id": cand_id, "voter_address": test_addr})
            ok3 = r3.status_code == 200 and r3.json().get("success") is True
            record("POST /api/vote", ok3,
                   f"tx={str(r3.json().get('tx_hash',''))[:12]}…")

            r4 = api("POST", "/vote",
                     token=voter_tok,
                     json={"candidate_id": cand_id, "voter_address": test_addr})
            record("POST /api/vote (double) → 409", r4.status_code == 409)

            r5 = api("GET", "/results")
            total = r5.json().get("total_votes", 0)
            record("Results updated after vote", total >= 1, f"total={total}")

        # Unregistered address → 403
        unregistered = _w3.eth.accounts[9]
        r6 = api("POST", "/vote",
                 token=voter_tok,
                 json={"candidate_id": 1, "voter_address": unregistered})
        record("Vote unregistered address → 403", r6.status_code == 403)

    except Exception as e:
        record("Voter/vote API tests", False, str(e))

    # ── 7.15 Invalid address → 400 ───────────────────────────────────────────
    try:
        r = api("POST", "/admin/register-voter",
                token=admin_token,
                json={"address": "not-an-address"})
        record("Register invalid address → 400", r.status_code == 400)
    except Exception as e:
        record("Register invalid address → 400", False, str(e))

    # ── 7.17 Page routes ─────────────────────────────────────────────────────
    for path, _ in [("/", "login"), ("/login", "login"), ("/vote", "vote"), ("/admin", "admin")]:
        try:
            r = requests.get(f"http://127.0.0.1:8000{path}", timeout=3)
            ok = r.status_code == 200 and "VoteChain" in r.text
            record(f"Page route {path} serves HTML", ok)
        except Exception as e:
            record(f"Page route {path}", False, str(e))


def main():
    console.print(Panel.fit(
        "[bold cyan]VoteChain — Full Feature Test Suite[/]\n"
        "[dim]Blockchain · Auth · Database · End-to-End · Integrated API[/]",
        border_style="cyan"
    ))
    console.print()

    # Always run — no server needed
    run_jwt_unit_tests()
    run_db_unit_tests()
    w3, contract, accounts = run_blockchain_tests()
    if contract:
        run_period_edge_cases(w3, contract, accounts)
    run_e2e_simulation()

    # Needs FastAPI server
    console.print()
    console.print("[dim]Checking if FastAPI server is reachable…[/]")
    api_up = False
    try:
        r = requests.get("http://127.0.0.1:8000/api", timeout=2)
        api_up = r.status_code == 200
    except Exception:
        pass

    if api_up:
        voter_token, admin_token, voter_id = run_api_tests()
        if admin_token:
            run_blockchain_api_tests(admin_token)
    else:
        console.print(Panel(
            "[yellow]FastAPI server not reachable — skipping API & blockchain API tests.[/]\n"
            "[dim]Start it with:[/]\n"
            "[bold]  cd decentralized-voting/Database_API\n"
            "  uvicorn main:app --reload --host 127.0.0.1[/]",
            title="API Tests Skipped", border_style="yellow"
        ))

    print_summary()


if __name__ == "__main__":
    main()
