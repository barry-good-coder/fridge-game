"""Regression checks for spatial cooling, time preservation and fair reserve replay."""
import unittest
from dataclasses import replace
import thermo
from mock_fluid import props
from thermo import Level,solve_cycle
from levels import FoodSpec,design_for,HOME_FOOD
from food import FoodRun,simulate
from scoring import evaluate
from display import sci,parse_number

class GameplayTests(unittest.TestCase):
    def setUp(self):
        self.old=thermo._backend;thermo.set_backend(props)
        self.lv=Level(fluid='toy');self.p=design_for(self.lv);self.c=solve_cycle(self.p,self.lv)
    def tearDown(self):thermo.set_backend(self.old)
    def test_better_airflow_cools_faster_without_more_capacity(self):
        specs=(FoodSpec('Turkey',.8,3300.,320.,.4,True),)
        boost=FoodRun(self.lv,self.c,specs,initial_zones=('boost',))
        normal=FoodRun(self.lv,self.c,specs,initial_zones=('normal',))
        door=FoodRun(self.lv,self.c,specs,initial_zones=('door',))
        for run in (boost,normal,door):run.step(1800)
        self.assertLess(boost.foods[0].T,normal.foods[0].T)
        self.assertLess(normal.foods[0].T,door.foods[0].T)
        for run in (boost,normal,door):self.assertLessEqual(run.cooling_energy,self.c.Q_evap*run.time+1e-7)
    def test_moving_does_not_reset_clock_or_failure(self):
        specs=(FoodSpec('Deep pot',20.,3900.,330.15,.1,True),)
        run=FoodRun(self.lv,self.c,specs);run.step(7300.)
        self.assertTrue(run.foods[0].failed)
        start,time=run.foods[0].start57,run.time
        run.move(0,'boost');self.assertEqual(run.time,time);self.assertEqual(run.foods[0].start57,start)
        run.step(100);self.assertTrue(run.foods[0].failed)
    def test_placement_timeline_replays_same_thermal_result(self):
        run=FoodRun(self.lv,self.c,HOME_FOOD);run.step(600);run.move(0,'boost');run.step(1300);run.move(1,'door');run.step(self.lv.duration)
        replay=simulate(self.c,self.lv,HOME_FOOD,initial_zones=run.initial_zones,placement_schedule=tuple(run.moves))
        for a,b in zip(run.foods,replay.foods):self.assertAlmostEqual(a.T,b.T,places=10)
        self.assertAlmostEqual(run.cooling_energy,replay.cooling_energy,places=6)
        e=evaluate(self.p,self.lv,self.c,HOME_FOOD,run.initial_zones,tuple(run.moves))
        self.assertTrue(e.passed)
        at_limit=simulate(self.c,self.lv,HOME_FOOD,e.reserve_factor,run.initial_zones,tuple(run.moves))
        self.assertTrue(at_limit.passed)
        self.assertFalse(simulate(self.c,self.lv,HOME_FOOD,e.reserve_factor+.01,run.initial_zones,tuple(run.moves)).passed)
    def test_blocking_vent_reduces_airflow_to_other_food(self):
        specs=(FoodSpec('A',.5,3300.,300.,.2),FoodSpec('B',.5,3300.,300.,.2))
        a=FoodRun(self.lv,self.c,specs);b=FoodRun(self.lv,self.c,specs,initial_zones=('blocked','normal'))
        a.step(600);b.step(600);self.assertGreater(b.foods[1].T,a.foods[1].T)
    def test_capacity_limit_and_energy_accounting_with_zones(self):
        run=simulate(self.c,self.lv,HOME_FOOD,2.,('boost','door','normal','normal'))
        removed=sum(f.mass*f.spec.cp*(f.spec.T_initial-f.T) for f in run.foods)
        leak=self.lv.cabinet_UA*(self.lv.T_ambient-self.lv.T_cabinet)*self.lv.duration
        self.assertAlmostEqual(run.cooling_energy,removed+leak,places=5)
        self.assertLessEqual(run.cooling_energy,self.c.Q_evap*self.lv.duration+1e-5)
    def test_fresh_retry_starts_with_original_food(self):
        a=FoodRun(self.lv,self.c,HOME_FOOD);a.step(5000);a.move(0,'boost')
        b=FoodRun(self.lv,self.c,HOME_FOOD)
        self.assertEqual(b.time,0);self.assertFalse(any(f.failed for f in b.foods))
        self.assertEqual(b.foods[0].T,HOME_FOOD[0].T_initial)
    def test_scientific_format_and_parser(self):
        self.assertEqual(sci(.0025,'kg/s'),'2.500 × 10⁻³ kg/s')
        self.assertEqual(sci(275,'K'),'2.750 × 10² K')
        self.assertEqual(sci(4.,'m/s'),'4.000 m/s')
        self.assertEqual(sci(0.,'W'),'0.000 W')
        for text in ('2.500 × 10⁻³','2.500 * 10^-3','2.500e-3','.0025'):
            self.assertAlmostEqual(parse_number(text),.0025)
        for text in ('__import__("os")','nan','inf'):
            with self.assertRaises(ValueError):parse_number(text)

if __name__=='__main__':unittest.main(verbosity=2)
