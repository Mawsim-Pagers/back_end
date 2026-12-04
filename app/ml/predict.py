"""Supply prediction used by declarations and the scheduler."""
import json
import math
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache

import joblib
import pandas as pd

from app.config import ARTIFACT_DIR, MODEL_VERSION

REGION_REAL_YIELD_T_HA = 40


@dataclass
class SupplyPrediction:
    predicted_t: float
    p10_t: float
    p90_t: float
    reliability: float
    drivers: list[str] = field(default_factory=list)
    model_version: str = MODEL_VERSION


@lru_cache(maxsize=1)
def _models():
    path = ARTIFACT_DIR / "supply_models.joblib"
    return joblib.load(path) if path.exists() else None


def reload_models() -> None:
    _models.cache_clear()


def metrics() -> dict:
    p = ARTIFACT_DIR / "metrics.json"
    return json.loads(p.read_text()) if p.exists() else {"model_version": MODEL_VERSION, "status": "not trained"}


def _drivers(declared_yield: float, contract: bool, history_ratio: float | None, drive_min: float) -> list[str]:
    out = []
    if declared_yield > 55:
        out.append(f"Declared {declared_yield:.0f} t/ha vs ~{REGION_REAL_YIELD_T_HA} t/ha typically harvested in the region")
    if not contract:
        out.append("No signed contract: higher risk of selling to the fresh market")
    if history_ratio is not None and not math.isnan(history_ratio):
        out.append(f"Delivered {history_ratio * 100:.0f}% of declarations in past seasons")
    else:
        out.append("No delivery history yet: estimate based on similar farms")
    if drive_min > 120:
        out.append(f"Long haul ({drive_min / 60:.1f} h drive) to the factory")
    return out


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
    land = max(land_size_ha, 0.1)
    declared_yield = declared_t / land
    lead = max((earliest_delivery - today).days, 0)
    hist = float("nan") if history_ratio is None else history_ratio
    drivers = _drivers(declared_yield, contract_signed, history_ratio, drive_min)
    m = _models()
    if m is None:  # rule-based fallback
        ratio = hist if not math.isnan(hist) else (0.55 if contract_signed else 0.4)
        ratio *= min(1.0, REGION_REAL_YIELD_T_HA * 1.6 / max(declared_yield, 1))
        return SupplyPrediction(
            round(declared_t * ratio, 1), round(declared_t * ratio * 0.6, 1), round(min(declared_t, declared_t * ratio * 1.4), 1),
            round(min(0.95, ratio), 2), drivers + ["Rule-based fallback (model not trained)"], "rules_v0",
        )
    X = pd.DataFrame([{
        "declared_t_per_ha": declared_yield, "land_size_ha": land, "contract_signed": int(contract_signed),
        "drive_min": drive_min, "history_ratio": hist, "lead_days": lead, "holiday_window": int(holiday_window),
    }])[m["features"]]
    r = float(m["median"].predict(X)[0])
    lo, hi = sorted((float(m["p10"].predict(X)[0]), float(m["p90"].predict(X)[0])))
    clip = lambda v: max(0.0, min(1.05, v))  # noqa: E731
    r, lo, hi = clip(r), clip(min(lo, r)), clip(max(hi, r))
    rel = float(m["clf"].predict_proba(X)[0, 1])
    return SupplyPrediction(round(declared_t * r, 1), round(declared_t * lo, 1), round(declared_t * hi, 1), round(rel, 2), drivers)
