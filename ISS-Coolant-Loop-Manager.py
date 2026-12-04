import math
import random
from pathlib import Path
from urllib.parse import quote

import streamlit as st
import streamlit.components.v1 as components
from CoolProp.CoolProp import PropsSI, set_reference_state


set_reference_state("Ammonia", "ASHRAE")


st.set_page_config(
    page_title="ISS coolant lab",
    page_icon="🛰️",
    layout="wide",
    initial_sidebar_state="auto",
)


SCENARIOS = {
    "Nominal operations": {
        "load": 14.0,
        "target": 12.0,
        "brief": "Maintain cabin cooling while keeping both circuits inside their operating bands.",
        "water": 82,
        "ammonia": 78,
        "radiator": 82,
        "bypass": 12,
    },
    "High crew heat load": {
        "load": 19.0,
        "target": 17.0,
        "brief": "Crew activity has increased the heat load. Recover cooling margin without overdriving the pumps.",
        "water": 88,
        "ammonia": 86,
        "radiator": 94,
        "bypass": 8,
    },
    "Radiator section unavailable": {
        "load": 15.0,
        "target": 11.0,
        "brief": "A radiator panel is unavailable. Rebalance circulation and the heat-exchanger bypass to protect heat rejection.",
        "water": 84,
        "ammonia": 84,
        "radiator": 68,
        "bypass": 5,
    },
}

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

PUMP_SETTING_MIN = 40
PUMP_SETTING_MAX = 100
CHALLENGE_FLOW_TOLERANCE = 0.03

PUMP_CURVES = {
    "water": {"intercept": 0.12, "slope": 0.0042, "label": "Water-loop pump"},
    "ammonia": {"intercept": 0.06, "slope": 0.0035, "label": "Ammonia-loop pump"},
}

SYSTEM_CHALLENGES = [
    {
        "title": "Two-loop balance · water demand",
        "story": "The ammonia reference circuit is steady. Use its locked pump setting and radiator state change to determine the heat transferred across the interface, then size the water-loop pump for its stated state change.",
        "fluid": "Water",
        "loop": "water",
        "inlet_c": 32.0,
        "inlet_pressure_kpa": 330,
        "outlet_c": 24.0,
        "outlet_pressure_kpa": 300,
        "reference": {
            "fluid": "Ammonia",
            "loop": "ammonia",
            "pump_setting": 80,
            "inlet_c": 30.0,
            "inlet_pressure_kpa": 1800,
            "outlet_c": 23.0,
            "outlet_pressure_kpa": 1770,
        },
        "starting_setting": 40,
        "mission": {
            "brief": "Match the water circulation to the duty measured on the locked ammonia loop.",
            "radiator": 85, "bypass": 12,
        },
    },
    {
        "title": "Two-loop balance · radiator demand",
        "story": "The water reference circuit is steady. Use its locked pump setting and heat-exchanger state change to determine the transferred duty, then size the ammonia radiator flow for its stated state change.",
        "fluid": "Ammonia",
        "loop": "ammonia",
        "inlet_c": 28.0,
        "inlet_pressure_kpa": 1690,
        "outlet_c": 15.0,
        "outlet_pressure_kpa": 1650,
        "reference": {
            "fluid": "Water",
            "loop": "water",
            "pump_setting": 80,
            "inlet_c": 36.0,
            "inlet_pressure_kpa": 340,
            "outlet_c": 28.0,
            "outlet_pressure_kpa": 310,
        },
        "starting_setting": 92,
        "mission": {
            "brief": "Match the radiator flow to the duty measured on the locked water loop.",
            "radiator": 90, "bypass": 6,
        },
    },
    {
        "title": "Two-loop balance · elevated load",
        "story": "The ammonia reference circuit is carrying an elevated load. Establish its heat-transfer rate from the locked pump and radiator states, then calculate the water-pump command needed across the stated water-side states.",
        "fluid": "Water",
        "loop": "water",
        "inlet_c": 43.0,
        "inlet_pressure_kpa": 480,
        "outlet_c": 30.0,
        "outlet_pressure_kpa": 430,
        "reference": {
            "fluid": "Ammonia",
            "loop": "ammonia",
            "pump_setting": 88,
            "inlet_c": 38.0,
            "inlet_pressure_kpa": 2150,
            "outlet_c": 29.0,
            "outlet_pressure_kpa": 2100,
        },
        "starting_setting": 40,
        "mission": {
            "brief": "Maintain the elevated duty while the ammonia reference circuit remains fixed.",
            "radiator": 95, "bypass": 4,
        },
    },
    {
        "title": "Two-loop balance · high-pressure return",
        "story": "The water reference circuit is steady at higher pressure. Find its heat-transfer rate from the locked command and state change, then size the ammonia pump using the radiator inlet and outlet states.",
        "fluid": "Ammonia",
        "loop": "ammonia",
        "inlet_c": 38.0,
        "inlet_pressure_kpa": 2250,
        "outlet_c": 24.0,
        "outlet_pressure_kpa": 2180,
        "reference": {
            "fluid": "Water",
            "loop": "water",
            "pump_setting": 84,
            "inlet_c": 40.0,
            "inlet_pressure_kpa": 2270,
            "outlet_c": 32.0,
            "outlet_pressure_kpa": 2200,
        },
        "starting_setting": 95,
        "mission": {
            "brief": "Hold the ammonia radiator duty against the fixed higher-pressure water reference.",
            "radiator": 90, "bypass": 8,
        },
    },
]

def starfield_background():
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


def simulate(load, target, water_pump, ammonia_pump, radiator, bypass, challenge=None):
    """Return simplified station readings and mission performance."""
    water_curve = PUMP_CURVES["water"]
    ammonia_curve = PUMP_CURVES["ammonia"]
    water_flow = water_curve["intercept"] + water_pump * water_curve["slope"]
    ammonia_flow = ammonia_curve["intercept"] + ammonia_pump * ammonia_curve["slope"]
    water_factor = min(1.0, water_flow / 0.43)
    ammonia_factor = min(1.0, ammonia_flow / 0.32)
    exchanger_capacity = 22.0 * (1 - bypass / 100) * water_factor**0.55 * ammonia_factor**0.35
    radiator_capacity = 22.0 * (radiator / 100) * ammonia_factor**0.7
    transfer = min(load, exchanger_capacity, radiator_capacity)
    margin = transfer - target

    water_delta = min(13.0, transfer / max(water_flow * 2.8, 0.6))
    ammonia_delta = min(12.0, transfer / max(ammonia_flow * 3.8, 0.6))
    return_temp = 27.0 + load * 0.32
    supply_temp = return_temp - water_delta
    ammonia_warm = 4.0 + (load - transfer) * 0.8
    ammonia_cold = ammonia_warm - ammonia_delta

    if challenge:
        loop = challenge["loop"]
        flow = water_flow if loop == "water" else ammonia_flow
        inlet_enthalpy = enthalpy_at_state(
            challenge["fluid"],
            challenge["inlet_c"],
            challenge["inlet_pressure_kpa"],
        )
        outlet_enthalpy = inlet_enthalpy - transfer / flow
        outlet_temp = interpolate_temperature(
            challenge["fluid"],
            outlet_enthalpy,
            challenge["outlet_pressure_kpa"],
        )
        if loop == "water":
            return_temp = challenge["inlet_c"]
            supply_temp = outlet_temp
        else:
            ammonia_warm = challenge["inlet_c"] - 1.2
            ammonia_cold = outlet_temp

    water_base_pressure = 260 + water_pump * 1.15
    ammonia_base_pressure = 1550 + ammonia_pump * 4.0
    water_stations = [
        ("IATCS load → Water pump (load return)", return_temp, water_base_pressure - 24),
        ("Water pump → Heat exchanger (pump discharge)", return_temp + 0.5, water_base_pressure),
        ("Heat exchanger → IATCS load (load supply)", supply_temp, water_base_pressure - 38),
    ]
    ammonia_stations = [
        ("Heat exchanger → Ammonia pump", ammonia_warm, ammonia_base_pressure - 22),
        ("Ammonia pump → Radiator (radiator inlet)", ammonia_warm + 1.2, ammonia_base_pressure - 65),
        ("Radiator → Heat exchanger (radiator outlet)", ammonia_cold, ammonia_base_pressure - 110),
    ]

    if challenge:
        def set_state(stations, index, temperature, pressure):
            name = stations[index][0]
            stations[index] = (name, temperature, pressure)

        def set_state_pair(stations, state, outlet_temperature=None):
            inlet_index = 0 if state["loop"] == "water" else 1
            outlet_index = -1
            set_state(
                stations,
                inlet_index,
                state["inlet_c"],
                state["inlet_pressure_kpa"],
            )
            set_state(
                stations,
                outlet_index,
                state["outlet_c"] if outlet_temperature is None else outlet_temperature,
                state["outlet_pressure_kpa"],
            )

        target_stations = water_stations if challenge["loop"] == "water" else ammonia_stations
        reference = challenge["reference"]
        reference_stations = water_stations if reference["loop"] == "water" else ammonia_stations
        set_state_pair(target_stations, challenge, outlet_temp)
        set_state_pair(reference_stations, reference)

    def station_rows(stations, fluid):
        rows = []
        for name, temp, pressure in stations:
            density = PropsSI(
                "D",
                "T",
                temp + 273.15,
                "P",
                pressure * 1000,
                fluid,
            )
            rows.append(
                {
                    "Connection": name,
                    "Pressure (kPa)": round(pressure),
                    "Temperature (°C)": round(temp, 1),
                    "Density (kg/m³)": round(density, 1),
                }
            )
        return rows

    cooling_fraction = min(1.0, transfer / max(target, 0.1))
    score = max(0, min(100, round(cooling_fraction * 100 - max(0, water_pump - 92) * 0.7 - max(0, ammonia_pump - 92) * 0.7)))
    return {
        "transfer": transfer,
        "margin": margin,
        "score": score,
        "water_flow": water_flow,
        "ammonia_flow": ammonia_flow,
        "water_stations": station_rows(water_stations, "Water"),
        "ammonia_stations": station_rows(ammonia_stations, "Ammonia"),
    }


def enthalpy_at_state(fluid, temperature_c, pressure_kpa):
    return PropsSI(
        "H",
        "T",
        temperature_c + 273.15,
        "P",
        pressure_kpa * 1000,
        f"HEOS::{fluid}",
    ) / 1000


def enthalpy_table_rows(fluid, states):
    return [
        {
            "Temperature (°C)": temperature,
            "Pressure (kPa)": pressure,
            "Enthalpy (kJ/kg)": round(enthalpy_at_state(fluid, temperature, pressure), 3),
        }
        for temperature, pressure in states
    ]


def interpolate_temperature(fluid, enthalpy, pressure_kpa):
    temperatures = PROPERTY_TABLES[fluid]["temperatures_c"]
    lower, upper = temperatures[0], temperatures[-1]
    lower_h = enthalpy_at_state(fluid, lower, pressure_kpa)
    upper_h = enthalpy_at_state(fluid, upper, pressure_kpa)
    if not lower_h <= enthalpy <= upper_h:
        raise ValueError(f"{enthalpy} kJ/kg is outside the {fluid} reference table.")
    for _ in range(40):
        midpoint = (lower + upper) / 2
        midpoint_h = enthalpy_at_state(fluid, midpoint, pressure_kpa)
        if midpoint_h < enthalpy:
            lower = midpoint
        else:
            upper = midpoint
    return (lower + upper) / 2


def challenge_calculation_answers(challenge):
    """Return expected intermediate results for the two-loop SFEE worksheet."""
    reference = challenge["reference"]
    reference_curve = PUMP_CURVES[reference["loop"]]
    reference_flow = (
        reference_curve["intercept"]
        + reference_curve["slope"] * reference["pump_setting"]
    )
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
    reference_delta_h = reference_inlet_h - reference_outlet_h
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
    target_delta_h = target_inlet_h - target_outlet_h
    if reference_delta_h <= 0 or target_delta_h <= 0:
        raise ValueError("Challenge states must describe cooling on both loop sides.")
    target_flow = heat_duty / target_delta_h
    target_curve = PUMP_CURVES[challenge["loop"]]
    target_command = (target_flow - target_curve["intercept"]) / target_curve["slope"]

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


CHALLENGE_STEP_TOLERANCES = {
    "reference_flow": 0.0015,
    "reference_delta_h": 0.35,
    "heat_duty": 0.2,
    "target_delta_h": 0.35,
    "target_flow": 0.003,
    "target_command": 0.6,
}


def challenge_step_matches(challenge, step, submitted_values):
    expected = challenge["answers"][step - 1]
    if step in (2, 4):
        side = "reference" if step == 2 else "target"
        inlet_key = f"{side}_inlet_h"
        outlet_key = f"{side}_outlet_h"
        delta_key = f"{side}_delta_h"
        submitted_delta = submitted_values[delta_key]
        return (
            abs(
                submitted_values[inlet_key]
                - submitted_values[outlet_key]
                - submitted_delta
            )
            <= 0.2
            and abs(submitted_delta - expected[delta_key])
            <= CHALLENGE_STEP_TOLERANCES[delta_key]
        )
    return all(
        abs(submitted_values[key] - value) <= CHALLENGE_STEP_TOLERANCES[key]
        for key, value in expected.items()
    )


def challenge_conditions_met(challenge, result):
    loop = challenge["loop"]
    actual_flow = result[f"{loop}_flow"]
    outlet_stations = result[f"{loop}_stations"]
    outlet_temp = outlet_stations[-1]["Temperature (°C)"]
    required_flow = challenge["answers"][4]["target_flow"]
    return (
        abs(actual_flow - required_flow)
        <= max(0.005, required_flow * CHALLENGE_FLOW_TOLERANCE)
        and result["transfer"] >= challenge["mission"]["target"] - 0.05
        and abs(outlet_temp - challenge["outlet_c"]) <= 0.5
    )


def prepare_challenges():
    for challenge in SYSTEM_CHALLENGES:
        answers = challenge_calculation_answers(challenge)
        challenge["answers"] = answers
        duty = answers[2]["heat_duty"]
        reference = challenge["reference"]
        mission = challenge["mission"]
        mission["load"] = mission["target"] = duty
        mission[reference["loop"]] = reference["pump_setting"]

        target_setting = answers[4]["target_command"]
        if not PUMP_SETTING_MIN <= target_setting <= PUMP_SETTING_MAX:
            raise ValueError(
                f'{challenge["title"]} requires a pump setting outside '
                f'{PUMP_SETTING_MIN}–{PUMP_SETTING_MAX}%.'
            )

        controls = challenge["mission"].copy()
        controls[challenge["loop"]] = round(target_setting)
        result = simulate(
            controls["load"],
            controls["target"],
            controls["water"],
            controls["ammonia"],
            controls["radiator"],
            controls["bypass"],
            challenge=challenge,
        )
        if not challenge_conditions_met(challenge, result):
            raise ValueError(f'{challenge["title"]} cannot meet its duty at the nearest slider setting.')


prepare_challenges()


def shuffled_challenge_order():
    water_cases = [i for i, case in enumerate(SYSTEM_CHALLENGES) if case["loop"] == "water"]
    ammonia_cases = [i for i, case in enumerate(SYSTEM_CHALLENGES) if case["loop"] == "ammonia"]
    random.shuffle(water_cases)
    random.shuffle(ammonia_cases)
    if random.choice((True, False)):
        return [water_cases[0], ammonia_cases[0], water_cases[1], ammonia_cases[1]]
    return [ammonia_cases[0], water_cases[0], ammonia_cases[1], water_cases[1]]


def open_challenge_incident(order, position):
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
    st.session_state.challenge_round += 1
    st.session_state.challenge_active = True
    open_challenge_incident(shuffled_challenge_order(), 0)


def advance_system_challenge():
    order = st.session_state.challenge_order
    position = st.session_state.challenge_position + 1
    if position >= len(order):
        order = shuffled_challenge_order()
        position = 0
        st.session_state.challenge_round += 1
    open_challenge_incident(order, position)


def dismiss_system_challenge_popup():
    st.session_state.challenge_popup_open = False


def reopen_system_challenge_popup():
    st.session_state.challenge_popup_open = True


@st.dialog(
    "THERMAL FAULT · SFEE SETTING",
    width="large",
    on_dismiss=dismiss_system_challenge_popup,
)
def show_system_challenge(challenge, result):
    position = st.session_state.challenge_position
    slider_key = f"challenge_slider_{st.session_state.challenge_round}_{position}"
    count = len(SYSTEM_CHALLENGES)
    loop = challenge["loop"]
    curve = PUMP_CURVES[loop]
    actual_flow = result[f"{loop}_flow"]
    outlet_station = result[f"{loop}_stations"][-1]
    outlet_temp = outlet_station["Temperature (°C)"]

    st.progress((position + 1) / count, text=f"INCIDENT {position + 1} OF {count} · {st.session_state.challenge_solved} solved")
    st.markdown(f"### {challenge['title']}")
    st.markdown(challenge["story"])

    reference = challenge["reference"]

    def show_state_data(title, state):
        st.markdown(f"#### {title} · {state['loop'].upper()} / {state['fluid']}")
        inlet, outlet = st.columns(2)
        inlet.metric(
            "Inlet",
            f'{state["inlet_c"]:.1f} °C · {state["inlet_pressure_kpa"]} kPa',
        )
        outlet.metric(
            "Outlet",
            f'{state["outlet_c"]:.1f} °C · {state["outlet_pressure_kpa"]} kPa',
        )

    show_state_data("Locked reference states", reference)
    st.caption(
        f"{PUMP_CURVES[reference['loop']]['label']} command · "
        f"{reference['pump_setting']}% (locked)"
    )
    show_state_data("Loop to size", challenge)

    steps = [
        (
            "Reference circulation",
            [("reference_flow", "Reference-loop flow (kg/s)", "%.4f", 0.001)],
        ),
        (
            "Reference-side enthalpy drop",
            [
                ("reference_inlet_h", "Reference inlet enthalpy (kJ/kg)", "%.2f", 0.1),
                ("reference_outlet_h", "Reference outlet enthalpy (kJ/kg)", "%.2f", 0.1),
                ("reference_delta_h", "Reference enthalpy drop, inlet minus outlet (kJ/kg)", "%.2f", 0.1),
            ],
        ),
        (
            "Heat-transfer rate",
            [("heat_duty", "Transferred heat rate (kW)", "%.2f", 0.1)],
        ),
        (
            "Target-side enthalpy drop",
            [
                ("target_inlet_h", "Target-loop inlet enthalpy (kJ/kg)", "%.2f", 0.1),
                ("target_outlet_h", "Target-loop outlet enthalpy (kJ/kg)", "%.2f", 0.1),
                ("target_delta_h", "Target-loop enthalpy drop, inlet minus outlet (kJ/kg)", "%.2f", 0.1),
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
            st.caption("Enter the cooling drop as inlet enthalpy minus outlet enthalpy.")
        elif step in (1, 5):
            calibration = PUMP_CURVES[reference["loop"]] if step == 1 else curve
            st.caption(
                f"{calibration['label']} calibration · mass flow (kg/s) = "
                f"{calibration['intercept']:.3f} + {calibration['slope']:.4f} × command (%)."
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

    if st.session_state.challenge_work_complete:
        st.markdown("### Apply the calculated command")
        minimum_flow = curve["intercept"] + curve["slope"] * PUMP_SETTING_MIN
        maximum_flow = curve["intercept"] + curve["slope"] * PUMP_SETTING_MAX
        st.caption(
            f"{curve['label']} calibration: flow = {curve['intercept']:.3f} + "
            f"{curve['slope']:.4f} × command (%) kg/s. Slider range "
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
        live[2].metric("Live outlet temperature", f"{outlet_temp:.1f} °C")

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
    """Draw two circular coolant paths with a shared heat exchanger."""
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
active_challenge = None
if challenge_active:
    active_challenge = SYSTEM_CHALLENGES[
        st.session_state.challenge_order[st.session_state.challenge_position]
    ]
    if st.session_state.challenge_popup_open:
        slider_key = f"challenge_slider_{st.session_state.challenge_round}_{st.session_state.challenge_position}"
        if slider_key not in st.session_state:
            st.session_state[slider_key] = st.session_state.challenge_current_setting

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
        st.caption("Incident heat load is derived from the locked reference-loop states.")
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
        with st.form("mission_controls"):
            scenario_name = st.selectbox("Mission scenario", list(SCENARIOS.keys()))
            scenario = SCENARIOS[scenario_name]
            st.markdown(
                f'<div class="brief">{scenario["brief"]}<br><br><span class="mono">Heat load · {scenario["load"]:.0f} kW &nbsp; / &nbsp; Target · {scenario["target"]:.0f} kW</span></div>',
                unsafe_allow_html=True,
            )
            st.markdown("#### Actuator settings")
            water_pump = st.slider("Water-loop pump", PUMP_SETTING_MIN, PUMP_SETTING_MAX, scenario["water"], format="%d%%")
            ammonia_pump = st.slider("Ammonia-loop pump", PUMP_SETTING_MIN, PUMP_SETTING_MAX, scenario["ammonia"], format="%d%%")
            radiator = st.slider("Radiator availability", 40, 100, scenario["radiator"], format="%d%%")
            bypass = st.slider("Heat-exchanger bypass", 0, 60, scenario["bypass"], format="%d%%")
            submitted = st.form_submit_button("Run thermal check", use_container_width=True)

        if submitted:
            st.session_state.runs += 1

result = simulate(
    scenario["load"],
    scenario["target"],
    water_pump,
    ammonia_pump,
    radiator,
    bypass,
    challenge=active_challenge,
)
st.session_state.best_score = max(st.session_state.best_score, result["score"])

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
    status_class = "status-good" if result["margin"] >= 0 else "status-warn" if result["margin"] >= -2 else "status-bad"
    status_text = (
        "TARGET ACHIEVED · The loops can reject the requested heat load with the current settings."
        if result["margin"] >= 0
        else "MARGIN LOW · Adjust one or more controls to meet the mission cooling target."
        if result["margin"] >= -2
        else "THERMAL ALERT · Heat rejection is below target. Prioritize radiator capacity and loop flow."
    )

tab_ops, tab_learn, tab_log, tab_build = st.tabs(
    ["COMMAND DECK", "LEARN THE LOOPS", "MISSION LOG", "BUILD THE LOOPS"]
)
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
            ("Heat transferred", f'{result["transfer"]:.1f} kW', f'target {scenario["target"]:.1f} kW'),
            ("Thermal margin", f'{result["margin"]:+.1f} kW', "transfer minus target"),
            ("Mission score", f'{result["score"]} / 100', f'personal best {st.session_state.best_score}'),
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
    st.markdown("#### What changes when you move a control?")
    st.markdown(
        """
        - **Pump settings** increase modeled flow and improve the heat-transfer capacity, with diminishing returns.
        - **Heat-exchanger bypass** routes more flow around the exchanger; more bypass lowers modeled transfer.
        - **Radiator availability** changes how much heat the external loop can reject.
        - **Thermal margin** is the heat transferred minus the mission target. A non-negative margin earns a target-achieved result.
        """
    )
    st.markdown("#### Slider settings in the steady-flow equation")
    st.markdown(
        "The pump sliders are commands in percent, not flow rates. These calibration curves convert the selected percentages to the mass-flow term used by the SFEE:"
    )
    st.latex(r"\dot m_{\mathrm{water}} = 0.12 + 0.0042\,p_{\mathrm{water}}\quad \mathrm{kg/s}")
    st.latex(r"\dot m_{\mathrm{ammonia}} = 0.06 + 0.0035\,p_{\mathrm{ammonia}}\quad \mathrm{kg/s}")
    st.caption("Here p is the slider number from 40 to 100. For example, 80% gives 0.456 kg/s water flow or 0.340 kg/s ammonia flow.")
    st.markdown(
        "The other two percentages set the modeled heat-transfer limit: let b be bypass % and r be radiator availability %. With flows in kg/s:"
    )
    st.latex(r"f_w=\min(1,\dot m_w/0.43),\qquad f_a=\min(1,\dot m_a/0.32)")
    st.latex(r"\dot Q_{\mathrm{HX,max}}=22(1-b/100)f_w^{0.55}f_a^{0.35}\quad \mathrm{kW}")
    st.latex(r"\dot Q_{\mathrm{rad,max}}=22(r/100)f_a^{0.7}\quad \mathrm{kW}")
    st.latex(r"\dot Q_{\mathrm{transfer}}=\min(\mathrm{heat\ load},\dot Q_{\mathrm{HX,max}},\dot Q_{\mathrm{rad,max}})")
    st.markdown(
        "For a cooling stream with negligible shaft work and kinetic/potential-energy changes, use the resulting transfer as the heat removed:"
    )
    st.latex(r"\dot Q_{\mathrm{removed}}=\dot m(h_{\mathrm{in}}-h_{\mathrm{out}}),\qquad \dot m=\frac{\dot Q_{\mathrm{removed}}}{h_{\mathrm{in}}-h_{\mathrm{out}}}")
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

with tab_log:
    st.markdown("### Flight director's log")
    st.markdown(f'<div class="panel"><div class="panel-head"><div class="panel-title">Current run · {scenario_name}</div><div class="signal"><span class="dot"></span>CHECK #{st.session_state.runs:02d}</div></div><div class="small-copy">{scenario["brief"]}</div></div>', unsafe_allow_html=True)
    st.markdown("")
    log_cols = st.columns(3)
    log_cols[0].metric("Current score", f'{result["score"]} / 100')
    log_cols[1].metric("Best score", f'{st.session_state.best_score} / 100')
    log_cols[2].metric("Checks run", st.session_state.runs)
    st.markdown("#### Operator reflection")
    st.markdown("Use the station telemetry to explain where pressure drops occur, how temperature changes across the heat exchanger, and which actuator most effectively restores thermal margin.")

with tab_build:
    challenge_html = Path(__file__).with_name("loop-challenge.html").read_text(encoding="utf-8")
    components.html(challenge_html, height=540, scrolling=True)

if challenge_active and st.session_state.challenge_popup_open:
    show_system_challenge(active_challenge, result)
