"""Seeded fixed scenarios, starting designs and fictional equipment prices."""
from dataclasses import dataclass, replace
import random
from thermo import Level, Params, props

@dataclass(frozen=True)
class FoodSpec:
    name: str
    mass: float
    cp: float                 # J/kg/K, illustrative educational food properties
    T_initial: float          # K
    UA: float                 # W/K, assumed lumped food-to-cabinet conductance
    cooked: bool = False

@dataclass(frozen=True)
class RoundGoal:
    level: int
    title: str
    prompt: str
    cooling_required: float  # J over one fictional hour
    max_power: float | None = None  # W

HOME_FOOD = (FoodSpec("Soup",1.5,3900.,333.15,4.,True),
             FoodSpec("Produce",3.,3800.,295.15,5.),
             FoodSpec("Drinks",2.,3900.,293.15,3.),
             FoodSpec("Cooked turkey",.8,3300.,333.15,2.8,True))
RESTAURANT_FOOD = (FoodSpec("Cooked turkey",25.,3300.,333.15,45.,True),
                   FoodSpec("Cooked rice",15.,3300.,333.15,30.,True),
                   FoodSpec("Produce",10.,3800.,295.15,18.))

def make_level(kind="home", seed=310):
    if kind not in ("home","restaurant"):
        raise ValueError("Choose home or restaurant")
    r=random.Random(seed)
    scale=1. if kind=="home" else 15.
    z=tuple(round(r.uniform(.1,1.8 if kind=="home" else 2.5),2) for _ in range(4))
    # Textbook simplification: adiabatic compressor/valve; heat exchangers
    # have their intended heat transfer only. Cabinet load remains separate.
    leaks=(0.,0.,0.,0.)
    lv=Level(name="Home refrigerator" if kind=="home" else "Restaurant refrigerator",
        T_ambient=295.15 if kind=="home" else 305.15,z=z,leaks=leaks,
        capacities=tuple((n,q*scale) for n,q in (("small",170.),("medium",255.),("large",340.))),
        A3=1e-5*scale,A4=1e-5*scale,
        area_bounds=(2e-6*scale,4e-5*scale),flow_bounds=(.0002*scale,.004*scale),
        budget=1000. if kind=="home" else 10000.,cabinet_UA=1. if kind=="home" else 6.,seed=seed)
    return lv, HOME_FOOD if kind=="home" else RESTAURANT_FOOD

def design_for(lv, capacity="small", T_cond=None, T_evap=268.15, superheat=3.):
    """A helpful starting design, not an optimization solution.
    Solves flow to target modest inlet superheat with the full first law.
    """
    from thermo import solve_cycle
    # Find the reference design using the original fixed package rating.  The
    # introductory learning mode then scales that same per-kilogram effect.
    solve_level=replace(lv,specific_cooling=None) if lv.specific_cooling is not None else lv
    tc=T_cond if T_cond is not None else lv.T_ambient+8.
    ph=props("P","T",tc,"Q",0,lv.fluid)
    pl=props("P","T",T_evap,"Q",0,lv.fluid)
    q=lv.cooling_rate(capacity)
    h3=props("H","T",tc-lv.subcool,"P",ph,lv.fluid)
    h1=props("H","T",T_evap+superheat,"P",pl,lv.fluid)
    md=(q+lv.leaks[2]+lv.leaks[3])/(h1-h3)
    scale=dict(lv.capacities)["small"]/170.
    p=Params(md,1e-5*scale,1e-5*scale,tc,ph-pl,capacity)
    # Refine with bisection on temperature at state 1. Opposite ends need not
    # be admissible game designs, but must solve as property states.
    lo,hi=md*.97,md*1.03
    for _ in range(35):
        mid=(lo+hi)/2
        c=solve_cycle(replace(p,m_dot=mid),solve_level)
        if not c.valid: raise ValueError("Starting design property solve failed: "+str(c.messages))
        if c.states[1].T > T_evap+superheat: lo=mid
        else: hi=mid
    p=replace(p,m_dot=(lo+hi)/2)
    check=solve_cycle(p,solve_level)
    if not check.ok:
        raise ValueError("No admissible starting design for these givens: "+" ".join(check.messages))
    return p

def make_learning_level(number, seed=310):
    """Two one-hour teaching rounds built on the same R-134a cycle."""
    if number not in (1,2):
        raise ValueError("Learning level must be 1 or 2")
    base,_=make_level("home",seed)
    reference=design_for(base)
    specific=base.cooling_rate(reference.capacity)/reference.m_dot
    level=replace(base,name=f"Learning level {number}",
                  duration=12600. if number==1 else 3600.,
                  specific_cooling=None if number==1 else specific,budget=2000.)
    if number==1:
        foods=(FoodSpec("Fine meats",8.,3300.,295.15,40.),
               FoodSpec("Fine cheeses",6.,3000.,295.15,35.),
               FoodSpec("Water bottles",24.,4200.,295.15,50.))
        goal=RoundGoal(1,"Level 1 • Meet the charcuterie load",
            "Cool the fine meats, cheeses, and restocked water to 41°F or below during Taylor's 3.5-hour show.",
            2_700_000.)
    else:
        foods=(FoodSpec("Soup",1.5,3900.,333.15,4.,True),
               FoodSpec("Juice boxes",5.,3900.,295.15,8.))
        goal=RoundGoal(2,"Level 2 • Cool within a power limit",
            "Deliver enough cooling in one hour without exceeding the compressor power limit. Mass flow helps cooling, but component settings must improve efficiency.",
            850_000.,45.)
    return level,foods,goal

def equipment_cost(p,lv):
    """Game credits, NOT dollars or real quotations. Revisions/retries are free.
    Cost depends on design-rated flow, port sizes and evaporator selection.
    """
    scale=dict(lv.capacities)["small"]/170.
    base=lv.budget*.30
    compressor=lv.budget*.13*(p.m_dot/(.001*scale))
    ports=lv.budget*.035*((p.A_in+p.A_out)/(1e-5*scale))
    evaporator=lv.budget*{"small":.10,"medium":.18,"large":.27}[p.capacity]
    return {"base":base,"compressor":compressor,"ports":ports,"evaporator":evaporator,
            "total":base+compressor+ports+evaporator}
