"""Regression checks for the deliberately simple first onboarding level."""
import unittest

from main import App
from onboarding import OnboardingSession,calculate


class OnboardingTests(unittest.TestCase):
    def test_onboarding_is_a_separate_landing_entry(self):
        self.assertEqual(App.TITLE_ENTRIES, ("New Game", "Acknowledgements on AI"))

    def test_fixed_scenario_values(self):
        session = OnboardingSession()
        self.assertEqual(session.water_temperature_f, 75.0)
        self.assertEqual((session.TARGET_LOW_F, session.TARGET_HIGH_F), (55.0, 60.0))
        self.assertEqual(session.DURATION_SECONDS, 7200.0)
        self.assertGreater(session.predicted_final_temperature_f, 60.0)
        self.assertEqual(session.WATER_MASS_KG, 40.0)
        self.assertEqual(session.WATER_CP_J_PER_KG_K, 4200.0)
        self.assertEqual(session.REFRIGERANT_H1_J_PER_KG, 240000.0)
        self.assertEqual(session.REFRIGERANT_H2_J_PER_KG, 400000.0)
        self.assertEqual(session.SPECIFIC_COOLING_J_PER_KG, 160000.0)

    def test_calibrated_low_middle_and_high_results(self):
        low = OnboardingSession.temperature_after(
            OnboardingSession.MIN_MASS_FLOW, OnboardingSession.DURATION_SECONDS
        )
        middle = OnboardingSession.temperature_after(
            0.0016, OnboardingSession.DURATION_SECONDS
        )
        high = OnboardingSession.temperature_after(
            OnboardingSession.MAX_MASS_FLOW, OnboardingSession.DURATION_SECONDS
        )
        self.assertGreater(low, 60.0)
        self.assertEqual(OnboardingSession.outcome_for_temperature(low), "too_warm")
        self.assertGreaterEqual(middle, 55.0)
        self.assertLessEqual(middle, 60.0)
        self.assertEqual(OnboardingSession.outcome_for_temperature(middle), "success")
        self.assertLess(high, 55.0)
        self.assertEqual(OnboardingSession.outcome_for_temperature(high), "too_cold")

    def test_target_boundaries_are_inclusive(self):
        self.assertEqual(OnboardingSession.outcome_for_temperature(55.0), "success")
        self.assertEqual(OnboardingSession.outcome_for_temperature(60.0), "success")

    def test_failure_guidance_points_mass_flow_in_the_physical_direction(self):
        cold = OnboardingSession(mass_flow=OnboardingSession.MAX_MASS_FLOW)
        cold.start();cold.advance(cold.DURATION_SECONDS)
        self.assertEqual(cold.outcome, "too_cold")
        self.assertIn("decreasing", cold.result_guidance)

        warm = OnboardingSession(mass_flow=OnboardingSession.MIN_MASS_FLOW)
        warm.start();warm.advance(warm.DURATION_SECONDS)
        self.assertEqual(warm.outcome, "too_warm")
        self.assertIn("increasing", warm.result_guidance)

    def test_only_mass_flow_is_adjustable_and_it_locks_during_run(self):
        session = OnboardingSession()
        self.assertEqual(session.adjustable_controls, ("mass_flow",))
        session.acknowledge_scenario()
        self.assertTrue(session.set_mass_flow(0.0016))
        self.assertTrue(session.start())
        self.assertFalse(session.set_mass_flow(0.0018))
        self.assertEqual(session.mass_flow, 0.0016)

    def test_run_finishes_at_exactly_two_hours(self):
        session = OnboardingSession(mass_flow=0.0016)
        session.start()
        session.advance(7199.0)
        self.assertEqual(session.phase, "running")
        session.advance(50.0)
        self.assertEqual(session.phase, "result")
        self.assertEqual(session.elapsed_seconds, 7200.0)
        self.assertEqual(
            session.water_temperature_f,
            session.temperature_after(session.mass_flow, session.DURATION_SECONDS),
        )

    def test_retry_resets_attempt_and_preserves_flow(self):
        session = OnboardingSession()
        session.acknowledge_scenario()
        session.set_mass_flow(OnboardingSession.MIN_MASS_FLOW)
        session.start()
        session.advance(OnboardingSession.DURATION_SECONDS)
        self.assertEqual(session.outcome, "too_warm")
        self.assertTrue(session.failed_once)
        self.assertEqual(session.last_failure_outcome, "too_warm")
        self.assertTrue(session.retry())
        self.assertEqual(session.phase, "planning")
        self.assertEqual(session.elapsed_seconds, 0.0)
        self.assertEqual(session.water_temperature_f, 75.0)
        self.assertEqual(session.mass_flow, OnboardingSession.MIN_MASS_FLOW)
        self.assertEqual(session.prompt_step, 3)
        self.assertIn("increasing", session.result_guidance)

    def test_progressive_prompts_follow_player_actions(self):
        session = OnboardingSession()
        self.assertEqual(session.prompt_step, 1)
        session.acknowledge_scenario()
        self.assertEqual(session.prompt_step, 2)
        session.set_mass_flow(0.0015)
        self.assertEqual(session.prompt_step, 3)

    def test_embedded_calculator_supports_arithmetic_only(self):
        self.assertEqual(calculate('40 × 4200'), 168000.0)
        self.assertEqual(calculate('(75-55) × 5 ÷ 9'), 100/9)
        with self.assertRaises(ValueError):
            calculate('__import__("os")')

    def test_successful_attempt_can_restart(self):
        session = OnboardingSession(mass_flow=0.0016)
        session.start();session.advance(session.DURATION_SECONDS)
        self.assertEqual(session.outcome, 'success')
        self.assertTrue(session.retry())
        self.assertEqual(session.phase, 'planning')
        self.assertEqual(session.water_temperature_f, 75.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
