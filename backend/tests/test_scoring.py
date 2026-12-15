from services.scoring import StationReading, rank_grounds, recommend_best_window, score_ground


def test_close_fresh_agreeing_stations_give_high_confidence():
    stations = [
        StationReading("s1", "Station A", 28.6139, 77.2090, aqi=120, pm25=43.0, age_minutes=15),
        StationReading("s2", "Station B", 28.6200, 77.2150, aqi=126, pm25=45.0, age_minutes=20),
    ]
    res = score_ground(28.6150, 77.2100, stations, wind_speed_kmh=10.0, humidity=55.0)
    assert res["confidence_score"] >= 80
    assert res["confidence_label"] == "HIGH"
    assert res["safety_verdict"] == "USE_CAUTION"


def test_stale_distant_station_gives_low_confidence():
    stations = [
        StationReading("s1", "Far Stale", 28.7100, 77.2100, aqi=45, pm25=12.0, age_minutes=260),
    ]
    res = score_ground(28.6139, 77.2090, stations, wind_speed_kmh=2.0, humidity=90.0)
    assert res["confidence_score"] < 45
    assert res["confidence_label"] == "LOW"
    assert res["safety_verdict"] == "UNRELIABLE_DATA"


def test_no_stations_returns_zero_confidence():
    res = score_ground(28.6139, 77.2090, [])
    assert res["confidence_score"] == 0
    assert res["estimated_aqi"] is None
    assert res["safety_verdict"] == "UNRELIABLE_DATA"


def test_tiered_ranking_puts_trusted_above_unreliable_low_aqi():
    grounds = [
        {"name": "Trap Ground", "estimated_aqi": 45, "confidence_score": 25},
        {"name": "Trusted Ground", "estimated_aqi": 115, "confidence_score": 88},
    ]
    ranked = rank_grounds(grounds)
    assert ranked[0]["name"] == "Trusted Ground"


def test_recommend_best_window_picks_afternoon_dispersion():
    hourly = [
        {"hour": 7, "wind_speed": 2.0, "humidity": 90.0},
        {"hour": 14, "wind_speed": 12.0, "humidity": 48.0},
        {"hour": 19, "wind_speed": 3.0, "humidity": 82.0},
    ]
    rec = recommend_best_window(hourly, current_hour=6)
    assert "2:00 PM" in rec["window"]


def test_240_minute_staleness_caps_confidence_at_44():
    stations = [
        StationReading("s1", "Close Stale", 28.6139, 77.2090, aqi=80, pm25=25.0, age_minutes=250),
        StationReading("s2", "Close Stale 2", 28.6145, 77.2095, aqi=82, pm25=26.0, age_minutes=250),
    ]
    res = score_ground(28.6140, 77.2091, stations, wind_speed_kmh=10.0, humidity=50.0)
    assert res["confidence_score"] <= 44
    assert res["safety_verdict"] == "UNRELIABLE_DATA"


def test_unsafe_verdict_when_high_aqi_and_high_confidence():
    stations = [
        StationReading("s1", "Station A", 28.6139, 77.2090, aqi=210, pm25=130.0, age_minutes=10),
        StationReading("s2", "Station B", 28.6150, 77.2100, aqi=215, pm25=135.0, age_minutes=12),
    ]
    res = score_ground(28.6142, 77.2092, stations, wind_speed_kmh=10.0, humidity=50.0)
    assert res["confidence_score"] >= 60
    assert res["safety_verdict"] == "UNSAFE"


def test_large_sensor_spread_lowers_agreement_score():
    stations = [
        StationReading("s1", "Low", 28.6139, 77.2090, aqi=50, pm25=12.0, age_minutes=10),
        StationReading("s2", "High", 28.6150, 77.2100, aqi=220, pm25=140.0, age_minutes=10),
    ]
    res = score_ground(28.6142, 77.2092, stations, wind_speed_kmh=10.0, humidity=50.0)
    assert res["trust_breakdown"]["agreement_score"] == 20
