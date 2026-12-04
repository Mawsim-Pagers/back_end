from dataclasses import dataclass, field
from datetime import date

import joblib
import pandas as pd

from app.config import MODEL_VERSION
from app.ml.train import MODEL_PATH


@dataclass
class SupplyPrediction:
    predicted_t: float
    p10_t: float
    p90_t: float
    reliability: float
    drivers: list[str] = field(default_factory=list)
    model_version: str = MODEL_VERSION


def reload_models() -> None:
    pass  # we load the file on every call, so nothing to clear


def metrics() -> dict:
    status = "trained" if MODEL_PATH.exists() else "not trained"
    return {"model_version": MODEL_VERSION, "status": status}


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
    saved = joblib.load(MODEL_PATH)

    past_ratio = 0.8 if history_ratio is None else history_ratio  # 0.8 is our assumption
    days_ahead = min(max((earliest_delivery - today).days, 1), 14)

    X = pd.DataFrame([{"declared_t": declared_t, "past_ratio": past_ratio, "days_ahead": days_ahead}])
    ratio = float(saved["model"].predict(X)[0])

    def tonnes(r):
        return round(float(declared_t * max(0.0, min(r, 1.05))), 1)

    drivers = [f"Declared {days_ahead} day(s) ahead"]
    if history_ratio is None:
        drivers.append("No delivery history: assumed 80%")
    else:
        drivers.append(f"Delivered {history_ratio:.0%} of past declarations")

    return SupplyPrediction(
        predicted_t=tonnes(ratio),
        p10_t=tonnes(ratio + saved["low"]),
        p90_t=tonnes(ratio + saved["high"]),
        reliability=round(max(0.0, min(ratio, 0.95)), 2),  # temporary stand-in
        drivers=drivers,
    )