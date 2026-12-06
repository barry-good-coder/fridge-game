"""Four-component SSSF model. SI units; positive Q enters, positive W leaves.
Each connection has one P,h,V,z shared by adjoining components. Compressor
port transitions are included in adjoining heat exchanger control volumes.
Compressor efficiency is an empirical STATIC enthalpy-rise closure; shaft work
then follows the full first law. This is not a compressor performance map.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional
import math
try:
    from CoolProp.CoolProp import PropsSI as _COOLPROP
except ImportError:
    _COOLPROP = None
_backend = _COOLPROP
G = 9.80665
COMPONENTS = ("compressor", "condenser", "valve", "evaporator")
def set_backend(fn):
    global _backend
    _backend = fn
def props(*args):
    if _backend is None:
        raise ImportError("Install CoolProp: python -m pip install CoolProp")
    return _backend(*args)

@dataclass(frozen=True)
class Params:
    m_dot: float = 0.001
    A_in: float = 1e-5
    A_out: float = 1e-5
    T_cond: float = 303.15
    dP_valve: float = 530000.0
    capacity: str = "small"

@dataclass(frozen=True)
class Level:
    name: str = "Home refrigerator"
    fluid: str = "R134a"
    T_cabinet: float = 277.15
    T_ambient: float = 295.15
    eta_s: float = 0.75
    subcool: float = 3.0
    # Four shared connection elevations: compressor inlet, exit, condenser exit,
    # valve exit. Heat exchanger volumes include any port-area transitions.
    z: tuple = (0.25, 0.50, 1.25, 1.0)
    A3: float = 1e-5
    A4: float = 1e-5
    # Optional extra signed heat rates, ordered as COMPONENTS.
    # Default scenarios set all to zero; compressor and valve are adiabatic.
    # Condenser's useful rejection and evaporator's useful cooling are separate.
    leaks: tuple = (0.0, 0.0, 0.0, 0.0)
    capacities: tuple = (("small", 170.0), ("medium", 255.0), ("large", 340.0))
    V_in_max: float = 40.0
    V_out_max: float = 40.0
    V_other_max: float = 40.0
    T_discharge_max: float = 393.15
    dT_min: float = 1.0
    area_bounds: tuple = (2e-6, 4e-5)
    flow_bounds: tuple = (0.0002, 0.004)
    budget: float = 1000.0
    cabinet_UA: float = 1.0
    duration: float = 21600.0
    seed: int = 310
    # Introductory levels hold the refrigerating effect per kilogram fixed so
    # Qdot_L = mdot*q_specific.  None preserves the equipment-package model.
    specific_cooling: Optional[float] = None
    def cooling_rate(self, choice):
        return dict(self.capacities)[choice]

@dataclass
class State:
    name: str
    P: float
    h: float
    T: float
    s: float
    v: float
    region: str
    x: Optional[float] = None
    dT_sub: Optional[float] = None
    dT_sup: Optional[float] = None
    V: float = 0.0
    z: float = 0.0
    A: float = 0.0
    @property
    def total_h(self):
        return self.h + self.V**2/2 + G*self.z

@dataclass
class Balance:
    component: str
    inlet: int
    outlet: int
    Q: float
    W: float
    enthalpy: float
    kinetic: float
    potential: float
    entropy_generation: float
    @property
    def residual(self):
        return self.Q-self.W-self.enthalpy-self.kinetic-self.potential

@dataclass
class Cycle:
    valid: bool = False
    states: Dict[int, State] = field(default_factory=dict)
    balances: dict = field(default_factory=dict)
    P_high: float = float("nan")
    P_low: float = float("nan")
    T_evap: float = float("nan")
    T_cond: float = float("nan")
    m_dot: float = float("nan")
    Q_evap: float = float("nan")
    Q_cond: float = float("nan")
    W_in: float = float("nan")
    COP: float = float("nan")
    COP_carnot: float = float("nan")
    score_raw: float = float("nan")
    flags: dict = field(default_factory=dict)
    messages: List[str] = field(default_factory=list)
    @property
    def ok(self):
        return self.valid and not any(self.flags.values())
    @property
    def score(self):
        return min(1., max(0., self.score_raw))
    @property
    def V1(self):
        return self.states[1].V
    @property
    def V2(self):
        return self.states[2].V
    @property
    def cycle_residual(self):
        return sum(b.Q-b.W for b in self.balances.values())

def classify_state(fluid: str, P: float, h: float, tol: float = 50.0) -> dict:
    """
    Where is (P, h) relative to the saturation dome?   tol is in J/kg.

        h < hf(P)      compressed liquid     -> dT_sub = Tsat - T
        hf <= h <= hg  mixture               -> x = (h - hf)/(hg - hf)
        h > hg(P)      superheated vapor     -> dT_sup = T - Tsat

    States within tol of the boundary are reported as saturated liquid/vapor.
    """
    hf = props("H", "P", P, "Q", 0, fluid)
    hg = props("H", "P", P, "Q", 1, fluid)
    Tsat = props("T", "P", P, "Q", 0, fluid)
    if h < hf - tol:
        T = props("T", "P", P, "H", h, fluid)
        return {"region": "compressed liquid", "dT_sub": Tsat - T}
    if h > hg + tol:
        T = props("T", "P", P, "H", h, fluid)
        return {"region": "superheated vapor", "dT_sup": T - Tsat}
    x = (h - hf) / (hg - hf)
    x = min(max(x, 0.0), 1.0)
    if x <= 1e-3 or h <= hf + tol:
        region = "saturated liquid"
    elif x >= 1 - 1e-3 or h >= hg - tol:
        region = "saturated vapor"
    else:
        region = "mixture"
    return {"region": region, "x": x}


def make_state(name: str, fluid: str, P: float, h: float) -> State:
    T = props("T", "P", P, "H", h, fluid)
    s = props("S", "P", P, "H", h, fluid)
    rho = props("D", "P", P, "H", h, fluid)
    return State(name, P, h, T, s, 1.0 / rho, **classify_state(fluid, P, h))


def _sat_state(name: str, fluid: str, P: float, Q: float) -> State:
    """Exactly-saturated state built from (P, Q) so we never flash on the boundary."""
    h = props("H", "P", P, "Q", Q, fluid)
    T = props("T", "P", P, "Q", Q, fluid)
    s = props("S", "P", P, "Q", Q, fluid)
    rho = props("D", "P", P, "Q", Q, fluid)
    region = "saturated liquid" if Q == 0 else "saturated vapor"
    return State(name, P, h, T, s, 1.0 / rho, region, x=float(Q))



def port_state(name, fluid, P, h, m_dot, area, z):
    s = make_state(str(name), fluid, P, h)
    s.A, s.z = area, z
    s.V = m_dot*s.v/area
    return s

def state_from_total(name, fluid, P, total_h, m_dot, area, z):
    """Solve h + (m*v(P,h)/A)^2/2 + gz = given total enthalpy.
    A fixed-point solve is used in the low-Mach design range; divergence is
    rejected instead of silently dropping KE. No CFD/nozzle model is implied.
    """
    h = total_h-G*z
    for _ in range(100):
        rho = props("D", "P", P, "H", h, fluid)
        next_h = total_h-G*z-0.5*(m_dot/(rho*area))**2
        if abs(next_h-h) < 1e-7:
            s = port_state(name, fluid, P, next_h, m_dot, area, z)
            if abs(s.total_h-total_h) > 1e-4:
                raise ValueError("Total-enthalpy solution did not close")
            return s
        h = 0.5*(h+next_h)
    raise ValueError("Velocity too high for this low-Mach component model")

def solve_cycle(p: Params, lv: Level) -> Cycle:
    c = Cycle()
    try:
        vals = (p.m_dot,p.A_in,p.A_out,p.T_cond,p.dP_valve,lv.T_cabinet,
                lv.T_ambient,lv.eta_s,lv.subcool,*lv.z,*lv.leaks,lv.A3,lv.A4)
        if not all(math.isfinite(v) for v in vals):
            raise ValueError("Inputs must be finite numbers")
        if min(p.m_dot,p.A_in,p.A_out,p.dP_valve,lv.A3,lv.A4) <= 0:
            raise ValueError("Mass flow, areas and pressure drop must be positive")
        if not (0 < lv.eta_s <= 1) or lv.subcool < 0:
            raise ValueError("Efficiency must be in (0,1]; subcooling cannot be negative")
        if lv.T_ambient <= lv.T_cabinet or lv.T_cabinet <= 0:
            raise ValueError("Reservoirs must satisfy 0 < T_cabinet < T_ambient")
        if len(lv.z)!=4 or len(lv.leaks)!=4:
            raise ValueError("Provide exactly four elevations and four heat leaks")
        qL = (p.m_dot*lv.specific_cooling if lv.specific_cooling is not None
              else lv.cooling_rate(p.capacity))
        if not math.isfinite(qL) or qL <= 0:
            raise ValueError("Evaporator capacity must be positive")
        f = lv.fluid
        ph = props("P", "T", p.T_cond, "Q", 0, f)
        pl = ph-p.dP_valve
        if pl <= 0:
            raise ValueError("Valve pressure drop exceeds the high-side pressure")
        h3 = (props("H","T",p.T_cond-lv.subcool,"P",ph,f) if lv.subcool>1e-9
              else props("H","P",ph,"Q",0,f))
        s3 = port_state(3,f,ph,h3,p.m_dot,lv.A3,lv.z[2])
        s4 = state_from_total(4,f,pl,s3.total_h+lv.leaks[2]/p.m_dot,
                              p.m_dot,lv.A4,lv.z[3])
        s1 = state_from_total(1,f,pl,s4.total_h+(qL+lv.leaks[3])/p.m_dot,
                              p.m_dot,p.A_in,lv.z[0])
        h2s = props("H","P",ph,"S",s1.s,f)
        h2 = s1.h+(h2s-s1.h)/lv.eta_s
        s2 = port_state(2,f,ph,h2,p.m_dot,p.A_out,lv.z[1])
        win = p.m_dot*(s2.total_h-s1.total_h)-lv.leaks[0]
        qH = p.m_dot*(s2.total_h-s3.total_h)+lv.leaks[1]
        if win <= 0 or qH <= 0:
            raise ValueError("Compressor input and condenser rejection must be positive")
        c.states = {1:s1,2:s2,3:s3,4:s4}
        c.P_high,c.P_low,c.T_cond,c.m_dot = ph,pl,p.T_cond,p.m_dot
        c.T_evap = props("T","P",pl,"Q",0,f)
        c.Q_evap,c.Q_cond,c.W_in = qL,qH,win
        c.COP = qL/win
        c.COP_carnot = carnot_cop(lv.T_cabinet,lv.T_ambient)
        c.score_raw = c.COP/c.COP_carnot
        qs = (lv.leaks[0],-qH+lv.leaks[1],lv.leaks[2],qL+lv.leaks[3])
        for j,(name,i,o) in enumerate(zip(COMPONENTS,(1,2,3,4),(2,3,4,1))):
            a,b = c.states[i],c.states[o]
            entropy_heat = lv.leaks[j]/lv.T_ambient
            if name=="condenser": entropy_heat -= qH/lv.T_ambient
            if name=="evaporator": entropy_heat += qL/lv.T_cabinet
            c.balances[name] = Balance(name,i,o,qs[j],-win if j==0 else 0.,
                p.m_dot*(b.h-a.h), p.m_dot*(b.V*b.V-a.V*a.V)/2,
                p.m_dot*G*(b.z-a.z),p.m_dot*(b.s-a.s)-entropy_heat)
        c.valid = True
        def flag(name,condition,message):
            c.flags[name] = bool(condition)
            if condition: c.messages.append(message)
        flag("liquid_slugging",s1.region not in ("saturated vapor","superheated vapor"),
             "Liquid reaches the compressor. Try reducing mass flow for this cooling capacity.")
        flag("evap_cannot_absorb",max(s1.T,s4.T,c.T_evap)>lv.T_cabinet-lv.dT_min+1e-7,
             "The evaporator outlet or boiling temperature is too warm. Rebalance flow and valve pressure drop.")
        flag("cond_cannot_reject",min(s2.T,s3.T,p.T_cond)<lv.T_ambient+lv.dT_min-1e-7,
             "Part of the condenser is too cold to reject heat to the room. Increase condensing temperature.")
        flag("discharge_too_hot",s2.T>lv.T_discharge_max,"Compressor discharge is too hot.")
        flag("inlet_velocity_high",s1.V>lv.V_in_max,"Compressor inlet velocity is too high. Increase inlet area.")
        flag("outlet_velocity_high",s2.V>lv.V_out_max,"Compressor outlet velocity is too high. Increase outlet area.")
        flag("other_velocity_high",max(s3.V,s4.V)>lv.V_other_max,"A fixed pipe velocity exceeds its limit.")
        flag("area_bounds",not all(lv.area_bounds[0]<=a<=lv.area_bounds[1] for a in (p.A_in,p.A_out)),
             "Both compressor areas must be within the scenario's design bounds.")
        flag("flow_bounds",not lv.flow_bounds[0]<=p.m_dot<=lv.flow_bounds[1],"Mass flow is outside the equipment range.")
        flag("second_law_violation",c.score_raw>1+1e-7 or any(b.entropy_generation < -1e-6 for b in c.balances.values()),
             "A second-law check failed; this operating point is not admissible.")
        flag("energy_balance",abs(c.cycle_residual)>1e-4 or any(abs(b.residual)>1e-4 for b in c.balances.values()),
             "An energy balance failed to close.")
    except (ValueError,KeyError,ZeroDivisionError,RuntimeError,ImportError,OverflowError,TypeError) as err:
        c.valid=False
        c.messages.append(str(err))
    return c

def ideal_cycle(fluid: str, P_low: float, P_high: float) -> dict:
    """Ideal vapor-compression cycle between the same two pressures:
    saturated vapor at 1, isentropic compression, saturated liquid at 3,
    isenthalpic throttle."""
    S1 = _sat_state("1", fluid, P_low, 1)
    S3 = _sat_state("3", fluid, P_high, 0)
    h2 = props("H", "P", P_high, "S", S1.s, fluid)
    S2 = make_state("2", fluid, P_high, h2)
    S4 = make_state("4", fluid, P_low, S3.h)
    return {
        "states": {1: S1, 2: S2, 3: S3, 4: S4},
        "q_L": S1.h - S4.h,
        "w_in": S2.h - S1.h,
        "COP": (S1.h - S4.h) / (S2.h - S1.h),
    }


def carnot_cop(T_cold: float, T_hot: float) -> float:
    return T_cold / (T_hot - T_cold)
