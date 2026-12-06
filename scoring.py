"""Feasibility gates, reserve capacity test and transparent game scoring."""
from dataclasses import dataclass
from food import simulate
from levels import equipment_cost

@dataclass(frozen=True)
class Evaluation:
    passed: bool
    budget_ok: bool
    cost: float
    carnot_fraction: float
    reserve_factor: float
    multiplier: float
    points: float
    reserve_lower_bound: bool
    message: str

def evaluate(p,level,cycle,specs,initial_zones=None,placement_schedule=()):
    def trial(factor=1.):
        return simulate(cycle,level,specs,factor,initial_zones,placement_schedule)
    cost=equipment_cost(p,level)["total"]
    budget_ok=cost<=level.budget+1e-7
    if not cycle.ok:
        return Evaluation(False,budget_ok,cost,0.,0.,0.,0.,False,"Revise the cycle: "+" ".join(cycle.messages))
    fraction=cycle.COP/cycle.COP_carnot
    base=trial()
    if not base.passed:
        return Evaluation(False,budget_ok,cost,fraction,0.,0.,0.,False,"Original cooling challenge missed. Free retry available.")
    # Tested resolution: about 0.002 of baseline mass. Seed/settings unchanged.
    lo,hi=1.,8.
    limit=trial(hi).passed
    if limit: lo=hi
    else:
        for _ in range(12):
            mid=(lo+hi)/2
            if trial(mid).passed: lo=mid
            else: hi=mid
    multiplier=min(lo,2.)
    passed=budget_ok
    return Evaluation(passed,budget_ok,cost,fraction,lo,multiplier,
          100*fraction*multiplier if passed else 0.,limit,
          "Challenge passed!" if passed else "Cooling passed, but equipment exceeds the budget. Free retry available.")
