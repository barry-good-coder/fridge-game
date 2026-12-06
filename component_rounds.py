"""Simple, deterministic models for the three progressive component rounds."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ComponentRoundSpec:
    key: str
    component: str
    title: str
    short_title: str
    story: str
    success_story: str
    failure_story: str
    load_name: str
    initial_f: float
    target_min_f: float
    target_max_f: float
    duration_hours: float
    heat_capacity_j_per_k: float
    new_term: str
    term_color: str
    purpose: str
    control_name: str
    control_min: float
    control_max: float
    control_default: float
    control_unit: str
    constants: tuple
    compressor_cop: float = 2.0


ROUND_SPECS = (
    ComponentRoundSpec(
        'compressor','compressor','TRAVIS’S PERFECT CHOCOLATE','THE CHOCOLATE CHALLENGE',
        "Taylor has left to go home after the show. Travis realizes the chocolate bar in his pocket will melt. "
        "He puts it in Taylor’s refrigerator and stalls for two hours before retrieving it. The chocolate starts "
        "at 88°F and tastes best between 60 and 62°F.",
        'The chocolate reaches 60–62°F. Travis retrieves it at the perfect temperature.',
        'If the chocolate finishes outside 60–62°F, it is either unpleasantly warm or too firm to enjoy.',
        'chocolate bar',88.,60.,62.,2.,45_000.,'Ẇ','#8b5cc7',
        'The compressor adds shaft work, raising the refrigerant pressure so the cycle can keep moving thermal energy.',
        'Compressor power',40.,90.,40.,'W',
        (('Chocolate heat capacity','45,000 J/K'),('Starting chocolate temperature','88°F'),('Cooling time','2.0 hours'),
         ('Normal compressor power limit','170 W')),
        2.0),
    ComponentRoundSpec(
        'condenser','condenser','POST-OUTAGE WATER RECOVERY','THE POWER-OUTAGE CHALLENGE',
        "The next day, a power outage interrupts the refrigerator. Taylor still requires her water between 55 and "
        "60°F after two hours. While the system recovers, compressor input is limited to 100 W. The condenser is on "
        "the venue roof, above the green room.",
        'The recovering refrigerator delivers Taylor’s water between 55 and 60°F.',
        'If the water misses 55–60°F, Taylor’s post-outage refrigerator is not ready for the show.',
        'water bottles',72.,55.,60.,2.,70_000.,'gΔz','#2c8b78',
        'The condenser rejects thermal energy to the surroundings. Its rooftop position makes elevation part of the energy balance.',
        'Condenser inlet-to-outlet elevation change, Δz',0.,12.,0.,'m',
        (('Water heat capacity','70,000 J/K'),('Starting water temperature','72°F'),('Cooling time','2.0 hours'),
         ('Compressor power limit','100 W'),('Available condenser elevation change, Δz','0–12 m')),
        .9),
    ComponentRoundSpec(
        'valve','valve','THE BACKSTAGE PARTY LOAD','THE PARTY CHALLENGE',
        "Taylor is hosting friends backstage after the show. Food and drinks for 20 people must cool while she performs "
        "for 3.5 hours. The expansion valve must meter the refrigerant so the large load reaches 36–41°F.",
        'The food and drinks reach 36–41°F before Taylor and her friends arrive.',
        'If the party load misses 36–41°F, the food and drinks are not ready for Taylor’s guests.',
        'food and drinks for 20 people',72.,36.,41.,3.5,85_200.,'Δ(V²/2)','#4e859d',
        'The expansion valve restricts the refrigerant, lowering its pressure and changing its velocity before the evaporator.',
        'Valve opening • percent of maximum flow area',60.,100.,65.,'%',
        (('Combined party-load heat capacity','85,200 J/K'),('Starting food temperature','72°F'),('Cooling time','3.5 hours'),
         ('Compressor power limit','170 W'),('Inherited evaporator setting, Q̇','170 W')),
        2.0),
)


class ComponentRoundSession:
    SPECIFIC_COOLING_J_PER_KG = 160_000.
    MIN_MASS_FLOW = .0002
    MAX_MASS_FLOW = .0040

    def __init__(self,index):
        self.index=index;self.spec=ROUND_SPECS[index]
        self.mass_flow=.0011;self.evaporator_capacity_w=170.
        self.compressor_power_w=40. if index==0 else (100. if index==1 else 170.)
        self.condenser_elevation_m=0. if index==1 else 12.
        self.valve_opening_percent=65.
        self.component_revealed=False;self.component_inspected=False;self.failed_once=False
        self.phase='planning';self.elapsed_seconds=0.;self.temperature_f=self.spec.initial_f;self.outcome=None

    @property
    def duration_seconds(self):return self.spec.duration_hours*3600.

    @property
    def current_control(self):
        return (self.compressor_power_w if self.spec.component=='compressor' else
                self.condenser_elevation_m if self.spec.component=='condenser' else self.valve_opening_percent)

    def control_for(self,component):
        return (self.compressor_power_w if component=='compressor' else
                self.condenser_elevation_m if component=='condenser' else self.valve_opening_percent)

    @property
    def condenser_capacity_w(self):
        """Map the condenser elevation setting to the progression capacity.

        The progression game uses a qualitative equipment model: increasing
        Δz from 0 to 12 m raises the condenser limit from 50 W to 120 W while
        making the potential-energy term visible in the SSSF balance.
        """
        elevation_fraction=self.condenser_elevation_m/12.
        return 50.+70.*max(0.,min(1.,elevation_fraction))

    @property
    def cooling_rate_w(self):
        rate=min(self.mass_flow*self.SPECIFIC_COOLING_J_PER_KG,self.evaporator_capacity_w)
        rate=min(rate,self.compressor_power_w*self.spec.compressor_cop)
        if self.index>=1:rate=min(rate,self.condenser_capacity_w)
        if self.index>=2:rate*=self.valve_opening_percent/100.
        return max(0.,rate)

    def temperature_after(self,seconds):
        delta_k=self.cooling_rate_w*max(0.,seconds)/self.spec.heat_capacity_j_per_k
        return self.spec.initial_f-delta_k*9/5

    def set_mass_flow(self,value):
        if self.phase!='planning':return False
        value=float(value)
        if not self.MIN_MASS_FLOW<=value<=self.MAX_MASS_FLOW:raise ValueError('Mass flow is outside the available range.')
        self.mass_flow=value;return True

    def set_evaporator_capacity(self,value):
        """Keep the already-introduced evaporator adjustable in later rounds."""
        if self.phase!='planning':return False
        value=float(value)
        if not 100.<=value<=220.:raise ValueError('Evaporator setting is outside its range.')
        self.evaporator_capacity_w=value;return True

    def reveal_component(self):self.component_revealed=True
    def inspect_component(self):self.component_revealed=True;self.component_inspected=True

    def set_component_control(self,value):
        if self.phase!='planning' or not self.component_inspected:return False
        value=float(value)
        if not self.spec.control_min<=value<=self.spec.control_max:raise ValueError('Component setting is outside its range.')
        if self.spec.component=='compressor':self.compressor_power_w=value
        elif self.spec.component=='condenser':self.condenser_elevation_m=value
        else:self.valve_opening_percent=value
        return True

    def set_component_control_for(self,component,value):
        if self.phase!='planning':return False
        spec=next(item for item in ROUND_SPECS if item.component==component)
        value=float(value)
        if not spec.control_min<=value<=spec.control_max:raise ValueError('Component setting is outside its range.')
        if component=='compressor':self.compressor_power_w=value
        elif component=='condenser':self.condenser_elevation_m=value
        else:self.valve_opening_percent=value
        return True

    def start(self):
        if self.phase!='planning':return False
        self.phase='running';self.elapsed_seconds=0.;self.temperature_f=self.spec.initial_f;self.outcome=None;return True

    def advance(self,seconds):
        if self.phase!='running':return False
        self.elapsed_seconds=min(self.duration_seconds,self.elapsed_seconds+max(0.,float(seconds)))
        self.temperature_f=self.temperature_after(self.elapsed_seconds)
        if self.elapsed_seconds>=self.duration_seconds:
            self.phase='result'
            self.outcome=('too_warm' if self.temperature_f>self.spec.target_max_f else
                          'too_cold' if self.temperature_f<self.spec.target_min_f else 'success')
            if self.outcome!='success':self.failed_once=True
        return True

    def retry(self):
        if self.phase!='result':return False
        self.phase='planning';self.elapsed_seconds=0.;self.temperature_f=self.spec.initial_f;self.outcome=None;return True

    @property
    def result_guidance(self):
        direction='increasing' if self.outcome=='too_warm' else 'decreasing'
        if not self.component_revealed:
            return (f'Mass flow rate and the evaporator cannot solve this challenge by themselves. '
                    f'You MUST use the {self.spec.component} to reach the target. Continue to meet the {self.spec.component}.')
        if not self.component_inspected:
            return (f'The {self.spec.component} is required for this challenge. You MUST select its active card, '
                    f'look inside, and adjust {self.spec.control_name.lower()} before the refrigerator can succeed.')
        return (f'The {self.spec.load_name} finished {"too warm" if self.outcome=="too_warm" else "too cold"}. '
                f'Try {direction} {self.spec.control_name.lower()}, then test the refrigerator again.')
