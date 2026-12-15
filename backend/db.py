import os
import sqlite3
from contextlib import closing
from pathlib import Path

_DEFAULT_DB_PATH = Path(__file__).resolve().parent / "clear_air.db"
DB_PATH = Path(os.getenv("CLEAR_AIR_DB_PATH") or _DEFAULT_DB_PATH)


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Return a SQLite connection with Row factory and foreign keys enabled."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sports_grounds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    osm_id TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    ground_type TEXT NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    city TEXT NOT NULL,
    cached_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS aqi_stations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    external_id TEXT UNIQUE NOT NULL,
    source TEXT NOT NULL,
    name TEXT NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    sensor_type TEXT DEFAULT 'unknown',
    last_fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS aqi_readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    station_id INTEGER NOT NULL,
    pm25 REAL,
    pm10 REAL,
    aqi INTEGER,
    measured_at TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    FOREIGN KEY (station_id) REFERENCES aqi_stations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS weather_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lat_bucket INTEGER NOT NULL,
    lon_bucket INTEGER NOT NULL,
    wind_speed REAL,
    humidity REAL,
    temperature REAL,
    utc_offset_seconds INTEGER NOT NULL DEFAULT 0,
    hourly_forecast_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    UNIQUE(lat_bucket, lon_bucket)
);

CREATE INDEX IF NOT EXISTS idx_grounds_city ON sports_grounds(city);
CREATE INDEX IF NOT EXISTS idx_stations_coords ON aqi_stations(lat, lon);
CREATE INDEX IF NOT EXISTS idx_readings_station_time ON aqi_readings(station_id, measured_at DESC);
"""


def init_db(db_path: Path = DB_PATH) -> None:
    """Create tables, indexes, and WAL mode if they do not exist."""
    with closing(get_connection(db_path)) as conn:
        conn.execute("PRAGMA journal_mode = WAL;")
        with conn:
            conn.executescript(SCHEMA_SQL)
