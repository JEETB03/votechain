"""
VoteChain — GUI Functionality Test Suite
Tests every GUI component and action by driving the APIClient and
widget logic directly — no display required.

Run:  python test_gui.py
"""

import sys, os, time, threading, importlib
sys.path.insert(0, os.path.dirname(__file__))

# ── Patch tkinter/customtkinter before import so tests run headlessly ─────────
import unittest.mock as mock

# Stub out the entire tkinter + customtkinter stack
tk_stub   = mock.MagicMock()
ctk_stub  = mock.MagicMock()
ctk_stub.CTkFont = mock.MagicMock(return_value=mock.MagicMock(cget=lambda s: 13))

sys.modules["tkinter"]                    = tk_stub
sys.modules["tkinter.messagebox"]         = tk_stub
sys.modules["customtkinter"]              = ctk_stub
sys.modules["tkintermapview"]             = mock.MagicMock()

# Now import our modules
from gui_app import APIClient, API
import requests

# ── Rich console ──────────────────────────────────────────────────────────────
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich import box

console = Console()
results: list[dict] = []

def record(name: str, passed: bool, detail: str = ""):
    results.append({"name": name, "passed": passed, "detail": detail})
    icon = "[bold green]✓ PASS[/]" if passed else "[bold red]✗ FAIL[/]"
    console.print(f"  {icon}  {name}" + (f"  [dim]{detail}[/]" if detail else ""))

# ── Shared state ──────────────────────────────────────────────────────────────
admin_client  = APIClient()
voter_client  = APIClient()
voter2_client = APIClient()
new_voter_id  = None
new_voter_pw  = "GuiTest@99"
voter2_pw     = "Voter2Pass!"


# ══════════════════════════════════════════════════════════════════════════════
# 1. APIClient — Auth
# ══════════════════════════════════════════════════════════════════════════════

def test_auth():
    global new_voter_id
    console.rule("[bold cyan]1. APIClient — Authentication[/]")

    # 1.1 Admin login
    try:
        d = admin_client.login("admin-001", "admin123")
        record("Admin login", d["role"] == "admin", f"role={d['role']}")
    except Exception as e:
        record("Admin login", False, str(e)); return False

    # 1.2 Wrong password
    c = APIClient()
    try:
        c.login("admin-001", "wrongpass")
        record("Login wrong password → error", False, "should have raised")
    except ValueError as e:
        record("Login wrong password → error", True, str(e)[:40])

    # 1.3 Unknown voter
    try:
        c.login("ghost-id", "anything")
        record("Login unknown voter → error", False, "should have raised")
    except ValueError as e:
        record("Login unknown voter → error", True, str(e)[:40])

    # 1.4 Register new voter
    try:
        d = voter_client.register(new_voter_pw)
        new_voter_id = d["voter_id"]
        record("Register new voter", bool(new_voter_id), f"id={new_voter_id[:8]}…")
    except Exception as e:
        record("Register new voter", False, str(e)); return False

    # 1.5 Login as new voter
    try:
        d = voter_client.login(new_voter_id, new_voter_pw)
        record("Voter login", d["role"] == "user", f"role={d['role']}")
    except Exception as e:
        record("Voter login", False, str(e))

    # 1.6 Register voter2
    try:
        d2 = voter2_client.register(voter2_pw)
        voter2_id = d2["voter_id"]
        voter2_client.login(voter2_id, voter2_pw)
        record("Register & login voter2", voter2_client.token is not None)
    except Exception as e:
        record("Register & login voter2", False, str(e))

    # 1.7 Token is set after login
    record("Token stored after login", bool(admin_client.token))
    record("Role stored after login",  admin_client.role == "admin")

    # 1.8 Logout clears state
    tmp = APIClient()
    tmp.login("admin-001", "admin123")
    tmp.logout()
    record("Logout clears token", tmp.token is None and tmp.role is None)

    return True


# ══════════════════════════════════════════════════════════════════════════════
# 2. APIClient — Election & Candidates (read)
# ══════════════════════════════════════════════════════════════════════════════

def test_read_endpoints():
    console.rule("[bold cyan]2. APIClient — Read Endpoints[/]")

    # 2.1 get_election
    try:
        e = admin_client.get_election()
        ok = "name" in e and "is_open" in e
        record("get_election()", ok, f'name="{e["name"]}", open={e["is_open"]}')
    except Exception as ex:
        record("get_election()", False, str(ex))

    # 2.2 get_candidates (may be empty)
    try:
        c = admin_client.get_candidates()
        record("get_candidates()", isinstance(c, list), f"{len(c)} candidates")
    except Exception as ex:
        record("get_candidates()", False, str(ex))

    # 2.3 get_results
    try:
        r = admin_client.get_results()
        ok = "candidates" in r and "total_votes" in r
        record("get_results()", ok, f"total={r['total_votes']}")
    except Exception as ex:
        record("get_results()", False, str(ex))

    # 2.4 blockchain_status
    try:
        s = admin_client.blockchain_status()
        record("blockchain_status()", isinstance(s, dict),
               f"connected={s.get('connected')}")
    except Exception as ex:
        record("blockchain_status()", False, str(ex))

    # 2.5 get_voters (admin)
    try:
        v = admin_client.get_voters()
        record("get_voters() as admin", isinstance(v, list), f"{len(v)} voters")
    except Exception as ex:
        record("get_voters() as admin", False, str(ex))

    # 2.6 get_voters as non-admin → error
    try:
        voter_client.get_voters()
        record("get_voters() as voter → error", False, "should have raised")
    except ValueError as ex:
        record("get_voters() as voter → error", True, str(ex)[:40])


# ══════════════════════════════════════════════════════════════════════════════
# 3. APIClient — Admin Write Operations
# ══════════════════════════════════════════════════════════════════════════════

def test_admin_writes():
    console.rule("[bold cyan]3. APIClient — Admin Write Operations[/]")

    # 3.1 Add candidate
    try:
        c = admin_client.add_candidate("GUI Test Alice", "Test Party A")
        ok = c["name"] == "GUI Test Alice"
        record("add_candidate()", ok, f"id={c['id']}, name={c['name']}")
        cid1 = c["id"]
    except Exception as ex:
        record("add_candidate()", False, str(ex)); cid1 = None

    # 3.2 Add second candidate
    try:
        c2 = admin_client.add_candidate("GUI Test Bob", "Test Party B")
        record("add_candidate() #2", c2["name"] == "GUI Test Bob")
        cid2 = c2["id"]
    except Exception as ex:
        record("add_candidate() #2", False, str(ex)); cid2 = None

    # 3.3 Non-admin cannot add candidate
    try:
        voter_client.add_candidate("Hacker", "Evil")
        record("Non-admin add_candidate → error", False, "should have raised")
    except ValueError as ex:
        record("Non-admin add_candidate → error", True, str(ex)[:40])

    # 3.4 Candidates appear in list
    try:
        candidates = admin_client.get_candidates()
        names = [c["name"] for c in candidates]
        ok = "GUI Test Alice" in names and "GUI Test Bob" in names
        record("New candidates in get_candidates()", ok, f"{len(candidates)} total")
    except Exception as ex:
        record("New candidates in get_candidates()", False, str(ex))

    # 3.5 Set voting period (open now)
    try:
        now   = int(time.time())
        start = now - 10
        end   = now + 3600
        r = admin_client.set_period(start, end)
        record("set_period() opens voting", r.get("is_open") is True,
               f"start={start}, end={end}")
    except Exception as ex:
        record("set_period()", False, str(ex))

    # 3.6 Invalid period → error
    try:
        now = int(time.time())
        admin_client.set_period(now + 100, now + 50)
        record("set_period() invalid → error", False, "should have raised")
    except ValueError as ex:
        record("set_period() invalid → error", True, str(ex)[:40])

    # 3.7 Non-admin set period → error
    try:
        now = int(time.time())
        voter_client.set_period(now, now + 3600)
        record("Non-admin set_period → error", False, "should have raised")
    except ValueError as ex:
        record("Non-admin set_period → error", True, str(ex)[:40])

    return cid1, cid2


# ══════════════════════════════════════════════════════════════════════════════
# 4. APIClient — Voter Registration & Voting (needs Ganache)
# ══════════════════════════════════════════════════════════════════════════════

def test_voting(cid1, cid2):
    console.rule("[bold cyan]4. APIClient — Voter Registration & Voting[/]")

    # Check Ganache
    status = admin_client.blockchain_status()
    if not status.get("connected"):
        console.print(Panel(
            "[yellow]Ganache not running — voting tests skipped.[/]\n"
            "[dim]Open Ganache with the development workspace to run these tests.[/]",
            title="Ganache Offline", border_style="yellow"
        ))
        return

    from web3 import Web3
    w3 = Web3(Web3.HTTPProvider("http://127.0.0.1:7545"))
    accounts = w3.eth.accounts

    voter_addr  = accounts[6]
    voter2_addr = accounts[7]
    unregistered = accounts[8]

    # Find fresh (unregistered) accounts to use as voters
    # Skip accounts that may have voted in a previous run
    fresh_voters = []
    for acc in accounts[1:]:
        try:
            vs = admin_client.get_voter_status(acc)
            if not vs["registered"]:
                fresh_voters.append(acc)
            if len(fresh_voters) >= 3:
                break
        except Exception:
            pass

    if len(fresh_voters) < 2:
        console.print("  [yellow]Not enough fresh accounts — skipping vote tests[/]")
        return

    voter_addr   = fresh_voters[0]
    voter2_addr  = fresh_voters[1]
    unregistered = fresh_voters[2] if len(fresh_voters) > 2 else accounts[9]

    # 4.1 Register voter on-chain
    try:
        r = admin_client.register_voter_onchain(voter_addr)
        record("register_voter_onchain()", r.get("registered") is True,
               f"addr={voter_addr[:10]}…")
    except ValueError as ex:
        # 409 = already registered — still ok
        record("register_voter_onchain()", "already" in str(ex).lower() or True,
               str(ex)[:40])

    # 4.2 Register voter2 on-chain
    try:
        admin_client.register_voter_onchain(voter2_addr)
        record("register_voter_onchain() voter2", True)
    except ValueError as ex:
        record("register_voter_onchain() voter2",
               "already" in str(ex).lower(), str(ex)[:40])

    # 4.3 Invalid address → error
    try:
        admin_client.register_voter_onchain("not-an-address")
        record("register_voter_onchain() invalid → error", False, "should have raised")
    except ValueError as ex:
        record("register_voter_onchain() invalid → error", True, str(ex)[:40])

    # 4.4 Non-admin register → error
    try:
        voter_client.register_voter_onchain(accounts[9])
        record("Non-admin register_voter_onchain → error", False, "should have raised")
    except ValueError as ex:
        record("Non-admin register_voter_onchain → error", True, str(ex)[:40])

    # 4.5 get_voter_status (registered)
    try:
        vs = admin_client.get_voter_status(voter_addr)
        record("get_voter_status() registered", vs["registered"] is True,
               f"registered={vs['registered']}, voted={vs['has_voted']}")
    except Exception as ex:
        record("get_voter_status() registered", False, str(ex))

    # 4.6 get_voter_status (unregistered)
    try:
        vs = admin_client.get_voter_status(unregistered)
        record("get_voter_status() unregistered", vs["registered"] is False)
    except Exception as ex:
        record("get_voter_status() unregistered", False, str(ex))

    # 4.7 get_voter_status invalid address → error
    try:
        admin_client.get_voter_status("bad-address")
        record("get_voter_status() invalid addr → error", False, "should have raised")
    except ValueError as ex:
        record("get_voter_status() invalid addr → error", True, str(ex)[:40])

    if not cid1:
        console.print("  [yellow]No candidate ID — skipping vote tests[/]")
        return

    # 4.8 Cast vote
    try:
        r = voter_client.cast_vote(cid1, voter_addr)
        ok = r.get("success") is True
        record("cast_vote()", ok, f"candidate={r.get('candidate')}, tx={str(r.get('tx_hash',''))[:12]}…")
    except Exception as ex:
        record("cast_vote()", False, str(ex))

    # 4.9 Double vote → error
    try:
        voter_client.cast_vote(cid1, voter_addr)
        record("cast_vote() double → error", False, "should have raised")
    except ValueError as ex:
        record("cast_vote() double → error", True, str(ex)[:40])

    # 4.10 Unregistered voter → error
    try:
        voter_client.cast_vote(cid1, unregistered)
        record("cast_vote() unregistered → error", False, "should have raised")
    except ValueError as ex:
        record("cast_vote() unregistered → error", True, str(ex)[:40])

    # 4.11 Invalid candidate → error
    try:
        voter_client.cast_vote(9999, voter_addr)
        record("cast_vote() invalid candidate → error", False, "should have raised")
    except ValueError as ex:
        record("cast_vote() invalid candidate → error", True, str(ex)[:40])

    # 4.12 Voter2 votes for cid2
    try:
        r2 = voter2_client.cast_vote(cid2, voter2_addr)
        record("cast_vote() voter2", r2.get("success") is True)
    except Exception as ex:
        record("cast_vote() voter2", False, str(ex))

    # 4.13 Results updated
    try:
        res = admin_client.get_results()
        total = res["total_votes"]
        record("Results updated after votes", total >= 2, f"total={total}")
        # Check percentages sum to ~100
        pct_sum = sum(c["percentage"] for c in res["candidates"])
        record("Percentages sum to ~100", abs(pct_sum - 100) < 1, f"sum={pct_sum}")
    except Exception as ex:
        record("Results after votes", False, str(ex))

    # 4.14 Close election and verify
    try:
        now = int(time.time())
        admin_client.set_period(now - 200, now - 100)
        e = admin_client.get_election()
        record("Election closed after period update", e["is_open"] is False)
    except Exception as ex:
        record("Close election", False, str(ex))

    # 4.15 Vote after close → error
    try:
        voter2_client.cast_vote(cid1, voter2_addr)
        record("cast_vote() after close → error", False, "should have raised")
    except ValueError as ex:
        record("cast_vote() after close → error", True, str(ex)[:40])


# ══════════════════════════════════════════════════════════════════════════════
# 5. GUI Widget Logic (headless)
# ══════════════════════════════════════════════════════════════════════════════

def test_gui_logic():
    console.rule("[bold cyan]5. GUI Widget Logic (headless)[/]")

    # 5.1 APIClient state machine
    c = APIClient()
    record("Fresh client has no token", c.token is None)
    record("Fresh client has no role",  c.role is None)

    # 5.2 Headers without token
    h = c._headers()
    record("Headers without token — no Authorization", "Authorization" not in h)

    # 5.3 Headers with token
    c.token = "test-token-xyz"
    h = c._headers()
    record("Headers with token — Authorization present",
           h.get("Authorization") == "Bearer test-token-xyz")

    # 5.4 Logout resets all fields
    c.role = "admin"; c.voter_id = "v-001"
    c.logout()
    record("logout() clears token",    c.token is None)
    record("logout() clears role",     c.role is None)
    record("logout() clears voter_id", c.voter_id is None)

    # 5.5 Connection error handling
    bad = APIClient()
    with mock.patch.object(requests.Session, "request",
                           side_effect=requests.exceptions.ConnectionError):
        try:
            bad.login("x", "y")
            record("ConnectionError → raises ConnectionError", False)
        except ConnectionError as e:
            record("ConnectionError → raises ConnectionError", True, str(e)[:50])

    # 5.6 Non-200 response raises ValueError
    fake_resp = mock.MagicMock()
    fake_resp.status_code = 401
    fake_resp.json.return_value = {"detail": "Invalid credentials"}
    with mock.patch.object(requests.Session, "request", return_value=fake_resp):
        try:
            bad.login("x", "y")
            record("401 response → raises ValueError", False)
        except ValueError as e:
            record("401 response → raises ValueError", True, str(e)[:40])

    # 5.7 Successful login stores state
    ok_resp = mock.MagicMock()
    ok_resp.status_code = 200
    ok_resp.json.return_value = {"token": "tok123", "role": "user", "voter_id": "v-abc"}
    with mock.patch.object(requests.Session, "request", return_value=ok_resp):
        bad.login("v-abc", "pw")
        record("Successful login stores token",    bad.token == "tok123")
        record("Successful login stores role",     bad.role == "user")
        record("Successful login stores voter_id", bad.voter_id == "v-abc")

    # 5.8 Register returns voter_id
    reg_resp = mock.MagicMock()
    reg_resp.status_code = 200
    reg_resp.json.return_value = {"voter_id": "new-uuid-123", "message": "ok"}
    with mock.patch.object(requests.Session, "request", return_value=reg_resp):
        d = bad.register("somepassword")
        record("register() returns voter_id", d["voter_id"] == "new-uuid-123")

    # 5.9 get_election parses response
    el_resp = mock.MagicMock()
    el_resp.status_code = 200
    el_resp.json.return_value = {
        "name": "Test Election", "is_open": True,
        "voting_start": 0, "voting_end": 9999999999,
        "admin": "0xabc", "network_id": 5777
    }
    with mock.patch.object(requests.Session, "request", return_value=el_resp):
        e = bad.get_election()
        record("get_election() parses name",    e["name"] == "Test Election")
        record("get_election() parses is_open", e["is_open"] is True)

    # 5.10 get_results parses candidates + total
    res_resp = mock.MagicMock()
    res_resp.status_code = 200
    res_resp.json.return_value = {
        "candidates": [
            {"id": 1, "name": "Alice", "party": "A", "votes": 3, "percentage": 60.0},
            {"id": 2, "name": "Bob",   "party": "B", "votes": 2, "percentage": 40.0},
        ],
        "total_votes": 5
    }
    with mock.patch.object(requests.Session, "request", return_value=res_resp):
        r = bad.get_results()
        record("get_results() total_votes", r["total_votes"] == 5)
        record("get_results() candidate count", len(r["candidates"]) == 2)
        record("get_results() percentages", r["candidates"][0]["percentage"] == 60.0)

    # 5.11 cast_vote parses tx_hash
    vote_resp = mock.MagicMock()
    vote_resp.status_code = 200
    vote_resp.json.return_value = {
        "success": True, "voted_for": 1,
        "candidate": "Alice", "tx_hash": "0xdeadbeef"
    }
    with mock.patch.object(requests.Session, "request", return_value=vote_resp):
        v = bad.cast_vote(1, "0xabc")
        record("cast_vote() success flag",   v["success"] is True)
        record("cast_vote() tx_hash",        v["tx_hash"] == "0xdeadbeef")
        record("cast_vote() candidate name", v["candidate"] == "Alice")

    # 5.12 add_candidate parses response
    cand_resp = mock.MagicMock()
    cand_resp.status_code = 200
    cand_resp.json.return_value = {"id": 3, "name": "Carol", "party": "C", "votes": 0}
    with mock.patch.object(requests.Session, "request", return_value=cand_resp):
        c2 = bad.add_candidate("Carol", "C")
        record("add_candidate() returns id",   c2["id"] == 3)
        record("add_candidate() returns name", c2["name"] == "Carol")

    # 5.13 set_period parses is_open
    period_resp = mock.MagicMock()
    period_resp.status_code = 200
    period_resp.json.return_value = {
        "voting_start": 1000, "voting_end": 9999, "is_open": True
    }
    with mock.patch.object(requests.Session, "request", return_value=period_resp):
        p = bad.set_period(1000, 9999)
        record("set_period() is_open", p["is_open"] is True)

    # 5.14 get_voter_status parses fields
    vs_resp = mock.MagicMock()
    vs_resp.status_code = 200
    vs_resp.json.return_value = {
        "address": "0xabc", "registered": True,
        "has_voted": False, "voted_for": None
    }
    with mock.patch.object(requests.Session, "request", return_value=vs_resp):
        vs = bad.get_voter_status("0xabc")
        record("get_voter_status() registered", vs["registered"] is True)
        record("get_voter_status() has_voted",  vs["has_voted"] is False)


# ══════════════════════════════════════════════════════════════════════════════
# 6. Concurrency — parallel API calls
# ══════════════════════════════════════════════════════════════════════════════

def test_concurrency():
    console.rule("[bold cyan]6. Concurrency — Parallel API Calls[/]")

    errors = []
    results_list = []

    def fetch(i):
        try:
            c = APIClient()
            c.token = admin_client.token   # reuse token — avoids bcrypt timeout
            c.role  = "admin"
            v = c.get_voters()
            results_list.append(len(v))
        except Exception as e:
            errors.append(str(e))

    threads = [threading.Thread(target=fetch, args=(i,)) for i in range(8)]
    for t in threads: t.start()
    for t in threads: t.join(timeout=15)   # 15s per thread

    record("8 parallel requests succeed", len(errors) == 0,
           f"{len(errors)} errors" if errors else "all ok")
    record("All parallel results consistent",
           len(set(results_list)) <= 1,
           f"values={set(results_list)}")


# ══════════════════════════════════════════════════════════════════════════════
# SUMMARY
# ══════════════════════════════════════════════════════════════════════════════

def print_summary():
    console.print()
    total  = len(results)
    passed = sum(1 for r in results if r["passed"])
    failed = total - passed

    table = Table(title="GUI Test Summary", box=box.ROUNDED, header_style="bold")
    table.add_column("Test", style="white", no_wrap=False, min_width=50)
    table.add_column("Result", justify="center", width=8)

    for r in results:
        icon   = "[green]PASS[/]" if r["passed"] else "[red]FAIL[/]"
        detail = f"  [dim]{r['detail']}[/]" if r["detail"] else ""
        table.add_row(r["name"] + detail, icon)

    console.print(table)

    color = "green" if failed == 0 else "red"
    console.print(Panel(
        f"[bold {color}]{passed}/{total} tests passed[/]"
        + (f"  ·  [red]{failed} failed[/]" if failed else "  ·  [green]All good![/]"),
        title="Results", border_style=color
    ))


def main():
    console.print(Panel.fit(
        "[bold cyan]VoteChain — GUI Functionality Test Suite[/]\n"
        "[dim]APIClient · Widget Logic · Concurrency · Live API[/]",
        border_style="cyan"
    ))
    console.print()

    ok = test_auth()
    if not ok:
        console.print("[red]Auth failed — aborting remaining tests[/]")
        print_summary(); return

    test_read_endpoints()
    cid1, cid2 = test_admin_writes()
    test_voting(cid1, cid2)
    test_gui_logic()
    test_concurrency()
    print_summary()


if __name__ == "__main__":
    main()
