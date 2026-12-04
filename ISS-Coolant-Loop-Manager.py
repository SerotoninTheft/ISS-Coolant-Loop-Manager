import math
import random
from pathlib import Path
from urllib.parse import quote

import streamlit as st
import streamlit.components.v1 as components
from thermal_model import (
    EXCHANGER_CONNECTIONS,
    NOMINAL_LOAD_KW,
    PUMP_CURVES,
    WATER_SUPPLY_C,
    enthalpy_at_state,
    simulate,
)


# Configure the Streamlit page before rendering controls
st.set_page_config(
    page_title="ISS coolant lab",
    page_icon="🛰️",
    layout="wide",
    initial_sidebar_state="auto",
)


# Regular mission presets and classroom temperature limits
SCENARIOS = {
    "Nominal operations": {
        "load": NOMINAL_LOAD_KW,
        "supply_limit": WATER_SUPPLY_C,
        "return_limit": 26.0,
        "brief": "Start at the calibrated operating point and keep both water temperatures within their limits.",
        "water": 100,
        "ammonia": 100,
        "radiator": 100,
        "bypass": 0,
    },
    "High crew heat load": {
        "load": 19.0,
        "supply_limit": 28.0,
        "return_limit": 40.0,
        "brief": "Crew activity has increased the heat load. Reduce exchanger bypass to recover cooling margin.",
        "water": 100,
        "ammonia": 100,
        "radiator": 100,
        "bypass": 8,
    },
    "Radiator section unavailable": {
        "load": 15.0,
        "supply_limit": 27.0,
        "return_limit": 37.0,
        "radiator_limit": 68,
        "brief": "A radiator panel is unavailable. Rebalance circulation and the heat-exchanger bypass to protect heat rejection.",
        "water": 100,
        "ammonia": 100,
        "radiator": 68,
        "bypass": 8,
    },
}

# Sample property tables shown in the learning tab
PROPERTY_TABLES = {
    "Water": {
        "pressure_kpa": 300,
        "reference_note": "CoolProp HEOS default enthalpy reference.",
        "temperatures_c": (0.0, 10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0),
    },
    "Ammonia": {
        "pressure_kpa": 1800,
        "reference_note": "CoolProp HEOS ASHRAE enthalpy reference.",
        "temperatures_c": (-20.0, -10.0, 0.0, 10.0, 20.0, 30.0, 40.0),
    },
}

# Pump slider limits and final SFEE flow tolerance
PUMP_SETTING_MIN = 40
PUMP_SETTING_MAX = 100
CHALLENGE_FLOW_TOLERANCE = 0.03

# Design operating points used to generate the SFEE incidents
SYSTEM_CHALLENGES = [
    {
        "title": "Two-loop balance · water demand",
        "story": "The ammonia reference circuit is steady. Use its locked flow and exchanger enthalpy gain to size the water pump.",
        "loop": "water",
        "starting_setting": 40,
        "mission": {"load": 12, "water": 68, "ammonia": 80, "radiator": 85, "bypass": 12,
                    "brief": "Match the water flow to the heat picked up by the ammonia loop."},
    },
    {
        "title": "Two-loop balance · radiator demand",
        "story": "Radiator availability is reduced. Use the locked water circuit and its exchanger enthalpy drop to size the ammonia pump.",
        "loop": "ammonia",
        "starting_setting": 92,
        "mission": {"load": 13, "water": 80, "ammonia": 64, "radiator": 70, "bypass": 6,
                    "brief": "Size the ammonia flow with reduced radiator availability."},
    },
    {
        "title": "Two-loop balance · elevated load",
        "story": "The ammonia circuit is removing an elevated heat load. Use its exchanger states to size the water pump.",
        "loop": "water",
        "starting_setting": 40,
        "mission": {"load": 18, "water": 85, "ammonia": 88, "radiator": 95, "bypass": 4,
                    "brief": "Maintain the elevated exchanger duty with the ammonia pump locked."},
    },
    {
        "title": "Two-loop balance · exchanger bypass",
        "story": "The exchanger is operating with increased bypass. Use the locked water circuit to size the ammonia pump.",
        "loop": "ammonia",
        "starting_setting": 95,
        "mission": {"load": 14, "water": 84, "ammonia": 74, "radiator": 90, "bypass": 24,
                    "brief": "Match the exchanger duty with increased bypass."},
    },
]


def starfield_background():
    """Generate three reproducible star layers for the dashboard background"""
    rng = random.Random(42)
    layers = []
    for count, brightness in ((85, 0.26), (115, 0.18), (145, 0.12)):
        stars = "".join(
            f'<circle cx="{rng.randrange(1440)}" cy="{rng.randrange(1000)}" '
            f'r="{rng.uniform(0.45, 1.2):.2f}" opacity="{rng.uniform(brightness / 2, brightness):.2f}"/>'
            for _ in range(count)
        )
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1440 1000" '
            'preserveAspectRatio="xMidYMid slice" fill="#d8e9ff">'
            f'{stars}</svg>'
        )
        layers.append(f'url("data:image/svg+xml,{quote(svg)}")')
    return ", ".join(layers)


# Dashboard styling, animation, and accessibility preferences
st.markdown(
    """
    <style>
    :root { --ink:#e7f2f4; --muted:#89a5ac; --panel:#101d24; --line:#243840; --mint:#68e0c1; --blue:#6bb7ff; --amber:#f6bf66; }
    html, body, [class*="css"] { font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }
    .stApp { background:radial-gradient(ellipse at 70% -15%,#18343c 0%,#0b151b 48%,#091116 100%); color:var(--ink); }
    [data-testid="stMain"] {
        background-image: STARFIELD_LAYERS;
        background-size: 100% calc(100% + 24px);
        background-repeat: no-repeat;
        background-attachment: fixed;
    }
    @keyframes starfield-drift {
        to { background-position: 0 -44px, 0 -28px, 0 -12px; }
    }
    @supports (animation-timeline: scroll(self)) {
        @media (prefers-reduced-motion: no-preference) {
            [data-testid="stMain"] {
                animation: starfield-drift linear both;
                animation-timeline: scroll(self);
            }
        }
    }
    [data-testid="stHeader"] { background:transparent; }
    [data-testid="stSidebar"] { background:#0d181e; border-right:1px solid #20343b; }
    [data-testid="stSidebar"] > div:first-child { padding-top:1.2rem; }
    h1,h2,h3 { font-family:'Space Grotesk',sans-serif !important; color:var(--ink) !important; }
    h1 { letter-spacing:-.04em; }
    .eyebrow,.mono { font-family:ui-monospace,SFMono-Regular,Menlo,monospace; letter-spacing:.12em; text-transform:uppercase; }
    .eyebrow { color:var(--mint); font-size:.72rem; }
    .hero { display:flex; align-items:flex-start; justify-content:space-between; gap:1.5rem; padding:.5rem 0 1.2rem; }
    .hero-title { font:600 2.25rem/1.05 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; letter-spacing:-.045em; margin:.45rem 0 .55rem; }
    .hero-sub { color:var(--muted); font-size:.97rem; max-width:650px; line-height:1.5; }
    .live-pill { border:1px solid #285347; background:#102a27; color:#8cebd1; border-radius:999px; padding:.45rem .75rem; font:500 .68rem 'DM Mono',monospace; white-space:nowrap; margin-top:.4rem; }
    .panel { background:linear-gradient(145deg,rgba(17,31,38,.96),rgba(13,25,31,.94)); border:1px solid var(--line); border-radius:15px; padding:1.05rem 1.15rem; }
    .panel-head { display:flex; align-items:center; justify-content:space-between; gap:1rem; margin-bottom:.8rem; }
    .panel-title { font:600 1rem system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }
    .panel-note { color:var(--muted); font-size:.78rem; }
    .signal { display:flex; align-items:center; gap:.45rem; color:#a5babf; font: .67rem 'DM Mono',monospace; text-transform:uppercase; letter-spacing:.08em; }
    .dot { width:7px; height:7px; border-radius:50%; background:var(--mint); box-shadow:0 0 10px #68e0c1; }
    .metric-card { background:#0d1a20; border:1px solid #20353c; border-radius:12px; padding:.8rem .9rem; min-height:94px; }
    .metric-label { color:var(--muted); font: .67rem 'DM Mono',monospace; text-transform:uppercase; letter-spacing:.09em; }
    .metric-value { font:600 1.55rem system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; color:var(--ink); margin:.28rem 0 .12rem; }
    .metric-detail { color:#7f9aa1; font-size:.72rem; }
    .status { padding:.85rem 1rem; border-radius:11px; border:1px solid; margin:.75rem 0; font-size:.9rem; }
    .status-good { color:#9cead7; background:#102a26; border-color:#245749; }
    .status-warn { color:#ffd596; background:#2b2417; border-color:#62502e; }
    .status-bad { color:#ffb1a8; background:#311e1c; border-color:#663b35; }
    .brief { border-left:2px solid var(--mint); padding:.15rem 0 .15rem .75rem; color:#b8cacf; font-size:.84rem; line-height:1.5; }
    .legend { display:flex; gap:1.3rem; flex-wrap:wrap; color:#91a9af; font: .68rem 'DM Mono',monospace; margin:.3rem 0 .25rem; }
    .legend span { display:flex; align-items:center; gap:.4rem; }
    .swatch { display:inline-block; width:17px; height:3px; border-radius:3px; }
    .stTabs [data-baseweb="tab-list"] { gap:1.15rem; border-bottom:1px solid #263a40; }
    .stTabs [data-baseweb="tab"] { color:#8fa7ad; font:500 .82rem 'DM Mono',monospace; }
    .stTabs [aria-selected="true"] { color:var(--mint) !important; }
    div[data-testid="stMetric"] { background:#0d1a20; border:1px solid #20353c; border-radius:12px; padding:.75rem .9rem; }
    div[data-testid="stMetricLabel"] { color:#91a9af; }
    div[data-testid="stMetricValue"] { color:#e7f2f4; font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }
    .stButton button, [data-testid="stFormSubmitButton"] button { border-radius:9px; border:1px solid #55c9ab; background:#1b806e; color:white; font-weight:700; }
    .stButton button:hover, [data-testid="stFormSubmitButton"] button:hover { border-color:#8cebd1; background:#23927d; color:white; }
    [data-testid="stDataFrame"] { border:1px solid #253a41; border-radius:10px; overflow:hidden; }
    .panel svg { width:100%; height:auto; }
    .flow-arrow {
        transform-box:view-box;
        transform:rotate(var(--start-angle));
        animation:circulate var(--orbit-duration) linear infinite;
    }
    @keyframes circulate {
        to { transform:rotate(calc(var(--start-angle) + 1turn)); }
    }
    @media (prefers-reduced-motion:reduce) { .flow-arrow { animation:none; } }
    hr { border-color:#263a40; }
    .small-copy { color:#8ea5ab; font-size:.78rem; line-height:1.55; }
    @media (max-width:760px) { .hero-title{font-size:1.75rem} .hero{display:block} }
    </style>
    """.replace("STARFIELD_LAYERS", starfield_background()),
    unsafe_allow_html=True,
)


def enthalpy_table_rows(fluid, states):
    """Build display rows for enthalpy at the given temperatures and pressures"""
    return [
        {
            "Temperature (°C)": round(temperature, 3),
            "Pressure (kPa)": round(pressure, 2),
            "Enthalpy (kJ/kg)": round(enthalpy_at_state(fluid, temperature, pressure), 3),
        }
        for temperature, pressure in states
    ]


def challenge_calculation_answers(challenge):
    """Return expected intermediate results for the two-loop SFEE worksheet"""
    reference = challenge["reference"]
    reference_flow = PUMP_CURVES[reference["loop"]]["flow"] * reference["pump_setting"] / 100
    reference_inlet_h = enthalpy_at_state(
        reference["fluid"],
        reference["inlet_c"],
        reference["inlet_pressure_kpa"],
    )
    reference_outlet_h = enthalpy_at_state(
        reference["fluid"],
        reference["outlet_c"],
        reference["outlet_pressure_kpa"],
    )
    reference_sign = 1 if reference["loop"] == "water" else -1
    reference_delta_h = reference_sign * (reference_inlet_h - reference_outlet_h)
    heat_duty = reference_flow * reference_delta_h

    target_inlet_h = enthalpy_at_state(
        challenge["fluid"],
        challenge["inlet_c"],
        challenge["inlet_pressure_kpa"],
    )
    target_outlet_h = enthalpy_at_state(
        challenge["fluid"],
        challenge["outlet_c"],
        challenge["outlet_pressure_kpa"],
    )
    target_sign = 1 if challenge["loop"] == "water" else -1
    target_delta_h = target_sign * (target_inlet_h - target_outlet_h)
    if reference_delta_h <= 0 or target_delta_h <= 0:
        raise ValueError("The exchanger must cool water and heat ammonia.")
    target_flow = heat_duty / target_delta_h
    target_curve = PUMP_CURVES[challenge["loop"]]
    target_command = 100 * target_flow / target_curve["flow"]

    return [
        {"reference_flow": reference_flow},
        {
            "reference_inlet_h": reference_inlet_h,
            "reference_outlet_h": reference_outlet_h,
            "reference_delta_h": reference_delta_h,
        },
        {"heat_duty": heat_duty},
        {
            "target_inlet_h": target_inlet_h,
            "target_outlet_h": target_outlet_h,
            "target_delta_h": target_delta_h,
        },
        {"target_flow": target_flow, "target_command": target_command},
    ]


# Accepted numerical tolerances for individual worksheet answers
CHALLENGE_STEP_TOLERANCES = {
    "reference_flow": 0.0015,
    "reference_delta_h": 0.35,
    "heat_duty": 0.2,
    "target_delta_h": 0.35,
    "target_flow": 0.003,
    "target_command": 0.6,
}


def challenge_step_matches(challenge, step, submitted_values):
    """Grade one worksheet step using its numerical tolerances"""
    expected = challenge["answers"][step - 1]
    if step in (2, 4):
        side = "reference" if step == 2 else "target"
        inlet_key = f"{side}_inlet_h"
        outlet_key = f"{side}_outlet_h"
        delta_key = f"{side}_delta_h"
        submitted_delta = submitted_values[delta_key]
        loop = challenge["reference"]["loop"] if step == 2 else challenge["loop"]
        sign = 1 if loop == "water" else -1
        return (
            abs(sign * (submitted_values[inlet_key] - submitted_values[outlet_key]) - submitted_delta)
            <= 0.2
            and abs(submitted_delta - expected[delta_key])
            <= CHALLENGE_STEP_TOLERANCES[delta_key]
        )
    return all(
        abs(submitted_values[key] - value) <= CHALLENGE_STEP_TOLERANCES[key]
        for key, value in expected.items()
    )


def challenge_conditions_met(challenge, result):
    """Check live flow, exchanger duty, and the target-side outlet state"""
    loop = challenge["loop"]
    actual_flow = result[f"{loop}_flow"]
    _, outlet_index = EXCHANGER_CONNECTIONS[loop]
    outlet_temp, outlet_pressure = result[f"{loop}_states"][outlet_index]
    required_flow = challenge["answers"][4]["target_flow"]
    return (
        abs(actual_flow - required_flow)
        <= max(0.005, required_flow * CHALLENGE_FLOW_TOLERANCE)
        and abs(result["transfer"] - challenge["answers"][2]["heat_duty"]) <= 0.05
        and abs(outlet_temp - challenge["outlet_c"]) <= 0.5
        and abs(outlet_pressure - challenge["outlet_pressure_kpa"]) <= 3
    )


def prepare_challenges(definitions):
    """Generate each incident’s states and verify its design pump command"""
    def measured_states(loop, result):
        """Extract the exchanger inlet and outlet states for one loop"""
        inlet_index, outlet_index = EXCHANGER_CONNECTIONS[loop]
        states = result[f"{loop}_states"]
        inlet_c, inlet_pressure = states[inlet_index]
        outlet_c, outlet_pressure = states[outlet_index]
        return {
            "loop": loop,
            "fluid": PUMP_CURVES[loop]["fluid"],
            "inlet_c": inlet_c,
            "inlet_pressure_kpa": inlet_pressure,
            "outlet_c": outlet_c,
            "outlet_pressure_kpa": outlet_pressure,
        }

    cases = []
    for definition in definitions:
        mission = definition["mission"]
        loop = definition["loop"]
        reference_loop = "ammonia" if loop == "water" else "water"
        result = simulate(
            mission["load"], mission["water"], mission["ammonia"],
            mission["radiator"], mission["bypass"],
        )
        challenge = {
            **definition,
            **measured_states(loop, result),
            "reference": {
                **measured_states(reference_loop, result),
                "pump_setting": mission[reference_loop],
            },
        }
        challenge["answers"] = challenge_calculation_answers(challenge)
        target_command = challenge["answers"][4]["target_command"]
        if abs(target_command - mission[loop]) > 0.001 or not challenge_conditions_met(challenge, result):
            raise ValueError(f'{challenge["title"]} does not reproduce its design operating point.')
        cases.append(challenge)
    return cases


# Generate the worksheet states before the player starts a challenge
SYSTEM_CHALLENGES = prepare_challenges(SYSTEM_CHALLENGES)


def shuffled_challenge_order():
    """Shuffle incidents while alternating water and ammonia targets"""
    water_cases = [i for i, case in enumerate(SYSTEM_CHALLENGES) if case["loop"] == "water"]
    ammonia_cases = [i for i, case in enumerate(SYSTEM_CHALLENGES) if case["loop"] == "ammonia"]
    random.shuffle(water_cases)
    random.shuffle(ammonia_cases)
    if random.choice((True, False)):
        return [water_cases[0], ammonia_cases[0], water_cases[1], ammonia_cases[1]]
    return [ammonia_cases[0], water_cases[0], ammonia_cases[1], water_cases[1]]


def open_challenge_incident(order, position):
    """Load an incident and reset its worksheet and pump control"""
    challenge = SYSTEM_CHALLENGES[order[position]]
    st.session_state.challenge_order = order
    st.session_state.challenge_position = position
    st.session_state.challenge_popup_open = True
    st.session_state.challenge_current_setting = challenge["starting_setting"]
    st.session_state.challenge_feedback = None
    st.session_state.challenge_work_step = 1
    st.session_state.challenge_work_feedback = None
    st.session_state.challenge_work_answers = {}
    st.session_state.challenge_work_complete = False


def start_system_challenge():
    """Start a new round and open its first incident"""
    st.session_state.challenge_round += 1
    st.session_state.challenge_active = True
    open_challenge_incident(shuffled_challenge_order(), 0)


def advance_system_challenge():
    """Open the next incident or start a fresh round"""
    order = st.session_state.challenge_order
    position = st.session_state.challenge_position + 1
    if position >= len(order):
        order = shuffled_challenge_order()
        position = 0
        st.session_state.challenge_round += 1
    open_challenge_incident(order, position)


def dismiss_system_challenge_popup():
    """Close the worksheet dialog while retaining incident progress"""
    st.session_state.challenge_popup_open = False


def reopen_system_challenge_popup():
    """Show the worksheet dialog for the current incident"""
    st.session_state.challenge_popup_open = True


@st.dialog(
    "THERMAL FAULT · SFEE SETTING",
    width="large",
    on_dismiss=dismiss_system_challenge_popup,
)
def show_system_challenge(challenge, result):
    """Render the SFEE worksheet and the final pump-setting check"""
    position = st.session_state.challenge_position
    slider_key = f"challenge_slider_{st.session_state.challenge_round}_{position}"
    count = len(SYSTEM_CHALLENGES)
    loop = challenge["loop"]
    curve = PUMP_CURVES[loop]
    actual_flow = result[f"{loop}_flow"]
    _, outlet_index = EXCHANGER_CONNECTIONS[loop]
    outlet_temp, outlet_pressure = result[f"{loop}_states"][outlet_index]

    st.progress((position + 1) / count, text=f"INCIDENT {position + 1} OF {count} · {st.session_state.challenge_solved} solved")
    st.markdown(f"### {challenge['title']}")
    st.markdown(challenge["story"])

    reference = challenge["reference"]

    def show_state_data(title, state):
        """Display the given inlet and outlet conditions for one fluid"""
        st.markdown(f"#### {title} · {state['loop'].upper()} / {state['fluid']}")
        inlet, outlet = st.columns(2)
        inlet.metric(
            "Exchanger inlet",
            f'{state["inlet_c"]:.3f} °C · {state["inlet_pressure_kpa"]:.2f} kPa',
        )
        outlet.metric(
            "Exchanger outlet",
            f'{state["outlet_c"]:.3f} °C · {state["outlet_pressure_kpa"]:.2f} kPa',
        )

    show_state_data("Locked reference states", reference)
    st.caption(
        f"{PUMP_CURVES[reference['loop']]['label']} command · "
        f"{reference['pump_setting']}% (locked)"
    )
    show_state_data("Loop to size", challenge)

    # Worksheet steps and their numeric input fields
    steps = [
        (
            "Reference circulation",
            [("reference_flow", "Reference-loop flow (kg/s)", "%.4f", 0.001)],
        ),
        (
            "Reference-side enthalpy difference",
            [
                ("reference_inlet_h", "Reference inlet enthalpy (kJ/kg)", "%.2f", 0.1),
                ("reference_outlet_h", "Reference outlet enthalpy (kJ/kg)", "%.2f", 0.1),
                ("reference_delta_h", "Reference enthalpy difference magnitude (kJ/kg)", "%.2f", 0.1),
            ],
        ),
        (
            "Heat-transfer rate",
            [("heat_duty", "Transferred heat rate (kW)", "%.2f", 0.1)],
        ),
        (
            "Target-side enthalpy difference",
            [
                ("target_inlet_h", "Target-loop inlet enthalpy (kJ/kg)", "%.2f", 0.1),
                ("target_outlet_h", "Target-loop outlet enthalpy (kJ/kg)", "%.2f", 0.1),
                ("target_delta_h", "Target-loop enthalpy difference magnitude (kJ/kg)", "%.2f", 0.1),
            ],
        ),
        (
            "Required circulation and pump command",
            [
                ("target_flow", "Required target-loop flow (kg/s)", "%.4f", 0.001),
                ("target_command", "Calculated pump command (%)", "%.1f", 0.1),
            ],
        ),
    ]
    step = st.session_state.challenge_work_step
    if step <= len(steps):
        step_title, fields = steps[step - 1]
        st.markdown(f"### Calculation {step} of {len(steps)} · {step_title}")
        if step in (2, 4):
            state = reference if step == 2 else challenge
            fluid = state["fluid"]
            with st.expander(f"{fluid} enthalpy at the incident pressures", expanded=True):
                st.caption(PROPERTY_TABLES[fluid]["reference_note"])
                st.dataframe(
                    enthalpy_table_rows(
                        fluid,
                        [
                            (state["inlet_c"], state["inlet_pressure_kpa"]),
                            (state["outlet_c"], state["outlet_pressure_kpa"]),
                        ],
                    ),
                    width="stretch",
                    hide_index=True,
                )
            if state["loop"] == "water":
                st.caption("Water cools across the exchanger. Subtract outlet enthalpy from inlet enthalpy.")
            else:
                st.caption("Ammonia warms across the exchanger. Subtract inlet enthalpy from outlet enthalpy.")
        elif step in (1, 5):
            calibration = PUMP_CURVES[reference["loop"]] if step == 1 else curve
            st.caption(
                f"{calibration['label']} calibration · mass flow (kg/s) = "
                f"{calibration['flow']:.6f} × command / 100."
            )
        form_key = f"challenge_work_{st.session_state.challenge_round}_{position}_{step}"
        with st.form(form_key):
            submitted_values = {}
            for key, label, number_format, increment in fields:
                submitted_values[key] = st.number_input(
                    label,
                    value=0.0,
                    step=increment,
                    format=number_format,
                    key=f"{form_key}_{key}",
                )
            verify = st.form_submit_button(
                "Verify calculation step",
                type="primary",
                use_container_width=True,
            )
        if verify:
            st.session_state.challenge_attempts += 1
            if challenge_step_matches(challenge, step, submitted_values):
                answers = st.session_state.challenge_work_answers.copy()
                answers.update(submitted_values)
                st.session_state.challenge_work_answers = answers
                st.session_state.challenge_work_step += 1
                st.session_state.challenge_work_feedback = "correct"
                if step == len(steps):
                    st.session_state.challenge_work_complete = True
            else:
                st.session_state.challenge_work_feedback = "incorrect"
            st.rerun(scope="app")

    if st.session_state.challenge_work_answers:
        with st.expander("Verified work so far"):
            answers = st.session_state.challenge_work_answers
            for title, fields in steps:
                verified_values = [
                    f"{label}: {answers[key]:.3f}"
                    for key, label, _, _ in fields
                    if key in answers
                ]
                if verified_values:
                    st.markdown(f"**{title}** · {' · '.join(verified_values)}")

    if st.session_state.challenge_work_feedback == "correct":
        st.success("Calculation verified. Continue to the next step.")
    elif st.session_state.challenge_work_feedback == "incorrect":
        st.warning("That step does not balance yet. Recheck the state properties and units.")

    # Unlock the pump command after the worksheet is verified
    if st.session_state.challenge_work_complete:
        st.markdown("### Apply the calculated command")
        minimum_flow = curve["flow"] * PUMP_SETTING_MIN / 100
        maximum_flow = curve["flow"] * PUMP_SETTING_MAX / 100
        st.caption(
            f"{curve['label']} calibration: flow = {curve['flow']:.6f} × command / 100 kg/s. Slider range "
            f"{PUMP_SETTING_MIN}–{PUMP_SETTING_MAX}% = {minimum_flow:.3f}–"
            f"{maximum_flow:.3f} kg/s. Accepted flow tolerance: {CHALLENGE_FLOW_TOLERANCE:.0%}."
        )
        setting = st.slider(
            f'{curve["label"]} command',
            min_value=PUMP_SETTING_MIN,
            max_value=PUMP_SETTING_MAX,
            step=1,
            key=slider_key,
            disabled=st.session_state.challenge_feedback == "correct",
        )
        if setting != st.session_state.challenge_current_setting:
            st.session_state.challenge_current_setting = setting
            st.session_state.challenge_feedback = None
            st.rerun(scope="app")

        live = st.columns(3)
        live[0].metric("Command", f"{setting}%")
        live[1].metric("Live loop flow", f"{actual_flow:.3f} kg/s")
        live[2].metric("Live exchanger outlet", f"{outlet_temp:.1f} °C · {outlet_pressure:.0f} kPa")

        if st.session_state.challenge_feedback == "correct":
            st.success(
                f"Mission solved. {st.session_state.challenge_solved} incident(s) "
                f"solved · streak {st.session_state.challenge_streak}."
            )
            if st.button(
                "Next incident",
                type="primary",
                use_container_width=True,
                on_click=advance_system_challenge,
            ):
                st.rerun(scope="app")
        else:
            if st.session_state.challenge_feedback == "incorrect":
                st.warning(
                    "The live flow and outlet state are not within the required "
                    "tolerance. Recheck the calculated command."
                )
            if st.button("Check setting", type="primary", use_container_width=True):
                st.session_state.challenge_attempts += 1
                if challenge_conditions_met(challenge, result):
                    st.session_state.challenge_feedback = "correct"
                    st.session_state.challenge_solved += 1
                    st.session_state.challenge_streak += 1
                else:
                    st.session_state.challenge_feedback = "incorrect"
                    st.session_state.challenge_streak = 0
                st.rerun(scope="app")

    if st.button("Exit challenge", use_container_width=True):
        st.session_state.challenge_active = False
        st.session_state.challenge_popup_open = False
        st.rerun(scope="app")


def render_loop_svg(result):
    """Draw two circular coolant paths with a shared heat exchanger"""
    center_y, radius = 216, 145
    exchanger_x = 445
    loops = (
        ("water", "WATER", "#68e0c1", 300, 120, ((120, "IATCS load"), (240, "Water pump"))),
        ("ammonia", "NH₃", "#6bb7ff", 590, 180, ((300, "Ammonia pump"), (60, "Radiator"))),
    )
    svg = [
        '<svg viewBox="0 24 890 360" role="img" aria-label="Water and ammonia coolant loops sharing a heat exchanger">',
    ]

    def point_on_loop(center_x, angle):
        """Convert an angle on a loop to SVG coordinates"""
        radians = math.radians(angle)
        return center_x + radius * math.cos(radians), center_y + radius * math.sin(radians)

    svg.append('<g text-anchor="middle" font-family="ui-monospace, Menlo, monospace">')
    for loop, title, color, center_x, first_connection_angle, nodes in loops:
        stations = result[f"{loop}_stations"]
        mass_flow = result[f"{loop}_flow"]
        orbit_duration = 2.0 / mass_flow
        svg.append(
            f'<circle cx="{center_x}" cy="{center_y}" r="{radius}" fill="{color}" fill-opacity=".04" '
            f'stroke="{color}" stroke-width="3"/>'
        )
        for angle in (45, 225):
            svg.append(
                f'<path class="flow-arrow" d="M{center_x - 6} 65 l13 6 -13 6 z" fill="{color}" '
                f'style="transform-origin:{center_x}px {center_y}px; '
                f'--start-angle:{angle}deg; --orbit-duration:{orbit_duration:.3f}s"/>'
            )
        svg.append(
            f'<text x="{center_x}" y="220" fill="{color}" font-size="18" font-weight="700">{title}</text>'
        )
        for angle, label in nodes:
            node_x, node_y = point_on_loop(center_x, angle)
            label_y = node_y - 20 if node_y < center_y else node_y + 27
            svg.append(
                f'<circle cx="{node_x:.1f}" cy="{node_y:.1f}" r="8" fill="#101d24" '
                f'stroke="{color}" stroke-width="3"/>'
            )
            svg.append(
                f'<text x="{node_x:.1f}" y="{label_y:.1f}" fill="#e7f2f4" font-size="13">{label}</text>'
            )
        for index, station in enumerate(stations):
            angle = first_connection_angle + 60 + 120 * index
            x, y = point_on_loop(center_x, angle)
            reading = f'{station["Temperature (°C)"]:.1f}°C · {station["Pressure (kPa)"]} kPa'
            svg.append(
                f'<rect x="{x - 67:.1f}" y="{y - 12:.1f}" width="134" height="24" rx="7" '
                f'fill="#101d24" stroke="{color}" stroke-opacity=".35"/>'
                f'<text x="{x:.1f}" y="{y + 4:.1f}" fill="{color}" font-size="12" font-weight="600">'
                f'<title>{station["Connection"]}</title>{reading}</text>'
            )

    svg.extend([
        f'<circle cx="{exchanger_x}" cy="{center_y}" r="11" fill="#101d24"/>',
        '<path d="M445 205 A11 11 0 0 0 445 227" fill="none" stroke="#68e0c1" stroke-width="3"/>',
        '<path d="M445 205 A11 11 0 0 1 445 227" fill="none" stroke="#6bb7ff" stroke-width="3"/>',
        '<rect x="382" y="233" width="126" height="28" rx="8" fill="#101d24"/>',
        '<text x="445" y="252" fill="#e7f2f4" font-size="13">Heat exchanger</text>',
        '</g></svg>',
    ])
    return "".join(svg)


# Initialize dashboard and challenge state for the current session
for key, value in {
    "best_score": 0,
    "runs": 0,
    "challenge_active": False,
    "challenge_popup_open": False,
    "challenge_round": 0,
    "challenge_solved": 0,
    "challenge_attempts": 0,
    "challenge_streak": 0,
    "challenge_work_step": 1,
    "challenge_work_feedback": None,
    "challenge_work_answers": {},
    "challenge_work_complete": False,
}.items():
    if key not in st.session_state:
        st.session_state[key] = value

challenge_active = st.session_state.challenge_active
# Resolve the active incident and restore its slider value on reruns
active_challenge = None
if challenge_active:
    active_challenge = SYSTEM_CHALLENGES[
        st.session_state.challenge_order[st.session_state.challenge_position]
    ]
    if st.session_state.challenge_popup_open:
        slider_key = f"challenge_slider_{st.session_state.challenge_round}_{st.session_state.challenge_position}"
        if slider_key not in st.session_state:
            st.session_state[slider_key] = st.session_state.challenge_current_setting

# Show regular mission controls or the current incident’s locked settings
with st.sidebar:
    st.markdown('<div class="eyebrow">Mission control · 01</div>', unsafe_allow_html=True)
    if challenge_active:
        scenario_name = active_challenge["title"]
        scenario = active_challenge["mission"]
        controls = scenario.copy()
        controls[active_challenge["loop"]] = st.session_state.challenge_current_setting
        water_pump = controls["water"]
        ammonia_pump = controls["ammonia"]
        radiator = controls["radiator"]
        bypass = controls["bypass"]

        st.markdown("## Fault challenge")
        st.markdown(
            '<div class="small-copy">Mission controls are locked. Complete the five SFEE steps in the incident popup, then use its single unlocked pump command; the deck reflects changes live.</div>',
            unsafe_allow_html=True,
        )
        st.markdown(f"**{active_challenge['title']}**")
        st.caption("The reference states describe the operating point you are trying to restore.")
        st.markdown("#### Locked controls")
        control_labels = {
            "water": "Water-loop pump",
            "ammonia": "Ammonia-loop pump",
            "radiator": "Radiator availability",
            "bypass": "Heat-exchanger bypass",
        }
        for key in ("water", "ammonia", "radiator", "bypass"):
            if key != active_challenge["loop"]:
                st.markdown(f"`{control_labels[key]}` · {controls[key]}%")
        unlocked_label = PUMP_CURVES[active_challenge["loop"]]["label"]
        setting_state = (
            "Unlocked"
            if st.session_state.challenge_work_complete
            else "Locked until SFEE steps are verified"
        )
        st.markdown(f"#### {setting_state} · {unlocked_label}")
        st.markdown(f"Current command: **{controls[active_challenge['loop']]}%**")
    else:
        st.markdown("## Configure the loop")
        st.markdown('<div class="small-copy">Tune circulation, heat-exchanger bypass, and radiator availability. Submit to evaluate your operating point.</div>', unsafe_allow_html=True)
        scenario_name = st.selectbox("Mission scenario", list(SCENARIOS.keys()))
        scenario = SCENARIOS[scenario_name]
        with st.form(f"mission_controls_{scenario_name}"):
            st.markdown(
                f'<div class="brief">{scenario["brief"]}<br><br><span class="mono">Heat load · {scenario["load"]:.0f} kW &nbsp; / &nbsp; Water limits · {scenario["supply_limit"]:.0f} °C supply, {scenario["return_limit"]:.0f} °C return</span></div>',
                unsafe_allow_html=True,
            )
            st.markdown("#### Actuator settings")
            water_pump = st.slider("Water-loop pump", PUMP_SETTING_MIN, PUMP_SETTING_MAX, scenario["water"], format="%d%%")
            ammonia_pump = st.slider("Ammonia-loop pump", PUMP_SETTING_MIN, PUMP_SETTING_MAX, scenario["ammonia"], format="%d%%")
            radiator = st.slider("Radiator availability", 40, scenario.get("radiator_limit", 100), scenario["radiator"], format="%d%%")
            bypass = st.slider("Heat-exchanger bypass", 0, 60, scenario["bypass"], format="%d%%")
            submitted = st.form_submit_button("Run thermal check", use_container_width=True)

        if submitted:
            st.session_state.runs += 1

# Solve the current operating point and update the mission score
result = simulate(
    scenario["load"],
    water_pump,
    ammonia_pump,
    radiator,
    bypass,
)
supply_c, _ = result["water_states"][-1]
return_c, _ = result["water_states"][0]
limits = scenario if not challenge_active else SCENARIOS["Nominal operations"]
supply_margin = limits["supply_limit"] - supply_c
return_margin = limits["return_limit"] - return_c
margin = min(supply_margin, return_margin)
limiting_state = "Water supply" if supply_margin <= return_margin else "Water return"
score = max(0, min(100, round(100 + 5 * margin)))
st.session_state.best_score = max(st.session_state.best_score, score)

st.markdown(
    f"""
    <div class="hero">
      <div>
        <div class="eyebrow">ISS thermal systems · interactive learning lab</div>
        <div class="hero-title">ISS<span style="color:#68e0c1"> / </span>Coolant loop manager</div>
        <div class="hero-sub">The American half of the International Space Station's thermal management system includes two main loops: an internal water loop, and an external ammonia loop. Balance the circuits, move heat across the heat exchanger, and keep the station's thermal margin in the green.</div>
      </div>
      <div class="live-pill">● &nbsp; SIMULATION ONLINE</div>
    </div>
    """,
    unsafe_allow_html=True,
)

if challenge_active:
    challenge_met = (
        st.session_state.challenge_work_complete
        and challenge_conditions_met(active_challenge, result)
    )
    status_class = "status-good" if challenge_met else "status-warn"
    status_text = (
        "SFEE SETPOINT MATCH · The live flow, heat transfer, and outlet state meet the incident requirements."
        if challenge_met
        else "FAULT ACTIVE · Complete the five SFEE calculation steps, then adjust the unlocked pump to meet the outlet-state requirement."
    )
else:
    status_class = "status-good" if margin >= -0.05 else "status-warn" if margin >= -2 else "status-bad"
    status_text = (
        "TARGET ACHIEVED · The modeled water supply and return meet their temperature limits."
        if margin >= -0.05
        else "MARGIN LOW · Adjust one or more controls to meet the mission cooling target."
        if margin >= -2
        else f"THERMAL ALERT · {limiting_state} is above its temperature limit."
    )

# Dashboard navigation and tab content
tab_ops, tab_learn, tab_log, tab_build = st.tabs(
    ["COMMAND DECK", "LEARN THE LOOPS", "MISSION LOG", "BUILD THE LOOPS"]
)
# Command Deck status, metrics, circulation map, and telemetry
with tab_ops:
    st.markdown(f'<div class="status {status_class}"><span class="mono">{status_text}</span></div>', unsafe_allow_html=True)
    if challenge_active:
        if st.session_state.challenge_popup_open:
            st.info(
                f"FAULT CHALLENGE ACTIVE · {st.session_state.challenge_solved} solved · "
                f"{st.session_state.challenge_attempts} attempts · streak {st.session_state.challenge_streak}"
            )
        else:
            st.button(
                "Reopen active fault popup",
                on_click=reopen_system_challenge_popup,
                type="primary",
            )
            st.info(
                f"FAULT CHALLENGE PAUSED · {st.session_state.challenge_solved} solved · "
                f"{st.session_state.challenge_attempts} attempts · streak {st.session_state.challenge_streak}"
            )
    else:
        st.button(
            "Launch SFEE fault challenge",
            on_click=start_system_challenge,
            type="primary",
        )
    if challenge_active:
        metrics = [
            ("Challenge score", f'{st.session_state.challenge_solved} solved', f'{st.session_state.challenge_attempts} calculation/check attempts'),
            ("Streak", str(st.session_state.challenge_streak), "consecutive incidents solved"),
        ]
    else:
        metrics = [
            ("Heat transferred", f'{result["transfer"]:.2f} kW', f'{result["radiator_duty"]:.2f} kW rejected at radiator'),
            ("Thermal margin", f'{round(margin, 1) + 0.0:+.1f} °C', f"{limiting_state.lower()} is limiting"),
            ("Mission score", f'{score} / 100', f'personal best {st.session_state.best_score}'),
        ]
    metrics.append(
        ("Circulation", f'{result["water_flow"]:.2f} / {result["ammonia_flow"]:.2f}', "water / ammonia · kg/s")
    )
    top = st.columns(len(metrics))
    for col, (label, value, detail) in zip(top, metrics):
        col.markdown(
            f'<div class="metric-card"><div class="metric-label">{label}</div><div class="metric-value">{value}</div><div class="metric-detail">{detail}</div></div>',
            unsafe_allow_html=True,
        )

    st.markdown("")
    st.markdown(
        f"""
        <div class="panel">
          <div class="panel-head">
            <div><div class="panel-title">Two-loop circulation map</div><div class="panel-note">Temperature and pressure along each connection · arrows show flow direction</div></div>
            <div class="signal"><span class="dot"></span>LIVE MODEL</div>
          </div>
          {render_loop_svg(result)}
          <div class="legend"><span><i class="swatch" style="background:#68e0c1"></i>WATER · internal loop</span><span><i class="swatch" style="background:#6bb7ff"></i>AMMONIA · external loop</span><span>Heat exchanger · loop-to-loop transfer</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("")
    left, right = st.columns(2)
    with left:
        st.markdown("#### Water loop · station telemetry")
        st.dataframe(result["water_stations"], width="stretch", hide_index=True)
    with right:
        st.markdown("#### Ammonia loop · station telemetry")
        st.dataframe(result["ammonia_stations"], width="stretch", hide_index=True)
    st.caption("Density is calculated from the temperature and pressure of each connection.")

# Background material, model equations, and example property tables
with tab_learn:
    st.markdown("### Follow the heat")
    st.markdown('<div class="small-copy">At a high level, the internal water-based IATCS collects heat and the external ammonia-based EATCS rejects it through radiator panels. They exchange heat across a heat exchanger without mixing fluids. The real EATCS has independent Port/P1 (Loop A) and Starboard/S1 (Loop B) circuits; this game traces Loop A as its representative ammonia path.</div>', unsafe_allow_html=True)
    st.markdown("")
    a, b = st.columns(2)
    with a:
        st.markdown(
            """
            <div class="panel">
              <div class="eyebrow">01 / Internal-side circuit</div>
              <h3>Water loop</h3>
              <p class="small-copy">Water carries heat away from station equipment and reaches the water side of the interloop heat exchanger. Cooler water then circulates back toward the loads.</p>
              <div class="mono" style="color:#68e0c1;font-size:.74rem">EQUIPMENT LOADS → WATER PUMP → HEAT EXCHANGER → LOADS</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with b:
        st.markdown(
            """
            <div class="panel">
              <div class="eyebrow">02 / External-side circuit</div>
              <h3>Ammonia loop</h3>
              <p class="small-copy">The ammonia side receives that heat, and its pump circulates ammonia through radiator panels where heat is radiated to space. The ammonia remains single-phase in this loop.</p>
              <div class="mono" style="color:#6bb7ff;font-size:.74rem">HEAT EXCHANGER → AMMONIA PUMP → RADIATOR → HEAT EXCHANGER</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    st.markdown("")
    st.markdown("#### ISS loops vs. a vapor-compression refrigerator")
    st.markdown(
        """
        | Refrigerator component | Closest ISS function | Important difference |
        |---|---|---|
        | Compressor | A pump in each coolant circuit | The pumps circulate liquid; they do not compress refrigerant vapor. |
        | Evaporator | Equipment cold plates / air heat exchangers collect station heat | Heat is carried by the fluid warming up; there is no boiling evaporator in this simplified ISS path. |
        | Condenser | External ammonia radiator panels | The radiator emits heat to space; it does not condense ammonia vapor. |
        | Expansion valve | No direct equivalent | Control and bypass valves route or regulate flow, but do not throttle fluid to create a two-phase refrigeration cycle. |
        """
    )
    st.markdown("The water-to-ammonia heat exchanger is the coupling between the two loops, not an evaporator or condenser. Heat moves through its walls, and the water and ammonia stay in separate circuits.")
    st.caption("Terminology note: the NASA references below use IATCS, EATCS, and heat exchanger.")
    st.markdown("#### How the model solves the loops")
    st.markdown(
        """
        1. **Flow and pressure.** Pump command scales the reference mass flow. Each loop
           starts from one suction pressure. The two passive components split the
           quadratic pressure loss equally, and the pump restores that loss.
        2. **Energy balance.** The equipment load adds heat to water. Each pump adds
           ideal hydraulic work. The heat exchanger transfers the load plus water-pump
           work to ammonia. The radiator rejects that duty plus ammonia-pump work.
        3. **Temperatures.** A gray-radiator balance sets the mean radiator temperature.
           A counterflow exchanger balance then determines the water supply temperature.
           Less active radiator area or more effective bypass generally raises the
           temperature needed to reject the same load. At fixed load, lower water flow
           widens the supply-to-return temperature rise. Water supply can cool while
           equipment return gets hotter.
        """
    )
    st.caption(
        "Thermal margin is the smaller of the water supply and return temperature margins. "
        "The scenario limits are classroom scoring thresholds."
    )
    st.latex(r"\dot m=\dot m_{\mathrm{ref}}\,p/100,\qquad \Delta P=\Delta P_{\mathrm{ref}}(p/100)^2,\qquad \Delta h_{\mathrm{pump}}\approx \Delta P/\rho_{\mathrm{ref}}")
    st.latex(r"\dot Q_{\mathrm{HX}}=\dot m_w(h_{w,\mathrm{in}}-h_{w,\mathrm{out}})=\dot m_a(h_{a,\mathrm{out}}-h_{a,\mathrm{in}})")
    st.latex(r"\dot Q_{\mathrm{HX}}=UA_{\mathrm{eff}}\,\Delta T_{\mathrm{lm}},\qquad \dot Q_{\mathrm{rad}}=K_{\mathrm{eff}}\,(T_{\mathrm{mean}}^4-T_{\mathrm{sink}}^4)")
    st.caption("The radiator equation uses absolute temperatures in kelvin. Telemetry pressures are absolute.")
    st.markdown(
        "**NASA reference points.** The representative water supply is 17 °C (Destiny MTL). "
        "The water flow scale uses the Node 2 pump’s 3,000 lb/h capability, and its pressure "
        "datum uses Columbus’s approximately 180 kPa accumulator pressure. The ammonia flow "
        "and suction scales use Loop A’s 8,200 lb/h and 300 psia. The model uses the published "
        "2.8 °C controlled ammonia supply as its nominal cold-side exchanger inlet benchmark."
    )
    st.markdown(
        "[NASA ATCS overview](https://www.nasa.gov/wp-content/uploads/2021/02/473486main_iss_atcs_overview.pdf) · "
        "[NASA Node 2 water-loop paper](https://ntrs.nasa.gov/citations/20020016722) · "
        "[Columbus ITCS operating pressures](https://ntrs.nasa.gov/citations/20190028808)"
    )
    st.caption(
        "The representative point combines values from different ISS subsystems. The 14 kW "
        "classroom load, linear flow controls, nominal pressure heads, equal loss split, "
        "260 K effective sink, and bypass-as-UA scaling are model assumptions. Radiator and "
        "exchanger conductances are fitted at that one point. The simplified path omits flight "
        "mixing valves and branch networks."
    )
    st.markdown("#### Pressure-aware property tables")
    st.caption(
        "These tables use one pressure per fluid. For the worksheet, use the table in the "
        "incident popup, which lists enthalpy at each state’s temperature and pressure."
    )
    property_columns = st.columns(2)
    for column, (fluid, table) in zip(property_columns, PROPERTY_TABLES.items()):
        with column:
            st.markdown(f"**{fluid} · {table['pressure_kpa']} kPa**")
            st.dataframe(
                enthalpy_table_rows(
                    fluid,
                    [(temperature, table["pressure_kpa"]) for temperature in table["temperatures_c"]],
                ),
                width="stretch",
                hide_index=True,
            )
            st.caption(table["reference_note"])
    st.caption(
        "Enthalpy's zero is a reference convention. The water and ammonia tables use "
        "different references; only an inlet-to-outlet enthalpy difference for the "
        "same fluid is used in each energy balance. Ammonia uses CoolProp's ASHRAE "
        "reference state. See the [CoolProp property interface](https://coolprop.org/coolprop/HighLevelAPI.html) "
        "and [ammonia equation-of-state reference](https://coolprop.org/fluid_properties/fluids/Ammonia.html)."
    )
    st.markdown(
        """
        **NASA background:** [IATCS description and its water/ammonia heat-exchanger interface](https://ntrs.nasa.gov/citations/20110010958) ·
        [EATCS Port/Starboard ammonia loops described as single-phase and mechanically pumped](https://ntrs.nasa.gov/citations/20220003097)
        """
    )
    st.info("This is a simplified model. Real systems require property tables, phase/state constraints, component maps, and mission-specific limits.")

# Mission summary and operator reflection
with tab_log:
    st.markdown("### Flight director's log")
    st.markdown(f'<div class="panel"><div class="panel-head"><div class="panel-title">Current run · {scenario_name}</div><div class="signal"><span class="dot"></span>CHECK #{st.session_state.runs:02d}</div></div><div class="small-copy">{scenario["brief"]}</div></div>', unsafe_allow_html=True)
    st.markdown("")
    log_cols = st.columns(3)
    log_cols[0].metric("Current score", f'{score} / 100')
    log_cols[1].metric("Best score", f'{st.session_state.best_score} / 100')
    log_cols[2].metric("Checks run", st.session_state.runs)
    st.markdown("#### Operator reflection")
    st.markdown("Use the station telemetry to explain where pressure drops occur, how temperature changes across the heat exchanger, and which actuator most effectively restores thermal margin.")

# Embed the standalone component-placement exercise
with tab_build:
    challenge_html = Path(__file__).with_name("loop-challenge.html").read_text(encoding="utf-8")
    components.html(challenge_html, height=540, scrolling=True)

# Render the active worksheet dialog when it is open
if challenge_active and st.session_state.challenge_popup_open:
    show_system_challenge(active_challenge, result)
