from __future__ import annotations
import json
import sqlite3
from pathlib import Path
from typing import Any

class Database:
    def __init__(self, path: Path):
        self.path = path
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._schema()

    def _schema(self) -> None:
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS guild_config (
            guild_id INTEGER PRIMARY KEY,
            welcome_channel_id INTEGER,
            goodbye_channel_id INTEGER,
            log_channel_id INTEGER,
            feedback_channel_id INTEGER,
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
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """)
        # Safe, additive migrations for databases created by earlier bot builds.
        config_columns = {row[1] for row in self.conn.execute("PRAGMA table_info(guild_config)")}
        if "feedback_channel_id" not in config_columns:
            self.conn.execute("ALTER TABLE guild_config ADD COLUMN feedback_channel_id INTEGER")
        existing = {row[1] for row in self.conn.execute("PRAGMA table_info(tickets)")}
        for name, declaration in {
            "category": "TEXT", "subject": "TEXT", "details": "TEXT",
            "claimed_by": "INTEGER", "closed_at": "TEXT",
        }.items():
            if name not in existing:
                self.conn.execute(f"ALTER TABLE tickets ADD COLUMN {name} {declaration}")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_tickets_opener_status ON tickets(guild_id, opener_id, status)")
        self.conn.commit()

    def config(self, guild_id: int) -> dict[str, Any]:
        self.conn.execute("INSERT OR IGNORE INTO guild_config(guild_id) VALUES(?)", (guild_id,))
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM guild_config WHERE guild_id=?", (guild_id,)).fetchone()
        return dict(row)

    def set_config(self, guild_id: int, **values: Any) -> None:
        allowed = {
            "welcome_channel_id", "goodbye_channel_id", "log_channel_id", "feedback_channel_id", "autorole_id",
            "ticket_category_id", "ticket_staff_role_id", "ticket_transcript_channel_id",
            "anti_nuke_enabled", "anti_nuke_threshold", "anti_nuke_window", "anti_nuke_action",
            "automod_enabled"
        }
        values = {k: v for k, v in values.items() if k in allowed}
        if not values:
            return
        self.config(guild_id)
        assignments = ", ".join(f"{k}=?" for k in values)
        self.conn.execute(f"UPDATE guild_config SET {assignments}, updated_at=CURRENT_TIMESTAMP WHERE guild_id=?",
                          (*values.values(), guild_id))
        self.conn.commit()

    def add_warning(self, guild_id: int, user_id: int, moderator_id: int, reason: str) -> int:
        cur = self.conn.execute("INSERT INTO warnings(guild_id,user_id,moderator_id,reason) VALUES(?,?,?,?)",
                                (guild_id, user_id, moderator_id, reason))
        self.conn.commit()
        return int(cur.lastrowid)

    def warnings(self, guild_id: int, user_id: int):
        return self.conn.execute(
            "SELECT * FROM warnings WHERE guild_id=? AND user_id=? ORDER BY id DESC LIMIT 20",
            (guild_id, user_id)).fetchall()

    def add_ticket(self, channel_id: int, guild_id: int, opener_id: int,
                   category: str = "General Support", subject: str = "", details: str = "") -> None:
        self.conn.execute(
            "INSERT INTO tickets(channel_id,guild_id,opener_id,status,category,subject,details) VALUES(?,?,?,'open',?,?,?)",
            (channel_id, guild_id, opener_id, category, subject, details))
        self.conn.commit()

    def open_ticket_for(self, guild_id: int, opener_id: int):
        return self.conn.execute(
            "SELECT * FROM tickets WHERE guild_id=? AND opener_id=? AND status='open' ORDER BY created_at DESC LIMIT 1",
            (guild_id, opener_id)).fetchone()

    def claim_ticket(self, channel_id: int, user_id: int | None) -> None:
        self.conn.execute("UPDATE tickets SET claimed_by=? WHERE channel_id=? AND status='open'", (user_id, channel_id))
        self.conn.commit()

    def ticket(self, channel_id: int):
        return self.conn.execute("SELECT * FROM tickets WHERE channel_id=?", (channel_id,)).fetchone()

    def close_ticket(self, channel_id: int) -> None:
        self.conn.execute("UPDATE tickets SET status='closed', closed_at=CURRENT_TIMESTAMP WHERE channel_id=?", (channel_id,))
        self.conn.commit()

    def record_anti_event(self, guild_id: int, executor_id: int, action: str, window: int) -> int:
        self.conn.execute(
            "INSERT INTO anti_nuke_events(guild_id,executor_id,action) VALUES(?,?,?)",
            (guild_id, executor_id, action))
        self.conn.execute(
            "DELETE FROM anti_nuke_events WHERE created_at < datetime('now', ?)",
            (f"-{max(1, window)} seconds",))
        self.conn.commit()
        row = self.conn.execute(
            "SELECT COUNT(*) n FROM anti_nuke_events WHERE guild_id=? AND executor_id=? AND created_at >= datetime('now', ?)",
            (guild_id, executor_id, f"-{max(1, window)} seconds")).fetchone()
        return int(row["n"])

    def add_partnership(self, guild_id: int, applicant_id: int, invite_url: str, description: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO partnerships(guild_id,applicant_id,invite_url,description) VALUES(?,?,?,?)",
            (guild_id, applicant_id, invite_url, description))
        self.conn.commit()
        return int(cur.lastrowid)

    def pending_partnerships(self, guild_id: int):
        return self.conn.execute(
            "SELECT * FROM partnerships WHERE guild_id=? AND status='pending' ORDER BY id DESC LIMIT 20",
            (guild_id,)).fetchall()

    def review_partnership(self, item_id: int, status: str, reviewer_id: int) -> None:
        self.conn.execute("UPDATE partnerships SET status=?, reviewer_id=? WHERE id=?",
                          (status, reviewer_id, item_id))
        self.conn.commit()

    def close(self):
        self.conn.close()
