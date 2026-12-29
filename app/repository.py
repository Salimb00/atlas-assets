"""SQLite persistence and transactional activity logging."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from .models import AssetInput

FIELDS = tuple(AssetInput.model_fields)
SEED = Path(__file__).with_name("seed.json")

class Conflict(Exception):
    pass

class NotFound(Exception):
    pass

def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

class Repository:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def initialize(self, seed: bool = True):
        with self.connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS assets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tag TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL CHECK(category IN ('Laptop','Desktop','Monitor','Mobile','Peripheral','Network','Other')),
                    status TEXT NOT NULL CHECK(status IN ('Available','Assigned','Maintenance','Retired')),
                    assignee TEXT NOT NULL DEFAULT '',
                    location TEXT NOT NULL,
                    serial TEXT NOT NULL DEFAULT '',
                    purchase_date TEXT,
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    CHECK((status = 'Assigned' AND length(assignee) > 0) OR (status <> 'Assigned' AND assignee = ''))
                );
                CREATE UNIQUE INDEX IF NOT EXISTS assets_serial_unique
                    ON assets(serial COLLATE NOCASE) WHERE serial <> '';
                CREATE TABLE IF NOT EXISTS activity (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    asset_id INTEGER,
                    asset_tag TEXT NOT NULL,
                    asset_name TEXT NOT NULL,
                    action TEXT NOT NULL CHECK(action IN ('Created','Updated','Deleted')),
                    detail TEXT NOT NULL,
                    actor TEXT NOT NULL DEFAULT 'System',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """)
            conn.execute("BEGIN IMMEDIATE")
            if "actor" not in {row["name"] for row in conn.execute("PRAGMA table_info(activity)")}:
                conn.execute("ALTER TABLE activity ADD COLUMN actor TEXT NOT NULL DEFAULT 'System'")
            if seed:
                # The marker prevents deleted demo assets being recreated on restart.
                if not conn.execute("SELECT 1 FROM metadata WHERE key='seeded'").fetchone():
                    if not conn.execute("SELECT 1 FROM assets LIMIT 1").fetchone():
                        for row in json.loads(SEED.read_text()):
                            self._insert(conn, AssetInput(**row))
                    conn.execute("INSERT INTO metadata VALUES ('seeded', '1')")

    def _log(self, conn, asset, action, detail, timestamp, actor="System"):
        conn.execute(
            "INSERT INTO activity(asset_id,asset_tag,asset_name,action,detail,actor,created_at) VALUES (?,?,?,?,?,?,?)",
            (asset["id"], asset["tag"], asset["name"], action, detail, actor, timestamp),
        )

    def _insert(self, conn, data: AssetInput, actor="System"):
        values = data.model_dump(mode="json")
        timestamp = now()
        try:
            cursor = conn.execute(
                f"INSERT INTO assets({','.join(FIELDS)},created_at,updated_at) VALUES ({','.join('?' for _ in range(len(FIELDS)+2))})",
                (*[values[field] for field in FIELDS], timestamp, timestamp),
            )
        except sqlite3.IntegrityError as exc:
            raise Conflict("An asset with this tag or serial number already exists.") from exc
        record = {"id": cursor.lastrowid, **values, "created_at": timestamp, "updated_at": timestamp}
        self._log(conn, record, "Created", f"Registered as {data.status.lower()}.", timestamp, actor)
        return record

    def list(self, q: str = "", status: str | None = None, category: str | None = None):
        where, values = [], []
        if q:
            # instr gives literal, case-insensitive search: percent and underscore are not wildcards.
            where.append("(" + " OR ".join(f"instr(lower({col}), lower(?)) > 0" for col in ("tag","name","assignee","serial","location")) + ")")
            values.extend([q] * 5)
        for column, value in (("status", status), ("category", category)):
            if value:
                where.append(f"{column} = ?")
                values.append(value)
        query = "SELECT * FROM assets" + ((" WHERE " + " AND ".join(where)) if where else "") + " ORDER BY tag, id"
        with self.connect() as conn:
            return [dict(row) for row in conn.execute(query, values)]

    def get(self, asset_id: int):
        with self.connect() as conn:
            return self._get(conn, asset_id)

    def _get(self, conn, asset_id):
        row = conn.execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone()
        if row is None:
            raise NotFound("Asset not found.")
        return dict(row)

    def create(self, data: AssetInput, actor="System"):
        with self.connect() as conn:
            return self._insert(conn, data, actor)

    def update(self, asset_id: int, data: AssetInput, actor="System"):
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            old = self._get(conn, asset_id)
            values = data.model_dump(mode="json")
            changed = [field for field in FIELDS if old[field] != values[field]]
            if not changed:
                return old
            timestamp = now()
            try:
                conn.execute(
                    "UPDATE assets SET " + ",".join(f"{field}=?" for field in FIELDS) + ",updated_at=? WHERE id=?",
                    (*[values[field] for field in FIELDS], timestamp, asset_id),
                )
            except sqlite3.IntegrityError as exc:
                raise Conflict("An asset with this tag or serial number already exists.") from exc
            record = self._get(conn, asset_id)
            detail = (f"Status changed from {old['status']} to {record['status']}." if "status" in changed
                      else "Changed " + ", ".join(field.replace("_"," ") for field in changed) + ".")
            self._log(conn, record, "Updated", detail, timestamp, actor)
            return record

    def delete(self, asset_id: int, actor="System"):
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            record = self._get(conn, asset_id)
            self._log(conn, record, "Deleted", "Removed from inventory.", now(), actor)
            conn.execute("DELETE FROM assets WHERE id=?", (asset_id,))

    def activities(self, limit: int = 100):
        with self.connect() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM activity ORDER BY id DESC LIMIT ?", (limit,))]
