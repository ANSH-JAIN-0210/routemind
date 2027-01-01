import importlib.util
import unittest

@unittest.skipUnless(importlib.util.find_spec("fastapi") and importlib.util.find_spec("httpx"),"HTTP tests need optional deps")
class DemoTests(unittest.TestCase):
    def test_public_demo_endpoints(self):
        from fastapi.testclient import TestClient
        from routemind.demo import app
        c=TestClient(app)
        self.assertIn("Routing Time Machine",c.get("/").text)
        self.assertEqual(c.get("/health").json()["version"],"1.0.0")
        self.assertFalse(c.get("/health").json()["provider_calls"])
        self.assertEqual(c.get("/api/benchmarks").json()["migration"]["held_out_rows"],50000)
        self.assertEqual(c.get("/api/workflow?budget=6&latency=1900&risk=.15").status_code,200)
        self.assertEqual(c.get("/api/workflow?budget=0&latency=300&risk=.02").status_code,422)
        self.assertEqual(c.get("/api/shadow?budget=1&calls=6").status_code,200)
        self.assertEqual(c.get("/route").status_code,404)
