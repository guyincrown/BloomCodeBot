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
        self.db.set_config(123, welcome_channel_id=456, automod_enabled=0)
        cfg = self.db.config(123)
        self.assertEqual(cfg["welcome_channel_id"], 456)
        self.assertEqual(cfg["automod_enabled"], 0)

    def test_warning_records(self):
        warning_id = self.db.add_warning(1, 2, 3, "test")
        rows = self.db.warnings(1, 2)
        self.assertEqual(rows[0]["id"], warning_id)
        self.assertEqual(rows[0]["reason"], "test")

    def test_ticket_lifecycle(self):
        self.db.add_ticket(10, 1, 2)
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
