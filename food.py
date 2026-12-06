"""Transient lumped food model driven by a quasi-steady refrigerant cycle.
Fixed 4 C cabinet is an ideal controlled air node: finite food UA limits heat
transfer; rated evaporator capacity limits total removal. Air pull-down and
bacterial growth are not modeled. An overload caps removal; food cooling slows.
"""
from dataclasses import dataclass, field
import math

# Illustrative conductance multipliers, not measured refrigerator airflow.
# The energy cap below prevents placement from creating refrigeration capacity.
ZONE_FACTORS={'normal':1., 'boost':1.35, 'door':.8, 'blocked':.65}

@dataclass
class Food:
    spec: object
    mass: float
    T: float
    start57: float | None = None
    reach21: float | None = None
    reach5: float | None = None
    failed: bool = False

@dataclass
class FoodRun:
    level: object
    cycle: object
    specs: tuple
    factor: float = 1.
    foods: list = field(init=False)
    time: float = 0.
    electrical_energy: float = 0.
    cooling_energy: float = 0.
    history: list = field(default_factory=list)
    initial_zones: tuple | None = None
    placement_schedule: tuple = ()
    zones: list = field(init=False)
    moves: list = field(default_factory=list)
    schedule_index: int = 0
    def __post_init__(self):
        if not math.isfinite(self.factor) or self.factor<=0: raise ValueError("Mass factor must be positive")
        if not self.cycle.ok: raise ValueError("An admissible cycle is required for a food test")
        self.zones=list(self.initial_zones or ('normal',)*len(self.specs))
        if len(self.zones)!=len(self.specs) or any(z not in ZONE_FACTORS for z in self.zones):
            raise ValueError('One valid zone is required per food')
        self.initial_zones=tuple(self.zones)
        self.placement_schedule=tuple(sorted(self.placement_schedule,key=lambda e:e[0]))
        self.foods=[Food(s,s.mass*self.factor,s.T_initial,
                    0. if s.cooked and 278.15<s.T_initial<=330.15 else None,
                    0. if s.T_initial<=294.15 else None,
                    0. if s.T_initial<=278.15 else None) for s in self.specs]
        self.history.append((0.,*[f.T for f in self.foods]))
    def move(self,index,zone,record=True):
        if zone not in ZONE_FACTORS: raise ValueError('Unknown cooling zone')
        if self.zones[index]==zone: return
        self.zones[index]=zone
        if record: self.moves.append((self.time,index,zone))
    def step(self, seconds):
        if not math.isfinite(seconds) or seconds<0: raise ValueError("Time step must be nonnegative")
        # Small fixed substeps make deadline evaluation independent of playback.
        remaining=min(seconds,max(0.,self.level.duration-self.time))
        while remaining>1e-8:
            while self.schedule_index<len(self.placement_schedule) and self.placement_schedule[self.schedule_index][0]<=self.time+1e-7:
                _,index,zone=self.placement_schedule[self.schedule_index]
                self.move(index,zone,record=False)
                self.schedule_index+=1
            dt=min(10.,remaining)
            if self.schedule_index<len(self.placement_schedule):
                dt=min(dt,self.placement_schedule[self.schedule_index][0]-self.time)
            self._step(dt)
            remaining-=dt
    def _step(self,dt):
        air=self.level.T_cabinet
        leak=max(0.,self.level.cabinet_UA*(self.level.T_ambient-air))
        available=max(0.,self.cycle.Q_evap-leak)
        airflow=.7 if 'blocked' in self.zones else 1.
        requested=[max(0.,f.mass*f.spec.cp*(f.T-air)*
                   (-math.expm1(-f.spec.UA*ZONE_FACTORS[z]*airflow*dt/(f.mass*f.spec.cp)))) for f,z in zip(self.foods,self.zones)]
        total=sum(requested)
        fraction=min(1.,available*dt/total) if total else 0.
        removed=0.
        for f,request in zip(self.foods,requested):
            old=f.T
            energy=request*fraction
            f.T=max(air,old-energy/(f.mass*f.spec.cp))
            removed+=energy
            def crossing(threshold):
                return self.time+dt*(old-threshold)/(old-f.T) if old>threshold>=f.T else None
            if f.spec.cooked and f.start57 is None:
                f.start57=crossing(330.15)
            if f.reach21 is None: f.reach21=crossing(294.15)
            if f.reach5 is None: f.reach5=crossing(278.15)
            if f.spec.cooked and f.start57 is not None:
                if ((f.reach21 is None and self.time+dt-f.start57>7200.+1e-6) or
                    (f.reach21 is not None and f.reach21-f.start57>7200.+1e-6) or
                    (f.reach5 is None and self.time+dt-f.start57>21600.+1e-6) or
                    (f.reach5 is not None and f.reach5-f.start57>21600.+1e-6)):
                    f.failed=True
        # Compressor cycles off when the full rating is not needed.
        cooling=min(self.cycle.Q_evap*dt,leak*dt+removed)
        self.cooling_energy+=cooling
        self.electrical_energy+=cooling/self.cycle.COP
        self.time+=dt
        if self.time>=self.level.duration-1e-7:
            for f in self.foods:
                if f.reach5 is None: f.failed=True
        self.history.append((self.time,*[f.T for f in self.foods]))
    @property
    def passed(self):
        # All food must reach 5 C by end of the assigned run. Cooked-food
        # checkpoints must ALSO pass; whole produce has only a game target.
        return (self.time>=self.level.duration-1e-6 and
                self.cycle.Q_evap>self.level.cabinet_UA*(self.level.T_ambient-self.level.T_cabinet) and
                all(not f.failed and f.reach5 is not None for f in self.foods))

def simulate(cycle,level,specs,factor=1.,initial_zones=None,placement_schedule=()):
    run=FoodRun(level,cycle,specs,factor,initial_zones=initial_zones,placement_schedule=placement_schedule)
    run.step(level.duration)
    return run
