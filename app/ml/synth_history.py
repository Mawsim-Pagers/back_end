"""Synthetic supplier-season history, calibrated to harvestflow-research/sim_parameters.json.

Real figures it reproduces (sources in HarvestFlow_Real_Data_Report.md):
- declared yields 60-100 t/ha vs ~40 t/ha really achieved (RVO citing Benmehaia 2018)
- 53% average contract default (NEWMEDIT-2018), 18% near-total defaulters (FOODS-2024)
- 63% of farms under 5 ha, typical 5-10 ha, large 50-200 ha (RVO)
This is SYNTHETIC data: it gives the model a realistic shape, not real accuracy.
"""
import numpy as np
import pandas as pd

FEATURES = [
    "declared_t_per_ha",
    "land_size_ha",
    "contract_signed",
    "drive_min",
    "history_ratio",
    "lead_days",
    "holiday_window",
]


def farm_size(rng: np.random.Generator) -> float:
    u = rng.random()
    if u < 0.55:
        return round(float(rng.uniform(2, 5)), 1)
    if u < 0.90:
        return round(float(rng.uniform(5, 25)), 1)
    return round(float(rng.uniform(40, 120)), 1)


def generate(n_suppliers: int = 500, seasons: int = 3, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for s in range(n_suppliers):
        trait = rng.beta(2.2, 2.0)  # hidden reliability of the farmer
        if rng.random() < 0.18:
            trait *= 0.25  # near-total defaulters
        ha = farm_size(rng)
        contract = rng.random() < 0.35 + 0.5 * trait
        drive = float(rng.choice([9, 37, 41, 46, 51, 53, 60, 74, 480, 510]))
        ratios: list[float] = []
        for season in range(seasons):
            declared_yield = rng.uniform(60, 100)
            declared = ha * declared_yield
            real_yield = rng.normal(40, 9) * (0.85 + 0.3 * trait)
            produced = ha * max(real_yield, 8)
            # share sent to the factory instead of the fresh market (side-selling) or lost
            share = np.clip(rng.normal(0.25 + 0.95 * trait, 0.15), 0.0, 1.0)
            if contract:
                share = min(1.0, share + 0.08)
            share *= 1 - 0.0006 * max(drive - 60, 0)  # far farms deliver less
            holiday = int(rng.random() < 0.12)
            share *= 0.92 if holiday else 1.0
            lead = int(rng.integers(2, 21))
            actual = produced * share * (1 - 0.004 * lead)
            hist = float(np.mean(ratios)) if ratios else np.nan
            rows.append(
                {
                    "supplier": s,
                    "season": season,
                    "declared_t": declared,
                    "declared_t_per_ha": declared_yield,
                    "land_size_ha": ha,
                    "contract_signed": int(contract),
                    "drive_min": drive,
                    "history_ratio": hist,
                    "lead_days": lead,
                    "holiday_window": holiday,
                    "actual_t": actual,
                }
            )
            ratios.append(actual / declared)
    df = pd.DataFrame(rows)
    df["ratio"] = df["actual_t"] / df["declared_t"]
    df["reliable"] = (df["ratio"] >= 0.6).astype(int)
    return df


if __name__ == "__main__":
    d = generate()
    print(d.describe().T[["mean", "min", "max"]])
    print("default rate (1 - delivered/declared):", round(1 - d["actual_t"].sum() / d["declared_t"].sum(), 3))
    print("reliable share:", round(d["reliable"].mean(), 3))
