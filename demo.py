"""Print a scenario, balances, food outcome and reserve score (no graphics)."""
from thermo import solve_cycle
from levels import make_level, design_for, equipment_cost
from scoring import evaluate

if __name__=='__main__':
    for kind in ('home','restaurant'):
        lv,food=make_level(kind)
        p=design_for(lv)
        c=solve_cycle(p,lv)
        print('\n'+lv.name, '| seed',lv.seed)
        print('Controls:',p)
        print('Fixed heights [m]:',lv.z,' | signed leaks [W]:',lv.leaks)
        if not c.ok:
            print('Cycle needs revision:',c.messages)
            continue
        for k,s in c.states.items():
            print(k,s.region,f'T={s.T-273.15:.2f} C P={s.P/1000:.1f} kPa h={s.h/1000:.2f} kJ/kg V={s.V:.2f} m/s z={s.z:.2f} m')
        print('Balance terms [W]: Q, W, mdh, mdKE, mdPE, residual')
        for name,b in c.balances.items():
            print(name,*[round(v,6) for v in (b.Q,b.W,b.enthalpy,b.kinetic,b.potential,b.residual)])
        print('COP:',c.COP,'Carnot COP:',c.COP_carnot)
        print('Equipment [game credits]:',equipment_cost(p,lv))
        print(evaluate(p,lv,c,food))
