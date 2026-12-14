import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from bloomcode_bot.services.transcript_service import build_html_transcript

class HistoryChannel:
    name = "ticket-test"
    async def history(self, limit, oldest_first):
        yield SimpleNamespace(
            author=SimpleNamespace(__str__=lambda self: "<tester>"),
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            clean_content="hello <script>alert(1)</script>\nGITHUB_TOKEN=ghp_abcdefghijklmnopqrstuvwxyz123456",
            attachments=[SimpleNamespace(
                filename="report.txt",
                url="https://cdn.example.test/report.txt?access_token=verysecretvalue",
                size=3,
            )],
            embeds=[]
        )

class PanelChannel:
    name = "ticket-panel"
    async def history(self, limit, oldest_first):
        text = SimpleNamespace(content="Subject: editor crash")
        yield SimpleNamespace(author="bot", created_at=None, clean_content="", attachments=[], embeds=[],
                              components=[SimpleNamespace(children=[text])])

class TranscriptTests(unittest.IsolatedAsyncioTestCase):
    async def test_html_escapes_content_and_redacts_secret(self):
        result = await build_html_transcript(HistoryChannel())
        self.assertIn("&lt;script&gt;", result)
        self.assertNotIn("ghp_abcdefghijklmnopqrstuvwxyz123456", result)
        self.assertIn("[REDACTED]", result)
        self.assertIn("report.txt", result)
        self.assertNotIn("verysecretvalue", result)
        self.assertIn("<br>", result)

    async def test_component_text_is_included(self):
        self.assertIn("editor crash", await build_html_transcript(PanelChannel()))

if __name__ == "__main__":
    unittest.main()
