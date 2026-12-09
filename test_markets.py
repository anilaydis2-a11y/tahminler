import unittest
from markets import predict


class MarketEngineTests(unittest.TestCase):
    def setUp(self):
        self.history = []
        from datetime import date, timedelta
        for i in range(30):
            self.history.append({
                "date": date(2026, 1, 1) + timedelta(days=i),
                "home": "Home FC" if i % 2 == 0 else "Other FC",
                "away": "Away FC" if i % 2 == 0 else "Other Away",
                "hg": 2 if i % 3 else 1, "ag": 1 if i % 4 else 2,
                "hh": 1, "ah": 0, "hc": 6, "ac": 4, "season": "2526"
            })

    def test_all_markets_are_returned(self):
        result = predict(self.history, {"home": "Home FC", "away": "Away FC"})
        self.assertIsNotNone(result)
        for key in ("1x2", "ou", "btts", "htft", "ah", "corners"):
            self.assertIn(key, result)
        self.assertAlmostEqual(sum(result["1x2"].values()), 1.0, places=6)
        self.assertAlmostEqual(sum(result["htft"].values()), 1.0, places=6)
        self.assertAlmostEqual(result["corners"]["over_9_5"] + result["corners"]["under_9_5"], 1.0, places=6)

    def test_insufficient_team_history_returns_none(self):
        self.assertIsNone(predict(self.history[:2], {"home": "Home FC", "away": "Away FC"}))


if __name__ == "__main__":
    unittest.main()
