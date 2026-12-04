from dataclasses import dataclass, field
from datetime import date, timedelta

import joblib
import pandas as pd

from app.config import MODEL_VERSION
from app.ml.train import MODEL_PATH, train

_CACHED_ARTIFACT: dict | None = None


def _get_artifact() -> dict:
    global _CACHED_ARTIFACT
    if _CACHED_ARTIFACT is None:
        if not MODEL_PATH.exists():
            _CACHED_ARTIFACT = train()
        else:
            _CACHED_ARTIFACT = joblib.load(MODEL_PATH)
    return _CACHED_ARTIFACT


def reload_models() -> None:
    global _CACHED_ARTIFACT
    _CACHED_ARTIFACT = None


def metrics() -> dict:
    if not MODEL_PATH.exists():
        return {"model_version": MODEL_VERSION, "status": "not trained"}
    saved = _get_artifact()
    return {
        "model_version": MODEL_VERSION,
        "status": "trained",
        "models": [
            "Supplier Quantity & Reliability RF",
            "Delivery Readiness Deviation RF",
            "Gate Queue & Wait-Time RF",
        ],
        "quantity_ratio_mae": saved.get("ratio_mae"),
        "delivery_delay_mae_days": saved.get("delay_mae"),
        "wait_time_mae_hours": saved.get("wait_mae"),
        "features": saved.get("features", []),
        "queue_features": saved.get("queue_features", []),
    }


@dataclass
class SupplyPrediction:
    predicted_t: float
    p10_t: float
    p90_t: float
    reliability: float
    drivers: list[str] = field(default_factory=list)
    model_version: str = MODEL_VERSION
    predicted_delay_days: float = 0.0
    predicted_delivery_date: date | None = None


@dataclass
class WaitTimePrediction:
    expected_wait_hours: float
    congestion_level: str  # LOW, MODERATE, HIGH, CRITICAL
    drivers: list[str] = field(default_factory=list)
    model_version: str = MODEL_VERSION


def predict(
    declared_t: float,
    land_size_ha: float,
    contract_signed: bool,
    drive_min: float,
    history_ratio: float | None,
    earliest_delivery: date,
    today: date,
    holiday_window: bool = False,
) -> SupplyPrediction:
    saved = _get_artifact()

    safe_land_ha = max(float(land_size_ha or 1.0), 0.25)
    safe_drive_min = float(drive_min or 45.0)
    declared_yield_ha = declared_t / safe_land_ha

    default_prior = 0.82 if contract_signed else 0.68
    past_ratio = default_prior if history_ratio is None else float(history_ratio)
    days_ahead = min(max((earliest_delivery - today).days, 1), 14)

    X = pd.DataFrame([{
        "declared_t": float(declared_t),
        "land_size_ha": safe_land_ha,
        "declared_yield_ha": declared_yield_ha,
        "past_ratio": past_ratio,
        "days_ahead": days_ahead,
        "contract_signed": int(contract_signed),
        "drive_min": safe_drive_min,
        "holiday_window": int(holiday_window),
    }])

    ratio = float(saved["model"].predict(X)[0])
    delay_days = round(float(saved["delay_model"].predict(X)[0]), 1)
    adjusted_date = earliest_delivery + timedelta(days=round(delay_days))

    def tonnes(r: float) -> float:
        return round(float(declared_t * max(0.0, min(r, 1.05))), 1)

    fulfillment_component = max(0.0, min(ratio, 1.0))
    history_component = max(0.0, min(past_ratio, 1.0))
    contract_component = 1.0 if contract_signed else 0.35
    punctuality_component = max(0.0, 1.0 - (abs(delay_days) / 4.0))

    reliability = round(
        max(
            0.05,
            min(
                0.45 * fulfillment_component
                + 0.35 * history_component
                + 0.12 * contract_component
                + 0.08 * punctuality_component,
                0.99,
            ),
        ),
        2,
    )

    drivers = [f"Declared {days_ahead} day(s) ahead"]
    if declared_yield_ha > 50:
        drivers.append(f"High yield claim ({declared_yield_ha:.0f} t/ha vs ~40 t/ha avg)")
    if not contract_signed:
        drivers.append("No signed contract (higher default & delay risk)")
    if holiday_window:
        drivers.append("Holiday window (expect volume drop & +1d delay)")
    if delay_days >= 0.8:
        drivers.append(f"Expected ~{delay_days:.1f} day(s) after declared readiness")
    if history_ratio is None:
        drivers.append(f"No delivery history: assumed {default_prior:.0%} prior")
    else:
        drivers.append(f"Delivered {history_ratio:.0%} of past declarations")

    return SupplyPrediction(
        predicted_t=tonnes(ratio),
        p10_t=tonnes(ratio + saved["low"]),
        p90_t=tonnes(ratio + saved["high"]),
        reliability=reliability,
        drivers=drivers,
        predicted_delay_days=delay_days,
        predicted_delivery_date=adjusted_date,
    )


def predict_wait_time(
    scheduled_tonnes: float,
    reception_capacity_t: float,
    processing_capacity_t: float,
    truck_count: int,
    carryover_tonnes: float = 0.0,
    peak_hour_share: float = 0.55,
    unscheduled_trucks: int = 2,
) -> WaitTimePrediction:
    saved = _get_artifact()

    safe_rec_cap = max(float(reception_capacity_t), 1.0)
    safe_proc_cap = max(float(processing_capacity_t), 1.0)

    X = pd.DataFrame([{
        "scheduled_tonnes": float(scheduled_tonnes),
        "carryover_tonnes": float(carryover_tonnes),
        "reception_capacity_t": safe_rec_cap,
        "processing_capacity_t": safe_proc_cap,
        "truck_count": int(max(truck_count, 1)),
        "peak_hour_share": float(peak_hour_share),
        "unscheduled_trucks": int(max(unscheduled_trucks, 0)),
    }])

    wait_hours = round(float(saved["wait_model"].predict(X)[0]), 1)

    if wait_hours >= 12.0:
        level = "CRITICAL"
    elif wait_hours >= 5.0:
        level = "HIGH"
    elif wait_hours >= 2.0:
        level = "MODERATE"
    else:
        level = "LOW"

    util_pct = ((scheduled_tonnes + carryover_tonnes) / safe_rec_cap) * 100
    drivers = [f"Reception load at {util_pct:.0f}% of daily capacity"]
    if carryover_tonnes > 50:
        drivers.append(f"{carryover_tonnes:.0f} t unprocessed carryover in yard")
    if peak_hour_share >= 0.65:
        drivers.append(f"Heavy morning rush ({peak_hour_share:.0%} arriving in peak window)")
    if safe_proc_cap < scheduled_tonnes:
        drivers.append("Processing line bottleneck below incoming supply")

    return WaitTimePrediction(
        expected_wait_hours=wait_hours,
        congestion_level=level,
        drivers=drivers,
    )