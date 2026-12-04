import random

import streamlit as st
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
        "phase": "single-phase liquid",
        "reference_note": "CoolProp HEOS reference state; values rounded to 0.001 kJ/kg.",
        "rows": [
            (0.0, 0.263),
            (10.0, 42.313),
            (20.0, 84.194),
            (30.0, 126.004),
            (40.0, 167.792),
            (50.0, 209.590),
            (60.0, 251.416),
            (70.0, 293.285),
            (80.0, 335.213),
        ],
    },
    "Ammonia": {
        "pressure_kpa": 1800,
        "phase": "single-phase liquid",
        "reference_note": "CoolProp HEOS with the ASHRAE enthalpy reference; values rounded to 0.001 kJ/kg.",
        "rows": [
            (-20.0, 90.905),
            (-10.0, 136.203),
            (0.0, 181.950),
            (10.0, 228.225),
            (20.0, 275.140),
            (30.0, 322.845),
            (40.0, 371.546),
        ],
    },
}

PUMP_SETTING_MIN = 40
PUMP_SETTING_MAX = 100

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
            "component": "radiator",
        },
        "starting_setting": 40,
        "flow_tolerance_fraction": 0.03,
        "mission": {
            "load": 0.0, "target": 0.0,
            "brief": "Match the water circulation to the duty measured on the locked ammonia loop.",
            "water": 40, "ammonia": 80, "radiator": 85, "bypass": 12,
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
            "component": "internal loop",
        },
        "starting_setting": 92,
        "flow_tolerance_fraction": 0.03,
        "mission": {
            "load": 0.0, "target": 0.0,
            "brief": "Match the radiator flow to the duty measured on the locked water loop.",
            "water": 80, "ammonia": 92, "radiator": 90, "bypass": 6,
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
            "component": "radiator",
        },
        "starting_setting": 40,
        "flow_tolerance_fraction": 0.03,
        "mission": {
            "load": 0.0, "target": 0.0,
            "brief": "Maintain the elevated duty while the ammonia reference circuit remains fixed.",
            "water": 40, "ammonia": 88, "radiator": 95, "bypass": 4,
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
            "component": "internal loop",
        },
        "starting_setting": 95,
        "flow_tolerance_fraction": 0.03,
        "mission": {
            "load": 0.0, "target": 0.0,
            "brief": "Hold the ammonia radiator duty against the fixed higher-pressure water reference.",
            "water": 84, "ammonia": 95, "radiator": 90, "bypass": 8,
        },
    },
]

st.markdown(
    """
    <style>
    :root { --ink:#e7f2f4; --muted:#89a5ac; --panel:#101d24; --line:#243840; --mint:#68e0c1; --blue:#6bb7ff; --amber:#f6bf66; }
    html, body, [class*="css"] { font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }
    .stApp { background:radial-gradient(ellipse at 70% -15%,#18343c 0%,#0b151b 48%,#091116 100%); color:var(--ink); }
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
    hr { border-color:#263a40; }
    .small-copy { color:#8ea5ab; font-size:.78rem; line-height:1.55; }
    @media (max-width:760px) { .hero-title{font-size:1.75rem} .hero{display:block} }
    </style>
    """,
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
        inlet_enthalpy, _ = enthalpy_at_state(
            challenge["fluid"],
            challenge["inlet_c"],
            challenge["inlet_pressure_kpa"],
        )
        outlet_enthalpy = inlet_enthalpy - transfer / flow
        outlet_temp, _ = interpolate_temperature(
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
        ("IATCS load return", return_temp, water_base_pressure - 24, "water"),
        ("IATCS pump discharge", return_temp + 0.5, water_base_pressure, "water"),
        ("Heat exchanger · water side", supply_temp + 2.0, water_base_pressure - 31, "water"),
        ("IATCS load supply", supply_temp, water_base_pressure - 38, "water"),
    ]
    ammonia_stations = [
        ("Heat exchanger · ammonia side", ammonia_warm, ammonia_base_pressure - 22, "ammonia"),
        ("EATCS pump discharge", ammonia_warm + 0.4, ammonia_base_pressure, "ammonia"),
        ("Radiator inlet", ammonia_warm + 1.2, ammonia_base_pressure - 65, "ammonia"),
        ("Radiator outlet", ammonia_cold, ammonia_base_pressure - 110, "ammonia"),
    ]

    if challenge:
        def set_state(stations, index, temperature, pressure):
            name, _, _, fluid = stations[index]
            stations[index] = (name, temperature, pressure, fluid)

        def set_state_pair(stations, state, outlet_temperature=None):
            inlet_index = 0 if state["loop"] == "water" else 2
            outlet_index = 3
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
        for name, temp, pressure, _ in stations:
            fluid_name = "Water" if fluid == "water" else "Ammonia"
            density = PropsSI(
                "D",
                "T",
                temp + 273.15,
                "P",
                pressure * 1000,
                fluid_name,
            )
            rows.append(
                {
                    "Station": name,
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
        "water_stations": station_rows(water_stations, "water"),
        "ammonia_stations": station_rows(ammonia_stations, "ammonia"),
        "water_temps": [point[1] for point in water_stations],
        "ammonia_temps": [point[1] for point in ammonia_stations],
        "water_pressures": [point[2] for point in water_stations],
        "ammonia_pressures": [point[2] for point in ammonia_stations],
    }


def interpolate_enthalpy_table(fluid, temperature_c):
    table = PROPERTY_TABLES[fluid]
    rows = table["rows"]
    if not rows[0][0] <= temperature_c <= rows[-1][0]:
        raise ValueError(f"{temperature_c}°C is outside the {fluid} reference table.")
    for (t_low, h_low), (t_high, h_high) in zip(rows, rows[1:]):
        if t_low <= temperature_c <= t_high:
            fraction = (temperature_c - t_low) / (t_high - t_low)
            enthalpy = h_low + fraction * (h_high - h_low)
            return enthalpy, (t_low, h_low, t_high, h_high, fraction)
    return rows[-1][1], (*rows[-1], *rows[-1], 0.0)


def enthalpy_at_state(fluid, temperature_c, pressure_kpa=None):
    table = PROPERTY_TABLES[fluid]
    _, bracket = interpolate_enthalpy_table(fluid, temperature_c)
    state_pressure = pressure_kpa if pressure_kpa is not None else table["pressure_kpa"]
    enthalpy = PropsSI(
        "H",
        "T",
        temperature_c + 273.15,
        "P",
        state_pressure * 1000,
        fluid,
    ) / 1000
    return enthalpy, bracket


def interpolate_temperature(fluid, enthalpy, pressure_kpa=None):
    rows = PROPERTY_TABLES[fluid]["rows"]
    state_pressure = (
        pressure_kpa
        if pressure_kpa is not None
        else PROPERTY_TABLES[fluid]["pressure_kpa"]
    )
    lower = rows[0][0]
    upper = rows[-1][0]
    lower_h, _ = enthalpy_at_state(fluid, lower, state_pressure)
    upper_h, _ = enthalpy_at_state(fluid, upper, state_pressure)
    if not lower_h <= enthalpy <= upper_h:
        raise ValueError(f"{enthalpy} kJ/kg is outside the {fluid} reference table.")
    for _ in range(40):
        midpoint = (lower + upper) / 2
        midpoint_h, _ = enthalpy_at_state(fluid, midpoint, state_pressure)
        if midpoint_h < enthalpy:
            lower = midpoint
        else:
            upper = midpoint
    temperature = (lower + upper) / 2
    _, bracket = enthalpy_at_state(fluid, temperature, state_pressure)
    return temperature, bracket


def challenge_calculation_answers(challenge):
    """Return expected intermediate results for the two-loop SFEE worksheet."""
    reference = challenge["reference"]
    reference_curve = PUMP_CURVES[reference["loop"]]
    reference_flow = (
        reference_curve["intercept"]
        + reference_curve["slope"] * reference["pump_setting"]
    )
    reference_inlet_h, _ = enthalpy_at_state(
        reference["fluid"],
        reference["inlet_c"],
        reference["inlet_pressure_kpa"],
    )
    reference_outlet_h, _ = enthalpy_at_state(
        reference["fluid"],
        reference["outlet_c"],
        reference["outlet_pressure_kpa"],
    )
    reference_delta_h = reference_inlet_h - reference_outlet_h
    heat_duty = reference_flow * reference_delta_h

    target_inlet_h, _ = enthalpy_at_state(
        challenge["fluid"],
        challenge["inlet_c"],
        challenge["inlet_pressure_kpa"],
    )
    target_outlet_h, _ = enthalpy_at_state(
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


def challenge_heat_duty(challenge):
    return challenge_calculation_answers(challenge)[2]["heat_duty"]


def challenge_required_flow(challenge):
    return challenge_calculation_answers(challenge)[4]["target_flow"]


CHALLENGE_STEP_TOLERANCES = {
    "reference_flow": 0.0015,
    "reference_delta_h": 0.35,
    "heat_duty": 0.2,
    "target_delta_h": 0.35,
    "target_flow": 0.003,
    "target_command": 0.6,
}


def challenge_step_matches(challenge, step, submitted_values):
    expected = challenge_calculation_answers(challenge)[step - 1]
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
    outlet_stations = result["water_stations"] if loop == "water" else result["ammonia_stations"]
    outlet_temp = outlet_stations[-1]["Temperature (°C)"]
    required_flow = challenge_required_flow(challenge)
    return (
        abs(actual_flow - required_flow)
        <= max(0.005, required_flow * challenge["flow_tolerance_fraction"])
        and result["transfer"] >= challenge["mission"]["target"] - 0.05
        and abs(outlet_temp - challenge["outlet_c"]) <= 0.5
    )


def required_pump_setting(challenge):
    curve = PUMP_CURVES[challenge["loop"]]
    return (challenge_required_flow(challenge) - curve["intercept"]) / curve["slope"]


def validate_challenge_feasibility():
    for challenge in SYSTEM_CHALLENGES:
        reference = challenge["reference"]
        if challenge["mission"][reference["loop"]] != reference["pump_setting"]:
            raise ValueError(
                f'{challenge["title"]} reference pump setting does not match its locked mission control.'
            )
        duty = challenge_heat_duty(challenge)
        challenge["mission"]["load"] = duty
        challenge["mission"]["target"] = duty

        target_setting = required_pump_setting(challenge)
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


validate_challenge_feasibility()


def shuffled_challenge_order():
    water_cases = [i for i, case in enumerate(SYSTEM_CHALLENGES) if case["loop"] == "water"]
    ammonia_cases = [i for i, case in enumerate(SYSTEM_CHALLENGES) if case["loop"] == "ammonia"]
    random.shuffle(water_cases)
    random.shuffle(ammonia_cases)
    if random.choice((True, False)):
        return [water_cases[0], ammonia_cases[0], water_cases[1], ammonia_cases[1]]
    return [ammonia_cases[0], water_cases[0], ammonia_cases[1], water_cases[1]]


def start_system_challenge():
    order = shuffled_challenge_order()
    challenge = SYSTEM_CHALLENGES[order[0]]
    st.session_state.challenge_round = st.session_state.get("challenge_round", 0) + 1
    st.session_state.challenge_order = order
    st.session_state.challenge_position = 0
    st.session_state.challenge_active = True
    st.session_state.challenge_popup_open = True
    st.session_state.challenge_current_setting = challenge["starting_setting"]
    st.session_state.challenge_feedback = None
    st.session_state.challenge_work_step = 1
    st.session_state.challenge_work_feedback = None
    st.session_state.challenge_work_answers = {}
    st.session_state.challenge_work_complete = False


def advance_system_challenge():
    order = st.session_state.challenge_order
    position = st.session_state.challenge_position + 1
    if position >= len(order):
        order = shuffled_challenge_order()
        position = 0
        st.session_state.challenge_round += 1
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
    outlet_station = (
        result["water_stations"][-1]
        if loop == "water"
        else result["ammonia_stations"][-1]
    )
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
    show_state_data("Loop to size", challenge)

    steps = [
        (
            "Reference circulation",
            [("reference_flow", "Reference-loop flow (kg/s)", "%.4f", 0.001)],
        ),
        (
            "Reference-side enthalpy change",
            [
                ("reference_inlet_h", "Reference inlet enthalpy (kJ/kg)", "%.2f", 0.1),
                ("reference_outlet_h", "Reference outlet enthalpy (kJ/kg)", "%.2f", 0.1),
                ("reference_delta_h", "Reference enthalpy change (kJ/kg)", "%.2f", 0.1),
            ],
        ),
        (
            "Heat-transfer rate",
            [("heat_duty", "Transferred heat rate (kW)", "%.2f", 0.1)],
        ),
        (
            "Target-side enthalpy change",
            [
                ("target_inlet_h", "Target-loop inlet enthalpy (kJ/kg)", "%.2f", 0.1),
                ("target_outlet_h", "Target-loop outlet enthalpy (kJ/kg)", "%.2f", 0.1),
                ("target_delta_h", "Target-loop enthalpy change (kJ/kg)", "%.2f", 0.1),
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
        st.caption(
            "Use the reference property tables in Learn the Loops and your pressure-specific "
            "property data. Enthalpy reference zeros can differ; use consistent enthalpy "
            "differences. The target pump stays locked until all five calculation steps are verified."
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
            f"{maximum_flow:.3f} kg/s. Accepted flow tolerance: 3%."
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
    """Draw the paired circulation paths and place compact live telemetry on each node."""
    x_positions = [92, 320, 548, 776]
    water_labels = ["IATCS load return", "Water pump discharge", "Heat exchanger · water", "IATCS load supply"]
    ammonia_labels = ["Heat exchanger · ammonia", "Ammonia pump discharge", "Radiator inlet", "Radiator outlet"]
    width, height = 870, 318
    svg = [
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Interactive schematic of the station water and ammonia coolant loops">',
        '<defs><marker id="arrowW" markerWidth="8" markerHeight="8" refX="5" refY="3" orient="auto"><path d="M0,0 L0,6 L6,3 z" fill="#68e0c1"/></marker><marker id="arrowA" markerWidth="8" markerHeight="8" refX="5" refY="3" orient="auto"><path d="M0,0 L0,6 L6,3 z" fill="#6bb7ff"/></marker></defs>',
        '<path d="M92 93 H776" fill="none" stroke="#68e0c1" stroke-width="4" stroke-linecap="round" marker-end="url(#arrowW)"/>',
        '<path d="M92 225 H776" fill="none" stroke="#6bb7ff" stroke-width="4" stroke-linecap="round" marker-end="url(#arrowA)"/>',
        '<text x="20" y="98" fill="#68e0c1" font-size="12" font-family="DM Mono,monospace">WATER</text>',
        '<text x="20" y="230" fill="#6bb7ff" font-size="12" font-family="DM Mono,monospace">NH₃</text>',
    ]
    for i, x in enumerate(x_positions):
        water = result["water_stations"][i]
        ammonia = result["ammonia_stations"][i]
        svg.extend(
            [
                f'<circle cx="{x}" cy="93" r="10" fill="#102a27" stroke="#68e0c1" stroke-width="3"/>',
                f'<circle cx="{x}" cy="225" r="10" fill="#13243a" stroke="#6bb7ff" stroke-width="3"/>',
                f'<text x="{x}" y="45" text-anchor="middle" fill="#b9d1d2" font-size="11" font-family="DM Sans,sans-serif">{water_labels[i]}</text>',
                f'<text x="{x}" y="128" text-anchor="middle" fill="#e7f2f4" font-size="12" font-weight="600" font-family="DM Mono,monospace">{water["Temperature (°C)"]:.1f}°C · {water["Pressure (kPa)"]} kPa</text>',
                f'<text x="{x}" y="179" text-anchor="middle" fill="#b9d1d2" font-size="11" font-family="DM Sans,sans-serif">{ammonia_labels[i]}</text>',
                f'<text x="{x}" y="260" text-anchor="middle" fill="#e7f2f4" font-size="12" font-weight="600" font-family="DM Mono,monospace">{ammonia["Temperature (°C)"]:.1f}°C · {ammonia["Pressure (kPa)"]} kPa</text>',
            ]
        )
    svg.extend(
        [
            '<rect x="287" y="278" width="294" height="27" rx="13" fill="#14262d" stroke="#2a424a"/>',
            '<text x="434" y="296" text-anchor="middle" fill="#a5bbc0" font-size="11" font-family="DM Mono,monospace">Heat exchanger · water / ammonia interface</text>',
            "</svg>",
        ]
    )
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
    if "challenge_current_setting" not in st.session_state:
        st.session_state.challenge_current_setting = active_challenge["starting_setting"]
    if st.session_state.challenge_popup_open:
        slider_key = f"challenge_slider_{st.session_state.challenge_round}_{st.session_state.challenge_position}"
        if slider_key not in st.session_state:
            st.session_state[slider_key] = st.session_state.challenge_current_setting
submitted = False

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

if not challenge_active:
    scenario = SCENARIOS[scenario_name]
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
        <div class="hero-sub">Balance the water and ammonia circuits, move heat across the heat exchanger, and keep the station's thermal margin in the green.</div>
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

tab_ops, tab_learn, tab_log = st.tabs(
    ["COMMAND DECK", "LEARN THE LOOPS", "MISSION LOG"]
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
            ("Circulation", f'{result["water_flow"]:.2f} / {result["ammonia_flow"]:.2f}', "water / ammonia · kg/s"),
        ]
    else:
        metrics = [
            ("Heat transferred", f'{result["transfer"]:.1f} kW', f'target {scenario["target"]:.1f} kW'),
            ("Thermal margin", f'{result["margin"]:+.1f} kW', "transfer minus target"),
            ("Mission score", f'{result["score"]} / 100', f'personal best {st.session_state.best_score}'),
            ("Circulation", f'{result["water_flow"]:.2f} / {result["ammonia_flow"]:.2f}', "water / ammonia · kg/s"),
        ]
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
            <div><div class="panel-title">Two-loop circulation map</div><div class="panel-note">Station-by-station temperature and pressure · flow direction shown by arrows</div></div>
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
    st.caption("Model values are illustrative, not flight telemetry or engineering setpoints. Density is estimated with a simplified temperature relationship.")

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
        "Reference h(T) rows below are generated from CoolProp's real-fluid models at "
        "the listed pressure. The challenge calculations evaluate h directly at each "
        "state's temperature and pressure rather than applying a linear pressure correction."
    )
    property_columns = st.columns(2)
    for column, (fluid, table) in zip(property_columns, PROPERTY_TABLES.items()):
        with column:
            st.markdown(f"**{fluid} · {table['pressure_kpa']} kPa**")
            st.dataframe(
                [
                    {
                        "Temperature (°C)": temperature,
                        "Enthalpy (kJ/kg)": enthalpy,
                    }
                    for temperature, enthalpy in table["rows"]
                ],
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
    st.info("This is a conceptual classroom model, not a validated thermodynamic solver or flight-system representation. Real systems require property tables, phase/state constraints, component maps, and mission-specific limits.")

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

if challenge_active and st.session_state.challenge_popup_open:
    show_system_challenge(active_challenge, result)
