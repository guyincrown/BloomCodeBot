import tempfile
import unittest
from pathlib import Path
from bloomcode_bot.db import Database

class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "test.sqlite3")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_config_defaults_and_updates(self):
        cfg = self.db.config(123)
        self.assertEqual(cfg["guild_id"], 123)
        self.assertEqual(cfg["anti_nuke_enabled"], 0)
        self.db.set_config(123, welcome_channel_id=456, feedback_channel_id=789, showcase_channel_id=321, automod_enabled=0)
        cfg = self.db.config(123)
        self.assertEqual(cfg["welcome_channel_id"], 456)
        self.assertEqual(cfg["feedback_channel_id"], 789)
        self.assertEqual(cfg["showcase_channel_id"], 321)
        self.assertEqual(cfg["automod_enabled"], 0)

    def test_trusted_executor_and_protection_snapshot(self):
        self.db.set_trusted(1, 22, 33)
        self.assertTrue(self.db.is_trusted(1, 22))
        self.assertFalse(self.db.is_trusted(1, 23))
        self.db.set_snapshot(1, "role", 44, {"name": "Support", "members": [55]})
        self.assertEqual(self.db.snapshot(1, "role", 44)["members"], [55])
        self.assertEqual(self.db.record_anti_event(1, 22, "channel_delete", 12, audit_id=1, target_id=99), 1)
        self.assertEqual(self.db.record_anti_event(1, 22, "role_delete", 12, audit_id=2, target_id=100), 1)
        self.assertEqual(self.db.record_anti_event(1, 22, "channel_delete", 12, audit_id=3, target_id=101), 2)
        targets = [row["target_id"] for row in self.db.recent_anti_events(1, 22, "channel_delete", 12)]
        self.assertEqual(set(targets), {99, 101})

    def test_warning_records(self):
        warning_id = self.db.add_warning(1, 2, 3, "test")
        rows = self.db.warnings(1, 2)
        self.assertEqual(rows[0]["id"], warning_id)
        self.assertEqual(rows[0]["reason"], "test")

    def test_ticket_lifecycle(self):
        self.assertTrue(self.db.add_ticket(10, 1, 2))
        self.assertEqual(self.db.ticket(10)["status"], "open")
        self.assertFalse(self.db.add_ticket(11, 1, 2))
        self.assertTrue(self.db.begin_close_ticket(10))
        self.assertEqual(self.db.ticket(10)["status"], "closing")
        self.db.reopen_ticket(10)
        self.assertEqual(self.db.ticket(10)["status"], "open")
        self.db.close_ticket(10)
        self.assertEqual(self.db.ticket(10)["status"], "closed")

    def test_partnership_review(self):
        item_id = self.db.add_partnership(1, 2, "https://discord.gg/abc", "A dev community")
        self.assertEqual(len(self.db.pending_partnerships(1)), 1)
        self.db.review_partnership(item_id, "approve", 3)
        self.assertEqual(len(self.db.pending_partnerships(1)), 0)

if __name__ == "__main__":
    unittest.main()

class TicketMetadataTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.temp.name) / "tickets.sqlite3")

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def test_ticket_metadata_claim_and_open_lookup(self):
        self.db.add_ticket(1001, 2001, 3001, "Bug Report", "Editor crash", "Steps to reproduce")
        row = self.db.open_ticket_for(2001, 3001)
        self.assertEqual(row["category"], "Bug Report")
        self.assertEqual(row["subject"], "Editor crash")
        self.assertIsNone(row["claimed_by"])
        self.db.claim_ticket(1001, 4001)
        self.assertEqual(self.db.ticket(1001)["claimed_by"], 4001)
        self.db.close_ticket(1001)
        self.assertIsNone(self.db.open_ticket_for(2001, 3001))
        self.assertIsNotNone(self.db.ticket(1001)["closed_at"])

class LegacyMigrationTests(unittest.TestCase):
    def test_additive_migration_preserves_legacy_ticket_rows(self):
        tmp = tempfile.TemporaryDirectory()
        path = Path(tmp.name) / "legacy.sqlite3"
        import sqlite3
        conn = sqlite3.connect(path)
        conn.executescript("""
            CREATE TABLE guild_config (guild_id INTEGER PRIMARY KEY, welcome_channel_id INTEGER, goodbye_channel_id INTEGER, log_channel_id INTEGER, autorole_id INTEGER, ticket_category_id INTEGER, ticket_staff_role_id INTEGER, ticket_transcript_channel_id INTEGER, anti_nuke_enabled INTEGER NOT NULL DEFAULT 0, anti_nuke_threshold INTEGER NOT NULL DEFAULT 3, anti_nuke_window INTEGER NOT NULL DEFAULT 12, anti_nuke_action TEXT NOT NULL DEFAULT 'timeout', automod_enabled INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE tickets (channel_id INTEGER PRIMARY KEY, guild_id INTEGER NOT NULL, opener_id INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            INSERT INTO tickets(channel_id,guild_id,opener_id) VALUES(11,22,33);
        """)
        conn.commit(); conn.close()
        db = Database(path)
        try:
            row = db.ticket(11)
            self.assertEqual(row["opener_id"], 33)
            self.assertIn("claimed_by", row.keys())
            db.set_config(22, feedback_channel_id=44, showcase_channel_id=45)
            self.assertEqual(db.config(22)["feedback_channel_id"], 44)
            self.assertEqual(db.config(22)["showcase_channel_id"], 45)
        finally:
            db.close(); tmp.cleanup()
