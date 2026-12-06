"""Smoke tests for the submission's Streamlit entry point."""

from pathlib import Path
import unittest

from streamlit.testing.v1 import AppTest


class StreamlitAppTests(unittest.TestCase):
    def make_app(self):
        app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=30)
        app.run()
        self.assertFalse(app.exception)
        return app

    def test_title_screen_loads(self):
        app = self.make_app()
        labels = [button.label for button in app.button]
        self.assertIn("New Game", labels)
        self.assertIn("See a Realistic Refrigerator", labels)
        self.assertIn("Proof • First-Law Verification", labels)

    def test_new_game_opens_first_round(self):
        app = self.make_app()
        next(button for button in app.button if button.label == "New Game").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(any("Mass Flow Foundation" in heading.value for heading in app.title))
        self.assertTrue(any(button.label == "TEST MY FRIDGE" for button in app.button))

    def test_later_round_starts_without_device_placement_gate(self):
        app = self.make_app()
        next(button for button in app.button if button.label == "New Game").click().run()
        app.session_state["round_index"] = 1
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(any("Meet the Evaporator" in heading.value for heading in app.title))
        self.assertFalse(any(selectbox.label == "DEVICE TRAY" for selectbox in app.selectbox))
        self.assertTrue(any(button.label == "TEST MY FRIDGE" for button in app.button))
        slider_labels = [slider.label for slider in app.slider]
        self.assertIn("Mass flow, ṁ [kg/s]", slider_labels)
        self.assertIn("Evaporator heat absorption, Q̇ [W]", slider_labels)


if __name__ == "__main__":
    unittest.main()
