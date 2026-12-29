"""Local account management and server-side sessions."""
import hashlib
import hmac
import secrets
import time
from pathlib import Path
from .repository import Repository

COOKIE = "atlas_session"
SESSION_SECONDS = 8 * 60 * 60
ITERATIONS = 600_000
DEMO_ACCOUNTS = (
    ("demo-admin", "Demo administrator", "admin", "AtlasDemoAdmin!2026"),
    ("demo-viewer", "Demo viewer", "viewer", "AtlasDemoViewer!2026"),
)

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256:{ITERATIONS}:{salt.hex()}:{digest.hex()}"

def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, rounds, salt, digest = stored.split(":")
        if algorithm != "pbkdf2_sha256":
            return False
        computed = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds))
        return hmac.compare_digest(computed, bytes.fromhex(digest))
    except (ValueError, TypeError):
        return False

def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

class Accounts:
    def __init__(self, path: Path):
        self.repo = Repository(path)
        # Match the expensive check for unknown and existing usernames.
        self.dummy_hash = hash_password(secrets.token_urlsafe(24))

    def initialize(self, demo: bool = False):
        with self.repo.connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    display_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('admin','viewer')),
                    demo INTEGER NOT NULL DEFAULT 0 CHECK(demo IN (0,1))
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    expires_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS sessions_expiration ON sessions(expires_at);
            """)
        if demo:
            for username, name, role, password in DEMO_ACCOUNTS:
                with self.repo.connect() as conn:
                    if not conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone():
                        conn.execute("INSERT OR IGNORE INTO users(username,display_name,password_hash,role,demo) VALUES(?,?,?,?,1)",
                                     (username,name,hash_password(password),role))
        else:
            # Previously enabled demo credentials must not work in non-demo mode.
            with self.repo.connect() as conn:
                conn.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE demo=1)")
                conn.execute("DELETE FROM users WHERE demo=1")

    def add_user(self, username: str, display_name: str, role: str, password: str):
        username = username.strip().lower()
        display_name = display_name.strip()
        if not username or len(username)>64 or not display_name or len(display_name)>100:
            raise ValueError("Provide a username (1–64 chars) and display name (1–100 chars).")
        if role not in ("admin","viewer"):
            raise ValueError("Role must be admin or viewer.")
        if len(password)<12 or len(password)>256:
            raise ValueError("Password must contain 12–256 characters.")
        if username in {x[0] for x in DEMO_ACCOUNTS}:
            raise ValueError("This username is reserved for demo mode.")
        with self.repo.connect() as conn:
            conn.execute("INSERT INTO users(username,display_name,password_hash,role) VALUES(?,?,?,?)",
                         (username,display_name,hash_password(password),role))

    @staticmethod
    def public_user(row):
        return {key:row[key] for key in ("username","display_name","role")}

    def login(self, username: str, password: str):
        with self.repo.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE username=?", (username.strip(),)).fetchone()
            valid = verify_password(password,row["password_hash"] if row else self.dummy_hash)
            if not row or not valid:
                return None
            token = secrets.token_urlsafe(32)
            current = int(time.time())
            conn.execute("DELETE FROM sessions WHERE expires_at<=?", (current,))
            conn.execute("INSERT INTO sessions VALUES(?,?,?)", (token_hash(token), row["id"], current+SESSION_SECONDS))
            return token,self.public_user(row)

    def current(self, token: str | None):
        if not token or len(token)>128:
            return None
        with self.repo.connect() as conn:
            row = conn.execute("SELECT u.* FROM sessions s JOIN users u ON s.user_id=u.id WHERE s.token_hash=? AND s.expires_at>?",
                               (token_hash(token),int(time.time()))).fetchone()
            return self.public_user(row) if row else None

    def logout(self, token: str | None):
        if token and len(token)<=128:
            with self.repo.connect() as conn:
                conn.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash(token),))
