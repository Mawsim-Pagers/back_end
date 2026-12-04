"""Central settings. Every value can be overridden with an HF_* environment variable."""
import os
from datetime import date, datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
ARTIFACT_DIR = BASE_DIR / "app" / "ml" / "artifacts"

DB_URL = os.getenv("HF_DB_URL", f"sqlite:///{(BASE_DIR / 'harvestflow.db').as_posix()}")
JWT_SECRET = os.getenv("HF_JWT_SECRET", "dev-secret-change-me-before-any-real-use")
JWT_EXPIRE_MIN = int(os.getenv("HF_JWT_EXPIRE_MIN", "720"))

# Demo clock: the Figma mockups show "Thu, 03 Dec 2026 · 09:42".
DEMO_NOW = datetime.fromisoformat(os.getenv("HF_DEMO_NOW", "2026-12-03T09:42:00"))
DEMO_TODAY: date = DEMO_NOW.date()
PLAN_START = date.fromisoformat(os.getenv("HF_PLAN_START", "2026-12-12"))
PLAN_END = date.fromisoformat(os.getenv("HF_PLAN_END", "2026-12-19"))

# Factory defaults (sim_parameters.json: typical cannery 1,900 t/day; Figma shows 1,290 / 1,400).
DEFAULT_RECEPTION_T = int(os.getenv("HF_RECEPTION_T", "1290"))
DEFAULT_PROCESSING_T = int(os.getenv("HF_PROCESSING_T", "1400"))
YARD_BUFFER_T = int(os.getenv("HF_YARD_BUFFER_T", "300"))  # tomatoes that can wait on the yard overnight
TRUCK_T = 20
HEATWAVE_CAPACITY_FACTOR = 0.5
FACTORY_TOWN = "El Fedjoudj, Guelma"
TIMEZONE = "Africa/Algiers"

# Loss model (ANNASR-2020: ~30% of crop lost with waits above 50 h). Price: TN-2023, 12-13 DA/kg.
LOSS_AT_50H = 0.30
PRICE_DA_PER_KG = 12.5

MODEL_VERSION = "synthetic_demo_v1"
CORS_ORIGINS = os.getenv("HF_CORS_ORIGINS", "*").split(",")
