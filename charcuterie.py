"""State and deliberately simple energy model for the charcuterie sequel."""
from dataclasses import dataclass


@dataclass
class CharcuterieSession:
    """A second linear lesson: mass flow first, then evaporator capacity."""

    INITIAL_TEMPERATURE_F = 72.0
    TARGET_MIN_F = 36.0
    TARGET_MAX_F = 41.0
    DURATION_SECONDS = 3.5 * 3600.0
    LOAD_HEAT_CAPACITY_J_PER_K = 120_000.0
    REFRIGERANT_H1_J_PER_KG = 240_000.0
    REFRIGERANT_H2_J_PER_KG = 400_000.0
    SPECIFIC_COOLING_J_PER_KG = REFRIGERANT_H2_J_PER_KG - REFRIGERANT_H1_J_PER_KG
    MIN_MASS_FLOW = 0.0002
    MAX_MASS_FLOW = 0.0040
    DEFAULT_MASS_FLOW = 0.0010
    MAX_EVAPORATOR_SETTING_W = 220.0
    EVAPORATOR_CAPACITIES_W = {'small': 220.0, 'medium': 255.0, 'large': 340.0}
    MAX_BALANCED_FLOW = 0.0012

    mass_flow: float = DEFAULT_MASS_FLOW
    evaporator_package: str = 'small'
    evaporator_capacity_setting_w: float = 130.0
    phase: str = 'planning'
    elapsed_seconds: float = 0.0
    temperature_f: float = INITIAL_TEMPERATURE_F
    outcome: str | None = None
    evaporator_revealed: bool = False
    evaporator_inspected: bool = False
    failed_once: bool = False

    @property
    def evaporator_capacity_w(self):
        return self.evaporator_capacity_setting_w

    @property
    def refrigerant_capacity_w(self):
        return self.mass_flow * self.SPECIFIC_COOLING_J_PER_KG

    @property
    def effective_cooling_w(self):
        return min(self.refrigerant_capacity_w, self.evaporator_capacity_w)

    @property
    def predicted_final_temperature_f(self):
        return self.temperature_after(self.mass_flow, self.evaporator_capacity_w, self.DURATION_SECONDS)

    @classmethod
    def temperature_after(cls, mass_flow, evaporator_capacity_w, seconds):
        refrigerant_capacity=max(0.0, mass_flow) * cls.SPECIFIC_COOLING_J_PER_KG
        energy=min(refrigerant_capacity, max(0.0, evaporator_capacity_w)) * max(0.0, seconds)
        delta_kelvin=energy / cls.LOAD_HEAT_CAPACITY_J_PER_K
        return cls.INITIAL_TEMPERATURE_F - delta_kelvin * 9.0 / 5.0

    def set_mass_flow(self, value):
        if self.phase != 'planning':return False
        value=float(value)
        if not self.MIN_MASS_FLOW <= value <= self.MAX_MASS_FLOW:raise ValueError('Mass flow is outside the available range.')
        self.mass_flow=value
        return True

    def reveal_evaporator(self):
        self.evaporator_revealed=True

    def inspect_evaporator(self):
        self.evaporator_revealed=True;self.evaporator_inspected=True

    def set_evaporator_package(self, package):
        if self.phase!='planning' or not self.evaporator_inspected:return False
        if package not in self.EVAPORATOR_CAPACITIES_W:raise ValueError('Unknown evaporator package.')
        self.evaporator_package=package
        return True

    def set_evaporator_capacity(self, value):
        if self.phase!='planning' or not self.evaporator_inspected:return False
        value=float(value)
        if not 100.0<=value<=self.MAX_EVAPORATOR_SETTING_W:raise ValueError('Evaporator setting must be between 100 W and 220 W.')
        self.evaporator_capacity_setting_w=value
        return True

    def start(self):
        if self.phase!='planning':return False
        self.phase='running';self.elapsed_seconds=0.0;self.temperature_f=self.INITIAL_TEMPERATURE_F;self.outcome=None
        return True

    def advance(self, seconds):
        if self.phase!='running':return False
        self.elapsed_seconds=min(self.DURATION_SECONDS,self.elapsed_seconds+max(0.0,float(seconds)))
        self.temperature_f=self.temperature_after(self.mass_flow,self.evaporator_capacity_w,self.elapsed_seconds)
        if self.elapsed_seconds>=self.DURATION_SECONDS:
            self.phase='result'
            # The visible temperature target is the player's success
            # condition. Never contradict an in-range gauge with a hidden
            # balance failure; reserve that guidance for a genuine miss.
            in_target=self.TARGET_MIN_F<=self.temperature_f<=self.TARGET_MAX_F
            self.outcome=('success' if in_target else 'too_warm' if self.temperature_f>self.TARGET_MAX_F else 'too_cold')
            if self.outcome!='success':self.failed_once=True
        return True

    def retry(self):
        if self.phase!='result':return False
        self.phase='planning';self.elapsed_seconds=0.0;self.temperature_f=self.INITIAL_TEMPERATURE_F;self.outcome=None
        return True

    @property
    def result_guidance(self):
        if not self.evaporator_revealed:
            return ('There is not enough refrigerant moving through the refrigerator to remove the necessary thermal energy. '
                    'Try increasing the mass flow rate and test the refrigerator again.')
        if self.outcome=='too_cold':
            return ('The evaporator removed too much thermal energy, so the charcuterie fell below the 36°F lower limit. '
                    'Try decreasing the evaporator heat-absorption setting while keeping enough refrigerant moving through it.')
        if self.evaporator_capacity_w<170.0 and self.effective_cooling_w<170.0:
            return (f'The evaporator is set to absorb only {self.evaporator_capacity_w:.0f} W. That is not enough thermal energy removal for the food to reach the 36–41°F target. '
                    'Open the evaporator and increase its heat-absorption setting toward 170 W.')
        if self.refrigerant_capacity_w<self.evaporator_capacity_w:
            return ('The evaporator can absorb more thermal energy, but not enough refrigerant is moving through it. '
                    'Try increasing the mass flow rate.')
        return 'Balance mass flow with the evaporator setting. A setting near 170 W is a useful place to test.'
