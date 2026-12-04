from pathlib import Path

import joblib
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import train_test_split

from app.ml.synth_history import FEATURES, TARGET, generate

MODEL_PATH = Path(__file__).parent / "artifacts" / "supply_model.joblib"


def train():
    df = generate()
    train_df, test_df = train_test_split(df, test_size=0.2, random_state=42)

    model = LinearRegression()
    model.fit(train_df[FEATURES], train_df[TARGET])
    predictions = model.predict(test_df[FEATURES])

    # How far reality usually falls below or above the prediction
    errors = test_df[TARGET] - predictions

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {"model": model, "low": errors.quantile(0.1), "high": errors.quantile(0.9)},
        MODEL_PATH,
    )

    print(f"Baseline error: {mean_absolute_error(test_df[TARGET], test_df['past_ratio']):.3f}")
    print(f"Model error:    {mean_absolute_error(test_df[TARGET], predictions):.3f}")


if __name__ == "__main__":
    train()