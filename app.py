"""Streamlit edition of What The Fridge.

This entry point makes the project's progressive refrigeration simulation
available in a browser while preserving the desktop edition's teaching
sequence, visual language, and interactive refrigeration-cycle controls.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import streamlit as st

from charcuterie import CharcuterieSession
from component_rounds import ComponentRoundSession, ROUND_SPECS
from levels import design_for, make_level
from onboarding import OnboardingSession
from plots import cycle_figure
from thermo import Params, solve_cycle


ROOT = Path(__file__).resolve().parent
INK = "#243d4b"
ORANGE = "#f27622"
PURPLE = "#8b5cc7"
GREEN = "#2f8f79"
BLUE = "#4e91bd"
CREAM = "#fbfaf6"


st.set_page_config(
    page_title="What The Fridge",
    page_icon=str(ROOT / "assets" / "app-icon-final.png"),
    layout="wide",
)

st.markdown(
    f"""
    <style>
    .stApp {{ background: {CREAM}; color: {INK}; }}
    [data-testid="stHeader"] {{ background: rgba(251,250,246,.92); }}
    h1, h2, h3 {{ color: {INK}; letter-spacing: .01em; }}
    .wtf-shell {{
        border: 9px solid #3d9380; border-radius: 18px; padding: 2rem;
        background: #fffdf9; box-shadow: 0 12px 30px rgba(36,61,75,.12);
    }}
    .wtf-title {{ font-size: clamp(3rem, 7vw, 6.8rem); font-weight: 900;
        line-height: .95; text-align: center; margin: .25rem 0; }}
    .wtf-orange {{ color: {ORANGE}; }} .wtf-purple {{ color: {PURPLE}; }}
    .wtf-subtitle {{ color: #667d87; text-align:center; font-weight:700;
        letter-spacing:.08em; margin: 1rem 0 2rem; }}
    .round-kicker {{ color:{ORANGE}; font-weight:800; letter-spacing:.08em; }}
    .loop {{ border: 12px solid #3d9380; border-radius: 22px; min-height: 210px;
        padding: 1.4rem; background:#eff7f4; position:relative; }}
    .loop-grid {{ display:grid; grid-template-columns:repeat(4,1fr); gap:1rem;
        align-items:center; min-height:150px; }}
    .device {{ border:3px solid {PURPLE}; background:#f5effc; border-radius:10px;
        padding:.8rem .4rem; text-align:center; color:{INK}; font-weight:800; }}
    .device.pending {{ border-style:dashed; color:#6f7f87; background:white; }}
    .particle-row {{ color:{ORANGE}; letter-spacing:.45rem; font-size:1.15rem;
        text-align:center; margin-top:.7rem; white-space:nowrap; overflow:hidden; }}
    .target-card {{ background:#fff7d5; border-left:7px solid #d3a820;
        border-radius:6px; padding:1rem 1.2rem; margin:.8rem 0; }}
    .equation {{ background:#fff7d5; padding:1rem; border-radius:6px;
        font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:1.1rem;
        color:{INK}; }}
    .proof-section {{ background:white; border:1px solid #d5e1dd;
        border-radius:12px; padding:1.4rem; margin:1rem 0; }}
    .celebration {{ border:6px solid {PURPLE}; padding:2rem; text-align:center;
        background:white; border-radius:14px; }}
    div.stButton > button {{ border-radius:7px; min-height:3rem; font-weight:750; }}
    </style>
    """,
    unsafe_allow_html=True,
)


ROUND_NAMES = (
    "Mass Flow Foundation",
    "Meet the Evaporator",
    "Use the Compressor",
    "Use the Condenser",
    "Use the Expansion Valve",
)
def initialize_state() -> None:
    defaults = {
        "page": "title",
        "round_index": 0,
        "round_results": {},
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def go(page: str) -> None:
    st.session_state.page = page


def reset_game() -> None:
    st.session_state.round_index = 0
    st.session_state.round_results = {}
    st.session_state.page = "game"


def top_back(label: str = "Return to Title") -> None:
    if st.button(f"← {label}", key=f"back-{st.session_state.page}"):
        go("title")
        st.rerun()


def title_particle_banner() -> None:
    particles = []
    for number in range(15):
        particles.append(
            '<circle r="7" fill="#ef7622" stroke="#243d4b" stroke-width="2">'
            f'<animateMotion dur="9s" begin="{-number * .6}s" repeatCount="indefinite">'
            '<mpath href="#title-loop"/></animateMotion>'
            '<animate attributeName="fill" dur="9s" repeatCount="indefinite" '
            'values="#ef7622;#4e91bd;#68bfae;#f4cd63;#ef7622" keyTimes="0;.25;.5;.75;1"/>'
            '</circle>'
        )
    st.iframe(
        f"""
        <style>.wtf-title-loop{{margin:.2rem 0 1rem}}.wtf-title-loop svg{{width:100%;height:auto;display:block}}</style>
        <div class="wtf-title-loop"><svg viewBox="0 0 940 130" aria-label="Animated refrigerant loop">
          <defs><path id="title-loop" d="M45 24 H895 V106 H45 V24" fill="none"/></defs>
          <path d="M45 24 H895 V106 H45 V24" fill="none" stroke="#243d4b" stroke-width="22" stroke-linejoin="round"/>
          <path d="M45 24 H895 V106 H45 V24" fill="none" stroke="#3d9380" stroke-width="16" stroke-linejoin="round"/>
          <g fill="#f3ecfb" stroke="#8b5cc7" stroke-width="4">
            <rect x="20" y="8" width="70" height="48" rx="7"/><rect x="850" y="8" width="70" height="48" rx="7"/>
            <rect x="20" y="78" width="70" height="44" rx="7"/><rect x="850" y="78" width="70" height="44" rx="7"/>
          </g>
          {''.join(particles)}
        </svg></div>
        """,
        height=145,
        alt="Animated refrigerant loop",
    )


def render_title() -> None:
    st.markdown(
        '<div class="wtf-title"><span class="wtf-orange">WHAT THE</span> '
        '<span class="wtf-purple">FRIDGE</span></div>'
        '<div class="wtf-subtitle">STEADY-STATE • STEADY-FLOW REFRIGERATION</div>',
        unsafe_allow_html=True,
    )
    title_particle_banner()
    art, menu = st.columns([1.05, 1], gap="large")
    with art:
        st.image(ROOT / "assets" / "app-icon-final.png", width=310)
        st.caption("FOUR LOADS • ONE REFRIGERATION CYCLE")
    with menu:
        st.subheader("START OR EXPLORE")
        if st.button("New Game", type="primary", use_container_width=True):
            reset_game()
            st.rerun()
        if st.button("See a Realistic Refrigerator", use_container_width=True):
            go("realistic")
            st.rerun()
        if st.button("Proof • First-Law Verification", use_container_width=True):
            go("proof")
            st.rerun()
        if st.button("Acknowledgements on A.I.", use_container_width=True):
            go("ack")
            st.rerun()


def device_loop(current_round: int, active: bool) -> None:
    """Draw the same four-device loop with browser-native particle animation."""
    positions = (
        ("Compressor", 135, 140, 125, 72, 2),
        ("Condenser", 390, 36, 160, 70, 3),
        ("Expansion Valve", 680, 140, 125, 72, 4),
        ("Evaporator", 390, 255, 160, 70, 1),
    )
    device_svg = []
    for name, x, y, width, height, unlock_round in positions:
        unlocked = unlock_round <= current_round
        target = (not active and unlock_round == current_round + 1)
        if current_round == 0 and active:
            # The mass-flow lesson is the one round that starts without placement.
            unlocked = True
        if unlocked:
            fill, stroke, dash, label = "#f3ecfb", PURPLE, "", name.upper()
        elif target:
            fill, stroke, dash, label = "#fffdf9", PURPLE, 'stroke-dasharray="9 6"', "PLACE DEVICE HERE"
        else:
            fill, stroke, dash, label = "#f4f1eb", "#a5aaa8", 'stroke-dasharray="6 6"', "LOCKED"
        words = label.split()
        font_size = 12 if len(words) <= 2 else 10
        start_y = y + height / 2 - (len(words) - 1) * 8 + 4
        text_lines = "".join(
            f'<tspan x="{x + width / 2}" y="{start_y + line * 16}">{word}</tspan>'
            for line, word in enumerate(words)
        )
        device_svg.append(
            f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="10" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="5" {dash}/>'
            f'<text text-anchor="middle" font-family="Arial,sans-serif" font-size="{font_size}" '
            f'font-weight="800" fill="#243d4b">{text_lines}</text>'
        )
    particles = []
    for number in range(18):
        begin = -(number * .48)
        motion = (
            f'<animateMotion dur="8.6s" begin="{begin}s" repeatCount="indefinite" rotate="auto">'
            '<mpath href="#refrigerant-path"/></animateMotion>'
            if active
            else ""
        )
        particles.append(
            '<circle r="9" fill="#ef7622" stroke="#243d4b" stroke-width="3">'
            f'{motion}'
            '<animate attributeName="fill" dur="8.6s" repeatCount="indefinite" '
            'values="#ef7622;#4e91bd;#68bfae;#f4cd63;#ef7622" keyTimes="0;.25;.5;.75;1"/>'
            '</circle>'
        )
    if not active:
        particles = [
            f'<circle cx="{215 + i * 33}" cy="76" r="9" fill="#ef7622" stroke="#243d4b" stroke-width="3"/>'
            for i in range(14)
        ]
    status = "REFRIGERANT LOOP RUNNING" if active else "CYCLE PAUSED • PLACE THE DEVICE TO BEGIN"
    st.iframe(
        f"""
        <style>
        .wtf-cycle-frame{{background:#eff7f4;border:2px solid #c7ddd6;border-radius:14px;padding:5px}}
        .wtf-cycle-frame svg{{width:100%;height:auto;display:block}}
        </style>
        <div class="wtf-cycle-frame">
        <svg viewBox="0 0 940 355" role="img" aria-label="Animated four-device refrigeration loop">
          <defs>
            <path id="refrigerant-path" d="M200 76 H740 V290 H200 V76" fill="none"/>
          </defs>
          <path d="M200 76 H740 V290 H200 V76" fill="none" stroke="#243d4b" stroke-width="34" stroke-linejoin="round"/>
          <path d="M200 76 H740 V290 H200 V76" fill="none" stroke="#3d9380" stroke-width="25" stroke-linejoin="round"/>
          {''.join(particles)}
          {''.join(device_svg)}
          <text x="470" y="345" text-anchor="middle" font-family="Arial,sans-serif" font-size="15" font-weight="800" fill="#526b72">{status}</text>
        </svg>
        </div>
        """,
        height=395,
        alt="Animated four-device refrigeration loop",
    )


def temperature_plot(initial: float, final: float, hours: float, low: float, high: float):
    time_hours = np.linspace(0, hours, 61)
    temperature = np.linspace(initial, final, 61)
    fig, ax = plt.subplots(figsize=(8.6, 3.2), facecolor=CREAM)
    ax.plot(time_hours, temperature, color=BLUE, linewidth=3, label="Load temperature")
    ax.axhspan(low, high, color="#82c9a8", alpha=.35, label="Target range")
    ax.set(xlabel="Simulated time [hours]", ylabel="Temperature [°F]")
    ax.grid(alpha=.18)
    ax.legend(loc="best")
    fig.tight_layout()
    return fig


def round_controls(round_index: int):
    if round_index == 0:
        st.markdown(
            '<div class="target-card"><b>Taylor\'s water:</b> cool 40 kg of water from 75°F into '
            'the 55–60°F target during a two-hour show.</div>',
            unsafe_allow_html=True,
        )
        mass_flow = st.slider(
            "Global refrigerant mass flow, ṁ [kg/s]",
            OnboardingSession.MIN_MASS_FLOW,
            OnboardingSession.MAX_MASS_FLOW,
            OnboardingSession.DEFAULT_MASS_FLOW,
            .00005,
            format="%.5f",
        )
        final = OnboardingSession.temperature_after(mass_flow, OnboardingSession.DURATION_SECONDS)
        cooling = mass_flow * OnboardingSession.SPECIFIC_COOLING_J_PER_KG
        return final, cooling, 75.0, 55.0, 60.0, 2.0

    if round_index == 1:
        st.markdown(
            '<div class="target-card"><b>Charcuterie load:</b> cool the load from 72°F into the '
            '36–41°F target during Taylor\'s 3.5-hour show.</div>',
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns(2)
        mass_flow = c1.slider("Mass flow, ṁ [kg/s]", .0002, .0040, .0010, .00005, format="%.5f")
        evaporator = c2.slider("Evaporator heat absorption, Q̇ [W]", 100.0, 220.0, 130.0, 1.0)
        final = CharcuterieSession.temperature_after(
            mass_flow, evaporator, CharcuterieSession.DURATION_SECONDS
        )
        cooling = min(mass_flow * 160_000.0, evaporator)
        return final, cooling, 72.0, 36.0, 41.0, 3.5

    session = ComponentRoundSession(round_index - 2)
    spec = session.spec
    st.markdown(f'<div class="target-card"><b>{spec.short_title}:</b> {spec.story}</div>', unsafe_allow_html=True)
    columns = st.columns(min(round_index + 1, 4))
    mass_flow = columns[0].slider(
        "Mass flow, ṁ [kg/s]", .0002, .0040, .0011, .00005, format="%.5f", key=f"m-{round_index}"
    )
    evaporator = columns[1].slider(
        "Evaporator Q̇ [W]", 100.0, 220.0, 170.0, 1.0, key=f"e-{round_index}"
    )
    compressor = session.compressor_power_w
    condenser = session.condenser_elevation_m
    valve = session.valve_opening_percent
    if round_index >= 2:
        compressor = columns[2].slider(
            "Compressor Ẇ [W]", 40.0, 100.0, float(compressor), 1.0, key=f"c-{round_index}"
        )
    if round_index >= 3:
        condenser = columns[3].slider(
            "Condenser Δz [m]", 0.0, 12.0, float(condenser), .5, key=f"z-{round_index}"
        )
    if round_index >= 4:
        valve = st.slider(
            "Expansion-valve opening [% of maximum flow area]",
            60.0, 100.0, float(valve), 1.0, key=f"v-{round_index}"
        )
    session.mass_flow = mass_flow
    session.evaporator_capacity_w = evaporator
    session.compressor_power_w = compressor
    session.condenser_elevation_m = condenser
    session.valve_opening_percent = valve
    final = session.temperature_after(session.duration_seconds)
    return (
        final,
        session.cooling_rate_w,
        spec.initial_f,
        spec.target_min_f,
        spec.target_max_f,
        spec.duration_hours,
    )


def render_game() -> None:
    top_back()
    index = st.session_state.round_index
    st.markdown(f'<div class="round-kicker">ROUND {index + 1} OF {len(ROUND_NAMES)}</div>', unsafe_allow_html=True)
    st.title(ROUND_NAMES[index])
    # Streamlit rounds begin ready to play. Device placement remains a desktop-only
    # mechanic so the browser version never blocks the controls or simulation.
    device_loop(index, True)

    final, cooling, initial, low, high, hours = round_controls(index)
    m1, m2, m3 = st.columns(3)
    m1.metric("Predicted final temperature", f"{final:.1f}°F")
    m2.metric("Useful cooling rate", f"{cooling:.1f} W")
    m3.metric("Target", f"{low:.0f}–{high:.0f}°F")
    st.markdown(
        '<div class="equation">Q̇ − Ẇ = ṁ [ Δh + Δ(V²/2) + gΔz ]</div>',
        unsafe_allow_html=True,
    )

    if st.button("TEST MY FRIDGE", type="primary", use_container_width=True, key=f"test-{index}"):
        outcome = "success" if low <= final <= high else ("too_warm" if final > high else "too_cold")
        st.session_state.round_results[index] = {
            "outcome": outcome,
            "final": final,
            "cooling": cooling,
            "initial": initial,
            "low": low,
            "high": high,
            "hours": hours,
        }
        st.rerun()

    result = st.session_state.round_results.get(index)
    if not result:
        st.caption("Adjust the available controls, watch the prediction, and test the refrigerator when ready.")
        return
    st.pyplot(
        temperature_plot(initial, result["final"], hours, low, high),
        clear_figure=True,
        use_container_width=True,
    )
    if result["outcome"] == "success":
        st.success(f"Success — the load finished at {result['final']:.1f}°F inside the target range.")
        if index < len(ROUND_NAMES) - 1:
            if st.button("Continue to the next round →", type="primary"):
                st.session_state.round_index += 1
                st.rerun()
        else:
            st.balloons()
            st.markdown(
                '<div class="celebration"><h2>YOU COMPLETED WHAT THE FRIDGE!</h2>'
                '<p>Every device is unlocked and the full SSSF cycle is complete.</p></div>',
                unsafe_allow_html=True,
            )
    elif result["outcome"] == "too_warm":
        st.error(f"The load finished at {result['final']:.1f}°F, above the target. Increase effective cooling.")
    else:
        st.error(f"The load finished at {result['final']:.1f}°F, below the target. Reduce effective cooling.")


@st.cache_data(show_spinner=False)
def reference_design():
    level, _ = make_level("home", seed=310)
    design = design_for(level)
    return design.m_dot, design.A_in, design.A_out, design.T_cond, design.dP_valve


def render_realistic() -> None:
    top_back()
    st.title("See a Realistic Refrigerator")
    st.write(
        "Use the view controls to connect the four cycle devices to their physical locations in a refrigerator. "
        "The cabinet is slightly transparent so the piping and refrigerant flow remain visible."
    )
    controls, model = st.columns([1, 4], gap="large")
    with controls:
        st.subheader("VIEW")
        view = st.radio(
            "Refrigerator view",
            ("Front", "Right side", "Left side", "Back", "Top", "Bottom"),
            label_visibility="collapsed",
        )
        st.markdown("**VISUAL GUIDE**")
        st.markdown("🟧 High-pressure vapor")
        st.markdown("🟦 High-pressure liquid")
        st.markdown("🟩 Low-pressure mixture")
        st.markdown("🟨 Low-pressure vapor")
        st.markdown("🟪 Device")
        st.markdown("🟫 Food")
        if st.button("Refrigerant Cycle Diagrams", use_container_width=True):
            go("lab")
            st.rerun()
    with model:
        flip = "scale(-1 1) translate(-900 0)" if view == "Left side" else ""
        door = (
            '<g><rect x="55" y="88" width="210" height="440" rx="16" fill="#dceae5" '
            'stroke="#5f7f76" stroke-width="8"/><line x1="245" y1="150" x2="245" y2="470" '
            'stroke="#5f7f76" stroke-width="6"/><rect x="88" y="160" width="115" height="55" rx="9" '
            'fill="#c69b67"/><rect x="88" y="245" width="115" height="55" rx="9" fill="#c69b67"/>'
            '<rect x="88" y="330" width="115" height="55" rx="9" fill="#c69b67"/></g>'
            if view == "Front"
            else ""
        )
        particles = []
        for number in range(16):
            particles.append(
                '<circle r="8" fill="#ef7622" stroke="#243d4b" stroke-width="2">'
                f'<animateMotion dur="7.8s" begin="{-number * .48}s" repeatCount="indefinite">'
                '<mpath href="#physical-flow"/></animateMotion>'
                '<animate attributeName="fill" dur="7.8s" repeatCount="indefinite" '
                'values="#ef7622;#4e91bd;#68bfae;#f4cd63;#ef7622" keyTimes="0;.25;.5;.75;1"/>'
                '</circle>'
            )
        st.iframe(
            f"""
            <style>.wtf-realistic svg{{width:100%;height:auto;display:block}}</style>
            <div class="wtf-realistic"><svg viewBox="0 0 900 620" role="img" aria-label="{view} view of refrigerator components">
              <defs><path id="physical-flow" d="M405 470 C350 410 350 210 420 150 H700 V470 H405" fill="none"/></defs>
              <ellipse cx="520" cy="565" rx="285" ry="26" fill="#dfe5db"/>
              <g transform="{flip}">
                {door}
                <rect x="290" y="45" width="500" height="510" rx="22" fill="#d6e8e2" fill-opacity=".72" stroke="#5f7f76" stroke-width="10"/>
                <rect x="330" y="85" width="420" height="420" rx="10" fill="#f9fbf8" fill-opacity=".66" stroke="#94b7aa" stroke-width="6"/>
                <line x1="350" y1="215" x2="725" y2="215" stroke="#a9c8bc" stroke-width="7"/>
                <line x1="350" y1="335" x2="725" y2="335" stroke="#a9c8bc" stroke-width="7"/>
                <line x1="350" y1="455" x2="725" y2="455" stroke="#a9c8bc" stroke-width="7"/>
                <path d="M405 470 C350 410 350 210 420 150 H700 V470 H405" fill="none" stroke="#243d4b" stroke-width="24"/>
                <path d="M405 470 C350 410 350 210 420 150 H700 V470 H405" fill="none" stroke="#3d9380" stroke-width="17"/>
                <g fill="#c69b67" stroke="#8b663e" stroke-width="3">
                  <rect x="390" y="135" width="72" height="42" rx="8"/><rect x="495" y="135" width="72" height="42" rx="8"/>
                  <ellipse cx="445" cy="275" rx="58" ry="30"/><path d="M565 297 l48 -65 l28 65 z"/>
                  <rect x="390" y="375" width="95" height="42" rx="8"/><ellipse cx="600" cy="396" rx="56" ry="28"/>
                </g>
                <g fill="#8b5cc7" stroke="#543289" stroke-width="4" font-family="Arial,sans-serif" font-size="13" font-weight="800">
                  <rect x="330" y="475" width="118" height="55" rx="12"/><text x="389" y="508" text-anchor="middle" fill="white">COMPRESSOR</text>
                  <rect x="650" y="105" width="75" height="110" rx="10"/><text x="687" y="165" text-anchor="middle" fill="white" transform="rotate(90 687 165)">CONDENSER</text>
                  <path d="M665 440 l58 58 m0 -58 l-58 58" fill="none" stroke-width="14"/><text x="694" y="525" text-anchor="middle" fill="#543289">VALVE</text>
                  <rect x="355" y="110" width="92" height="60" rx="10"/><text x="401" y="145" text-anchor="middle" fill="white">EVAPORATOR</text>
                </g>
                {''.join(particles)}
              </g>
              <text x="450" y="602" text-anchor="middle" font-family="Arial,sans-serif" font-size="18" font-weight="800" fill="#243d4b">{view.upper()} VIEW</text>
            </svg></div>
            """,
            height=620,
            alt=f"{view} view of refrigerator components",
        )


def render_lab() -> None:
    top_back()
    st.title("Refrigerant Cycle Diagrams")
    st.write(
        "Explore the same complete four-device steady-state, steady-flow model shown during gameplay."
    )
    try:
        m0, ai0, ao0, tc0, dp0 = reference_design()
    except Exception as error:
        st.error(f"The reference design could not be created: {error}")
        return
    with st.sidebar:
        st.header("Cycle controls")
        mass = st.slider("Mass flow [kg/s]", .0002, .0040, float(m0), .00002, format="%.5f")
        area_in_micro = st.slider("Compressor inlet area [mm²]", 2.0, 40.0, ai0 * 1e6, .5)
        area_out_micro = st.slider("Compressor outlet area [mm²]", 2.0, 40.0, ao0 * 1e6, .5)
        cond_c = st.slider("Condensing temperature [°C]", 26.0, 45.0, tc0 - 273.15, .5)
        pressure_drop = st.slider("Valve pressure drop [kPa]", 350.0, 650.0, dp0 / 1000.0, 5.0)
        capacity = st.selectbox("Evaporator package", ("small", "medium", "large"))
    level, _ = make_level("home", seed=310)
    params = Params(
        m_dot=mass,
        A_in=area_in_micro * 1e-6,
        A_out=area_out_micro * 1e-6,
        T_cond=cond_c + 273.15,
        dP_valve=pressure_drop * 1000.0,
        capacity=capacity,
    )
    cycle = solve_cycle(params, level)
    if not cycle.valid:
        st.error("This design does not produce a valid refrigeration cycle.")
        for message in cycle.messages:
            st.write(f"• {message}")
        return
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Evaporator cooling", f"{cycle.Q_evap:.1f} W")
    m2.metric("Compressor input", f"{cycle.W_in:.1f} W")
    m3.metric("COP", f"{cycle.COP:.2f}")
    m4.metric("COP / Carnot COP", f"{100 * cycle.score_raw:.1f}%")
    if cycle.flags and any(cycle.flags.values()):
        st.warning("The property solve closed, but one or more design limits were exceeded.")
    st.pyplot(cycle_figure(cycle, level), clear_figure=True, use_container_width=True)
    st.subheader("Calculated state points")
    rows = []
    for number, state in cycle.states.items():
        rows.append(
            {
                "State": number,
                "Pressure [kPa]": round(state.P / 1000, 2),
                "Temperature [K]": round(state.T, 2),
                "Enthalpy [kJ/kg]": round(state.h / 1000, 2),
                "Entropy [kJ/(kg K)]": round(state.s / 1000, 4),
                "Region": state.region,
            }
        )
    st.dataframe(rows, hide_index=True, use_container_width=True)


def render_proof() -> None:
    top_back()
    st.title("Proof • First-Law Verification")
    st.write(
        "Each round unlocks one term in the steady-state, steady-flow energy equation. The numerical examples "
        "below use values available in the game."
    )
    sections = (
        (
            "1. Mass Flow Foundation",
            "Q̇_evap = ṁ(h_out − h_in)",
            "Steady state; one inlet and one outlet; no shaft work; negligible kinetic and potential changes.",
            "At ṁ = 0.00125 kg/s and Δh = 160,000 J/kg, Q̇ = 200 W. Over 7,200 s, the refrigerator removes 1,440,000 J.",
        ),
        (
            "2. Evaporator",
            "Q̇_evap = ṁ[Δh + Δ(V²/2) + gΔz]",
            "No evaporator shaft work. The game caps useful heat absorption at the selected evaporator setting.",
            "A 170 W setting can cool the 120,000 J/K charcuterie load by 17.85 K during a 3.5-hour round.",
        ),
        (
            "3. Compressor",
            "−Ẇ_comp = ṁ[Δh + Δ(V²/2) + gΔz]",
            "The compressor is adiabatic in the default model; shaft work enters the refrigerant.",
            "Increasing compressor input raises the available cycle capacity while the property model checks discharge temperature and port velocities.",
        ),
        (
            "4. Condenser",
            "−Q̇_cond = ṁ[Δh + Δ(V²/2) + gΔz]",
            "No condenser shaft work. Heat leaves the refrigerant, and the game exposes the elevation term gΔz.",
            "The round permits Δz from 0 to 12 m, changing the potential-energy contribution from 0 to 117.68 J/kg.",
        ),
        (
            "5. Expansion Valve",
            "0 = ṁ[Δh + Δ(V²/2) + gΔz]",
            "The valve is adiabatic with no shaft work, so total enthalpy is conserved across it.",
            "Changing flow area changes velocity and therefore the Δ(V²/2) term; the solver adjusts static enthalpy so total enthalpy still closes.",
        ),
    )
    for title, equation, assumptions, numerical in sections:
        st.markdown('<div class="proof-section">', unsafe_allow_html=True)
        st.subheader(title)
        st.markdown(f'<div class="equation">{equation}</div>', unsafe_allow_html=True)
        st.markdown(f"**Assumptions:** {assumptions}")
        st.markdown(f"**Numerical support:** {numerical}")
        st.markdown("</div>", unsafe_allow_html=True)


def render_acknowledgements() -> None:
    top_back()
    st.title("Acknowledgements on A.I.")
    statement = (ROOT / "AI_ACKNOWLEDGEMENTS.txt").read_text(encoding="utf-8")
    st.text(statement)


initialize_state()
page = st.session_state.page
if page == "title":
    render_title()
elif page == "game":
    render_game()
elif page == "lab":
    render_lab()
elif page == "realistic":
    render_realistic()
elif page == "proof":
    render_proof()
elif page == "ack":
    render_acknowledgements()
else:
    go("title")
    st.rerun()

