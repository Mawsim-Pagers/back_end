import numpy as np
import pandas as pd

FEATURES = [
    "declared_t",
    "land_size_ha",
    "declared_yield_ha",
    "past_ratio",
    "days_ahead",
    "contract_signed",
    "drive_min",
    "holiday_window",
]
TARGET = "delivered_ratio"
TARGET_DELAY = "delay_days"

QUEUE_FEATURES = [
    "scheduled_tonnes",
    "carryover_tonnes",
    "reception_capacity_t",
    "processing_capacity_t",
    "truck_count",
    "peak_hour_share",
    "unscheduled_trucks",
]
TARGET_WAIT = "wait_hours"


def generate(n: int = 2000, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)

    n_suppliers = 50
    supplier_reliability = rng.uniform(0.55, 1.02, size=n_suppliers)
    supplier_land_ha = rng.uniform(1.5, 25.0, size=n_suppliers)
    supplier_contract = (rng.random(size=n_suppliers) < 0.47).astype(int)
    supplier_drive_min = rng.uniform(15, 180, size=n_suppliers)

    supplier = rng.integers(0, n_suppliers, size=n)

    land_size_ha = supplier_land_ha[supplier]
    contract_signed = supplier_contract[supplier]
    drive_min = supplier_drive_min[supplier]

    declared_yield_ha = rng.uniform(35.0, 100.0, size=n)
    declared_t = land_size_ha * declared_yield_ha
    days_ahead = rng.integers(1, 15, size=n)
    holiday_window = (rng.random(size=n) < 0.12).astype(int)

    past_ratio = np.clip(
        supplier_reliability[supplier] + rng.normal(0, 0.03, size=n), 0.3, 1.05
    )

    yield_cap_factor = np.minimum(1.0, 44.0 / declared_yield_ha)
    delivered_ratio = (
        supplier_reliability[supplier] * (0.45 + 0.55 * yield_cap_factor)
        - 0.12 * (1 - contract_signed)
        - 0.005 * days_ahead
        - 0.08 * holiday_window
        + rng.normal(0, 0.045, size=n)
    )
    delivered_ratio = np.clip(delivered_ratio, 0.0, 1.05)

    delay_days = (
        0.2
        + 1.15 * (1 - contract_signed)
        + 1.35 * holiday_window
        + (drive_min / 120.0)
        + 1.8 * (1.0 - supplier_reliability[supplier])
        + rng.normal(0, 0.55, size=n)
    )
    delay_days = np.round(np.clip(delay_days, -1.0, 5.0), 1)

    return pd.DataFrame({
        "declared_t": declared_t,
        "land_size_ha": land_size_ha,
        "declared_yield_ha": declared_yield_ha,
        "past_ratio": past_ratio,
        "days_ahead": days_ahead,
        "contract_signed": contract_signed,
        "drive_min": drive_min,
        "holiday_window": holiday_window,
        "delivered_ratio": delivered_ratio,
        "delay_days": delay_days,
    })


def generate_gate_history(n: int = 2000, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed + 100)

    reception_capacity_t = rng.uniform(550.0, 1100.0, size=n)
    # Processing capacity is sometimes lower during line maintenance
    processing_capacity_t = reception_capacity_t * rng.uniform(0.65, 1.05, size=n)

    scheduled_tonnes = rng.uniform(250.0, 1550.0, size=n)
    carryover_tonnes = rng.exponential(scale=120.0, size=n)
    carryover_tonnes = np.clip(carryover_tonnes, 0.0, 650.0)

    # Average ~25-30 tonnes per industrial tomato truck
    truck_count = np.maximum(5, np.round(scheduled_tonnes / rng.uniform(24.0, 32.0, size=n))).astype(int)
    peak_hour_share = rng.uniform(0.30, 0.85, size=n)
    unscheduled_trucks = rng.poisson(lam=2.5, size=n)

    effective_load = scheduled_tonnes + carryover_tonnes + (unscheduled_trucks * 26.0)
    reception_util = effective_load / reception_capacity_t
    processing_util = effective_load / processing_capacity_t

    # Non-linear queueing: low wait under 85% load, sharp spike when overloaded
    overload = np.maximum(0.0, reception_util - 0.85)
    proc_bottleneck = np.maximum(0.0, processing_util - 0.95)

    wait_hours = (
        0.45
        + 1.6 * peak_hour_share
        + 0.18 * unscheduled_trucks
        + 21.0 * (overload ** 1.35)
        + 9.5 * (proc_bottleneck ** 1.2)
        + rng.normal(0, 0.45, size=n)
    )
    wait_hours = np.round(np.clip(wait_hours, 0.25, 48.0), 2)

    return pd.DataFrame({
        "scheduled_tonnes": scheduled_tonnes,
        "carryover_tonnes": carryover_tonnes,
        "reception_capacity_t": reception_capacity_t,
        "processing_capacity_t": processing_capacity_t,
        "truck_count": truck_count,
        "peak_hour_share": peak_hour_share,
        "unscheduled_trucks": unscheduled_trucks,
        "wait_hours": wait_hours,
    })


if __name__ == "__main__":
    print(generate_gate_history().head(10))