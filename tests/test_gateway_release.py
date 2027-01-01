import importlib.util
import json
import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from routemind.release import Contract, Pair, audit, Ledger

@unittest.skipUnless(importlib.util.find_spec("fastapi") and importlib.util.find_spec("httpx"),
                     "optional HTTP gateway test needs fastapi and httpx")
class GatewayReleaseTests(unittest.TestCase):
    def test_release_plan_and_rollback(self):
        from fastapi.testclient import TestClient
        from routemind import gateway
        c=Contract(("code",),max_quality_loss=.15,min_pairs=100,monitor_window=100)
        b={"code":"strong"}; a={"code":"cheap"}
        report=audit(c,b,a,[Pair(str(i),"code","strong","cheap",True,True,1,.1) for i in range(500)])
        with tempfile.TemporaryDirectory() as d:
            db=str(Path(d)/"ledger.sqlite")
            ledger=Ledger(db); rid=ledger.install(report)
            env={"ROUTEMIND_KEY":"test-only-key","ROUTEMIND_RELEASE_ID":rid,
                 "ROUTEMIND_RELEASE_DB":db,"ROUTEMIND_ENABLE_LIVE":"0",
                 "ROUTEMIND_MODELS":json.dumps([{"name":"strong","cost":1,"latency_ms":100},
                                               {"name":"cheap","cost":.1,"latency_ms":100}])}
            with patch.dict(os.environ,env), patch.object(gateway,"router",None):
                client=TestClient(gateway.app)
                h={"Authorization":"Bearer test-only-key"}
                payload={"prompt":"debug Python code","max_estimated_cost":1,"max_estimated_latency_ms":200}
                self.assertEqual(client.post("/route",json=payload).status_code,401)
                r=client.post("/route",json=payload,headers=h)
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.json()["mode"],"plan_only")
                self.assertEqual(r.json()["decision"]["model"],"cheap")
                for i in range(100):
                    ledger.observe(rid,Pair(f"s{i}","code","strong","cheap",True,False,1,.1))
                self.assertEqual(client.post("/route",json=payload,headers=h).json()["decision"]["model"],"strong")
                self.assertEqual(client.post("/route",json=dict(payload,max_estimated_cost=.1),headers=h).status_code,422)
                self.assertEqual(client.post("/route",json=dict(payload,prompt="Hello"),headers=h).status_code,422)
