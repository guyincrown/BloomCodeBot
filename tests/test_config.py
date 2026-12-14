import os
import unittest
from unittest.mock import patch

from bloomcode_bot.config import Config


class ConfigTests(unittest.TestCase):
    def test_load_requires_token(self):
        with patch.dict(os.environ, {"DISCORD_TOKEN": "", "GUILD_ID": "", "LOG_LEVEL": "INFO"}, clear=False):
            with self.assertRaisesRegex(RuntimeError, "DISCORD_TOKEN"):
                Config.load()

    def test_load_valid_configuration(self):
        values = {"DISCORD_TOKEN": "test-token", "GUILD_ID": "123456789", "LOG_LEVEL": "warning"}
        with patch.dict(os.environ, values, clear=False):
            config = Config.load()
        self.assertEqual(config.token, "test-token")
        self.assertEqual(config.guild_id, 123456789)
        self.assertEqual(config.log_level, "WARNING")

    def test_rejects_invalid_guild_id(self):
        values = {"DISCORD_TOKEN": "test-token", "GUILD_ID": "-1", "LOG_LEVEL": "INFO"}
        with patch.dict(os.environ, values, clear=False):
            with self.assertRaisesRegex(RuntimeError, "positive numeric"):
                Config.load()

    def test_rejects_invalid_log_level(self):
        values = {"DISCORD_TOKEN": "test-token", "GUILD_ID": "", "LOG_LEVEL": "LOUD"}
        with patch.dict(os.environ, values, clear=False):
            with self.assertRaisesRegex(RuntimeError, "LOG_LEVEL"):
                Config.load()


if __name__ == "__main__":
    unittest.main()
