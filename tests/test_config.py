"""Smoke tests for Step 1 configuration and project structure."""

from config.settings import (
    BASE_DIR,
    DB_PATH,
    DEFAULT_GROUNDS,
    LOCAL_TIMEZONE,
    OPENAQ_BASE_URL,
)


def test_base_dir_and_db_path() -> None:
    assert BASE_DIR.exists()
    assert DB_PATH.parent.name == "data"
    assert LOCAL_TIMEZONE == "Asia/Kolkata"
    assert OPENAQ_BASE_URL.startswith("https://")


def test_default_grounds_configured() -> None:
    names = {g["name"] for g in DEFAULT_GROUNDS}
    assert names == {
        "IIT BHU Cricket Ground",
        "BHU Sport Ground",
        "Agricultural Sports Ground",
    }
    for ground in DEFAULT_GROUNDS:
        assert -90 <= float(ground["latitude"]) <= 90
        assert -180 <= float(ground["longitude"]) <= 180
