from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


class Database:
    """Small synchronous SQLite store. All methods are short and called on the bot loop."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, timeout=15, isolation_level="DEFERRED")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA busy_timeout=15000")
        self._schema()

    def _schema(self) -> None:
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS guild_config (
            guild_id INTEGER PRIMARY KEY,
            welcome_channel_id INTEGER,
            goodbye_channel_id INTEGER,
            log_channel_id INTEGER,
            feedback_channel_id INTEGER,
            showcase_channel_id INTEGER,
            autorole_id INTEGER,
            ticket_category_id INTEGER,
            ticket_staff_role_id INTEGER,
            ticket_transcript_channel_id INTEGER,
            anti_nuke_enabled INTEGER NOT NULL DEFAULT 0,
            anti_nuke_threshold INTEGER NOT NULL DEFAULT 3,
            anti_nuke_window INTEGER NOT NULL DEFAULT 12,
            anti_nuke_action TEXT NOT NULL DEFAULT 'timeout',
            automod_enabled INTEGER NOT NULL DEFAULT 1,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS warnings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            moderator_id INTEGER NOT NULL,
            reason TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS tickets (
            channel_id INTEGER PRIMARY KEY,
            guild_id INTEGER NOT NULL,
            opener_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'open',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            category TEXT,
            subject TEXT,
            details TEXT,
            claimed_by INTEGER,
            closed_at TEXT
        );
        CREATE TABLE IF NOT EXISTS partnerships (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER NOT NULL,
            applicant_id INTEGER NOT NULL,
            invite_url TEXT NOT NULL,
            description TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            reviewer_id INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS anti_nuke_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER NOT NULL,
            executor_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            audit_id INTEGER,
            target_id INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS trusted_executors (
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            added_by INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (guild_id, user_id)
        );
        CREATE TABLE IF NOT EXISTS protection_snapshots (
            guild_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            object_id INTEGER NOT NULL,
            payload TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (guild_id, kind, object_id)
        );
        """)
        config_columns = {row[1] for row in self.conn.execute("PRAGMA table_info(guild_config)")}
        if "feedback_channel_id" not in config_columns:
            self.conn.execute("ALTER TABLE guild_config ADD COLUMN feedback_channel_id INTEGER")
        if "showcase_channel_id" not in config_columns:
            self.conn.execute("ALTER TABLE guild_config ADD COLUMN showcase_channel_id INTEGER")
        ticket_columns = {row[1] for row in self.conn.execute("PRAGMA table_info(tickets)")}
        for name, declaration in {
            "category": "TEXT", "subject": "TEXT", "details": "TEXT",
            "claimed_by": "INTEGER", "closed_at": "TEXT",
        }.items():
            if name not in ticket_columns:
                self.conn.execute(f"ALTER TABLE tickets ADD COLUMN {name} {declaration}")
        anti_columns = {row[1] for row in self.conn.execute("PRAGMA table_info(anti_nuke_events)")}
        if "audit_id" not in anti_columns:
            self.conn.execute("ALTER TABLE anti_nuke_events ADD COLUMN audit_id INTEGER")
        if "target_id" not in anti_columns:
            self.conn.execute("ALTER TABLE anti_nuke_events ADD COLUMN target_id INTEGER")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_tickets_opener_status ON tickets(guild_id, opener_id, status)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_anti_events_window ON anti_nuke_events(guild_id, executor_id, created_at)")
        self.conn.commit()

    def config(self, guild_id: int) -> dict[str, Any]:
        self.conn.execute("INSERT OR IGNORE INTO guild_config(guild_id) VALUES(?)", (guild_id,))
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM guild_config WHERE guild_id=?", (guild_id,)).fetchone()
        return dict(row)

    def set_config(self, guild_id: int, **values: Any) -> None:
        allowed = {
            "welcome_channel_id", "goodbye_channel_id", "log_channel_id", "feedback_channel_id", "showcase_channel_id", "autorole_id",
            "ticket_category_id", "ticket_staff_role_id", "ticket_transcript_channel_id",
            "anti_nuke_enabled", "anti_nuke_threshold", "anti_nuke_window", "anti_nuke_action",
            "automod_enabled"
        }
        values = {key: value for key, value in values.items() if key in allowed}
        if not values:
            return
        self.config(guild_id)
        assignments = ", ".join(f"{key}=?" for key in values)
        self.conn.execute(
            f"UPDATE guild_config SET {assignments}, updated_at=CURRENT_TIMESTAMP WHERE guild_id=?",
            (*values.values(), guild_id),
        )
        self.conn.commit()

    def add_warning(self, guild_id: int, user_id: int, moderator_id: int, reason: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO warnings(guild_id,user_id,moderator_id,reason) VALUES(?,?,?,?)",
            (guild_id, user_id, moderator_id, reason),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def warnings(self, guild_id: int, user_id: int):
        return self.conn.execute(
            "SELECT * FROM warnings WHERE guild_id=? AND user_id=? ORDER BY id DESC LIMIT 20",
            (guild_id, user_id),
        ).fetchall()

    def add_ticket(
        self, channel_id: int, guild_id: int, opener_id: int,
        category: str = "General Support", subject: str = "", details: str = "",
    ) -> bool:
        """Atomically enforce one open ticket per member per guild."""
        try:
            self.conn.execute("BEGIN IMMEDIATE")
            existing = self.conn.execute(
                "SELECT channel_id FROM tickets WHERE guild_id=? AND opener_id=? AND status IN ('open','closing') LIMIT 1",
                (guild_id, opener_id),
            ).fetchone()
            if existing:
                self.conn.rollback()
                return False
            self.conn.execute(
                """INSERT INTO tickets(channel_id,guild_id,opener_id,status,category,subject,details)
                   VALUES(?,?,?,'open',?,?,?)""",
                (channel_id, guild_id, opener_id, category, subject, details),
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            self.conn.rollback()
            return False
        except Exception:
            self.conn.rollback()
            raise

    def open_ticket_for(self, guild_id: int, opener_id: int):
        return self.conn.execute(
            """SELECT * FROM tickets WHERE guild_id=? AND opener_id=? AND status IN ('open','closing')
               ORDER BY created_at DESC LIMIT 1""",
            (guild_id, opener_id),
        ).fetchone()

    def claim_ticket(self, channel_id: int, user_id: int | None) -> bool:
        if user_id is None:
            cur = self.conn.execute(
                "UPDATE tickets SET claimed_by=NULL WHERE channel_id=? AND status='open' AND claimed_by IS NOT NULL",
                (channel_id,),
            )
        else:
            cur = self.conn.execute(
                "UPDATE tickets SET claimed_by=? WHERE channel_id=? AND status='open' AND (claimed_by IS NULL OR claimed_by=?)",
                (user_id, channel_id, user_id),
            )
        self.conn.commit()
        return cur.rowcount == 1

    def ticket(self, channel_id: int):
        return self.conn.execute("SELECT * FROM tickets WHERE channel_id=?", (channel_id,)).fetchone()

    def delete_ticket(self, channel_id: int) -> None:
        self.conn.execute("DELETE FROM tickets WHERE channel_id=?", (channel_id,))
        self.conn.commit()

    def begin_close_ticket(self, channel_id: int) -> bool:
        cur = self.conn.execute(
            "UPDATE tickets SET status='closing' WHERE channel_id=? AND status='open'",
            (channel_id,),
        )
        self.conn.commit()
        return cur.rowcount == 1

    def reopen_ticket(self, channel_id: int) -> None:
        self.conn.execute(
            "UPDATE tickets SET status='open' WHERE channel_id=? AND status='closing'",
            (channel_id,),
        )
        self.conn.commit()

    def close_ticket(self, channel_id: int) -> None:
        self.conn.execute(
            "UPDATE tickets SET status='closed', closed_at=CURRENT_TIMESTAMP WHERE channel_id=?",
            (channel_id,),
        )
        self.conn.commit()

    def closing_tickets(self):
        return self.conn.execute("SELECT * FROM tickets WHERE status='closing'").fetchall()

    def add_partnership(self, guild_id: int, applicant_id: int, invite_url: str, description: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO partnerships(guild_id,applicant_id,invite_url,description) VALUES(?,?,?,?)",
            (guild_id, applicant_id, invite_url, description),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def partnership(self, guild_id: int, item_id: int):
        return self.conn.execute(
            "SELECT * FROM partnerships WHERE guild_id=? AND id=?",
            (guild_id, item_id),
        ).fetchone()

    def pending_partnerships(self, guild_id: int):
        return self.conn.execute(
            "SELECT * FROM partnerships WHERE guild_id=? AND status='pending' ORDER BY id DESC LIMIT 20",
            (guild_id,),
        ).fetchall()

    def review_partnership(self, item_id: int, status: str, reviewer_id: int) -> bool:
        cur = self.conn.execute(
            "UPDATE partnerships SET status=?, reviewer_id=? WHERE id=? AND status='pending'",
            (status, reviewer_id, item_id),
        )
        self.conn.commit()
        return cur.rowcount == 1

    def set_trusted(self, guild_id: int, user_id: int, added_by: int) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO trusted_executors(guild_id,user_id,added_by) VALUES(?,?,?)",
            (guild_id, user_id, added_by),
        )
        self.conn.commit()

    def remove_trusted(self, guild_id: int, user_id: int) -> bool:
        cur = self.conn.execute(
            "DELETE FROM trusted_executors WHERE guild_id=? AND user_id=?",
            (guild_id, user_id),
        )
        self.conn.commit()
        return cur.rowcount > 0

    def is_trusted(self, guild_id: int, user_id: int) -> bool:
        return self.conn.execute(
            "SELECT 1 FROM trusted_executors WHERE guild_id=? AND user_id=?",
            (guild_id, user_id),
        ).fetchone() is not None

    def trusted_users(self, guild_id: int):
        return self.conn.execute(
            "SELECT user_id, added_by, created_at FROM trusted_executors WHERE guild_id=? ORDER BY created_at",
            (guild_id,),
        ).fetchall()

    def record_anti_event(
        self, guild_id: int, executor_id: int, action: str, window: int,
        audit_id: int | None = None, target_id: int | None = None,
    ) -> int:
        self.conn.execute(
            "INSERT INTO anti_nuke_events(guild_id,executor_id,action,audit_id,target_id) VALUES(?,?,?,?,?)",
            (guild_id, executor_id, action, audit_id, target_id),
        )
        self.conn.execute(
            "DELETE FROM anti_nuke_events WHERE guild_id=? AND created_at < datetime('now', ?)",
            (guild_id, f"-{max(1, window)} seconds"),
        )
        self.conn.commit()
        row = self.conn.execute(
            """SELECT COUNT(*) AS n FROM anti_nuke_events
               WHERE guild_id=? AND executor_id=? AND action=? AND created_at >= datetime('now', ?)""",
            (guild_id, executor_id, action, f"-{max(1, window)} seconds"),
        ).fetchone()
        return int(row["n"])

    def recent_anti_events(self, guild_id: int, executor_id: int, action: str, window: int):
        return self.conn.execute(
            """SELECT audit_id,target_id,action,created_at FROM anti_nuke_events
               WHERE guild_id=? AND executor_id=? AND action=?
               AND created_at >= datetime('now', ?) ORDER BY id DESC""",
            (guild_id, executor_id, action, f"-{max(1, window)} seconds"),
        ).fetchall()

    def clear_anti_events(self, guild_id: int, executor_id: int) -> None:
        self.conn.execute(
            "DELETE FROM anti_nuke_events WHERE guild_id=? AND executor_id=?",
            (guild_id, executor_id),
        )
        self.conn.commit()

    def set_snapshot(self, guild_id: int, kind: str, object_id: int, payload: dict[str, Any]) -> None:
        self.conn.execute(
            """INSERT INTO protection_snapshots(guild_id,kind,object_id,payload,updated_at)
               VALUES(?,?,?,?,CURRENT_TIMESTAMP)
               ON CONFLICT(guild_id,kind,object_id) DO UPDATE SET
                 payload=excluded.payload, updated_at=CURRENT_TIMESTAMP""",
            (guild_id, kind, object_id, json.dumps(payload, separators=(",", ":"))),
        )
        self.conn.commit()

    def snapshot(self, guild_id: int, kind: str, object_id: int) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT payload FROM protection_snapshots WHERE guild_id=? AND kind=? AND object_id=?",
            (guild_id, kind, object_id),
        ).fetchone()
        if not row:
            return None
        try:
            return json.loads(row["payload"])
        except (TypeError, json.JSONDecodeError):
            return None

    def snapshots(self, guild_id: int, kind: str):
        rows = self.conn.execute(
            "SELECT object_id,payload FROM protection_snapshots WHERE guild_id=? AND kind=?",
            (guild_id, kind),
        ).fetchall()
        result = {}
        for row in rows:
            try:
                result[int(row["object_id"])] = json.loads(row["payload"])
            except (TypeError, json.JSONDecodeError):
                continue
        return result

    def close(self):
        self.conn.close()
