from django.test import SimpleTestCase

from config.monitoring import _scrub


class ScrubTest(SimpleTestCase):
    def test_personal_data_removed(self):
        ev = {
            "request": {"url": "https://api.x.by/api/public/c/Ab12Cd34/answer?email=a@b.by", "data": {"answer": "секрет"},
                        "cookies": {"s": "1"}, "headers": {"Authorization": "Bearer x", "User-Agent": "UA"}},
            "transaction": "/api/public/me/tok123/help",
            "user": {"email": "a@b.by"},
            "exception": {"values": [{"stacktrace": {"frames": [{"vars": {"password": "1"}}]}}]},
        }
        out = _scrub(ev, {})
        self.assertNotIn("data", out["request"])
        self.assertNotIn("Ab12Cd34", out["request"]["url"])
        self.assertNotIn("email", out["request"]["url"])
        self.assertEqual(out["request"]["headers"], {"User-Agent": "UA"})
        self.assertNotIn("tok123", out["transaction"])
        self.assertNotIn("user", out)
        self.assertNotIn("vars", out["exception"]["values"][0]["stacktrace"]["frames"][0])
