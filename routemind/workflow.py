"""Sequential workflow planning: exact Pareto pruning for bounded small DAG chains."""
from dataclasses import dataclass
from math import isfinite

@dataclass(frozen=True)
class Option:
    model:str
    cost:float
    latency_ms:float
    failure_bound:float
    def __post_init__(self):
        if (not self.model or not all(isfinite(x) and x>=0 for x in (self.cost,self.latency_ms,self.failure_bound))
                or self.failure_bound>1): raise ValueError("invalid option")


def plan(stages,budget,latency_ms,max_failure,max_states=20000):
    """Minimize total cost with additive latency and union-bound failure risk.

    Failure bounds must be calibrated conditional on the actual workload/path.
    No independence assumption; this is a plan, not a service guarantee.
    """
    if (not all(isfinite(x) and x>=0 for x in (budget,latency_ms,max_failure))
            or max_failure>1 or not 1<=len(stages)<=12 or not 1<=max_states<=20000):
        raise ValueError("invalid constraints")
    states=[(0.,0.,0.,())]
    for stage,options in stages:
        if not stage or not 1<=len(options)<=8: raise ValueError("invalid stage")
        if len({o.model for o in options})!=len(options): raise ValueError("duplicate model")
        next_states=[]
        for c,l,r,choices in states:
            for o in options:
                sc,sl,sr=c+o.cost,l+o.latency_ms,r+o.failure_bound
                if sc<=budget and sl<=latency_ms and sr<=max_failure:
                    next_states.append((sc,sl,sr,choices+((stage,o.model),)))
        if not next_states: raise ValueError("no feasible workflow")
        # Sort by cost then latency/risk; prune only genuinely dominated states.
        frontier=[]
        for cur in sorted(next_states):
            if not any(x[1]<=cur[1] and x[2]<=cur[2] for x in frontier):
                frontier.append(cur)
                if len(frontier)>max_states: raise ValueError("search frontier limit")
        states=frontier
    c,l,r,choices=min(states)
    return {"steps":[{"stage":s,"model":m} for s,m in choices],"estimated_cost":c,
            "estimated_latency_ms":l,"failure_union_bound":r}
