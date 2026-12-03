import random

import streamlit as st


st.set_page_config(
    page_title="THERMAL OPS · ISS coolant lab",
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
        "reference_note": "Rounded values; h is referenced to 0 kJ/kg at 0°C.",
        "rows": [
            (0.0, 0.0),
            (10.0, 42.0),
            (20.0, 83.9),
            (30.0, 125.7),
            (40.0, 167.5),
            (50.0, 209.3),
            (60.0, 251.1),
            (70.0, 293.0),
            (80.0, 334.9),
        ],
    },
    "Ammonia": {
        "pressure_kpa": 1800,
        "phase": "single-phase liquid",
        "reference_note": "Rounded values; h is referenced to 0 kJ/kg at −20°C.",
        "rows": [
            (-20.0, 0.0),
            (-10.0, 47.3),
            (0.0, 94.7),
            (10.0, 142.2),
            (20.0, 189.9),
            (30.0, 237.8),
            (40.0, 285.9),
        ],
    },
}

SFEE_PROBLEMS = [
    {
        "title": "Water-side exchanger outlet",
        "story": "Water enters the heat exchanger warm. The exchanger removes 5.0 kW from this stream. Find the outlet temperature.",
        "fluid": "Water",
        "inlet_c": 27.0,
        "mass_flow": 0.40,
        "heat_into_kw": -5.0,
        "unknown": "outlet_temperature",
        "unknown_label": "Outlet temperature, T₂",
        "unit": "°C",
        "step": 0.1,
        "format": "%.1f",
        "tolerance": 0.35,
    },
    {
        "title": "Ammonia radiator duty",
        "story": "Ammonia cools from 22°C to 14°C through a radiator at 0.32 kg/s. Calculate the heat-rejection rate.",
        "fluid": "Ammonia",
        "inlet_c": 22.0,
        "outlet_c": 14.0,
        "mass_flow": 0.32,
        "unknown": "heat_rejected",
        "unknown_label": "Heat rejected, Q̇out",
        "unit": "kW",
        "step": 0.1,
        "format": "%.1f",
        "tolerance": 0.15,
    },
    {
        "title": "Required ammonia circulation",
        "story": "The ammonia stream must cool from 30°C to 18°C while rejecting 8.0 kW. Find the required mass-flow rate.",
        "fluid": "Ammonia",
        "inlet_c": 30.0,
        "outlet_c": 18.0,
        "heat_into_kw": -8.0,
        "unknown": "mass_flow",
        "unknown_label": "Required mass flow, ṁ",
        "unit": "kg/s",
        "step": 0.001,
        "format": "%.3f",
        "tolerance": 0.008,
    },
    {
        "title": "Water-side heat pickup",
        "story": "Water warms from 21°C to 36°C while passing station equipment at 0.45 kg/s. Calculate the heat added to the water.",
        "fluid": "Water",
        "inlet_c": 21.0,
        "outlet_c": 36.0,
        "mass_flow": 0.45,
        "unknown": "heat_added",
        "unknown_label": "Heat added, Q̇in",
        "unit": "kW",
        "step": 0.1,
        "format": "%.1f",
        "tolerance": 0.15,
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


def simulate(load, target, water_pump, ammonia_pump, radiator, bypass):
    """Return simplified station readings and mission performance."""
    water_flow = 0.12 + water_pump * 0.0042
    ammonia_flow = 0.08 + ammonia_pump * 0.0030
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

    def station_rows(stations, fluid):
        rows = []
        for name, temp, pressure, _ in stations:
            if fluid == "water":
                density = 997.0 - 0.30 * (temp - 20)
            else:
                density = 630.0 - 0.85 * (temp - 5)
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


def interpolate_enthalpy(fluid, temperature_c):
    rows = PROPERTY_TABLES[fluid]["rows"]
    if not rows[0][0] <= temperature_c <= rows[-1][0]:
        raise ValueError(f"{temperature_c}°C is outside the {fluid} reference table.")
    for (t_low, h_low), (t_high, h_high) in zip(rows, rows[1:]):
        if t_low <= temperature_c <= t_high:
            fraction = (temperature_c - t_low) / (t_high - t_low)
            enthalpy = h_low + fraction * (h_high - h_low)
            return enthalpy, (t_low, h_low, t_high, h_high, fraction)
    return rows[-1][1], (*rows[-1], *rows[-1], 0.0)


def interpolate_temperature(fluid, enthalpy):
    rows = PROPERTY_TABLES[fluid]["rows"]
    if not rows[0][1] <= enthalpy <= rows[-1][1]:
        raise ValueError(f"{enthalpy} kJ/kg is outside the {fluid} reference table.")
    for (t_low, h_low), (t_high, h_high) in zip(rows, rows[1:]):
        if h_low <= enthalpy <= h_high:
            fraction = (enthalpy - h_low) / (h_high - h_low)
            temperature = t_low + fraction * (t_high - t_low)
            return temperature, (t_low, h_low, t_high, h_high, fraction)
    return rows[-1][0], (*rows[-1], *rows[-1], 0.0)


def solve_sfee_problem(problem):
    fluid = problem["fluid"]
    h_in, in_bracket = interpolate_enthalpy(fluid, problem["inlet_c"])
    unknown = problem["unknown"]
    steps = [
        enthalpy_interpolation_step("h₁", problem["inlet_c"], in_bracket, h_in)
    ]

    if unknown == "outlet_temperature":
        h_out = h_in + problem["heat_into_kw"] / problem["mass_flow"]
        temperature, out_bracket = interpolate_temperature(fluid, h_out)
        steps.extend(
            [
                f"h₂ = h₁ + Q̇/ṁ = {h_in:.2f} + ({problem['heat_into_kw']:.2f}/{problem['mass_flow']:.3f}) = {h_out:.2f} kJ/kg",
                temperature_interpolation_step("T₂", h_out, out_bracket, temperature),
            ]
        )
        return temperature, steps, (h_in, h_out)

    h_out, out_bracket = interpolate_enthalpy(fluid, problem["outlet_c"])
    delta_h = h_out - h_in
    steps.append(enthalpy_interpolation_step("h₂", problem["outlet_c"], out_bracket, h_out))
    if unknown == "heat_rejected":
        heat_rejected = -problem["mass_flow"] * delta_h
        steps.append(
            f"Q̇out = −ṁ(h₂ − h₁) = −{problem['mass_flow']:.3f}({delta_h:.2f}) = {heat_rejected:.2f} kW"
        )
        return heat_rejected, steps, (h_in, h_out)
    if unknown == "mass_flow":
        mass_flow = problem["heat_into_kw"] / delta_h
        steps.append(
            f"ṁ = Q̇/(h₂ − h₁) = {problem['heat_into_kw']:.2f}/({delta_h:.2f}) = {mass_flow:.3f} kg/s"
        )
        return mass_flow, steps, (h_in, h_out)
    heat_added = problem["mass_flow"] * delta_h
    steps.append(
        f"Q̇in = ṁ(h₂ − h₁) = {problem['mass_flow']:.3f}({delta_h:.2f}) = {heat_added:.2f} kW"
    )
    return heat_added, steps, (h_in, h_out)


def enthalpy_interpolation_step(label, temperature, bracket, enthalpy):
    t_low, h_low, t_high, h_high, fraction = bracket
    return (
        f"{label} = {h_low:.2f} + ({temperature:.1f}−{t_low:.1f})/"
        f"({t_high:.1f}−{t_low:.1f}) × ({h_high:.2f}−{h_low:.2f}) "
        f"= {enthalpy:.2f} kJ/kg (interpolation fraction {fraction:.3f})"
    )


def temperature_interpolation_step(label, enthalpy, bracket, temperature):
    t_low, h_low, t_high, h_high, fraction = bracket
    return (
        f"{label} = {t_low:.1f} + ({enthalpy:.2f}−{h_low:.2f})/"
        f"({h_high:.2f}−{h_low:.2f}) × ({t_high:.1f}−{t_low:.1f}) "
        f"= {temperature:.2f}°C (interpolation fraction {fraction:.3f})"
    )


def advance_sfee_challenge():
    order = st.session_state.sfee_problem_order
    position = st.session_state.sfee_problem_position + 1
    if position >= len(order):
        order = list(range(len(SFEE_PROBLEMS)))
        random.shuffle(order)
        position = 0
    st.session_state.sfee_problem_order = order
    st.session_state.sfee_problem_position = position
    st.session_state.sfee_feedback = None
    st.session_state.sfee_current_attempts = 0
    st.session_state.sfee_answer = 0.0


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


with st.sidebar:
    st.markdown('<div class="eyebrow">Mission control · 01</div>', unsafe_allow_html=True)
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
        water_pump = st.slider("Water-loop pump", 40, 100, scenario["water"], format="%d%%")
        ammonia_pump = st.slider("Ammonia-loop pump", 40, 100, scenario["ammonia"], format="%d%%")
        radiator = st.slider("Radiator availability", 40, 100, scenario["radiator"], format="%d%%")
        bypass = st.slider("Heat-exchanger bypass", 0, 60, scenario["bypass"], format="%d%%")
        submitted = st.form_submit_button("Run thermal check", use_container_width=True)

if "best_score" not in st.session_state:
    st.session_state.best_score = 0
if "runs" not in st.session_state:
    st.session_state.runs = 0
if submitted:
    st.session_state.runs += 1

scenario = SCENARIOS[scenario_name]
result = simulate(
    scenario["load"],
    scenario["target"],
    water_pump,
    ammonia_pump,
    radiator,
    bypass,
)
st.session_state.best_score = max(st.session_state.best_score, result["score"])

if "sfee_problem_order" not in st.session_state:
    problem_order = list(range(len(SFEE_PROBLEMS)))
    random.shuffle(problem_order)
    st.session_state.sfee_problem_order = problem_order
    st.session_state.sfee_problem_position = 0
    st.session_state.sfee_feedback = None
    st.session_state.sfee_solved = 0
    st.session_state.sfee_attempts = 0
    st.session_state.sfee_streak = 0
    st.session_state.sfee_current_attempts = 0
    st.session_state.sfee_answer = 0.0

st.markdown(
    f"""
    <div class="hero">
      <div>
        <div class="eyebrow">ISS thermal systems · interactive learning lab</div>
        <div class="hero-title">THERMAL OPS<span style="color:#68e0c1"> / </span>Coolant loop manager</div>
        <div class="hero-sub">Balance the water and ammonia circuits, move heat across the heat exchanger, and keep the station's thermal margin in the green.</div>
      </div>
      <div class="live-pill">● &nbsp; SIMULATION ONLINE</div>
    </div>
    """,
    unsafe_allow_html=True,
)

status_class = "status-good" if result["margin"] >= 0 else "status-warn" if result["margin"] >= -2 else "status-bad"
status_text = (
    "TARGET ACHIEVED · The loops can reject the requested heat load with the current settings."
    if result["margin"] >= 0
    else "MARGIN LOW · Adjust one or more controls to meet the mission cooling target."
    if result["margin"] >= -2
    else "THERMAL ALERT · Heat rejection is below target. Prioritize radiator capacity and loop flow."
)

tab_ops, tab_learn, tab_sfee, tab_log = st.tabs(
    ["COMMAND DECK", "LEARN THE LOOPS", "SFEE CHALLENGE", "MISSION LOG"]
)
with tab_ops:
    st.markdown(f'<div class="status {status_class}"><span class="mono">{status_text}</span></div>', unsafe_allow_html=True)
    top = st.columns(4)
    metrics = [
        ("Heat transferred", f'{result["transfer"]:.1f} kW', f'target {scenario["target"]:.1f} kW'),
        ("Thermal margin", f'{result["margin"]:+.1f} kW', "transfer minus target"),
        ("Mission score", f'{result["score"]} / 100', f'personal best {st.session_state.best_score}'),
        ("Circulation", f'{result["water_flow"]:.2f} / {result["ammonia_flow"]:.2f}', "water / ammonia · kg/s"),
    ]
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
    st.markdown('<div class="small-copy">At a high level, the internal water-based IATCS collects heat and the external ammonia-based EATCS rejects it through radiator panels. They exchange heat across a heat exchanger without mixing fluids. The real system has multiple branches and redundant loops; this game simplifies it to one water path and one ammonia path.</div>', unsafe_allow_html=True)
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
    st.markdown("The water-to-ammonia heat exchanger is the coupling between the two loops—not an evaporator or condenser. Heat moves through its walls; the water and ammonia stay in separate circuits.")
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
    st.markdown(
        """
        **NASA background:** [IATCS description and its water/ammonia heat-exchanger interface](https://ntrs.nasa.gov/citations/20110010958) ·
        [EATCS Port/Starboard ammonia loops described as single-phase and mechanically pumped](https://ntrs.nasa.gov/citations/20220003097)
        """
    )
    st.info("This is a conceptual classroom model, not a validated thermodynamic solver or ISS diagram. Real systems require property tables, phase/state constraints, component maps, and mission-specific limits.")

with tab_sfee:
    position = st.session_state.sfee_problem_position
    problem = SFEE_PROBLEMS[st.session_state.sfee_problem_order[position]]
    expected, worked_steps, enthalpies = solve_sfee_problem(problem)
    table = PROPERTY_TABLES[problem["fluid"]]

    st.markdown("### Steady-flow problem set")
    st.markdown(
        "Each round gives you a control-volume problem and one unknown to calculate. Interpolate the fluid enthalpy from the reference table, apply the steady-flow energy equation, then enter the value you would set."
    )
    st.markdown(
        "For a real fluid, **h = u + Pv** is obtained from its state—pressure, temperature, and phase—using property data or an equation of state. These exercises hold pressure and phase fixed, so the included table reduces that lookup to h(T); the rounded values are for practice, not certified ISS data."
    )
    score_cols = st.columns(3)
    score_cols[0].metric("Problems solved", st.session_state.sfee_solved)
    score_cols[1].metric("Current streak", st.session_state.sfee_streak)
    score_cols[2].metric("Attempts", st.session_state.sfee_attempts)

    st.progress((position + 1) / len(SFEE_PROBLEMS), text=f"Problem {position + 1} of {len(SFEE_PROBLEMS)} in this shuffled set")
    st.markdown(
        f"""
        <div class="panel">
          <div class="eyebrow">CASE {position + 1:02d} · {problem["fluid"].upper()} LOOP</div>
          <h3>{problem["title"]}</h3>
          <p class="small-copy">{problem["story"]}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("#### Given")
    given = st.columns(4)
    given[0].metric("Fluid", problem["fluid"])
    given[1].metric("Reference pressure", f'{table["pressure_kpa"]} kPa')
    given[2].metric("Inlet temperature", f'{problem["inlet_c"]:.1f} °C')
    if "mass_flow" in problem:
        given[3].metric("Mass flow", f'{problem["mass_flow"]:.3f} kg/s')
    else:
        given[3].metric("Outlet temperature", f'{problem["outlet_c"]:.1f} °C')

    if "outlet_c" in problem:
        st.caption(f'Additional given: outlet temperature = {problem["outlet_c"]:.1f} °C.')
    if "heat_into_kw" in problem:
        heat_word = "heat removed from the stream" if problem["heat_into_kw"] < 0 else "heat added to the stream"
        st.caption(f'{heat_word.capitalize()} = {abs(problem["heat_into_kw"]):.1f} kW.')
    st.markdown(f'**Find:** {problem["unknown_label"]} in **{problem["unit"]}**.')

    with st.expander(f'Open {problem["fluid"].lower()} enthalpy lookup table'):
        st.caption(
            f'{table["phase"].capitalize()} at the fixed reference pressure of '
            f'{table["pressure_kpa"]} kPa. {table["reference_note"]} '
            "Values are rounded instructional data; interpolate linearly between adjacent temperatures."
        )
        st.dataframe(
            [
                {"Temperature (°C)": temperature, "h relative (kJ/kg)": enthalpy}
                for temperature, enthalpy in table["rows"]
            ],
            width="stretch",
            hide_index=True,
        )
        st.caption("Enthalpy's zero is a reference choice; the steady-flow equation uses enthalpy differences.")

    st.markdown("#### Energy balance")
    st.latex(
        r"\dot Q-\dot W_s=\dot m\left[(h_2-h_1)+\frac{V_2^2-V_1^2}{2}+g(z_2-z_1)\right]"
    )
    st.caption(
        "Sign convention: heat into the fluid and shaft work out of the control volume are positive. "
        "For these exchanger/radiator cases, shaft work and changes in kinetic and potential energy are negligible, "
        "so Q̇ = ṁ(h₂ − h₁)."
    )

    if st.session_state.sfee_feedback != "correct":
        with st.form("sfee_answer_form"):
            st.number_input(
                f"Your calculated {problem['unknown_label']} ({problem['unit']})",
                step=problem["step"],
                format=problem["format"],
                key="sfee_answer",
            )
            checked = st.form_submit_button("Check calculation", use_container_width=True)
        if checked:
            guess = st.session_state.sfee_answer
            st.session_state.sfee_attempts += 1
            st.session_state.sfee_current_attempts += 1
            if abs(guess - expected) <= problem["tolerance"]:
                st.session_state.sfee_feedback = "correct"
                st.session_state.sfee_solved += 1
                st.session_state.sfee_streak += 1
            else:
                st.session_state.sfee_feedback = "incorrect"
                st.session_state.sfee_streak = 0

    if st.session_state.sfee_feedback == "correct":
        st.success(
            f"Correct — {expected:.3f} {problem['unit']}. "
            f"Solved in {st.session_state.sfee_current_attempts} attempt(s)."
        )
        st.markdown("**Worked solution**")
        for step in worked_steps:
            st.markdown(f"- {step}")
        st.button("Next problem", on_click=advance_sfee_challenge, type="primary")
    elif st.session_state.sfee_feedback == "incorrect":
        st.warning("Not quite. Check your interpolation bracket and the sign of heat transfer, then try again.")

    with st.expander("How to interpolate one table entry"):
        st.markdown(
            r"If the wanted temperature lies between table rows \((T_a,h_a)\) and \((T_b,h_b)\), use "
            r"\(h=h_a+\frac{T-T_a}{T_b-T_a}(h_b-h_a)\). For an outlet-temperature unknown, first use the energy balance to find \(h_2\), then interpolate in reverse to get \(T_2\)."
        )
        st.caption(
            f"For this case, inlet interpolation gives h₁ = {enthalpies[0]:.2f} kJ/kg. "
            "The complete worked calculation appears after a correct answer."
        )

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
