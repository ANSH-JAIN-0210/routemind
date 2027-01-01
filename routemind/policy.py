"""Cost-constrained contextual routing using discounted Beta evidence."""
from dataclasses import dataclass
from math import sqrt, isfinite
from typing import Sequence
import re

@dataclass(frozen=True)
class Model:
    name: str
    cost: float  # conservative estimated request cost in consistent units
    latency_ms: float
    def __post_init__(self):
        if not self.name or not all(isfinite(x) and x >= 0 for x in (self.cost,self.latency_ms)):
            raise ValueError("invalid model")

@dataclass
class Evidence:
    good: float = 0
    bad: float = 0
    def update(self, success: bool, decay: float):
        self.good = self.good * decay + int(success)
        self.bad = self.bad * decay + int(not success)
    def estimate(self):
        a, b = self.good + 1, self.bad + 1
        return a/(a+b), sqrt(a*b/((a+b)**2*(a+b+1)))

def context(prompt: str) -> str:
    p = prompt.lower()
    if re.search(r"\b(code|python|javascript|sql|debug|function|algorithm)\b", p):
        return "code"
    if re.search(r"\b(calculate|equation|math|solve|probability|prove)\b", p):
        return "math"
    if len(p.split()) > 80 or re.search(r"\b(compare|analyze|explain|reason|design)\b", p):
        return "reasoning"
    return "general"

class Router:
    def __init__(self, models: Sequence[Model], floor=.75, decay=.98, z=1.0):
        if not models or len({m.name for m in models}) != len(models):
            raise ValueError("models must be unique and nonempty")
        if not (0 <= floor <= 1 and 0 < decay <= 1 and z >= 0):
            raise ValueError("invalid policy parameters")
        self.models = tuple(models)
        self.floor, self.decay, self.z = floor, decay, z
        self.evidence: dict[tuple[str,str], Evidence] = {}
    def stats(self, group, model):
        return self.evidence.setdefault((group,model), Evidence())
    def update(self, group, model, success):
        if model not in {m.name for m in self.models} or type(success) is not bool:
            raise ValueError("invalid feedback")
        self.stats(group, model).update(success,self.decay)
    def select(self, group, budget=float("inf"), max_latency=float("inf"), exclude=()):
        if budget < 0 or max_latency < 0:
            raise ValueError("negative constraint")
        candidates = [m for m in self.models if m.cost <= budget and m.latency_ms <= max_latency and m.name not in exclude]
        if not candidates:
            raise ValueError("no eligible model")
        ranked = []
        for m in candidates:
            mean, sd = self.stats(group,m.name).estimate()
            ranked.append((m, mean, max(0,mean-self.z*sd)))
        passed = [r for r in ranked if r[2] >= self.floor]
        if passed:
            m, mean, lower = min(passed,key=lambda r:(r[0].cost,r[0].latency_ms,r[0].name))
            reason = "quality_floor_met"
        else:
            m, mean, lower = max(ranked,key=lambda r:(r[2],r[1],-r[0].cost,r[0].name))
            reason = "best_available_below_floor"
        return {"model":m.name,"confidence":mean,"lower_score":lower,"reason":reason,"estimated_cost":m.cost,"estimated_latency_ms":m.latency_ms}
