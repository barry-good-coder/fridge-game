"""Regression checks for the two introductory feedback loops."""
import unittest
from dataclasses import replace
from levels import make_learning_level,design_for
from thermo import solve_cycle
from learning import goal_status
from food import simulate

class LearningLevelTests(unittest.TestCase):
    def test_charcuterie_level_requires_the_evaporator_package(self):
        lv,foods,goal=make_learning_level(1)
        self.assertEqual(lv.duration,3.5*3600)
        self.assertEqual(tuple(food.name for food in foods),('Fine meats','Fine cheeses','Water bottles'))
        small=goal_status(solve_cycle(design_for(lv,capacity='small'),lv),goal,duration=lv.duration)
        medium=goal_status(solve_cycle(design_for(lv,capacity='medium'),lv),goal,duration=lv.duration)
        self.assertFalse(small.cooling_ok)
        self.assertTrue(medium.cooling_ok)
        self.assertGreater(medium.cooling_energy,small.cooling_energy)

    def test_mass_flow_alone_cannot_raise_small_evaporator_capacity(self):
        lv,_,goal=make_learning_level(1);p=design_for(lv,capacity='small')
        start=solve_cycle(p,lv)
        raised=solve_cycle(replace(p,m_dot=min(lv.flow_bounds[1],p.m_dot*1.5)),lv)
        self.assertEqual(start.Q_evap,raised.Q_evap)
        self.assertFalse(goal_status(start,goal,duration=lv.duration).cooling_ok)

    def test_balanced_medium_evaporator_cools_charcuterie_safely(self):
        lv,foods,goal=make_learning_level(1)
        cycle=solve_cycle(design_for(lv,capacity='medium'),lv)
        self.assertTrue(goal_status(cycle,goal,duration=lv.duration).cooling_ok)
        run=simulate(cycle,lv,foods,initial_zones=('normal',)*len(foods))
        self.assertTrue(run.passed)
        self.assertTrue(all(food.T<=278.15+1e-7 for food in run.foods))

    def test_level_two_mass_flow_alone_breaks_power_limit(self):
        lv,_,goal=make_learning_level(2);p=design_for(lv)
        needed=goal.cooling_required/(lv.specific_cooling*lv.duration)
        status=goal_status(solve_cycle(replace(p,m_dot=needed),lv),goal,duration=lv.duration)
        self.assertTrue(status.cooling_ok)
        self.assertFalse(status.power_ok)

    def test_level_two_component_tuning_can_pass_both_constraints(self):
        lv,_,goal=make_learning_level(2);p=design_for(lv)
        needed=goal.cooling_required/(lv.specific_cooling*lv.duration)
        tuned=replace(p,m_dot=needed,T_cond=lv.T_ambient+8.,dP_valve=500_000.)
        cycle=solve_cycle(tuned,lv)
        self.assertTrue(cycle.ok,cycle.messages)
        self.assertTrue(goal_status(cycle,goal,duration=lv.duration).passed)

if __name__=='__main__':unittest.main(verbosity=2)
