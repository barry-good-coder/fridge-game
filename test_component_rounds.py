import unittest
from component_rounds import ComponentRoundSession,ROUND_SPECS


class ComponentRoundTests(unittest.TestCase):
    def test_each_round_initially_demonstrates_the_new_component_limit(self):
        for index in range(3):
            session=ComponentRoundSession(index);session.start();session.advance(session.duration_seconds)
            self.assertEqual(session.outcome,'too_warm',ROUND_SPECS[index].key)

    def test_each_round_has_a_tunable_success(self):
        settings=(47.,4.2,100.)
        for index,setting in enumerate(settings):
            session=ComponentRoundSession(index);session.inspect_component();session.set_component_control(setting)
            session.start();session.advance(session.duration_seconds)
            self.assertEqual(session.outcome,'success',(ROUND_SPECS[index].key,session.temperature_f))

    def test_party_round_is_solvable_with_inherited_component_limits(self):
        session=ComponentRoundSession(2);session.inspect_component()
        session.set_mass_flow(session.MAX_MASS_FLOW);session.set_evaporator_capacity(220.)
        session.set_component_control_for('compressor',90.)
        session.set_component_control_for('condenser',12.)
        session.set_component_control(100.)
        session.start();session.advance(session.duration_seconds)
        self.assertEqual(session.outcome,'success',session.temperature_f)
        self.assertGreaterEqual(session.temperature_f,session.spec.target_min_f)
        self.assertLessEqual(session.temperature_f,session.spec.target_max_f)

    def test_component_control_is_locked_until_inspection(self):
        session=ComponentRoundSession(0)
        self.assertFalse(session.set_component_control(50.))
        session.reveal_component();self.assertFalse(session.set_component_control(50.))
        session.inspect_component();self.assertTrue(session.set_component_control(50.))

    def test_failure_explicitly_requires_the_new_device(self):
        session=ComponentRoundSession(0);session.start();session.advance(session.duration_seconds)
        self.assertIn('MUST use the compressor',session.result_guidance)
        session.reveal_component()
        self.assertIn('MUST select its active card',session.result_guidance)

    def test_failure_guidance_uses_correct_direction_spelling(self):
        session=ComponentRoundSession(0);session.inspect_component()
        session.outcome='too_warm'
        self.assertIn('Try increasing',session.result_guidance)
        session.outcome='too_cold'
        self.assertIn('Try decreasing',session.result_guidance)

    def test_condenser_elevation_drives_capacity(self):
        session=ComponentRoundSession(1)
        self.assertEqual(session.condenser_capacity_w,50.)
        session.inspect_component();session.set_component_control(12.)
        self.assertEqual(session.condenser_capacity_w,120.)


if __name__=='__main__':unittest.main(verbosity=2)
