from pathlib import Path

import joblib
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import train_test_split

from app.ml.synth_history import (
    FEATURES,
    QUEUE_FEATURES,
    TARGET,
    TARGET_DELAY,
    TARGET_WAIT,
    generate,
    generate_gate_history,
)

MODEL_PATH = Path(__file__).parent / "artifacts" / "supply_model.joblib"


def train() -> dict:
    df = generate()
    train_df, test_df = train_test_split(df, test_size=0.2, random_state=42)

    # 1. Quantity fulfillment model
    ratio_model = RandomForestRegressor(
        n_estimators=120, max_depth=8, min_samples_leaf=5, random_state=42
    )
    ratio_model.fit(train_df[FEATURES], train_df[TARGET])
    ratio_preds = ratio_model.predict(test_df[FEATURES])
    ratio_errors = test_df[TARGET] - ratio_preds
    ratio_mae = float(mean_absolute_error(test_df[TARGET], ratio_preds))

    # 2. Readiness / delivery date deviation model (in days)
    delay_model = RandomForestRegressor(
        n_estimators=120, max_depth=8, min_samples_leaf=5, random_state=42
    )
    delay_model.fit(train_df[FEATURES], train_df[TARGET_DELAY])
    delay_preds = delay_model.predict(test_df[FEATURES])
    delay_mae = float(mean_absolute_error(test_df[TARGET_DELAY], delay_preds))

    # 3. Factory gate queue & waiting-time model (in hours)
    gate_df = generate_gate_history()
    g_train, g_test = train_test_split(gate_df, test_size=0.2, random_state=42)

    wait_model = RandomForestRegressor(
        n_estimators=120, max_depth=9, min_samples_leaf=4, random_state=42
    )
    wait_model.fit(g_train[QUEUE_FEATURES], g_train[TARGET_WAIT])
    wait_preds = wait_model.predict(g_test[QUEUE_FEATURES])
    wait_mae = float(mean_absolute_error(g_test[TARGET_WAIT], wait_preds))

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    artifact = {
        "model": ratio_model,
        "delay_model": delay_model,
        "wait_model": wait_model,
        "low": float(ratio_errors.quantile(0.1)),
        "high": float(ratio_errors.quantile(0.9)),
        "ratio_mae": round(ratio_mae, 4),
        "delay_mae": round(delay_mae, 4),
        "wait_mae": round(wait_mae, 4),
        "features": FEATURES,
        "queue_features": QUEUE_FEATURES,
    }
    joblib.dump(artifact, MODEL_PATH)

    baseline_mae = mean_absolute_error(test_df[TARGET], test_df["past_ratio"])
    print(f"1. Quantity Ratio -> Baseline MAE: {baseline_mae:.3f} | RF Model MAE: {ratio_mae:.3f}")
    print(f"2. Delivery Delay -> RF Model MAE: {delay_mae:.3f} days")
    print(f"3. Gate Wait Time -> RF Model MAE: {wait_mae:.3f} hours")
    return artifact


if __name__ == "__main__":
    train()