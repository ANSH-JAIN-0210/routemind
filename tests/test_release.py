import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from routemind.release import Contract, Pair, audit, Ledger

class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.c=Contract(("common","critical"),max_quality_loss=.15,min_pairs=100,
                        monitor_window=100,max_monitor_windows=2)
        self.b={s:"strong" for s in self.c.slices}
        self.a={s:"cheap" for s in self.c.slices}
        self.pairs=[Pair(f"{s}-{i}",s,"strong","cheap",True,s=="common",1,.1)
                    for s in self.c.slices for i in range(1000)]
        self.report=audit(self.c,self.b,self.a,self.pairs)
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"ledger.sqlite"
        self.l=Ledger(self.path)
        self.rid=self.l.install(self.report)

    def pair(self,i,success=False):
        return Pair(f"monitor-{i}","common","strong","cheap",True,success,1,.1)

    def test_slice_gate(self):
        self.assertEqual(self.report["approved"],{"common":"cheap","critical":"strong"})
        self.assertTrue(self.report["enabled"])
        self.assertEqual(self.report["slices"]["critical"]["reason"],"quality_bound_failed")

    def test_missing_slice(self):
        r=audit(self.c,self.b,self.a,self.pairs[:1000])
        self.assertEqual(r["approved"]["critical"],"strong")
        self.assertEqual(r["slices"]["critical"]["reason"],"insufficient_pairs")

    def test_duplicate_and_wrong_route(self):
        with self.assertRaises(ValueError): audit(self.c,self.b,self.a,[self.pairs[0]]*2)
        with self.assertRaises(ValueError): audit(self.c,self.b,self.a,[Pair("x","common","wrong","cheap",True,True,1,.1)])

    def test_tamper(self):
        with self.assertRaises(ValueError): self.l.install(dict(self.report,enabled=False))

    def test_drift_revoke_and_reinstall(self):
        for i in range(100): self.l.observe(self.rid,self.pair(i))
        fresh=Ledger(self.path)
        self.assertEqual(fresh.decide(self.rid,"common")["reason"],"drift_rollback")
        fresh.install(self.report)
        self.assertEqual(fresh.decide(self.rid,"common")["model"],"strong")

    def test_idempotency_conflict(self):
        self.assertEqual(self.l.observe(self.rid,self.pair(1)),"approved")
        self.assertEqual(self.l.observe(self.rid,self.pair(1)),"duplicate")
        with self.assertRaises(ValueError): self.l.observe(self.rid,self.pair(1,True))

    def test_horizon_expiry(self):
        for i in range(200): self.l.observe(self.rid,self.pair(i,True))
        self.assertEqual(self.l.decide(self.rid,"common")["reason"],"audit_expired")

    def test_threaded_duplicate(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            out=list(pool.map(lambda _:self.l.observe(self.rid,self.pair(1)),range(24)))
        self.assertEqual(out.count("approved"),1)
        self.assertEqual(out.count("duplicate"),23)

    def test_unknown_slice(self):
        with self.assertRaises(ValueError): self.l.decide(self.rid,"unknown")

    def test_aggregate_cost_gate(self):
        c=Contract(self.c.slices,max_quality_loss=.15,min_cost_saving=.6,min_pairs=100)
        r=audit(c,self.b,self.a,self.pairs)
        self.assertEqual(r["approved"],self.b)
        self.assertFalse(r["enabled"])

if __name__=="__main__": unittest.main()
