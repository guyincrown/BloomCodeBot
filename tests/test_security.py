import unittest
from bloomcode_bot.security import redact_sensitive

class RedactionTests(unittest.TestCase):
    def test_secret_assignment_is_masked(self):
        self.assertIn("[REDACTED]", redact_sensitive("DISCORD_TOKEN=abc123456"))

    def test_github_token_is_masked(self):
        self.assertIn("[REDACTED_GITHUB_TOKEN]", redact_sensitive("ghp_" + "A" * 35))

    def test_url_secret_parameters_are_redacted(self):
        value = redact_sensitive("https://example.test/callback?access_token=supersecretvalue&state=ok")
        self.assertNotIn("supersecretvalue", value)
        self.assertIn("state=ok", value)

    def test_normal_text_is_preserved(self):
        self.assertEqual(redact_sensitive("Editing main.py"), "Editing main.py")

if __name__ == "__main__":
    unittest.main()
