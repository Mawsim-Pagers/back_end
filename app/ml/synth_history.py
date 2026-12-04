import numpy as np
import pandas as pd

FEATURES = ["declared_t", "past_ratio", "days_ahead"]
TARGET = "delivered_ratio"


def generate(n=2000, seed=42):
    rng = np.random.default_rng(seed)

    # 50 fake suppliers, each with their own usual reliability
    reliability = rng.uniform(0.65, 1.05, size=50)
    supplier = rng.integers(0, 50, size=n)

    declared_t = rng.uniform(5, 120, size=n)
    days_ahead = rng.integers(1, 15, size=n)
    past_ratio = reliability[supplier] + rng.normal(0, 0.03, size=n)

    # Invented rule: early declarations are less accurate
    delivered_ratio = (
        reliability[supplier]
        - 0.006 * days_ahead
        + rng.normal(0, 0.05, size=n)
    )

    return pd.DataFrame({
        "declared_t": declared_t,
        "past_ratio": past_ratio,
        "days_ahead": days_ahead,
        "delivered_ratio": delivered_ratio,
    })


if __name__ == "__main__":
    print(generate().head(10))