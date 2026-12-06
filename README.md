# What The Fridge — Streamlit and macOS editions

## Run the required Streamlit application

The browser edition is the submission entry point. From this folder, create a
virtual environment, install the listed packages, and launch `app.py`:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

The Streamlit application includes the five-round progressive game, animated
refrigerant loop, first-law proof page, AI acknowledgements, and an interactive
refrigeration-cycle laboratory. Browser rounds start ready to run without the
desktop edition's device-placement gate. The native macOS/Tkinter edition
remains available through `main.py` and the packaged Mac application.

### Deploy with Streamlit Community Cloud

1. Push this folder to a GitHub repository.
2. In Streamlit Community Cloud, choose **Create app** and select that repository.
3. Choose the `main` branch and enter `app.py` as the main file.
4. Deploy. No passwords, API keys, or secrets are required by this project.

The `.gitignore` excludes local environments, build products, secrets, and
packaged applications. `requirements.txt` lists every non-standard package
required by the web simulation.

## Desktop edition background

A Python desktop game about designing a refrigerator and cooling a cute food crew. Version 0.5 rebuilds the opening around short, explicit feedback loops: plan a design, run it for one fictional hour, and review the result. Claude's three original scripts remain unchanged in `original/` in the ZIP.

## Introductory level flow

- **Level 1 — Mass flow:** the entire four-device cycle is visible immediately, with no thermodynamic graphs. The only control is shared refrigerant mass flow. A live meter compares predicted one-hour cooling energy with the required energy, so moving the slider gives immediate cause-and-effect feedback.
- **Level 2 — Cooling vs. power:** the cooling requirement increases and a compressor-power ceiling is added. Raising mass flow enough to meet cooling exceeds the initial power limit, so the player must open and tune the cycle components to satisfy both requirements. Thermodynamic plots are introduced here.

Each round has two active phases. During **PLAN**, the one-hour clock is frozen and controls are editable. During **RUN**, settings lock and a large analog minute hand advances through one fictional hour. **REVIEW** reports the two visible pass/fail requirements and offers a free revision and retry.

The teaching levels use a fixed refrigerating effect per kilogram, so `Qdot_L = mdot * q_specific`. This preserves a closed R-134a first-law model while making the Level 1 mass-flow relationship direct and monotonic.

## Start on a Mac

Extract the complete ZIP into a fresh folder and open `fridge_game`.

If you already have Python and installed the previous version's dependencies, you can launch with your existing Mac environment. The new launcher can also set up a fresh one:

1. Open Terminal.
2. Type `cd` followed by a space, drag the `fridge_game` folder into Terminal, and press Return.
3. Run:

```bash
bash START_MAC.command
```

The launcher creates `.venv-mac`, installs missing dependencies, and opens the title screen. It needs internet for the first installation. You can also double-click `START_MAC.command` in Finder when its executable permission is preserved. If Finder refuses to launch it, the Terminal command above runs the same script. Python with Tcl/Tk support must already be installed; the standard python.org macOS installer is a suitable source. Windows environments cannot be copied to a Mac.

To launch manually after setup:

```bash
.venv-mac/bin/python main.py
```

## Start on Windows

Extract the complete ZIP, open `fridge_game`, and double-click `START_WINDOWS.bat`. It creates a Windows virtual environment, installs dependencies and starts `main.py`. Install Python 3.11 or newer with Tcl/Tk support if needed. Internet is needed for initial setup.

For a manual launch on any desktop platform:

```bash
python3 -m venv .venv
# macOS / Linux:
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

Linux may need the system `python3-tk` package. Google Colab cannot open this native desktop window; `COLAB_PHYSICS_CHECK.ipynb` remains available for inspecting calculations and static plots.

## Menu and first-game navigation

- **New Game** → Level 1 / Level 2 → planning dashboard → one-hour run → review.
- **How to Play** → basic controls, objectives, rounds, scoring and parcel explanation → Back to Title.
- **Acknowledgements on AI** → placeholder statement → Back to Title.

`AI_ACKNOWLEDGEMENTS.txt` contains the editable AI statement. The current placeholder is intentionally limited to “Details about AI use in this project will be added here.” Edit the text and relaunch to update the screen.

Reading title-menu information starts no scenario or food clock. Returning to Title during a cooling round freezes execution. Starting a new game starts a fresh scenario; session saves are not permanent.

## Plan → Run → Review

**PLAN:** food time is paused. Watch the cooling feedback meter while adjusting the available controls. Level 1 exposes only mass flow; Level 2 unlocks component controls and focused views.

**RUN:** press Start cooling round. The cycle settings lock and one simulated hour runs at the selected playback speed. A large round clock shows the minute hand advancing from 0 to 60 minutes.

**REVIEW:** results show cooling energy delivered versus required and, in Level 2, compressor power versus the maximum. Revisions and retries are free.

**Revise & retry:** returns to planning with original food temperatures, zero elapsed time and the pre-test food layout. Fixed scenario conditions stay the same. Revisions and retries do not spend credits.

Each level currently has one cooling round, plus the optional automatic reserve demonstration. Progressive waves of additional food are not included.

## Classroom-style focused views

Double-click a device to show:

- A distinct animated cutaway and dashed refrigerant control-volume boundary.
- Inlet and outlet flow arrows with state numbers.
- Pressure in kPa, temperature in K, mass flow in kg/s, velocity in m/s and elevation in m at both external flow ports.
- Heat/work transfer directions and numerical rates in W; zero heat or work is explicitly shown when applicable.
- A full SSSF first-law balance and closure residual.
- Tabs for controls, additional state properties and fixed givens.

After the first pass, the Control volume menu also offers adjacent pairs and triples, including the evaporator → compressor wraparound. Non-adjacent selections are excluded. The whole-cycle choice has no external mass-flow inlet/outlet and explicitly identifies the closed boundary. Internal shared-stream terms cancel in combined balances; component heat/work arrows retain their respective locations and net totals appear in the equation.

## The gold refrigerant character

The face represents a parcel of refrigerant, not a molecular-dynamics simulation. One clock determines its position in the schematic, focused views, and both thermodynamic plots. It traverses connecting pipes continuously; the plot markers hold at a shared state during that pipe transit. Device paths shown on plots are sampled from the same cached property path used by the moving markers.

Use Pause parcel, Parcel speed and Follow one lap. The guided first pass instead replays the current device. These controls are independent of the food-simulation clock, so the parcel can move while planning and can be paused independently during execution.

**Timing is illustrative.** Assumed relative path lengths and endpoint velocities shape the display durations; a minimum duration keeps fast devices visible. Normal playback takes about 16 animation seconds per full lap. Within a segment, a positive interpolated velocity profile changes relative progress. Minimum display times, path assumptions and geometry mean this is not a predicted physical residence time or a solved internal flow field. Graph distance is not physical distance or velocity. No CFD is performed.

Teal-to-violet background particles show relative velocity. The gold outlined face is intentionally distinct. Liquid/vapor patterns are qualitative: bubble count and occupied pipe volume do not equal vapor mass quality.

## Units and numerical notation

Controls/readouts use kg/s, m², K and kPa. Enthalpy and entropy use kJ/kg and kJ/(kg K). Calculations retain full SI precision internally.

Displayed coefficients have three decimals: `2.500 × 10⁻³ kg/s`. A `× 10⁰` factor is omitted, e.g. `4.000 m/s`. Typed input accepts ordinary decimals, `2.500e-3`, or `2.500 * 10^-3`. Untouched displays do not round the underlying value. Time, credits, percentages and scores use readable ordinary notation.

## Scenario controls and assumptions

| Group | Player controls | Fixed |
|---|---|---|
| Global | Mass flow rate | Same mass flow throughout the single-path SSSF refrigerant loop |
| Compressor | Inlet and outlet areas | Isentropic efficiency, adiabatic operation, port heights, speed/area limits |
| Condenser | Condensing temperature | Subcooling, intended heat rejection, connecting area/heights |
| Expansion valve | Pressure drop | No shaft work, adiabatic operation, connecting areas/heights |
| Evaporator | Small / medium / large capacity package | Each package's rated cooling rate, connecting areas/heights |

There is no additional component insulation heat rate in the default scenarios. The optional `Level.leaks` field remains available for class problems with explicitly specified extra heat transfer, and defaults to zero. Cabinet heat gain is a separate cooling load. Elevations share connection states and telescope to zero around the full cycle.

Home ratings are 170 / 255 / 340 W; restaurant ratings are 2550 / 3825 / 5100 W. The UI uses fixed scenario seed 310 for repeatable comparisons. Home includes soup, produce, drinks and portioned cooked turkey; the restaurant includes portioned cooked turkey, cooked rice and produce. Food conductances, heat capacities, dimensions/animation assumptions and equipment prices are educational assumptions, not measurements or real quotations.

## Physics and signs

Every component retains all terms:

`Qdot - Wdot = mdot * (delta_h + delta_V_squared / 2 + g * delta_z)`

Positive heat enters the refrigerant; positive shaft work leaves it. Compressor work input is negative Wdot in this signed equation. Red arrows show heat entering, blue arrows show heat leaving, and purple arrows show shaft work direction. These colors describe transfer direction, not temperature.

Shared states are 1: compressor inlet / evaporator outlet; 2: compressor outlet / condenser inlet; 3: condenser outlet / valve inlet; 4: valve outlet / evaporator inlet. Adjustable compressor port boundaries are shared with adjoining exchanger control volumes, including area transitions. The valve and evaporator solve total enthalpy `h + V²/2 + gz`; the valve is not necessarily constant in static enthalpy when KE/PE changes matter.

The compressor uses a static enthalpy-rise isentropic-efficiency closure. Actual shaft input then follows the full first law, including KE and PE. This is an educational closure, not a compressor performance map. Property, first/second-law, temperature, phase, velocity and design-bound checks reject inadmissible operating points. Both the evaporator and condenser include outlet-temperature feasibility checks.

## Food placement and targets

Food uses a transient lumped model `dU = m*cp*dT` against an ideal controlled cabinet-air node at 277.15 K. Food UA limits requested cooling; the total is capped by evaporator capacity minus cabinet heat gain. Electrical energy uses a simple thermostat-duty estimate. Cabinet air pull-down, resolved air flow, food core gradients and bacterial growth are not calculated.

Illustrative placement multipliers are 1.35× UA at two cooling spots, 1.00× at four main-shelf spots, and 0.80× at two door spots. Blocking the labeled vent reduces all conductances by 0.70×; the obstructing item also uses 0.65× UA. Each position holds one item. These zones are game assumptions, not universal refrigerator temperature maps. Moving food changes its cooling rate and allocation of finite capacity, never its deadline or past history.

Cooked-food cooling follows the FDA Food Code §3-501.14 benchmark: from 57°C to 21°C within two hours, and to 5°C or below within six total hours, starting at the 57°C crossing. The game also requires all food to reach 5°C by the end of the six-hour round. Produce/drinks have a game target, not the cooked-food rule. Home uses this model-code cooling benchmark for education rather than asserting a household legal requirement. Turkey artwork represents portions in shallow containers.

Hover cards link to:

- FDA Food Code, cooling §3-501.14 and cold holding §3-501.16: https://www.fda.gov/media/164194/download
- FDA home refrigeration guidance: https://www.fda.gov/food/people-risk-foodborne-illness/tips-chill-food-food-safety-moms-be

Faces and color changes communicate game status; appearance cannot determine actual food safety or spoilage. Refrigerated shelf-life extension is not calculated.

## COP and scoring

`COP = useful evaporator cooling / compressor shaft input`

`COP_Carnot = T_cabinet / (T_ambient - T_cabinet)` using kelvin.

`reserve = maximum food mass passing all targets / assigned food mass`

`score = 100 * (COP / COP_Carnot) * min(reserve, 2)`

A score requires an admissible cycle, budget compliance and success on the original food challenge. The reserve search scales all food masses together while keeping settings, start temperatures, deadlines and the recorded placement timeline unchanged. Conductances stay fixed. Twelve bisection steps search 1×–8× mass; if 8× succeeds, reserve is reported as a lower bound. The multiplier always caps at 2×.

Both plots show calculated player states with illustrative connections, an ideal vapor-compression reference and a separate reversible Carnot reference between cabinet/room reservoirs. Carnot loop width is a display choice; geometric distance or enclosed area is never used for scoring. The numerical Carnot fraction remains separate from the game multiplier.

## Validation

```bash
python -m unittest discover -s . -p 'test_*py' -v
python test_real_r134a.py
python validate_textbook.py
```

- 30 logic/gameplay checks passed with an explicitly selected toy property backend. They cover component/combined balances, KE/PE, bounds, food energy/deadlines/placement replay, reserve scoring, notation, path continuity, parcel pause/lap behavior and synchronized graph coordinates.
- Native Tk workflow coverage from version 0.4 remains in the regression suite. Version 0.5 adds direct checks for the Level 1 mass-flow target and the Level 2 cooling/power tradeoff; a fresh visual pass should accompany interface changes.
- **Real R134a checks remain pending:** CoolProp could not be installed in the authoring environment. `test_real_r134a.py` includes 24 real-fluid cycle cases and eight baseline food/scoring checks for running after installation.
- Windows/macOS-specific rendering, launch permissions and DPI behavior still need local checks. The Mac launcher syntax is checked, but no macOS host is available here.
- `validate_textbook.py` must still be checked against your actual independently solved class problem. Remembered reference numbers are not independent textbook validation.

Normal play never substitutes toy properties for R134a. Toy properties are imported only by validation/test helpers.

## Source map

`main.py`: menus, guided navigation, rounds and synchronized view controller. `engine_ui.py`: shared controls, food interaction and equation highlighting. `control_volume.py`: adjacent groups and classroom diagrams. `tracer.py`: illustrative parcel timing and shared property paths. `plots.py`: diagrams and parcel markers. `visuals.py`: vector art. `startup.py`: mission/review lightbox. `thermo.py`: four-component refrigerant model. `food.py`: transient food/placement replay. `levels.py`: scenario assumptions and costs. `scoring.py`: reserve evaluation. `display.py`: units/notation. `AI_ACKNOWLEDGEMENTS.txt`: editable placeholder statement.

Still open for a later version: your completed AI statement, independent class-problem validation, permanent save files, and progressive multi-round food waves.
