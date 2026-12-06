import unittest

from charcuterie import CharcuterieSession


class CharcuterieTests(unittest.TestCase):
    def test_early_test_failure_encourages_more_mass_flow_and_unlocks_hints(self):
        session=CharcuterieSession(mass_flow=CharcuterieSession.DEFAULT_MASS_FLOW)
        self.assertTrue(session.start());session.advance(session.DURATION_SECONDS)
        self.assertEqual(session.outcome,'too_warm')
        self.assertTrue(session.failed_once)
        self.assertFalse(session.evaporator_revealed)
        self.assertIn('increasing the mass flow rate',session.result_guidance)

    def test_in_range_temperature_wins_over_hidden_balance_warning(self):
        session=CharcuterieSession(mass_flow=CharcuterieSession.MAX_MASS_FLOW,evaporator_capacity_setting_w=170.0)
        self.assertEqual(session.effective_cooling_w,170.0)
        session.inspect_evaporator();session.start();session.advance(session.DURATION_SECONDS)
        self.assertGreaterEqual(session.temperature_f,session.TARGET_MIN_F)
        self.assertLessEqual(session.temperature_f,session.TARGET_MAX_F)
        self.assertEqual(session.outcome,'success')

    def test_reported_40_point_8_degree_case_is_success(self):
        session=CharcuterieSession(mass_flow=CharcuterieSession.MAX_MASS_FLOW,
                                   evaporator_capacity_setting_w=165.0,
                                   evaporator_revealed=True,evaporator_inspected=True)
        session.start();session.advance(session.DURATION_SECONDS)
        self.assertAlmostEqual(session.temperature_f,40.8,places=1)
        self.assertEqual(session.outcome,'success')

    def test_balanced_mass_flow_solves_fixed_small_evaporator_level(self):
        session=CharcuterieSession(mass_flow=.0011,evaporator_capacity_setting_w=165.0,evaporator_revealed=True,evaporator_inspected=True)
        self.assertTrue(session.start());session.advance(session.DURATION_SECONDS)
        self.assertEqual(session.outcome,'success')
        self.assertGreaterEqual(session.temperature_f,session.TARGET_MIN_F)
        self.assertLessEqual(session.temperature_f,session.TARGET_MAX_F)

    def test_170_watts_remains_a_successful_setting(self):
        session=CharcuterieSession(mass_flow=.0011,evaporator_capacity_setting_w=170.0,evaporator_revealed=True,evaporator_inspected=True)
        session.start();session.advance(session.DURATION_SECONDS)
        self.assertEqual(session.outcome,'success')

    def test_evaporator_control_unlocks_only_after_inspection(self):
        session=CharcuterieSession()
        self.assertFalse(session.set_evaporator_capacity(170.0))
        session.reveal_evaporator();self.assertFalse(session.set_evaporator_capacity(170.0))
        session.inspect_evaporator();self.assertTrue(session.set_evaporator_capacity(170.0))
        self.assertEqual(session.evaporator_capacity_w,170.0)

    def test_maxing_both_controls_overcools_the_load(self):
        session=CharcuterieSession(mass_flow=CharcuterieSession.MAX_MASS_FLOW,
                                   evaporator_capacity_setting_w=220.0,
                                   evaporator_revealed=True,evaporator_inspected=True)
        session.start();session.advance(session.DURATION_SECONDS)
        self.assertEqual(session.outcome,'too_cold')
        self.assertLess(session.temperature_f,session.TARGET_MIN_F)

    def test_failure_and_retry_preserve_unlocked_learning(self):
        session=CharcuterieSession(mass_flow=CharcuterieSession.MIN_MASS_FLOW,evaporator_revealed=True,evaporator_inspected=True)
        session.start();session.advance(session.DURATION_SECONDS)
        self.assertEqual(session.outcome,'too_warm');self.assertTrue(session.failed_once)
        self.assertIn('increase',session.result_guidance)
        self.assertTrue(session.retry());self.assertTrue(session.evaporator_inspected)


if __name__=='__main__':unittest.main(verbosity=2)
