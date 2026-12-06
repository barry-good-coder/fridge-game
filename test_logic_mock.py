"""Run meaningful regression tests without CoolProp: python test_logic_mock.py.
Toy properties verify accounting/control logic only, not R134a accuracy.
"""
import unittest
from dataclasses import replace
import math
import thermo
from thermo import Params, Level, solve_cycle, COMPONENTS
from mock_fluid import props, Psat
from levels import make_level, design_for, equipment_cost, HOME_FOOD
from food import simulate, FoodRun
from scoring import evaluate

class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.previous=thermo._backend
        thermo.set_backend(props)
    @classmethod
    def tearDownClass(cls): thermo.set_backend(cls.previous)
    def setUp(self):
        self.lv=Level(fluid="toy",capacities=(("small",190.),("medium",285.),("large",380.)),
                      z=(.2,1.1,1.6,.7),leaks=(-.5,0.,.2,.4))
        self.p=design_for(self.lv)
    def test_every_component_and_whole_cycle_conserve_energy(self):
        c=solve_cycle(self.p,self.lv)
        self.assertTrue(c.ok,c.messages)
        for b in c.balances.values(): self.assertAlmostEqual(b.residual,0.,places=5)
        self.assertAlmostEqual(c.cycle_residual,0.,places=5)
        self.assertAlmostEqual(sum(b.kinetic for b in c.balances.values()),0.,places=8)
        self.assertAlmostEqual(sum(b.potential for b in c.balances.values()),0.,places=8)
        self.assertTrue(all(abs(b.kinetic)>0 for b in c.balances.values()))
        self.assertTrue(all(abs(b.potential)>0 for b in c.balances.values()))
    def test_valve_conserves_total_enthalpy_with_leak(self):
        c=solve_cycle(self.p,self.lv)
        a,b=c.states[3],c.states[4]
        self.assertAlmostEqual(self.p.m_dot*(b.total_h-a.total_h),self.lv.leaks[2],places=6)
        self.assertGreater(abs(b.h-a.h),.01)
    def test_heights_change_local_terms_not_cycle_potential(self):
        c=solve_cycle(self.p,self.lv)
        other=solve_cycle(self.p,replace(self.lv,z=(0.,0.,0.,0.)))
        self.assertNotEqual(c.balances['valve'].potential,other.balances['valve'].potential)
        self.assertAlmostEqual(sum(b.potential for b in c.balances.values()),0.)
    def test_independent_area_limits_and_velocity_warnings(self):
        c=solve_cycle(replace(self.p,A_out=self.p.A_out*.5),replace(self.lv,V_out_max=.01))
        self.assertTrue(c.flags['outlet_velocity_high'])
        self.assertFalse(c.flags['inlet_velocity_high'])
        d=solve_cycle(self.p,replace(self.lv,V_in_max=.01))
        self.assertTrue(d.flags['inlet_velocity_high'])
        bad=solve_cycle(replace(self.p,A_in=1.),self.lv)
        self.assertTrue(bad.flags['area_bounds'])
    def test_liquid_and_excessive_superheat_rejected(self):
        c=solve_cycle(replace(self.p,m_dot=self.p.m_dot*1.5),self.lv)
        self.assertTrue(c.flags['liquid_slugging'])
        c=solve_cycle(replace(self.p,m_dot=self.p.m_dot*.7),self.lv)
        self.assertTrue(c.flags['evap_cannot_absorb'])
    def test_invalid_inputs_return_messages(self):
        for p in (replace(self.p,m_dot=0),replace(self.p,A_in=-1),
                  replace(self.p,dP_valve=1e8),replace(self.p,T_cond=math.nan),
                  replace(self.p,capacity='unknown')):
            c=solve_cycle(p,self.lv)
            self.assertFalse(c.valid)
            self.assertTrue(c.messages)
    def test_seed_and_retry_cost_are_repeatable(self):
        self.assertEqual(make_level(seed=24),make_level(seed=24))
        self.assertNotEqual(make_level(seed=24)[0].z,make_level(seed=25)[0].z)
        self.assertEqual(equipment_cost(self.p,self.lv),equipment_cost(self.p,self.lv))
    def test_food_energy_and_playback_independence(self):
        c=solve_cycle(self.p,self.lv)
        a=simulate(c,self.lv,HOME_FOOD)
        b=FoodRun(self.lv,c,HOME_FOOD)
        for _ in range(360): b.step(60.)
        self.assertTrue(a.passed)
        for x,y in zip(a.foods,b.foods): self.assertAlmostEqual(x.T,y.T,places=10)
        removed=sum(f.mass*f.spec.cp*(f.spec.T_initial-f.T) for f in a.foods)
        leak=self.lv.cabinet_UA*(self.lv.T_ambient-self.lv.T_cabinet)*self.lv.duration
        self.assertAlmostEqual(a.cooling_energy,removed+leak,places=4)
        self.assertAlmostEqual(a.electrical_energy,a.cooling_energy/c.COP,places=5)
    def test_reserve_passes_below_boundary_fails_above(self):
        c=solve_cycle(self.p,self.lv)
        e=evaluate(self.p,self.lv,c,HOME_FOOD)
        self.assertTrue(e.passed,e.message)
        self.assertGreater(e.reserve_factor,1.)
        self.assertTrue(simulate(c,self.lv,HOME_FOOD,e.reserve_factor).passed)
        self.assertFalse(simulate(c,self.lv,HOME_FOOD,e.reserve_factor+.01).passed)
        self.assertAlmostEqual(e.points,100*c.COP/c.COP_carnot*min(2.,e.reserve_factor))
        # An admissible oversized design must fail ONLY the budget gate.
        p=replace(design_for(self.lv,'large'),A_in=4e-5,A_out=4e-5)
        cc=solve_cycle(p,self.lv)
        self.assertTrue(cc.ok,cc.messages)
        over=evaluate(p,self.lv,cc,HOME_FOOD)
        self.assertFalse(over.budget_ok)
        self.assertFalse(over.passed)
        self.assertEqual(over.points,0.)
    def test_cooked_deadline_can_fail_before_end(self):
        from levels import FoodSpec
        c=solve_cycle(self.p,self.lv)
        bad=(FoodSpec('Deep pot',20.,3900.,330.15,.1,True),)
        run=simulate(c,self.lv,bad)
        self.assertTrue(run.foods[0].failed)
        self.assertFalse(run.passed)
    def test_diagram_has_three_distinct_references(self):
        import mock_fluid as toy
        def graphical_backend(out,n1,v1,n2,v2,fluid):
            if out=='Tmin': return 200.
            if out=='Tcrit': return toy.Tc
            d={n1:v1,n2:v2}
            if 'T' in d and 'S' in d:
                T,s=d['T'],d['S']
                x=(s-toy.sf(T))/(toy.sg(T)-toy.sf(T))
                if out=='P': return toy.Psat(T)
                if out=='H': return toy.hf(T)+x*toy.hfg(T)
            return props(out,n1,v1,n2,v2,fluid)
        thermo.set_backend(graphical_backend)
        try:
            from plots import cycle_figure
            c=solve_cycle(self.p,self.lv)
            fig=cycle_figure(c,self.lv)
            for ax in fig.axes:
                labels=ax.get_legend_handles_labels()[1]
                self.assertEqual(set(labels),{'Your cycle','Ideal vapor compression','Carnot at reservoir T'})
            from matplotlib.backends.backend_agg import FigureCanvasAgg
            FigureCanvasAgg(fig).draw()
        finally: thermo.set_backend(props)

    def test_reference_ideal_cycle(self):
        ic=thermo.ideal_cycle('toy',Psat(268.15),Psat(303.15))
        self.assertLess(ic['COP'],thermo.carnot_cop(268.15,303.15))

if __name__=='__main__': unittest.main(verbosity=2)
