"""
VoteChain — Python GUI Application
Built with CustomTkinter. Talks to the FastAPI backend at http://127.0.0.1:8000

Run:  python gui_app.py
"""

import threading
import time
import requests
import customtkinter as ctk
from tkinter import messagebox
from datetime import datetime

# ── Theme ─────────────────────────────────────────────────────────────────────
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

API = "http://127.0.0.1:8000/api"

# ── Palette ───────────────────────────────────────────────────────────────────
C = {
    "bg":        "#0d1117",
    "surface":   "#161b22",
    "surface2":  "#21262d",
    "border":    "#30363d",
    "accent":    "#6366f1",
    "accent2":   "#8b5cf6",
    "success":   "#10b981",
    "error":     "#ef4444",
    "warning":   "#f59e0b",
    "text":      "#f0f6fc",
    "muted":     "#8b949e",
    "card":      "#1c2128",
}


# ══════════════════════════════════════════════════════════════════════════════
# API CLIENT
# ══════════════════════════════════════════════════════════════════════════════

class APIClient:
    def __init__(self):
        self.token: str | None = None
        self.role:  str | None = None
        self.voter_id: str | None = None

    def _headers(self):
        h = {"Content-Type": "application/json"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    def _req(self, method, path, **kwargs):
        try:
            session = requests.Session()   # new session per call — thread-safe
            r = session.request(
                method, f"{API}{path}",
                headers=self._headers(),
                timeout=6, **kwargs
            )
            return r
        except requests.exceptions.ConnectionError:
            raise ConnectionError("Cannot reach API server.\nMake sure it's running:\n  uvicorn main:app --host 127.0.0.1")

    def _json(self, r):
        """Parse JSON, raising ValueError with a clean message on failure."""
        try:
            return r.json()
        except Exception:
            raise ValueError(f"Server returned non-JSON (status {r.status_code}). "
                             "Is Ganache running?")

    def login(self, voter_id, password):
        r = self._req("POST", "/login", json={"voter_id": voter_id, "password": password})
        if r.status_code == 200:
            d = r.json()
            self.token    = d["token"]
            self.role     = d["role"]
            self.voter_id = d["voter_id"]
            return d
        raise ValueError(r.json().get("detail", "Login failed"))

    def register(self, password):
        r = self._req("POST", "/register", json={"password": password})
        if r.status_code == 200:
            return r.json()
        raise ValueError(r.json().get("detail", "Registration failed"))

    def _json(self, r):
        try:
            return r.json()
        except Exception:
            raise ValueError(f"Server returned non-JSON (HTTP {r.status_code}). "
                             "Is Ganache running?")

    def _ok(self, r, fallback):
        if r.status_code == 200:
            return self._json(r)
        raise ValueError(self._json(r).get("detail", fallback))

    def get_election(self):
        return self._ok(self._req("GET", "/election"), "Failed to load election")

    def get_candidates(self):
        return self._ok(self._req("GET", "/candidates"), "Failed to load candidates")

    def get_results(self):
        return self._ok(self._req("GET", "/results"), "Failed to load results")

    def get_voter_status(self, address):
        return self._ok(self._req("GET", f"/voter/{address}/status"), "Failed to get voter status")

    def cast_vote(self, candidate_id, voter_address):
        return self._ok(
            self._req("POST", "/vote", json={"candidate_id": candidate_id, "voter_address": voter_address}),
            "Vote failed"
        )

    def get_voters(self):
        return self._ok(self._req("GET", "/voters"), "Failed to load voters")

    def add_candidate(self, name, party):
        return self._ok(
            self._req("POST", "/admin/candidates", json={"name": name, "party": party}),
            "Failed to add candidate"
        )

    def set_period(self, start, end):
        return self._ok(
            self._req("POST", "/admin/period", json={"start": start, "end": end}),
            "Failed to set period"
        )

    def register_voter_onchain(self, address):
        return self._ok(
            self._req("POST", "/admin/register-voter", json={"address": address}),
            "Failed to register voter"
        )

    def blockchain_status(self):
        try:
            r = self._req("GET", "/../api/blockchain/status")
            return self._json(r) if r.status_code == 200 else {}
        except Exception:
            return {}

    def logout(self):
        self.token = self.role = self.voter_id = None


client = APIClient()


# ══════════════════════════════════════════════════════════════════════════════
# REUSABLE WIDGETS
# ══════════════════════════════════════════════════════════════════════════════

def make_label(parent, text, size=13, weight="normal", color=None, **kw):
    return ctk.CTkLabel(
        parent, text=text,
        font=ctk.CTkFont(size=size, weight=weight),
        text_color=color or C["text"], **kw
    )

def make_entry(parent, placeholder="", show=None, width=320):
    e = ctk.CTkEntry(
        parent, placeholder_text=placeholder,
        width=width, height=40,
        fg_color=C["surface2"], border_color=C["border"],
        text_color=C["text"], placeholder_text_color=C["muted"],
        font=ctk.CTkFont(size=13),
        show=show or "",
    )
    return e

def make_button(parent, text, command, width=320, color=None, hover=None, height=42):
    return ctk.CTkButton(
        parent, text=text, command=command,
        width=width, height=height,
        fg_color=color or C["accent"],
        hover_color=hover or C["accent2"],
        font=ctk.CTkFont(size=13, weight="bold"),
        corner_radius=8,
    )

def make_card(parent, **kw):
    return ctk.CTkFrame(
        parent,
        fg_color=C["card"],
        border_color=C["border"],
        border_width=1,
        corner_radius=12,
        **kw
    )

def status_badge(parent, text, color):
    f = ctk.CTkFrame(parent, fg_color=C["surface2"], corner_radius=20,
                     border_color=color, border_width=1)
    ctk.CTkLabel(f, text=f"● {text}",
                 font=ctk.CTkFont(size=11, weight="bold"),
                 text_color=color).pack(padx=10, pady=3)
    return f

def toast_popup(root, message, color=None):
    """Non-blocking floating toast."""
    color = color or C["accent"]
    win = ctk.CTkToplevel(root)
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.configure(fg_color=C["surface"])

    ctk.CTkLabel(win, text=message,
                 font=ctk.CTkFont(size=12),
                 text_color=color,
                 wraplength=300).pack(padx=16, pady=12)

    # Position bottom-right
    root.update_idletasks()
    x = root.winfo_x() + root.winfo_width() - 340
    y = root.winfo_y() + root.winfo_height() - 80
    win.geometry(f"+{x}+{y}")
    win.after(3500, win.destroy)


# ══════════════════════════════════════════════════════════════════════════════
# LOGIN / REGISTER SCREEN
# ══════════════════════════════════════════════════════════════════════════════

class LoginScreen(ctk.CTkFrame):
    def __init__(self, master, on_login):
        super().__init__(master, fg_color=C["bg"])
        self.on_login = on_login
        self._build()

    def _build(self):
        # Left branding panel
        left = ctk.CTkFrame(self, fg_color=C["surface"], corner_radius=0, width=340)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)

        brand = ctk.CTkFrame(left, fg_color="transparent")
        brand.place(relx=0.5, rely=0.5, anchor="center")

        # Logo
        logo_frame = ctk.CTkFrame(brand, fg_color=C["accent"], corner_radius=14,
                                  width=52, height=52)
        logo_frame.pack(pady=(0, 12))
        logo_frame.pack_propagate(False)
        ctk.CTkLabel(logo_frame, text="🗳", font=ctk.CTkFont(size=24)).place(relx=0.5, rely=0.5, anchor="center")

        make_label(brand, "VoteChain", size=22, weight="bold").pack()
        make_label(brand, "Decentralized Voting", size=12, color=C["muted"]).pack(pady=(2, 24))

        features = [
            "🔐  End-to-end encrypted ballots",
            "⛓  Immutable Ethereum ledger",
            "📊  Real-time result tracking",
            "🛡  Zero-trust voter verification",
        ]
        for f in features:
            make_label(brand, f, size=12, color=C["muted"]).pack(anchor="w", pady=2)

        # Right auth panel
        right = ctk.CTkFrame(self, fg_color=C["bg"], corner_radius=0)
        right.pack(side="right", fill="both", expand=True)

        self.auth_frame = ctk.CTkFrame(right, fg_color="transparent")
        self.auth_frame.place(relx=0.5, rely=0.5, anchor="center")

        self._show_login()

    def _clear_auth(self):
        for w in self.auth_frame.winfo_children():
            w.destroy()

    def _show_login(self):
        self._clear_auth()
        f = self.auth_frame

        make_label(f, "Welcome back", size=22, weight="bold").pack(pady=(0, 4))
        make_label(f, "Sign in to access the voting portal", size=12, color=C["muted"]).pack(pady=(0, 24))

        # Tab bar
        tab = ctk.CTkFrame(f, fg_color=C["surface2"], corner_radius=10)
        tab.pack(fill="x", pady=(0, 20))
        ctk.CTkButton(tab, text="Sign In", width=150, height=34,
                      fg_color=C["accent"], hover_color=C["accent2"],
                      font=ctk.CTkFont(size=12, weight="bold"),
                      corner_radius=8).pack(side="left", padx=4, pady=4)
        ctk.CTkButton(tab, text="Register", width=150, height=34,
                      fg_color="transparent", hover_color=C["surface"],
                      text_color=C["muted"],
                      font=ctk.CTkFont(size=12),
                      corner_radius=8,
                      command=self._show_register).pack(side="left", padx=4, pady=4)

        make_label(f, "Voter ID", size=12, color=C["muted"]).pack(anchor="w")
        self.voter_id_entry = make_entry(f, "e.g. admin-001 or your UUID")
        self.voter_id_entry.pack(pady=(2, 12))

        make_label(f, "Password", size=12, color=C["muted"]).pack(anchor="w")
        self.pw_entry = make_entry(f, "Enter your password", show="•")
        self.pw_entry.pack(pady=(2, 4))

        self.err_label = make_label(f, "", size=11, color=C["error"])
        self.err_label.pack(pady=(0, 8))

        self.login_btn = make_button(f, "Sign In", self._do_login)
        self.login_btn.pack(pady=(4, 0))

        make_label(f, "Default admin: admin-001 / admin123",
                   size=10, color=C["muted"]).pack(pady=(12, 0))

        self.voter_id_entry.bind("<Return>", lambda e: self.pw_entry.focus())
        self.pw_entry.bind("<Return>", lambda e: self._do_login())

    def _show_register(self):
        self._clear_auth()
        f = self.auth_frame

        make_label(f, "Create account", size=22, weight="bold").pack(pady=(0, 4))
        make_label(f, "Register to participate in the election", size=12, color=C["muted"]).pack(pady=(0, 24))

        tab = ctk.CTkFrame(f, fg_color=C["surface2"], corner_radius=10)
        tab.pack(fill="x", pady=(0, 20))
        ctk.CTkButton(tab, text="Sign In", width=150, height=34,
                      fg_color="transparent", hover_color=C["surface"],
                      text_color=C["muted"],
                      font=ctk.CTkFont(size=12),
                      corner_radius=8,
                      command=self._show_login).pack(side="left", padx=4, pady=4)
        ctk.CTkButton(tab, text="Register", width=150, height=34,
                      fg_color=C["accent"], hover_color=C["accent2"],
                      font=ctk.CTkFont(size=12, weight="bold"),
                      corner_radius=8).pack(side="left", padx=4, pady=4)

        make_label(f, "Password", size=12, color=C["muted"]).pack(anchor="w")
        self.reg_pw = make_entry(f, "Choose a password (min 6 chars)", show="•")
        self.reg_pw.pack(pady=(2, 12))

        make_label(f, "Confirm Password", size=12, color=C["muted"]).pack(anchor="w")
        self.reg_pw2 = make_entry(f, "Repeat your password", show="•")
        self.reg_pw2.pack(pady=(2, 4))

        self.reg_err = make_label(f, "", size=11, color=C["error"])
        self.reg_err.pack(pady=(0, 8))

        make_button(f, "Create Account", self._do_register).pack(pady=(4, 0))
        self.reg_pw2.bind("<Return>", lambda e: self._do_register())

    def _do_login(self):
        vid = self.voter_id_entry.get().strip()
        pw  = self.pw_entry.get()
        if not vid or not pw:
            self.err_label.configure(text="Please fill in all fields")
            return
        self.login_btn.configure(state="disabled", text="Signing in…")
        self.err_label.configure(text="")

        def task():
            try:
                data = client.login(vid, pw)
                self.after(0, lambda: self.on_login(data))
            except (ValueError, ConnectionError) as e:
                self.after(0, lambda: (
                    self.err_label.configure(text=str(e)),
                    self.login_btn.configure(state="normal", text="Sign In")
                ))
        threading.Thread(target=task, daemon=True).start()

    def _do_register(self):
        pw  = self.reg_pw.get()
        pw2 = self.reg_pw2.get()
        if len(pw) < 6:
            self.reg_err.configure(text="Password must be at least 6 characters")
            return
        if pw != pw2:
            self.reg_err.configure(text="Passwords do not match")
            return
        self.reg_err.configure(text="")

        def task():
            try:
                data = client.register(pw)
                self.after(0, lambda: self._show_success(data["voter_id"]))
            except (ValueError, ConnectionError) as e:
                self.after(0, lambda: self.reg_err.configure(text=str(e)))
        threading.Thread(target=task, daemon=True).start()

    def _show_success(self, voter_id):
        self._clear_auth()
        f = self.auth_frame

        ctk.CTkLabel(f, text="✅", font=ctk.CTkFont(size=48)).pack(pady=(0, 12))
        make_label(f, "Registration Successful!", size=20, weight="bold",
                   color=C["success"]).pack()
        make_label(f, "Save your Voter ID — you'll need it to sign in.",
                   size=12, color=C["muted"]).pack(pady=(4, 20))

        id_frame = make_card(f)
        id_frame.pack(fill="x", pady=(0, 16))
        make_label(id_frame, "Your Voter ID", size=10, color=C["muted"]).pack(pady=(10, 2))
        id_label = make_label(id_frame, voter_id, size=12, color=C["accent"])
        id_label.pack(padx=16, pady=(0, 10))

        def copy():
            f.clipboard_clear()
            f.clipboard_append(voter_id)
            toast_popup(self.winfo_toplevel(), "Voter ID copied!", C["success"])

        make_button(f, "📋  Copy Voter ID", copy, color=C["surface2"],
                    hover=C["border"]).pack(pady=(0, 8))
        make_button(f, "Continue to Sign In", self._show_login).pack()


# ══════════════════════════════════════════════════════════════════════════════
# VOTER SCREEN
# ══════════════════════════════════════════════════════════════════════════════

class VoterScreen(ctk.CTkFrame):
    def __init__(self, master, on_logout):
        super().__init__(master, fg_color=C["bg"])
        self.on_logout = on_logout
        self.selected_id   = None
        self.selected_name = None
        self.eth_address   = None
        self._build()
        self._load_all()

    def _build(self):
        # ── Navbar ────────────────────────────────────────────────────────────
        nav = ctk.CTkFrame(self, fg_color=C["surface"], corner_radius=0, height=56)
        nav.pack(fill="x")
        nav.pack_propagate(False)

        nav_inner = ctk.CTkFrame(nav, fg_color="transparent")
        nav_inner.place(relx=0, rely=0.5, anchor="w", x=20)

        logo = ctk.CTkFrame(nav_inner, fg_color=C["accent"], corner_radius=8,
                            width=30, height=30)
        logo.pack(side="left")
        logo.pack_propagate(False)
        ctk.CTkLabel(logo, text="🗳", font=ctk.CTkFont(size=14)).place(relx=0.5, rely=0.5, anchor="center")
        make_label(nav_inner, "  VoteChain", size=14, weight="bold").pack(side="left")

        nav_right = ctk.CTkFrame(nav, fg_color="transparent")
        nav_right.place(relx=1, rely=0.5, anchor="e", x=-20)

        self.chain_badge = ctk.CTkLabel(nav_right, text="⬤ Checking…",
                                        font=ctk.CTkFont(size=11),
                                        text_color=C["muted"])
        self.chain_badge.pack(side="left", padx=(0, 16))

        self.voter_chip = ctk.CTkLabel(nav_right,
                                       text=f"👤 {client.voter_id[:8]}…",
                                       font=ctk.CTkFont(size=11),
                                       text_color=C["muted"])
        self.voter_chip.pack(side="left", padx=(0, 12))

        make_button(nav_right, "Logout", self.on_logout,
                    width=80, height=30, color=C["surface2"], hover=C["border"]).pack(side="left")

        # ── Body ──────────────────────────────────────────────────────────────
        body = ctk.CTkFrame(self, fg_color=C["bg"])
        body.pack(fill="both", expand=True, padx=24, pady=20)

        # Election hero
        self.hero = make_card(body)
        self.hero.pack(fill="x", pady=(0, 20))

        hero_inner = ctk.CTkFrame(self.hero, fg_color="transparent")
        hero_inner.pack(fill="x", padx=20, pady=16)

        left_hero = ctk.CTkFrame(hero_inner, fg_color="transparent")
        left_hero.pack(side="left", fill="both", expand=True)

        self.status_badge_frame = ctk.CTkFrame(left_hero, fg_color="transparent")
        self.status_badge_frame.pack(anchor="w", pady=(0, 6))

        self.election_name_lbl = make_label(left_hero, "Loading election…",
                                            size=20, weight="bold")
        self.election_name_lbl.pack(anchor="w")

        self.voter_status_lbl = make_label(left_hero, "", size=12, color=C["muted"])
        self.voter_status_lbl.pack(anchor="w", pady=(4, 0))

        # Stats
        stats_frame = ctk.CTkFrame(hero_inner, fg_color="transparent")
        stats_frame.pack(side="right")

        self.stat_candidates = self._stat_box(stats_frame, "—", "Candidates")
        self.stat_votes      = self._stat_box(stats_frame, "—", "Total Votes")
        self.stat_leading    = self._stat_box(stats_frame, "—", "Leading")

        # Two-column layout
        cols = ctk.CTkFrame(body, fg_color="transparent")
        cols.pack(fill="both", expand=True)

        # Left: candidates
        left_col = ctk.CTkFrame(cols, fg_color="transparent")
        left_col.pack(side="left", fill="both", expand=True, padx=(0, 12))

        hdr = ctk.CTkFrame(left_col, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 10))
        make_label(hdr, "Candidates", size=14, weight="bold").pack(side="left")
        self.vote_hint = make_label(hdr, "Select one to vote", size=11, color=C["muted"])
        self.vote_hint.pack(side="right")

        self.candidates_scroll = ctk.CTkScrollableFrame(
            left_col, fg_color="transparent", scrollbar_button_color=C["border"])
        self.candidates_scroll.pack(fill="both", expand=True)

        # Vote confirmation panel (hidden initially)
        self.vote_panel = make_card(left_col)
        self.vote_panel.pack(fill="x", pady=(12, 0))
        self.vote_panel.pack_forget()

        vp_inner = ctk.CTkFrame(self.vote_panel, fg_color="transparent")
        vp_inner.pack(fill="x", padx=16, pady=12)

        ctk.CTkLabel(vp_inner, text="✓", font=ctk.CTkFont(size=18),
                     text_color=C["accent"]).pack(side="left", padx=(0, 10))
        vp_text = ctk.CTkFrame(vp_inner, fg_color="transparent")
        vp_text.pack(side="left", fill="both", expand=True)
        make_label(vp_text, "Selected candidate", size=10, color=C["muted"]).pack(anchor="w")
        self.selected_lbl = make_label(vp_text, "—", size=13, weight="bold",
                                       color=C["accent"])
        self.selected_lbl.pack(anchor="w")

        self.confirm_btn = make_button(vp_inner, "✓  Confirm Vote",
                                       self._do_vote, width=160, height=38)
        self.confirm_btn.pack(side="right")

        make_label(self.vote_panel,
                   "⚠  This action is permanent and cannot be undone on the blockchain.",
                   size=10, color=C["muted"]).pack(padx=16, pady=(0, 10))

        # Eth address input
        eth_frame = make_card(left_col)
        eth_frame.pack(fill="x", pady=(10, 0))
        eth_inner = ctk.CTkFrame(eth_frame, fg_color="transparent")
        eth_inner.pack(fill="x", padx=14, pady=10)
        make_label(eth_inner, "Your Ethereum Address", size=11, color=C["muted"]).pack(anchor="w")
        addr_row = ctk.CTkFrame(eth_inner, fg_color="transparent")
        addr_row.pack(fill="x", pady=(4, 0))
        self.eth_entry = ctk.CTkEntry(addr_row, placeholder_text="0x…",
                                      fg_color=C["surface2"], border_color=C["border"],
                                      text_color=C["text"], height=36,
                                      font=ctk.CTkFont(size=11, family="Courier"))
        self.eth_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        make_button(addr_row, "Set", self._set_eth_address,
                    width=60, height=36).pack(side="right")

        # Right: results
        right_col = ctk.CTkFrame(cols, fg_color="transparent", width=340)
        right_col.pack(side="right", fill="y")
        right_col.pack_propagate(False)

        res_hdr = ctk.CTkFrame(right_col, fg_color="transparent")
        res_hdr.pack(fill="x", pady=(0, 10))
        make_label(res_hdr, "Live Results", size=14, weight="bold").pack(side="left")
        make_button(res_hdr, "↻", self._load_results,
                    width=34, height=30, color=C["surface2"], hover=C["border"]).pack(side="right")

        self.results_scroll = ctk.CTkScrollableFrame(
            right_col, fg_color="transparent", scrollbar_button_color=C["border"])
        self.results_scroll.pack(fill="both", expand=True)

        make_label(right_col, "Results read from Ethereum blockchain",
                   size=10, color=C["muted"]).pack(pady=(8, 0))

    def _stat_box(self, parent, value, label):
        f = make_card(parent)
        f.pack(side="left", padx=4)
        ctk.CTkLabel(f, text=value, font=ctk.CTkFont(size=22, weight="bold"),
                     text_color=C["accent"]).pack(padx=20, pady=(10, 2))
        make_label(f, label, size=10, color=C["muted"]).pack(padx=20, pady=(0, 10))
        return f

    def _update_stat(self, frame, value):
        for w in frame.winfo_children():
            if isinstance(w, ctk.CTkLabel) and w.cget("font").cget("size") == 22:
                w.configure(text=str(value))
                return

    def _load_all(self):
        threading.Thread(target=self._bg_load, daemon=True).start()

    def _bg_load(self):
        try:
            election   = client.get_election()
            candidates = client.get_candidates()
            results    = client.get_results()
            self.after(0, lambda: self._render_election(election))
            self.after(0, lambda: self._render_candidates(candidates, election))
            self.after(0, lambda: self._render_results(results))
            # Chain status
            status = client.blockchain_status()
            self.after(0, lambda: self._update_chain_badge(status))
        except Exception as e:
            self.after(0, lambda: toast_popup(self.winfo_toplevel(), str(e), C["error"]))

    def _update_chain_badge(self, status):
        if status.get("connected"):
            self.chain_badge.configure(
                text=f"⬤ Ganache  block #{status.get('block', '?')}",
                text_color=C["success"])
        else:
            self.chain_badge.configure(text="⬤ No chain", text_color=C["error"])

    def _render_election(self, e):
        self.election_name_lbl.configure(text=e["name"])
        for w in self.status_badge_frame.winfo_children():
            w.destroy()
        if e["is_open"]:
            status_badge(self.status_badge_frame, "Voting Open", C["success"]).pack()
        else:
            status_badge(self.status_badge_frame, "Voting Closed", C["error"]).pack()

    def _render_candidates(self, candidates, election):
        for w in self.candidates_scroll.winfo_children():
            w.destroy()

        self._update_stat(self.stat_candidates, len(candidates))
        total = sum(c["votes"] for c in candidates)
        self._update_stat(self.stat_votes, total)
        if candidates:
            leader = max(candidates, key=lambda c: c["votes"])
            self._update_stat(self.stat_leading, leader["name"].split()[0])

        if not candidates:
            make_label(self.candidates_scroll, "No candidates registered yet",
                       size=12, color=C["muted"]).pack(pady=30)
            return

        self._candidate_cards = {}
        for c in candidates:
            self._add_candidate_card(c, election)

    def _add_candidate_card(self, c, election):
        card = ctk.CTkFrame(self.candidates_scroll,
                            fg_color=C["card"],
                            border_color=C["border"],
                            border_width=2,
                            corner_radius=12)
        card.pack(fill="x", pady=5)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=12)

        # Avatar
        initials = "".join(w[0] for w in c["name"].split())[:2].upper()
        av = ctk.CTkFrame(inner, fg_color=C["accent"], corner_radius=22,
                          width=44, height=44)
        av.pack(side="left", padx=(0, 12))
        av.pack_propagate(False)
        ctk.CTkLabel(av, text=initials, font=ctk.CTkFont(size=14, weight="bold"),
                     text_color="white").place(relx=0.5, rely=0.5, anchor="center")

        info = ctk.CTkFrame(inner, fg_color="transparent")
        info.pack(side="left", fill="both", expand=True)
        make_label(info, c["name"], size=13, weight="bold").pack(anchor="w")
        make_label(info, c["party"], size=11, color=C["muted"]).pack(anchor="w")

        # Check circle
        check = ctk.CTkFrame(inner, fg_color=C["surface2"],
                             border_color=C["border"], border_width=2,
                             corner_radius=12, width=24, height=24)
        check.pack(side="right")
        check.pack_propagate(False)

        self._candidate_cards[c["id"]] = (card, check)

        # Click to select
        can_vote = election.get("is_open", False)
        if can_vote:
            for widget in [card, inner, info, av]:
                widget.bind("<Button-1>", lambda e, cid=c["id"], cname=c["name"]: self._select(cid, cname))
            card.configure(cursor="hand2")

    def _select(self, cid, cname):
        # Deselect all
        for card_id, (card, check) in self._candidate_cards.items():
            card.configure(border_color=C["border"])
            check.configure(fg_color=C["surface2"], border_color=C["border"])
            for w in check.winfo_children():
                w.destroy()

        # Select this one
        card, check = self._candidate_cards[cid]
        card.configure(border_color=C["accent"])
        check.configure(fg_color=C["accent"], border_color=C["accent"])
        ctk.CTkLabel(check, text="✓", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color="white").place(relx=0.5, rely=0.5, anchor="center")

        self.selected_id   = cid
        self.selected_name = cname
        self.selected_lbl.configure(text=cname)
        self.vote_panel.pack(fill="x", pady=(12, 0))

    def _set_eth_address(self):
        addr = self.eth_entry.get().strip()
        if not addr.startswith("0x") or len(addr) != 42:
            toast_popup(self.winfo_toplevel(), "Invalid Ethereum address", C["error"])
            return
        self.eth_address = addr
        self.voter_chip.configure(text=f"⛓ {addr[:6]}…{addr[-4:]}")
        toast_popup(self.winfo_toplevel(), "Ethereum address set", C["success"])
        # Load voter status
        threading.Thread(target=self._load_voter_status, daemon=True).start()

    def _load_voter_status(self):
        try:
            vs = client.get_voter_status(self.eth_address)
            def update():
                if not vs["registered"]:
                    self.voter_status_lbl.configure(
                        text="⚠  Your address is not registered. Contact the admin.",
                        text_color=C["warning"])
                elif vs["has_voted"]:
                    self.voter_status_lbl.configure(
                        text="✅  Your vote has been recorded on the blockchain.",
                        text_color=C["success"])
                    self.vote_panel.pack_forget()
                    self.vote_hint.configure(text="You have already voted")
                else:
                    self.voter_status_lbl.configure(
                        text="✅  You are registered and eligible to vote.",
                        text_color=C["muted"])
            self.after(0, update)
        except Exception as e:
            self.after(0, lambda: toast_popup(self.winfo_toplevel(), str(e), C["error"]))

    def _do_vote(self):
        if not self.selected_id:
            toast_popup(self.winfo_toplevel(), "Select a candidate first", C["warning"])
            return
        if not self.eth_address:
            toast_popup(self.winfo_toplevel(), "Set your Ethereum address first", C["warning"])
            return

        self.confirm_btn.configure(state="disabled", text="Submitting…")

        def task():
            try:
                result = client.cast_vote(self.selected_id, self.eth_address)
                def done():
                    self.vote_panel.pack_forget()
                    self.selected_id = None
                    toast_popup(self.winfo_toplevel(),
                                f"✅ Vote cast for {result['candidate']}!\nTx: {result['tx_hash'][:16]}…",
                                C["success"])
                    self._load_all()
                self.after(0, done)
            except Exception as e:
                def err():
                    toast_popup(self.winfo_toplevel(), str(e), C["error"])
                    self.confirm_btn.configure(state="normal", text="✓  Confirm Vote")
                self.after(0, err)
        threading.Thread(target=task, daemon=True).start()

    def _load_results(self):
        threading.Thread(target=self._bg_results, daemon=True).start()

    def _bg_results(self):
        try:
            results = client.get_results()
            self.after(0, lambda: self._render_results(results))
        except Exception as e:
            self.after(0, lambda: toast_popup(self.winfo_toplevel(), str(e), C["error"]))

    def _render_results(self, data):
        for w in self.results_scroll.winfo_children():
            w.destroy()

        candidates = data.get("candidates", [])
        total      = data.get("total_votes", 0)

        if not candidates:
            make_label(self.results_scroll, "No results yet",
                       size=12, color=C["muted"]).pack(pady=20)
            return

        for i, c in enumerate(candidates):
            is_leading = i == 0 and c["votes"] > 0
            card = ctk.CTkFrame(self.results_scroll,
                                fg_color=C["card"],
                                border_color=C["accent"] if is_leading else C["border"],
                                border_width=1, corner_radius=10)
            card.pack(fill="x", pady=4)

            top = ctk.CTkFrame(card, fg_color="transparent")
            top.pack(fill="x", padx=14, pady=(10, 4))
            make_label(top, c["name"], size=12, weight="bold").pack(side="left")

            right_info = ctk.CTkFrame(top, fg_color="transparent")
            right_info.pack(side="right")
            make_label(right_info, f"{c['votes']} votes", size=11,
                       color=C["muted"]).pack(side="left", padx=(0, 8))
            make_label(right_info, f"{c['percentage']}%", size=12,
                       weight="bold", color=C["accent"]).pack(side="left")
            if is_leading:
                ctk.CTkLabel(right_info, text=" LEADING",
                             font=ctk.CTkFont(size=9, weight="bold"),
                             text_color=C["accent"],
                             fg_color=C["surface2"],
                             corner_radius=4).pack(side="left", padx=(6, 0))

            # Progress bar
            bar_bg = ctk.CTkFrame(card, fg_color=C["surface2"],
                                  corner_radius=3, height=6)
            bar_bg.pack(fill="x", padx=14, pady=(0, 10))
            bar_bg.pack_propagate(False)
            pct = c["percentage"] / 100
            if pct > 0:
                bar = ctk.CTkFrame(bar_bg,
                                   fg_color=C["accent"] if is_leading else C["accent2"],
                                   corner_radius=3, height=6)
                bar.place(relx=0, rely=0, relwidth=pct, relheight=1)


# ══════════════════════════════════════════════════════════════════════════════
# ADMIN SCREEN
# ══════════════════════════════════════════════════════════════════════════════

class AdminScreen(ctk.CTkFrame):
    def __init__(self, master, on_logout):
        super().__init__(master, fg_color=C["bg"])
        self.on_logout = on_logout
        self._build()
        self._load_all()

    def _build(self):
        # ── Navbar ────────────────────────────────────────────────────────────
        nav = ctk.CTkFrame(self, fg_color=C["surface"], corner_radius=0, height=56)
        nav.pack(fill="x")
        nav.pack_propagate(False)

        nav_inner = ctk.CTkFrame(nav, fg_color="transparent")
        nav_inner.place(relx=0, rely=0.5, anchor="w", x=20)
        logo = ctk.CTkFrame(nav_inner, fg_color=C["accent"], corner_radius=8,
                            width=30, height=30)
        logo.pack(side="left")
        logo.pack_propagate(False)
        ctk.CTkLabel(logo, text="🗳", font=ctk.CTkFont(size=14)).place(relx=0.5, rely=0.5, anchor="center")
        make_label(nav_inner, "  VoteChain", size=14, weight="bold").pack(side="left")

        # Admin badge
        badge = ctk.CTkLabel(nav_inner, text=" ADMIN",
                             font=ctk.CTkFont(size=9, weight="bold"),
                             text_color=C["warning"],
                             fg_color=C["surface2"],
                             corner_radius=4)
        badge.pack(side="left", padx=(8, 0))

        nav_right = ctk.CTkFrame(nav, fg_color="transparent")
        nav_right.place(relx=1, rely=0.5, anchor="e", x=-20)

        self.chain_badge = ctk.CTkLabel(nav_right, text="⬤ Checking…",
                                        font=ctk.CTkFont(size=11),
                                        text_color=C["muted"])
        self.chain_badge.pack(side="left", padx=(0, 16))

        make_button(nav_right, "Logout", self.on_logout,
                    width=80, height=30, color=C["surface2"], hover=C["border"]).pack(side="left")

        # ── Dashboard header ──────────────────────────────────────────────────
        dash_hdr = ctk.CTkFrame(self, fg_color=C["bg"])
        dash_hdr.pack(fill="x", padx=24, pady=(20, 0))

        hdr_left = ctk.CTkFrame(dash_hdr, fg_color="transparent")
        hdr_left.pack(side="left")
        make_label(hdr_left, "Election Dashboard", size=20, weight="bold").pack(anchor="w")
        make_label(hdr_left, "Manage candidates, voters, and the voting period",
                   size=12, color=C["muted"]).pack(anchor="w")

        stats = ctk.CTkFrame(dash_hdr, fg_color="transparent")
        stats.pack(side="right")
        self.dstat_candidates = self._dstat(stats, "—", "Candidates")
        self.dstat_votes      = self._dstat(stats, "—", "Votes Cast")
        self.dstat_voters     = self._dstat(stats, "—", "DB Voters")

        # ── Two-column grid ───────────────────────────────────────────────────
        body = ctk.CTkScrollableFrame(self, fg_color=C["bg"],
                                      scrollbar_button_color=C["border"])
        body.pack(fill="both", expand=True, padx=24, pady=16)

        cols = ctk.CTkFrame(body, fg_color="transparent")
        cols.pack(fill="both", expand=True)

        left  = ctk.CTkFrame(cols, fg_color="transparent")
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))
        right = ctk.CTkFrame(cols, fg_color="transparent")
        right.pack(side="right", fill="both", expand=True, padx=(10, 0))

        # ── Voting Period panel ───────────────────────────────────────────────
        self._panel(left, "🕐  Voting Period", C["warning"],
                    "Set when voting opens and closes",
                    self._build_period_panel)

        # ── Add Candidate panel ───────────────────────────────────────────────
        self._panel(left, "👤  Add Candidate", C["accent"],
                    "Register a new candidate for the election",
                    self._build_candidate_panel)

        # ── Register Voter panel ──────────────────────────────────────────────
        self._panel(left, "⛓  Register Voter", C["success"],
                    "Whitelist an Ethereum address to vote",
                    self._build_voter_reg_panel)

        # ── Candidates list ───────────────────────────────────────────────────
        self._panel(right, "📋  Candidates", C["accent2"],
                    "All registered candidates and vote counts",
                    self._build_candidates_list)

        # ── DB Voters list ────────────────────────────────────────────────────
        self._panel(right, "🗄  Registered Voters", "#3b82f6",
                    "Accounts in the database",
                    self._build_voters_list)

    def _dstat(self, parent, value, label):
        f = make_card(parent)
        f.pack(side="left", padx=4)
        ctk.CTkLabel(f, text=value, font=ctk.CTkFont(size=20, weight="bold"),
                     text_color=C["accent"]).pack(padx=16, pady=(8, 2))
        make_label(f, label, size=10, color=C["muted"]).pack(padx=16, pady=(0, 8))
        return f

    def _update_dstat(self, frame, value):
        for w in frame.winfo_children():
            if isinstance(w, ctk.CTkLabel) and w.cget("font").cget("size") == 20:
                w.configure(text=str(value))
                return

    def _panel(self, parent, title, icon_color, subtitle, builder):
        card = make_card(parent)
        card.pack(fill="x", pady=(0, 12))

        hdr = ctk.CTkFrame(card, fg_color=C["surface2"], corner_radius=0,
                           height=52)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        icon = ctk.CTkFrame(hdr, fg_color=C["bg"],
                            border_color=icon_color, border_width=1,
                            corner_radius=8, width=34, height=34)
        icon.pack(side="left", padx=12, pady=9)
        icon.pack_propagate(False)
        ctk.CTkLabel(icon, text=title.split()[0],
                     font=ctk.CTkFont(size=14)).place(relx=0.5, rely=0.5, anchor="center")

        txt = ctk.CTkFrame(hdr, fg_color="transparent")
        txt.pack(side="left", fill="y", pady=8)
        make_label(txt, " ".join(title.split()[1:]), size=12, weight="bold").pack(anchor="w")
        make_label(txt, subtitle, size=10, color=C["muted"]).pack(anchor="w")

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=14, pady=12)
        builder(body)

    def _build_period_panel(self, parent):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x")

        left = ctk.CTkFrame(row, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True, padx=(0, 8))
        make_label(left, "Start", size=11, color=C["muted"]).pack(anchor="w")
        self.start_entry = ctk.CTkEntry(left, placeholder_text="YYYY-MM-DD HH:MM",
                                        fg_color=C["surface2"], border_color=C["border"],
                                        text_color=C["text"], height=36,
                                        font=ctk.CTkFont(size=11))
        self.start_entry.pack(fill="x", pady=(2, 0))

        right = ctk.CTkFrame(row, fg_color="transparent")
        right.pack(side="right", fill="x", expand=True)
        make_label(right, "End", size=11, color=C["muted"]).pack(anchor="w")
        self.end_entry = ctk.CTkEntry(right, placeholder_text="YYYY-MM-DD HH:MM",
                                      fg_color=C["surface2"], border_color=C["border"],
                                      text_color=C["text"], height=36,
                                      font=ctk.CTkFont(size=11))
        self.end_entry.pack(fill="x", pady=(2, 0))

        # Quick presets
        presets = ctk.CTkFrame(parent, fg_color="transparent")
        presets.pack(fill="x", pady=(6, 8))
        make_label(presets, "Quick:", size=10, color=C["muted"]).pack(side="left", padx=(0, 6))
        for label, hours in [("1h", 1), ("24h", 24), ("7d", 168)]:
            ctk.CTkButton(presets, text=label, width=40, height=24,
                          fg_color=C["surface2"], hover_color=C["border"],
                          font=ctk.CTkFont(size=10), corner_radius=6,
                          command=lambda h=hours: self._preset_period(h)).pack(side="left", padx=2)

        make_button(parent, "✓  Set Voting Period", self._do_set_period,
                    width=200, height=36).pack(fill="x")

    def _preset_period(self, hours):
        now = datetime.now()
        end = datetime.fromtimestamp(now.timestamp() + hours * 3600)
        self.start_entry.delete(0, "end")
        self.start_entry.insert(0, now.strftime("%Y-%m-%d %H:%M"))
        self.end_entry.delete(0, "end")
        self.end_entry.insert(0, end.strftime("%Y-%m-%d %H:%M"))

    def _build_candidate_panel(self, parent):
        make_label(parent, "Full Name", size=11, color=C["muted"]).pack(anchor="w")
        self.cand_name = ctk.CTkEntry(parent, placeholder_text="e.g. Jane Smith",
                                      fg_color=C["surface2"], border_color=C["border"],
                                      text_color=C["text"], height=36,
                                      font=ctk.CTkFont(size=12))
        self.cand_name.pack(fill="x", pady=(2, 8))

        make_label(parent, "Party / Affiliation", size=11, color=C["muted"]).pack(anchor="w")
        self.cand_party = ctk.CTkEntry(parent, placeholder_text="e.g. Progressive Party",
                                       fg_color=C["surface2"], border_color=C["border"],
                                       text_color=C["text"], height=36,
                                       font=ctk.CTkFont(size=12))
        self.cand_party.pack(fill="x", pady=(2, 8))

        self.add_cand_btn = make_button(parent, "+  Add Candidate",
                                        self._do_add_candidate, width=200, height=36)
        self.add_cand_btn.pack(fill="x")

    def _build_voter_reg_panel(self, parent):
        make_label(parent, "Ethereum Address", size=11, color=C["muted"]).pack(anchor="w")
        self.voter_addr_entry = ctk.CTkEntry(
            parent, placeholder_text="0x…",
            fg_color=C["surface2"], border_color=C["border"],
            text_color=C["text"], height=36,
            font=ctk.CTkFont(size=11, family="Courier"))
        self.voter_addr_entry.pack(fill="x", pady=(2, 8))

        self.reg_voter_btn = make_button(parent, "⛓  Register on Blockchain",
                                         self._do_register_voter, width=200, height=36,
                                         color=C["success"], hover="#059669")
        self.reg_voter_btn.pack(fill="x")

    def _build_candidates_list(self, parent):
        self.cand_list_frame = ctk.CTkScrollableFrame(
            parent, fg_color="transparent",
            height=200, scrollbar_button_color=C["border"])
        self.cand_list_frame.pack(fill="x")
        make_label(self.cand_list_frame, "Loading…", size=11,
                   color=C["muted"]).pack(pady=10)

    def _build_voters_list(self, parent):
        refresh_btn = make_button(parent, "↻  Refresh", self._load_db_voters,
                                  width=200, height=32, color=C["surface2"],
                                  hover=C["border"])
        refresh_btn.pack(fill="x", pady=(0, 8))

        self.voters_list_frame = ctk.CTkScrollableFrame(
            parent, fg_color="transparent",
            height=200, scrollbar_button_color=C["border"])
        self.voters_list_frame.pack(fill="x")
        make_label(self.voters_list_frame, "Click Refresh to load",
                   size=11, color=C["muted"]).pack(pady=10)

    # ── Actions ───────────────────────────────────────────────────────────────
    def _load_all(self):
        threading.Thread(target=self._bg_load, daemon=True).start()

    def _bg_load(self):
        try:
            results = client.get_results()
            voters  = client.get_voters()
            status  = client.blockchain_status()
            self.after(0, lambda: self._render_candidates_list(results["candidates"]))
            self.after(0, lambda: self._render_voters_list(voters))
            self.after(0, lambda: self._update_stats(results, voters))
            self.after(0, lambda: self._update_chain_badge(status))
        except Exception as e:
            self.after(0, lambda: toast_popup(self.winfo_toplevel(), str(e), C["error"]))

    def _update_chain_badge(self, status):
        if status.get("connected"):
            self.chain_badge.configure(
                text=f"⬤ Ganache  block #{status.get('block', '?')}",
                text_color=C["success"])
        else:
            self.chain_badge.configure(text="⬤ No chain", text_color=C["error"])

    def _update_stats(self, results, voters):
        self._update_dstat(self.dstat_candidates, len(results["candidates"]))
        self._update_dstat(self.dstat_votes, results["total_votes"])
        self._update_dstat(self.dstat_voters, len(voters))

    def _render_candidates_list(self, candidates):
        for w in self.cand_list_frame.winfo_children():
            w.destroy()
        if not candidates:
            make_label(self.cand_list_frame, "No candidates yet",
                       size=11, color=C["muted"]).pack(pady=10)
            return
        for c in candidates:
            row = ctk.CTkFrame(self.cand_list_frame, fg_color="transparent")
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=f"#{c['id']}",
                         font=ctk.CTkFont(size=10, weight="bold"),
                         text_color=C["accent"],
                         fg_color=C["surface2"],
                         corner_radius=4, width=28).pack(side="left", padx=(0, 8))
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="both", expand=True)
            make_label(info, c["name"], size=12, weight="bold").pack(anchor="w")
            make_label(info, c["party"], size=10, color=C["muted"]).pack(anchor="w")
            ctk.CTkLabel(row, text=f"{c['votes']} votes",
                         font=ctk.CTkFont(size=11, weight="bold"),
                         text_color=C["accent"],
                         fg_color=C["surface2"],
                         corner_radius=6).pack(side="right", padx=4)
            ctk.CTkFrame(self.cand_list_frame, fg_color=C["border"],
                         height=1).pack(fill="x", pady=2)

    def _render_voters_list(self, voters):
        for w in self.voters_list_frame.winfo_children():
            w.destroy()
        if not voters:
            make_label(self.voters_list_frame, "No voters found",
                       size=11, color=C["muted"]).pack(pady=10)
            return
        for v in voters:
            row = ctk.CTkFrame(self.voters_list_frame, fg_color="transparent")
            row.pack(fill="x", pady=2)
            make_label(row, v["voter_id"], size=10,
                       color=C["muted"]).pack(side="left")
            role_color = C["warning"] if v["role"] == "admin" else C["accent"]
            ctk.CTkLabel(row, text=v["role"],
                         font=ctk.CTkFont(size=9, weight="bold"),
                         text_color=role_color,
                         fg_color=C["surface2"],
                         corner_radius=4).pack(side="right")
            ctk.CTkFrame(self.voters_list_frame, fg_color=C["border"],
                         height=1).pack(fill="x")

    def _load_db_voters(self):
        threading.Thread(target=lambda: (
            self.after(0, lambda: self._render_voters_list(client.get_voters()))
        ), daemon=True).start()

    def _do_set_period(self):
        s = self.start_entry.get().strip()
        e = self.end_entry.get().strip()
        try:
            start = int(datetime.strptime(s, "%Y-%m-%d %H:%M").timestamp())
            end   = int(datetime.strptime(e, "%Y-%m-%d %H:%M").timestamp())
        except ValueError:
            toast_popup(self.winfo_toplevel(),
                        "Use format: YYYY-MM-DD HH:MM", C["error"])
            return

        def task():
            try:
                client.set_period(start, end)
                self.after(0, lambda: toast_popup(
                    self.winfo_toplevel(), "Voting period updated ✓", C["success"]))
                self.after(0, self._load_all)
            except Exception as ex:
                self.after(0, lambda: toast_popup(
                    self.winfo_toplevel(), str(ex), C["error"]))
        threading.Thread(target=task, daemon=True).start()

    def _do_add_candidate(self):
        name  = self.cand_name.get().strip()
        party = self.cand_party.get().strip()
        if not name or not party:
            toast_popup(self.winfo_toplevel(), "Enter both name and party", C["warning"])
            return
        self.add_cand_btn.configure(state="disabled", text="Adding…")

        def task():
            try:
                c = client.add_candidate(name, party)
                def done():
                    self.cand_name.delete(0, "end")
                    self.cand_party.delete(0, "end")
                    self.add_cand_btn.configure(state="normal", text="+  Add Candidate")
                    toast_popup(self.winfo_toplevel(),
                                f'"{c["name"]}" added ✓', C["success"])
                    self._load_all()
                self.after(0, done)
            except Exception as ex:
                self.after(0, lambda: (
                    toast_popup(self.winfo_toplevel(), str(ex), C["error"]),
                    self.add_cand_btn.configure(state="normal", text="+  Add Candidate")
                ))
        threading.Thread(target=task, daemon=True).start()

    def _do_register_voter(self):
        addr = self.voter_addr_entry.get().strip()
        if not addr:
            toast_popup(self.winfo_toplevel(), "Enter an Ethereum address", C["warning"])
            return
        self.reg_voter_btn.configure(state="disabled", text="Registering…")

        def task():
            try:
                client.register_voter_onchain(addr)
                def done():
                    self.voter_addr_entry.delete(0, "end")
                    self.reg_voter_btn.configure(state="normal",
                                                 text="⛓  Register on Blockchain")
                    toast_popup(self.winfo_toplevel(),
                                f"{addr[:8]}… registered ✓", C["success"])
                self.after(0, done)
            except Exception as ex:
                self.after(0, lambda: (
                    toast_popup(self.winfo_toplevel(), str(ex), C["error"]),
                    self.reg_voter_btn.configure(state="normal",
                                                 text="⛓  Register on Blockchain")
                ))
        threading.Thread(target=task, daemon=True).start()


# ══════════════════════════════════════════════════════════════════════════════
# MAIN APP WINDOW
# ══════════════════════════════════════════════════════════════════════════════

class VoteChainApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("VoteChain — Decentralized Voting")
        self.geometry("1100x720")
        self.minsize(900, 600)
        self.configure(fg_color=C["bg"])

        # Check API on startup
        self._check_api()
        self._show_login()

    def _check_api(self):
        try:
            r = requests.get(f"{API}", timeout=2)
            if r.status_code != 200:
                raise ConnectionError()
        except Exception:
            messagebox.showwarning(
                "API Server Offline",
                "The VoteChain API server is not running.\n\n"
                "Start it with:\n"
                "  cd decentralized-voting/Database_API\n"
                "  uvicorn main:app --host 127.0.0.1\n\n"
                "The app will open but features won't work until the server is up."
            )

    def _clear(self):
        for w in self.winfo_children():
            w.destroy()

    def _show_login(self):
        self._clear()
        LoginScreen(self, on_login=self._on_login).pack(fill="both", expand=True)

    def _on_login(self, data):
        self._clear()
        if data["role"] == "admin":
            AdminScreen(self, on_logout=self._on_logout).pack(fill="both", expand=True)
        else:
            VoterScreen(self, on_logout=self._on_logout).pack(fill="both", expand=True)

    def _on_logout(self):
        client.logout()
        self._show_login()


# ══════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    app = VoteChainApp()
    app.mainloop()
