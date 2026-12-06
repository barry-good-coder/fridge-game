"""Real-fluid integration check. Run after installing CoolProp.
This does NOT replace comparison with your own solved class problem.
"""
from dataclasses import replace
from thermo import solve_cycle
from levels import make_level, design_for, equipment_cost
from scoring import evaluate

def main():
    count=0
    for kind in ('home','restaurant'):
        for seed in (0,24,310,999):
            lv,foods=make_level(kind,seed)
            for capacity in ('small','medium','large'):
                p=design_for(lv,capacity)
                c=solve_cycle(p,lv)
                assert c.ok,(kind,seed,capacity,c.messages)
                assert max(abs(b.residual) for b in c.balances.values())<1e-4
                assert abs(c.cycle_residual)<1e-4
                assert 0<c.COP<c.COP_carnot
                count+=1
            # Check a baseline food challenge and the independent budget gate.
            p=design_for(lv)
            c=solve_cycle(p,lv)
            e=evaluate(p,lv,c,foods)
            assert e.passed,(kind,seed,e)
            print(f'{kind:10} seed={seed:3} COP={c.COP:.3f} reserve={e.reserve_factor:.3f} cost={e.cost:.0f}/{lv.budget:.0f} score={e.points:.1f}')
    print(f'{count} real R134a cycle cases passed; 8 baseline food/scoring cases passed.')

if __name__=='__main__': main()
