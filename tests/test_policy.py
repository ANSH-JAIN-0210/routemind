import unittest
from routemind.policy import Model, Router, context
from routemind.replay import synthetic,evaluate,MODELS

class PolicyTests(unittest.TestCase):
    def setUp(self): self.r=Router(MODELS)
    def test_choose_cheapest_qualified(self):
        for _ in range(100):
            for m in MODELS: self.r.update("math",m.name,True)
        self.assertEqual(self.r.select("math")["model"],"small")
    def test_limits(self):
        self.assertEqual(self.r.select("general",budget=1)["model"],"small")
        self.assertEqual(self.r.select("general",max_latency=200)["model"],"small")
        with self.assertRaises(ValueError): self.r.select("general",budget=.1)
    def test_drift(self):
        for _ in range(100):
            self.r.update("code","small",True); self.r.update("code","medium",True)
        self.assertEqual(self.r.select("code")["model"],"small")
        for _ in range(100): self.r.update("code","small",False)
        self.assertEqual(self.r.select("code")["model"],"medium")
    def test_unknown_feedback(self):
        with self.assertRaises(ValueError): self.r.update("code","unknown",True)
    def test_context(self): self.assertEqual(context("debug a Python function"),"code")
    def test_replay_is_reproducible(self):
        rows=list(synthetic())
        a=evaluate(rows,MODELS,"adaptive"); b=evaluate(rows,MODELS,"adaptive")
        self.assertEqual(a,b); self.assertEqual(a[0]["overall"]["n"],1500)
    def test_oracle_upper_bound(self):
        rows=list(synthetic())
        self.assertGreaterEqual(evaluate(rows,MODELS,"oracle")[0]["overall"]["accuracy"],evaluate(rows,MODELS,"adaptive")[0]["overall"]["accuracy"])
    def test_incomplete_matrix(self):
        row=next(synthetic()); del row["outcomes"]["small"]
        with self.assertRaises(ValueError): evaluate([row],MODELS,"random")
    def test_budget(self):
        results,_=evaluate(list(synthetic()),MODELS,"adaptive",budget=3)
        self.assertEqual(results["overall"]["budget_overruns"],0)
if __name__=="__main__": unittest.main()
