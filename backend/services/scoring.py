import math
from dataclasses import dataclass
from statistics import pstdev
from typing import Any


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance between two coordinates in kilometers."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


@dataclass
class StationReading:
    station_id: str
    name: str
    lat: float
    lon: float
    aqi: int
    pm25: float | None
    age_minutes: float
    distance_km: float = 0.0


def _proximity_score(min_dist_km: float) -> float:
    if min_dist_km <= 1.0:
        return 100.0
    if min_dist_km >= 15.0:
        return 0.0
    return max(0.0, 100.0 * (1.0 - (min_dist_km - 1.0) / 14.0))


def _freshness_score(age_minutes: float) -> float:
    if age_minutes <= 30:
        return 100.0
    if age_minutes <= 60:
        return 100.0 - 20.0 * ((age_minutes - 30.0) / 30.0)
    if age_minutes <= 180:
        return 80.0 - 50.0 * ((age_minutes - 60.0) / 120.0)
    if age_minutes >= 360:
        return 0.0
    return 30.0 * (1.0 - (age_minutes - 180.0) / 180.0)


def _agreement_score(stations_within_5km: list[StationReading]) -> float:
    if len(stations_within_5km) <= 1:
        return 50.0
    spread = pstdev([s.aqi for s in stations_within_5km])
    if spread <= 10:
        return 100.0
    if spread >= 60:
        return 20.0
    return 100.0 - 80.0 * ((spread - 10.0) / 50.0)


def _weather_stability_score(wind_speed_kmh: float | None, humidity: float | None) -> float:
    if wind_speed_kmh is None or humidity is None:
        return 75.0
    if humidity > 85.0 and wind_speed_kmh < 5.0:
        return 35.0
    if humidity > 75.0 and wind_speed_kmh < 8.0:
        return 60.0
    return 95.0


def score_ground(
    ground_lat: float,
    ground_lon: float,
    stations: list[StationReading],
    wind_speed_kmh: float | None = None,
    humidity: float | None = None,
) -> dict[str, Any]:
    """Estimate ground AQI via IDW and compute an explainable 0-100 Confidence Score."""
    nearby: list[StationReading] = []
    for s in stations:
        dist = haversine_km(ground_lat, ground_lon, s.lat, s.lon)
        if dist <= 15.0 and s.age_minutes <= 360:
            nearby.append(
                StationReading(
                    station_id=s.station_id,
                    name=s.name,
                    lat=s.lat,
                    lon=s.lon,
                    aqi=s.aqi,
                    pm25=s.pm25,
                    age_minutes=s.age_minutes,
                    distance_km=round(dist, 2),
                )
            )

    if not nearby:
        return {
            "estimated_aqi": None,
            "confidence_score": 0,
            "confidence_label": "LOW",
            "safety_verdict": "UNRELIABLE_DATA",
            "trust_breakdown": {
                "proximity_score": 0,
                "freshness_score": 0,
                "agreement_score": 0,
                "weather_score": 0,
                "nearest_station_km": None,
                "reading_age_minutes": None,
                "nearby_station_count": 0,
            },
            "stations_used": [],
        }

    nearby.sort(key=lambda x: x.distance_km)

    # Inverse Distance Weighting (IDW)
    weights = [1.0 / ((s.distance_km + 0.5) ** 2) for s in nearby]
    estimated_aqi = round(sum(w * s.aqi for w, s in zip(weights, nearby)) / sum(weights))

    nearest = nearby[0]
    p_score = _proximity_score(nearest.distance_km)
    f_score = _freshness_score(nearest.age_minutes)
    within_5km = [s for s in nearby if s.distance_km <= 5.0]
    a_score = _agreement_score(within_5km)
    w_score = _weather_stability_score(wind_speed_kmh, humidity)

    confidence = round(0.40 * p_score + 0.35 * f_score + 0.15 * a_score + 0.10 * w_score)

    # Hard ceiling if nearest station is > 4 hours stale
    if nearest.age_minutes > 240:
        confidence = min(confidence, 44)

    confidence_label = "HIGH" if confidence >= 75 else ("MEDIUM" if confidence >= 45 else "LOW")

    if confidence < 60:
        verdict = "UNRELIABLE_DATA"
    elif estimated_aqi <= 100:
        verdict = "SAFE_AND_TRUSTED"
    elif estimated_aqi <= 150:
        verdict = "USE_CAUTION"
    else:
        verdict = "UNSAFE"

    return {
        "estimated_aqi": estimated_aqi,
        "confidence_score": confidence,
        "confidence_label": confidence_label,
        "safety_verdict": verdict,
        "trust_breakdown": {
            "proximity_score": round(p_score),
            "freshness_score": round(f_score),
            "agreement_score": round(a_score),
            "weather_score": round(w_score),
            "nearest_station_km": nearest.distance_km,
            "reading_age_minutes": round(nearest.age_minutes),
            # Count of stations within 5 km used for agreement check
            "nearby_station_count": len(within_5km),
        },
        "stations_used": [
            {
                "name": s.name,
                "distance_km": s.distance_km,
                "aqi": s.aqi,
                "age_minutes": round(s.age_minutes),
            }
            for s in nearby[:5]
        ],
    }


def rank_grounds(grounds: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Tiered ranking: Trusted & Playable > Trusted & Poor > Unreliable Data."""
    def sort_key(g: dict[str, Any]) -> tuple[int, int, int]:
        conf = g["confidence_score"]
        aqi = g["estimated_aqi"] if g["estimated_aqi"] is not None else 9999
        if conf >= 60 and aqi <= 150:
            tier = 0
        elif conf >= 60:
            tier = 1
        else:
            tier = 2
        return (tier, aqi, -conf)

    return sorted(grounds, key=sort_key)


def recommend_best_window(hourly_weather: list[dict[str, Any]], current_hour: int) -> dict[str, Any]:
    """Pick the cleanest 2-hour practice window today based on wind dispersion & diurnal inversion."""
    candidates = [h for h in hourly_weather if h["hour"] >= current_hour and 6 <= h["hour"] <= 20]
    if not candidates:
        return {
            "window": "Tomorrow 2:00 PM – 4:00 PM",
            "reason": "No remaining daylight practice hours today; afternoon offers best inversion breakup.",
        }

    def dispersion_score(h: dict[str, Any]) -> float:
        hour = h["hour"]
        wind = h.get("wind_speed", 5.0)
        hum = h.get("humidity", 70.0)
        # Afternoon (13-16) lifts winter temperature inversions
        diurnal_bonus = 25.0 if 13 <= hour <= 16 else (-20.0 if (6 <= hour <= 9 or hour >= 19) else 5.0)
        return wind * 4.0 - hum * 0.2 + diurnal_bonus

    best = max(candidates, key=dispersion_score)
    start_h = best["hour"]
    end_h = min(start_h + 2, 22)

    def fmt(hr: int) -> str:
        suffix = "AM" if hr < 12 else "PM"
        h12 = hr % 12 or 12
        return f"{h12}:00 {suffix}"

    return {
        "window": f"{fmt(start_h)} – {fmt(end_h)}",
        "reason": f"Wind {best.get('wind_speed', 0):.0f} km/h • Humidity {best.get('humidity', 0):.0f}% • Best dispersion window",
    }
