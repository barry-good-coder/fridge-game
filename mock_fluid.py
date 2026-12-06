"""TEST ONLY: Claude's original toy-fluid backend; never used by the game.
It checks equations and signs, not real refrigerant accuracy.
"""
import math
import thermo

Tc, Pc, A = 374.2, 4.059e6, 7.166
CL, CPV, VL, RV = 1250.0, 850.0, 7.5e-4, 81.5


def Psat(T): return Pc * math.exp(A * (1 - Tc / T))
def Tsat(P): return Tc / (1 - math.log(P / Pc) / A)
def hf(T): return CL * (T - 250.0)
def hfg(T): return 2.15e5 * ((Tc - T) / (Tc - 247.0)) ** 0.45
def hg(T): return hf(T) + hfg(T)
def sf(T): return CL * math.log(T / 250.0)
def sg(T): return sf(T) + hfg(T) / T


def bisect(fun, lo, hi):
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if fun(lo) * fun(mid) <= 0: hi = mid
        else: lo = mid
    return 0.5 * (lo + hi)


def from_Ph(P, h):
    Ts = Tsat(P)
    if h < hf(Ts):
        T = bisect(lambda t: hf(t) + VL * (P - Psat(t)) - h, 200.0, Ts)
        return T, sf(T), VL
    if h > hg(Ts):
        T = Ts + (h - hg(Ts)) / CPV
        return T, sg(Ts) + CPV * math.log(T / Ts), RV * T / P
    x = (h - hf(Ts)) / hfg(Ts)
    return Ts, sf(Ts) + x * (sg(Ts) - sf(Ts)), VL + x * (RV * Ts / P - VL)


def from_Ps(P, s):
    Ts = Tsat(P)
    if s > sg(Ts):
        T = Ts * math.exp((s - sg(Ts)) / CPV)
        return hg(Ts) + CPV * (T - Ts)
    x = (s - sf(Ts)) / (sg(Ts) - sf(Ts))
    return hf(Ts) + x * hfg(Ts)


def props(out, n1, v1, n2, v2, fluid):
    d = {n1: v1, n2: v2}
    if "Q" in d and "T" in d:
        T, Q = d["T"], d["Q"]; P = Psat(T)
        if out == "P": return P
        h = hf(T) + Q * hfg(T); s = sf(T) + Q * (sg(T) - sf(T)); v = VL + Q * (RV * T / P - VL)
    elif "Q" in d and "P" in d:
        P, Q = d["P"], d["Q"]; T = Tsat(P)
        h = hf(T) + Q * hfg(T); s = sf(T) + Q * (sg(T) - sf(T)); v = VL + Q * (RV * T / P - VL)
    elif "T" in d and "P" in d:
        T, P = d["T"], d["P"]
        if P > Psat(T): h, s, v = hf(T) + VL * (P - Psat(T)), sf(T), VL
        else:
            Ts = Tsat(P); h = hg(Ts) + CPV * (T - Ts); s = sg(Ts) + CPV * math.log(T / Ts); v = RV * T / P
    elif "P" in d and "H" in d:
        P = d["P"]; h = d["H"]; T, s, v = from_Ph(P, h)
    elif "P" in d and "S" in d:
        P = d["P"]; h = from_Ps(P, d["S"]); T, s, v = from_Ph(P, h)
    else:
        raise ValueError("unsupported input pair in mock")
    return {"T": T, "H": h, "S": s, "D": 1.0 / v, "P": d.get("P", None)}[out]


