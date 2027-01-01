import unittest
from routemind.optimizer import optimize, compare, shadow_plan
from routemind.release import Contract
from routemind.workflow import Option,plan
from routemind.resilience import Breaker

def cohort(prefix,n=800):
    return [{"id":f"{prefix}-{i}","group":"code","outcomes":{
        "a":{"success":True,"cost":1},"b":{"success":True,"cost":.1}}} for i in range(n)]

class V1Tests(unittest.TestCase):
    def test_optimize(self):
        r=optimize(cohort("c"),cohort("a"),cohort("t"),Contract(("code",),max_quality_loss=.15,min_pairs=100),{"code":"a"})
        self.assertEqual(r["release"]["approved"]["code"],"b")
        self.assertAlmostEqual(r["gated"]["__overall__"]["cost_saving"],.9)
    def test_leakage(self):
        with self.assertRaises(ValueError):optimize(cohort("c"),cohort("c"),cohort("t"),Contract(("code",)),{"code":"a"})
    def test_quality_debt(self):
        rows=cohort("c",2);rows[0]["outcomes"]["b"]["success"]=False
        r=compare(rows,{"code":"a"},{"code":"b"})
        self.assertEqual(r["code"]["quality_debt"],.5)
    def test_shadow_budget(self):
        r=shadow_plan([("code","a",.3,2),("math","b",.2,1),("general","c",.2,1)],.4,4)
        self.assertLessEqual(r["estimated_cost"],.4);self.assertLessEqual(r["calls"],4)
    def test_workflow(self):
        options=[Option("small",1,100,.2),Option("large",3,300,.03)]
        r=plan([("extract",options),("reason",options)],6,600,.1)
        self.assertEqual([s["model"] for s in r["steps"]],["large","large"])
        with self.assertRaises(ValueError):plan([("extract",options),("reason",options)],4,600,.1)
    def test_breaker(self):
        clock=[0]; b=Breaker(2,10,lambda:clock[0])
        self.assertTrue(b.acquire("a"));b.complete("a",False)
        self.assertTrue(b.acquire("a"));b.complete("a",False)
        self.assertFalse(b.acquire("a"));clock[0]=11
        self.assertTrue(b.acquire("a"));self.assertFalse(b.acquire("a"));b.complete("a",True)
        self.assertTrue(b.acquire("a"))
