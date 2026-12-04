import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import send_dm

TOKEN = "test-token-not-real"


class SendDmTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.replies = {"conversations.open": {"ok": True, "channel": {"id": "D123"}},
                        "chat.postMessage": {"ok": True, "ts": "1.2"}}

    def api(self, method, token, payload):
        self.calls.append((method, token, payload))
        return self.replies[method]

    def test_sends_text_unchanged_to_derek_only(self):
        text = ":ihsmk_knight: *IRONDALE WINTER GUARD* :ihsmk_knight:\n<https://x|Update>"
        self.assertEqual(send_dm.send(text, TOKEN, api=self.api), "1.2")
        self.assertEqual(self.calls, [
            ("conversations.open", TOKEN, {"users": "U03FHQD6MBN"}),
            ("chat.postMessage", TOKEN, {"channel": "D123", "text": text,
                                         "unfurl_links": False, "unfurl_media": False}),
        ])

    def test_slack_refusal_raises_without_showing_the_token(self):
        self.replies["chat.postMessage"] = {"ok": False, "error": "invalid_auth"}
        with self.assertRaises(send_dm.SendError) as caught:
            send_dm.send("hi", TOKEN, api=self.api)
        self.assertIn("invalid_auth", str(caught.exception))
        self.assertNotIn(TOKEN, str(caught.exception))

    def test_missing_token_sends_nothing(self):
        with self.assertRaises(send_dm.SendError):
            send_dm.send("hi", "", api=self.api)
        self.assertEqual(self.calls, [])

    def test_empty_message_sends_nothing(self):
        with self.assertRaises(send_dm.SendError):
            send_dm.send("  \n", TOKEN, api=self.api)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
