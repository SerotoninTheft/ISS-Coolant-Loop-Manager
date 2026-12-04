"""Steady, single-phase energy and pressure balances for the classroom loops"""

import math

from CoolProp.CoolProp import PropsSI, set_reference_state


# Use the same ammonia enthalpy reference for the model and worksheet
set_reference_state("Ammonia", "ASHRAE")

# NASA ATCS Team Overview, pages 2 and 10 (temperature and Loop A operating point)
# NASA's Node 2 bypass paper reports the water pump's maximum flow capability
LB_H_TO_KG_S = 0.45359237 / 3600
WATER_SUPPLY_C = 17.0
AMMONIA_COLD_C = 2.8
NOMINAL_LOAD_KW = 14.0

# Water suction pressure uses the published Columbus accumulator pressure
# as a representative datum
# The nominal heads and equal loss split are classroom assumptions
PUMP_CURVES = {
    "water": {
        "fluid": "Water", "label": "Water-loop pump", "flow": 3000 * LB_H_TO_KG_S,
        "suction_kpa": 180.0, "head_kpa": 100.0, "reference_c": WATER_SUPPLY_C,
    },
    "ammonia": {
        "fluid": "Ammonia", "label": "Ammonia-loop pump", "flow": 8200 * LB_H_TO_KG_S,
        "suction_kpa": 300 * 6.894757293, "head_kpa": 150.0, "reference_c": AMMONIA_COLD_C,
    },
}
# Effective radiative environment for the classroom radiator
EFFECTIVE_SINK_K = 260.0


def prop(output, key, value, pressure_kpa, fluid):
    """Evaluate a CoolProp property using an absolute pressure supplied in kPa"""
    return PropsSI(output, key, value, "P", pressure_kpa * 1000, f"HEOS::{fluid}")


def enthalpy_at_state(fluid, temperature_c, pressure_kpa):
    """Return specific enthalpy in kJ/kg from temperature and pressure"""
    return prop("H", "T", temperature_c + 273.15, pressure_kpa, fluid) / 1000


def temperature_at_state(fluid, enthalpy, pressure_kpa):
    """Recover temperature in degrees Celsius from enthalpy and pressure"""
    return prop("T", "H", enthalpy * 1000, pressure_kpa, fluid) - 273.15


def hydraulics(loop, command):
    """Return mass flow, connection pressures, and specific pump work"""
    curve = PUMP_CURVES[loop]
    fraction = command / 100
    flow = curve["flow"] * fraction
    suction = curve["suction_kpa"]
    # A fixed-resistance loop has a pressure loss proportional to flow squared
    head = curve["head_kpa"] * fraction**2
    density = prop("D", "T", curve["reference_c"] + 273.15, suction, curve["fluid"])
    # Ideal, adiabatic, nearly incompressible pump with work in kJ/kg from kPa / (kg/m³)
    return flow, (suction, suction + head, suction + head / 2), head / density


def bisect(lower, upper, residual):
    """Solve a monotone increasing residual for an equilibrium"""
    if lower >= upper or residual(lower) > 0 or residual(upper) < 0:
        raise ValueError("No liquid equilibrium in the model's operating range.")
    for _ in range(30):
        midpoint = (lower + upper) / 2
        if residual(midpoint) < 0:
            lower = midpoint
        else:
            upper = midpoint
    return (lower + upper) / 2


def log_mean(first, second):
    """Compute the counterflow exchanger’s log-mean temperature difference"""
    if min(first, second) <= 0:
        return 0.0
    if math.isclose(first, second):
        return (first + second) / 2
    return (first - second) / math.log(first / second)


def liquid_upper_bound(fluid, cold_pressure, pressures, enthalpy_rises):
    """Limit the cold-state temperature so every connection stays subcooled"""
    cold_enthalpy_limit = min(
        prop("H", "Q", 0, pressure, fluid) / 1000 - rise
        for pressure, rise in zip(pressures, enthalpy_rises)
    )
    return temperature_at_state(fluid, cold_enthalpy_limit - 0.01, cold_pressure)


def calibrate_conductances():
    """Fit the two unknown thermal conductances at one nominal point"""
    water_flow, (_, water_hot_p, water_cold_p), water_work = hydraulics("water", 100)
    ammonia_flow, (_, ammonia_hot_p, ammonia_cold_p), ammonia_work = hydraulics("ammonia", 100)
    exchanger_duty = NOMINAL_LOAD_KW + water_flow * water_work
    radiator_duty = exchanger_duty + ammonia_flow * ammonia_work

    ammonia_cold_h = enthalpy_at_state("Ammonia", AMMONIA_COLD_C, ammonia_cold_p)
    ammonia_hot_c = temperature_at_state(
        "Ammonia", ammonia_cold_h + radiator_duty / ammonia_flow, ammonia_hot_p,
    )
    ammonia_exchanger_out_c = temperature_at_state(
        "Ammonia", ammonia_cold_h + exchanger_duty / ammonia_flow,
        PUMP_CURVES["ammonia"]["suction_kpa"],
    )
    water_cold_h = enthalpy_at_state("Water", WATER_SUPPLY_C, water_cold_p)
    water_hot_c = temperature_at_state(
        "Water", water_cold_h + exchanger_duty / water_flow, water_hot_p,
    )
    mean_radiator_k = (AMMONIA_COLD_C + ammonia_hot_c) / 2 + 273.15
    radiator_factor = radiator_duty / (mean_radiator_k**4 - EFFECTIVE_SINK_K**4)
    exchanger_ua = exchanger_duty / log_mean(
        water_hot_c - ammonia_exchanger_out_c, WATER_SUPPLY_C - AMMONIA_COLD_C,
    )
    return radiator_factor, exchanger_ua


# Fit the thermal coefficients once at module import
RADIATOR_FACTOR, EXCHANGER_UA = calibrate_conductances()

# Connection names in the same order as the solved loop states
CONNECTIONS = {
    "water": (
        "IATCS load → Water pump (load return)",
        "Water pump → Heat exchanger (pump discharge)",
        "Heat exchanger → IATCS load (load supply)",
    ),
    "ammonia": (
        "Heat exchanger → Ammonia pump",
        "Ammonia pump → Radiator (radiator inlet)",
        "Radiator → Heat exchanger (radiator outlet)",
    ),
}

# Inlet and outlet connections for the interloop exchanger, in flow order
EXCHANGER_CONNECTIONS = {"water": (1, 2), "ammonia": (2, 0)}


def simulate(load, water_pump, ammonia_pump, radiator, bypass):
    """Solve the coupled steady-state loops for the selected load and controls"""
    water_flow, water_pressures, water_work = hydraulics("water", water_pump)
    ammonia_flow, ammonia_pressures, ammonia_work = hydraulics("ammonia", ammonia_pump)
    ammonia_suction_p, ammonia_hot_p, ammonia_cold_p = ammonia_pressures
    _, water_hot_p, water_cold_p = water_pressures
    # Close the loop energy balances before solving the temperatures
    exchanger_duty = load + water_flow * water_work
    radiator_duty = exchanger_duty + ammonia_flow * ammonia_work

    # The gray radiator's effective surface temperature is the mean coolant
    # temperature
    # The sink represents the external radiative environment
    mean_radiator_c = (
        EFFECTIVE_SINK_K**4 + radiator_duty / (RADIATOR_FACTOR * radiator / 100)
    )**0.25 - 273.15
    radiator_delta_h = radiator_duty / ammonia_flow

    def radiator_residual(cold_c):
        """Compare the trial mean ammonia temperature with the radiation balance"""
        cold_h = enthalpy_at_state("Ammonia", cold_c, ammonia_cold_p)
        hot_c = temperature_at_state("Ammonia", cold_h + radiator_delta_h, ammonia_hot_p)
        return (cold_c + hot_c) / 2 - mean_radiator_c

    ammonia_upper = liquid_upper_bound(
        "Ammonia", ammonia_cold_p, ammonia_pressures,
        (exchanger_duty / ammonia_flow, radiator_delta_h, 0),
    )
    ammonia_cold_c = bisect(-70, ammonia_upper, radiator_residual)
    ammonia_cold_h = enthalpy_at_state("Ammonia", ammonia_cold_c, ammonia_cold_p)
    ammonia_suction_h = ammonia_cold_h + exchanger_duty / ammonia_flow
    ammonia_hot_h = ammonia_suction_h + ammonia_work
    ammonia_suction_c = temperature_at_state("Ammonia", ammonia_suction_h, ammonia_suction_p)

    # An effective-UA bypass represents reduced heat-exchanger participation
    # Solve the counterflow LMTD equation for water supply temperature
    effective_ua = EXCHANGER_UA * (1 - bypass / 100)
    water_delta_h = exchanger_duty / water_flow

    def exchanger_residual(cold_c):
        """Compare the trial exchanger duty with the required heat transfer"""
        cold_h = enthalpy_at_state("Water", cold_c, water_cold_p)
        hot_c = temperature_at_state("Water", cold_h + water_delta_h, water_hot_p)
        return effective_ua * log_mean(
            hot_c - ammonia_suction_c, cold_c - ammonia_cold_c,
        ) - exchanger_duty

    water_upper = liquid_upper_bound(
        "Water", water_cold_p, water_pressures,
        (load / water_flow, water_delta_h, 0),
    )
    water_cold_c = bisect(max(0.1, ammonia_cold_c), water_upper, exchanger_residual)
    water_cold_h = enthalpy_at_state("Water", water_cold_c, water_cold_p)
    water_return_h = water_cold_h + load / water_flow
    water_hot_h = water_return_h + water_work

    def connection_states(loop, pressures, enthalpies):
        """Convert each pressure and enthalpy pair to temperature and pressure"""
        fluid = PUMP_CURVES[loop]["fluid"]
        return [
            (temperature_at_state(fluid, enthalpy, pressure), pressure)
            for pressure, enthalpy in zip(pressures, enthalpies)
        ]

    # Assemble the connection states for the map, telemetry, and SFEE checks
    water_states = connection_states(
        "water", water_pressures, (water_return_h, water_hot_h, water_cold_h),
    )
    ammonia_states = connection_states(
        "ammonia", ammonia_pressures, (ammonia_suction_h, ammonia_hot_h, ammonia_cold_h),
    )
    return {
        "transfer": exchanger_duty,
        "radiator_duty": radiator_duty,
        "water_flow": water_flow,
        "ammonia_flow": ammonia_flow,
        "water_states": water_states,
        "ammonia_states": ammonia_states,
        "water_stations": telemetry_rows("water", water_states),
        "ammonia_stations": telemetry_rows("ammonia", ammonia_states),
    }


def telemetry_rows(loop, states):
    """Format solved connection states and compute density for display"""
    fluid = PUMP_CURVES[loop]["fluid"]
    return [
        {
            "Connection": name,
            "Pressure (kPa)": round(pressure),
            "Temperature (°C)": round(temperature, 1),
            "Density (kg/m³)": round(prop("D", "T", temperature + 273.15, pressure, fluid), 1),
        }
        for name, (temperature, pressure) in zip(CONNECTIONS[loop], states)
    ]
