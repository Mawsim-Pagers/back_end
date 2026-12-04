"""Basins (farm communes) and drive times to the factory, from OSRM data in data/."""
from functools import lru_cache

import pandas as pd

from app.config import DATA_DIR, FACTORY_TOWN

TRUCK_SLOWDOWN = 1.4  # OSRM gives car times; loaded trucks are slower (README: x1.3-1.5)


@lru_cache(maxsize=1)
def _drive() -> dict[str, float]:
    df = pd.read_csv(DATA_DIR / "farm_to_factory_drive_matrix.csv")
    df = df[df["factory_town"] == FACTORY_TOWN]
    return {r.farm_commune: float(r.drive_min_car) * TRUCK_SLOWDOWN for r in df.itertuples()}


def basins() -> list[dict]:
    return [{"name": k, "wilaya": k.split(", ")[-1], "truck_drive_min": round(v)} for k, v in sorted(_drive().items(), key=lambda kv: kv[1])]


def drive_min(basin: str) -> float:
    return _drive().get(basin, 60.0)


def weather_site(basin: str) -> str:
    wilaya = basin.split(", ")[-1].strip()
    return {"El Tarf": "El_Tarf", "Aïn Defla": "Ain_Defla", "Souk Ahras": "Souk_Ahras"}.get(wilaya, wilaya)
