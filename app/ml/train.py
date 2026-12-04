"""Train the supply models on synthetic history and save them to app/ml/artifacts/.

Run: uv run python -m app.ml.train
The model predicts the delivered/declared RATIO (scale-free), then multiplies by the declaration.
Validation holds out whole suppliers and compares against "trust the declaration".
"""
import json

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.metrics import brier_score_loss, mean_absolute_error, roc_auc_score

from app.config import ARTIFACT_DIR, MODEL_VERSION
from app.ml.synth_history import FEATURES, generate


def train(seed: int = 7) -> dict:
    df = generate(seed=seed)
    test_sup = set(np.random.default_rng(seed).choice(df["supplier"].unique(), size=100, replace=False))
    test = df["supplier"].isin(test_sup)
    X, y_ratio, y_rel = df[FEATURES], df["ratio"], df["reliable"]

    common = dict(max_iter=250, learning_rate=0.06, random_state=seed)
    median = HistGradientBoostingRegressor(**common).fit(X[~test], y_ratio[~test])
    p10 = HistGradientBoostingRegressor(loss="quantile", quantile=0.1, **common).fit(X[~test], y_ratio[~test])
    p90 = HistGradientBoostingRegressor(loss="quantile", quantile=0.9, **common).fit(X[~test], y_ratio[~test])
    clf = HistGradientBoostingClassifier(**common).fit(X[~test], y_rel[~test])

    pred_t = median.predict(X[test]) * df.loc[test, "declared_t"]
    prob = clf.predict_proba(X[test])[:, 1]
    metrics = {
        "model_version": MODEL_VERSION,
        "data": "synthetic, calibrated to published Algerian figures; not real-world accuracy",
        "rows_train": int((~test).sum()),
        "rows_test": int(test.sum()),
        "mae_t_model": round(float(mean_absolute_error(df.loc[test, "actual_t"], pred_t)), 1),
        "mae_t_trust_declaration": round(float(mean_absolute_error(df.loc[test, "actual_t"], df.loc[test, "declared_t"])), 1),
        "reliability_auc": round(float(roc_auc_score(y_rel[test], prob)), 3),
        "reliability_brier": round(float(brier_score_loss(y_rel[test], prob)), 3),
    }
    metrics["mae_reduction_pct"] = round(100 * (1 - metrics["mae_t_model"] / metrics["mae_t_trust_declaration"]), 1)

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump({"median": median, "p10": p10, "p90": p90, "clf": clf, "features": FEATURES}, ARTIFACT_DIR / "supply_models.joblib")
    (ARTIFACT_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2))
    return metrics


if __name__ == "__main__":
    print(json.dumps(train(), indent=2))
