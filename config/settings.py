"""Central configuration for Clear Air Window.

All filesystem paths, environment variables, campus ground defaults,
and domain thresholds live here so modules stay decoupled and portable.
"""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

# Resolve project root directory regardless of where scripts are launched from.
BASE_DIR: Path = Path(__file__).resolve().parent.parent

# Load variables from .env if present (safe no-op if .env doesn't exist yet).
load_dotenv(BASE_DIR / ".env")

# Directory paths
DATA_DIR: Path = BASE_DIR / "data"
RAW_DATA_DIR: Path = DATA_DIR / "raw"
PROCESSED_DATA_DIR: Path = DATA_DIR / "processed"
ARTIFACTS_DIR: Path = BASE_DIR / "artifacts"
MODELS_DIR: Path = ARTIFACTS_DIR / "models"
PLOTS_DIR: Path = ARTIFACTS_DIR / "plots"

# Database configuration
_raw_db_path = os.getenv("DB_PATH", "data/clear_air.db")
DB_PATH: Path = (
    Path(_raw_db_path)
    if Path(_raw_db_path).is_absolute()
    else BASE_DIR / _raw_db_path
)

# External API configuration
OPENAQ_API_KEY: str = os.getenv("OPENAQ_API_KEY", "").strip()
OPENAQ_BASE_URL: str = "https://api.openaq.org/v3"
DATA_GOV_IN_API_KEY: str = os.getenv("DATA_GOV_IN_API_KEY", "").strip()

# Backend API configuration
API_HOST: str = os.getenv("API_HOST", "127.0.0.1")
API_PORT: int = int(os.getenv("API_PORT", "8000"))

# Domain & Geospatial configuration
LOCAL_TIMEZONE: str = "Asia/Kolkata"
DEFAULT_CITY: str = "Varanasi"
DEFAULT_SEARCH_RADIUS_KM: float = 25.0

# Freshness thresholds (age of observation in minutes)
FRESH_MAX_MINUTES: int = 60        # <= 1 hour: Fresh
MODERATE_MAX_MINUTES: int = 180    # 1 - 3 hours: Aging
STALE_MAX_MINUTES: int = 360       # 3 - 6 hours: Stale (> 6 hours: Outdated)

# Initial campus test grounds: IIT (BHU), Varanasi, Uttar Pradesh
# Coordinates are campus reference points and can be updated anytime in DB/config.
DEFAULT_GROUNDS: list[dict[str, object]] = [
    {
        "ground_code": "iit-bhu-cricket",
        "name": "IIT BHU Cricket Ground",
        "campus": "IIT (BHU) Varanasi",
        "city": "Varanasi",
        "latitude": 25.2638,
        "longitude": 82.9913,
        "notes": "Main institute cricket/gymkhana ground area.",
    },
    {
        "ground_code": "bhu-sport-ground",
        "name": "BHU Sport Ground",
        "campus": "Banaras Hindu University",
        "city": "Varanasi",
        "latitude": 25.2676,
        "longitude": 82.9959,
        "notes": "BHU Amphitheatre / main university sports ground complex.",
    },
    {
        "ground_code": "agricultural-sports-ground",
        "name": "Agricultural Sports Ground",
        "campus": "Institute of Agricultural Sciences, BHU",
        "city": "Varanasi",
        "latitude": 25.2668,
        "longitude": 82.9947,
        "notes": "Sports ground near the Institute of Agricultural Sciences.",
    },
]
