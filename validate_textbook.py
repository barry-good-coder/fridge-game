"""
validate_textbook.py -- check thermo.py against a hand-solved textbook problem.

Needs CoolProp:   pip install CoolProp
Run:              python validate_textbook.py

WHAT THIS DOES
The player-facing model has extra features (compressor efficiency, subcooling,
kinetic energy, heat leaks).  Switch them all off and the model must collapse
to the ideal vapor-compression cycle you solve by hand in class.

REFERENCE VALUES
The numbers in REF are my recollection of a common textbook example:
R-134a ideal cycle, evaporator 0.14 MPa, condenser 0.8 MPa, 0.05 kg/s.
They came from memory, so CONFIRM THEM against your own textbook (the table
values can differ slightly between editions), or replace P_LOW, P_HIGH, M_DOT
and REF with any other problem you have solved by hand.  Matching your own
hand calculation is the validation that matters for the report.
"""
import sys
import thermo
from thermo import props

FLUID = "R134a"
P_LOW, P_HIGH, M_DOT = 0.14e6, 0.80e6, 0.05      # Pa, Pa, kg/s

REF = {                                           # kJ/kg and kW (edit me)
    "h1": 239.16, "h2": 275.39, "h3": 95.47,
    "Q_L": 7.18, "W_in": 1.81, "COP": 3.97,
}
TOL = 0.015                                       # 1.5 % on Q_L, W, COP

# Textbook R-134a tables use the ASHRAE reference state (h = s = 0 for saturated
# liquid at -40 C).  CoolProp's default differs, which shifts every absolute h
# by a constant.  Differences (and COP) are unaffected, but this makes the
# absolute h values line up with the tables too.
try:
    from CoolProp.CoolProp import set_reference_state
    set_reference_state(FLUID, "ASHRAE")
except Exception as err:  # noqa: BLE001
    print(f"(could not set ASHRAE reference state: {err}; compare enthalpy DIFFERENCES only)")


def kj(x):
    return x / 1e3


def show_states(cyc):
    print(f"{'state':>5} {'region':>18} {'T [C]':>8} {'P [kPa]':>9} {'h [kJ/kg]':>10} {'s [kJ/kgK]':>11}  detail")
    for k in (1, 2, 3, 4):
        s = cyc.states[k]
        detail = (f"x={s.x:.3f}" if s.x is not None else
                  f"superheat={s.dT_sup:.1f} K" if s.dT_sup is not None else
                  f"subcooling={s.dT_sub:.1f} K" if s.dT_sub is not None else "")
        print(f"{k:>5} {s.region:>18} {s.T-273.15:8.2f} {kj(s.P):9.1f} {kj(s.h):10.2f} {kj(s.s):11.4f}  {detail}")


# ---------------------------------------------------------------------------
# 1. Ideal cycle through the full model with every extra feature switched off
# ---------------------------------------------------------------------------
lv = thermo.Level(
    fluid=FLUID, T_cabinet=263.15, T_ambient=298.15,
    eta_s=1.0,            # isentropic compressor
    subcool=0.0,          # saturated liquid leaves the condenser
    A3=1.0, A4=1.0, z=(0.,0.,0.,0.), leaks=(0.,0.,0.,0.),
    area_bounds=(1e-8,2.), flow_bounds=(1e-8,1.),
    V_in_max=1e9, V_out_max=1e9, V_other_max=1e9, T_discharge_max=1e9, dT_min=0.0,
)
T_cond = props("T", "P", P_HIGH, "Q", 0, FLUID)
h3 = props("H", "P", P_HIGH, "Q", 0, FLUID)
hg_low = props("H", "P", P_LOW, "Q", 1, FLUID)

from dataclasses import replace
lv = replace(lv, capacities=(("reference", M_DOT*(hg_low+1.0-h3)),))
p = thermo.Params(m_dot=M_DOT, A_in=1.0, A_out=1.0, T_cond=T_cond,
                  dP_valve=P_HIGH-P_LOW, capacity="reference")
cyc = thermo.solve_cycle(p, lv)
if not cyc.valid:
    print("Cycle did not solve:", cyc.messages)
    sys.exit(1)

print("=== Ideal cycle through solve_cycle() ===")
show_states(cyc)

S = cyc.states
got = {
    "h1": kj(S[1].h), "h2": kj(S[2].h), "h3": kj(S[3].h),
    "Q_L": kj(cyc.Q_evap), "W_in": kj(cyc.W_in), "COP": cyc.COP,
}
print(f"\n{'quantity':>8} {'model':>10} {'reference':>10} {'diff %':>8}")
ok = True
for k, ref in REF.items():
    diff = 100.0 * (got[k] - ref) / ref
    graded = k in ("Q_L", "W_in", "COP")
    flag = ""
    if graded:
        good = abs(diff) <= 100 * TOL
        ok &= good
        flag = "PASS" if good else "FAIL"
    print(f"{k:>8} {got[k]:10.3f} {ref:10.3f} {diff:8.2f}  {flag}")

# ---------------------------------------------------------------------------
# 2. The hand-calculation path (ideal_cycle) must agree with solve_cycle
# ---------------------------------------------------------------------------
ic = thermo.ideal_cycle(FLUID, P_LOW, P_HIGH)
agree = abs(ic["COP"] - cyc.COP) / ic["COP"] < 1e-3
ok &= agree
print(f"\nideal_cycle() COP = {ic['COP']:.3f}, solve_cycle() COP = {cyc.COP:.3f}  ->  {'PASS' if agree else 'FAIL'}")

# ---------------------------------------------------------------------------
# 3. Second-law sanity: ideal COP must be below Carnot between the same T's
# ---------------------------------------------------------------------------
T_L = ic["states"][1].T
carnot = thermo.carnot_cop(T_L, T_cond)
below = ic["COP"] < carnot
ok &= below
print(f"Carnot COP between {T_L-273.15:.1f} C and {T_cond-273.15:.1f} C = {carnot:.2f}; "
      f"ideal cycle = {ic['COP']:.2f}  ->  {'PASS' if below else 'FAIL'}")

# ---------------------------------------------------------------------------
# 4. A realistic home-fridge design point (informational, no pass/fail)
# ---------------------------------------------------------------------------
from levels import make_level, design_for
home, _ = make_level()
demo = thermo.solve_cycle(design_for(home), home)
print("\n=== Home-fridge design point (informational) ===")
if demo.valid:
    show_states(demo)
    print(f"COP = {demo.COP:.2f}   Carnot COP = {demo.COP_carnot:.2f}   score = {100*demo.score:.0f} %")
    print(f"T_evap = {demo.T_evap-273.15:.1f} C   inlet velocity = {demo.V1:.1f} m/s   W = {demo.W_in:.1f} W")
    print("Flags:", [k for k, v in demo.flags.items() if v] or "none")
else:
    print("Did not solve:", demo.messages)

print("\nREFERENCE REGRESSION:", "PASS" if ok else "FAIL (check REF against your textbook)")
print("Not independent textbook validation: REF is inherited from Claude and must be verified.")
sys.exit(0 if ok else 1)
