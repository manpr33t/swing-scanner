import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from swing_scanner.server import Poller, make_server


class TestPoller(unittest.TestCase):
    def test_demo_refresh_and_watchlist(self):
        poller = Poller(["SHOP.TO", "RY.TO"], demo=True, interval=5)
        snap = poller.refresh()
        self.assertEqual(len(snap["results"]), 2)
        self.assertTrue(snap["updated_at"])
        # Demo ticks move prices between polls.
        first = {r["symbol"]: r["close"] for r in snap["results"]}
        for _ in range(5):
            snap = poller.refresh()
        moved = {r["symbol"]: r["close"] for r in snap["results"]}
        self.assertNotEqual(first, moved)

        poller.add_symbol("aapl")
        self.assertIn("AAPL", poller.symbols)
        self.assertTrue(poller.remove_symbol("AAPL"))
        self.assertFalse(poller.remove_symbol("AAPL"))
        with self.assertRaises(ValueError):
            poller.add_symbol("bad symbol!")


class TestHttpApi(unittest.TestCase):
    def setUp(self):
        self.poller = Poller(["SHOP.TO"], demo=True, interval=5)
        self.poller.refresh()
        self.server = make_server("127.0.0.1", 0, self.poller)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.poller.stop()
        self.server.shutdown()
        self.server.server_close()

    def _get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}",
                                    timeout=5) as resp:
            return resp.status, resp.read().decode()

    def test_dashboard_and_api(self):
        status, html = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("Swing Scanner", html)
        self.assertIn("EventSource", html)

        status, body = self._get("/api/scan")
        data = json.loads(body)
        self.assertEqual(data["results"][0]["symbol"], "SHOP.TO")

        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/tickers",
            data=json.dumps({"symbol": "TD.TO"}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=5) as resp:
            self.assertEqual(resp.status, 201)
            self.assertIn("TD.TO", json.loads(resp.read())["symbols"])


if __name__ == "__main__":
    unittest.main()
