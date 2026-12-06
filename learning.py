"""Transparent success rules for the introductory one-hour rounds."""
from dataclasses import dataclass

@dataclass(frozen=True)
class GoalStatus:
    cooling_energy: float
    cooling_required: float
    power: float
    max_power: float | None
    cooling_ok: bool
    power_ok: bool

    @property
    def passed(self):
        return self.cooling_ok and self.power_ok

def goal_status(cycle, goal, elapsed=None, duration=3600.):
    seconds=duration if elapsed is None else max(0.,min(duration,elapsed))
    energy=cycle.Q_evap*seconds
    power=cycle.W_in
    return GoalStatus(energy,goal.cooling_required,power,goal.max_power,
                      energy+1e-7>=goal.cooling_required,
                      goal.max_power is None or power<=goal.max_power+1e-7)
