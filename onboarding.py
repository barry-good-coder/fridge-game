"""State and water-energy model for the first progressive onboarding level.

The full game solves the four-component R-134a cycle.  This first lesson keeps
those component settings fixed and exposes only the resulting relationship
Qdot_L = mdot * q_specific.  The reference refrigerating effect below comes
from the existing seeded home-cycle starting design in ``levels.py``.
"""
import ast
import operator
from dataclasses import dataclass


def fahrenheit_to_kelvin(value):
    return (value - 32.0) * 5.0 / 9.0 + 273.15


def kelvin_to_fahrenheit(value):
    return (value - 273.15) * 9.0 / 5.0 + 32.0


@dataclass
class OnboardingSession:
    """A deterministic two-hour water-cooling attempt.

    The pallet is modeled as 40 kg of water with a rounded specific heat of
    4200 J/(kg K).  During a run, thermal energy removed is Q = mdot*q*t.
    This intentionally isolates mass flow while remaining an energy balance.
    """

    INITIAL_TEMPERATURE_F = 75.0
    TARGET_LOW_F = 55.0
    TARGET_HIGH_F = 60.0
    DURATION_SECONDS = 2.0 * 60.0 * 60.0
    WATER_MASS_KG = 40.0
    # Rounded classroom values keep the first calculation approachable while
    # remaining representative of liquid water and the seeded R-134a cycle.
    WATER_CP_J_PER_KG_K = 4_200.0
    REFRIGERANT_H1_J_PER_KG = 240_000.0
    REFRIGERANT_H2_J_PER_KG = 400_000.0
    SPECIFIC_COOLING_J_PER_KG = REFRIGERANT_H2_J_PER_KG - REFRIGERANT_H1_J_PER_KG
    MIN_MASS_FLOW = 0.0002
    MAX_MASS_FLOW = 0.0040
    DEFAULT_MASS_FLOW = 0.0010
    adjustable_controls = ("mass_flow",)

    mass_flow: float = DEFAULT_MASS_FLOW
    elapsed_seconds: float = 0.0
    water_temperature_f: float = INITIAL_TEMPERATURE_F
    phase: str = "planning"
    prompt_step: int = 1
    slider_moved: bool = False
    failed_once: bool = False
    last_failure_outcome: str = ""

    def __post_init__(self):
        self._validate_mass_flow(self.mass_flow)

    @classmethod
    def _validate_mass_flow(cls, value):
        if not cls.MIN_MASS_FLOW <= value <= cls.MAX_MASS_FLOW:
            raise ValueError("Choose a mass-flow setting within the slider range.")

    @classmethod
    def temperature_after(cls, mass_flow, elapsed_seconds):
        """Return water temperature from the lumped thermal-energy balance."""
        cls._validate_mass_flow(mass_flow)
        elapsed = min(cls.DURATION_SECONDS, max(0.0, elapsed_seconds))
        energy_removed = mass_flow * cls.SPECIFIC_COOLING_J_PER_KG * elapsed
        delta_kelvin = energy_removed / (cls.WATER_MASS_KG * cls.WATER_CP_J_PER_KG_K)
        return kelvin_to_fahrenheit(
            fahrenheit_to_kelvin(cls.INITIAL_TEMPERATURE_F) - delta_kelvin
        )

    @property
    def predicted_final_temperature_f(self):
        return self.temperature_after(self.mass_flow, self.DURATION_SECONDS)

    @classmethod
    def outcome_for_temperature(cls, temperature_f):
        if temperature_f < cls.TARGET_LOW_F:
            return "too_cold"
        if temperature_f > cls.TARGET_HIGH_F:
            return "too_warm"
        return "success"

    @property
    def outcome(self):
        if self.phase != "result":
            return None
        return self.outcome_for_temperature(self.water_temperature_f)

    @property
    def result_message(self):
        return {
            "success": "Perfect! Taylor's water is ready for the show.",
            "too_warm": "The water is still too warm. Try increasing the mass flow.",
            "too_cold": "The water became too cold. Try decreasing the mass flow.",
        }.get(self.outcome, "")

    @property
    def result_guidance(self):
        """Return physically consistent coaching after a completed attempt."""
        outcome = self.outcome or self.last_failure_outcome
        return {
            "too_cold": (
                "Too much refrigerant mass is moving through the refrigerator, so it removes "
                "too much thermal energy. Try decreasing the mass flow rate."
            ),
            "too_warm": (
                "There is not enough refrigerant mass moving through the refrigerator to remove "
                "the necessary thermal energy. Try increasing the mass flow rate."
            ),
        }.get(outcome, "")

    def acknowledge_scenario(self):
        if self.phase == "planning":
            self.prompt_step = max(2, self.prompt_step)

    def set_mass_flow(self, value):
        if self.phase != "planning":
            return False
        value = float(value)
        self._validate_mass_flow(value)
        self.mass_flow = value
        self.slider_moved = True
        self.prompt_step = 3
        return True

    def start(self):
        if self.phase != "planning":
            return False
        self.elapsed_seconds = 0.0
        self.water_temperature_f = self.INITIAL_TEMPERATURE_F
        self.phase = "running"
        return True

    def advance(self, fictional_seconds):
        if self.phase != "running":
            return False
        self.elapsed_seconds = min(
            self.DURATION_SECONDS,
            self.elapsed_seconds + max(0.0, float(fictional_seconds)),
        )
        self.water_temperature_f = self.temperature_after(
            self.mass_flow, self.elapsed_seconds
        )
        if self.elapsed_seconds >= self.DURATION_SECONDS:
            self.phase = "result"
            outcome = self.outcome_for_temperature(self.water_temperature_f)
            if outcome != "success":
                self.failed_once = True
                self.last_failure_outcome = outcome
        return True

    def retry(self):
        """Reset the attempt but keep the player's last mass-flow setting."""
        if self.phase != "result":
            return False
        self.elapsed_seconds = 0.0
        self.water_temperature_f = self.INITIAL_TEMPERATURE_F
        self.phase = "planning"
        self.prompt_step = 3 if self.slider_moved else 2
        return True


_CALCULATOR_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def calculate(expression):
    """Evaluate the calculator's arithmetic-only expression safely."""
    expression = expression.replace('×', '*').replace('÷', '/')

    def evaluate(node):
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in _CALCULATOR_OPERATORS:
            return _CALCULATOR_OPERATORS[type(node.op)](evaluate(node.left), evaluate(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _CALCULATOR_OPERATORS:
            return _CALCULATOR_OPERATORS[type(node.op)](evaluate(node.operand))
        raise ValueError('Use numbers and +, −, ×, or ÷ only.')

    if not expression.strip() or len(expression) > 120:
        raise ValueError('Enter a short calculation.')
    try:
        return evaluate(ast.parse(expression, mode='eval'))
    except (SyntaxError, ZeroDivisionError, OverflowError) as error:
        raise ValueError('Check the calculation and try again.') from error
