import asyncio
import json
import logging
import os
from contextlib import closing
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from db import get_connection
from services.scoring import StationReading

logger = logging.getLogger(__name__)

CITY_PRESETS: dict[str, tuple[float, float]] = {
    "delhi": (28.6139, 77.2090),
    "new delhi": (28.6139, 77.2090),
    "lahore": (31.5204, 74.3587),
    "bangalore": (12.9716, 77.5946),
    "bengaluru": (12.9716, 77.5946),
    "salt lake city": (40.7608, -111.8910),
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def pm25_to_us_aqi(pm25: float | None) -> int:
    """Convert PM2.5 (ug/m3) to approximate US EPA AQI (pre-2024 breakpoints)."""
    if pm25 is None or pm25 < 0:
        return 0
    breakpoints = [
        (0.0, 12.0, 0, 50),
        (12.1, 35.4, 51, 100),
        (35.5, 55.4, 101, 150),
        (55.5, 150.4, 151, 200),
        (150.5, 250.4, 201, 300),
        (250.5, 500.4, 301, 500),
    ]
    for c_low, c_high, i_low, i_high in breakpoints:
        if pm25 <= c_high:
            return round(((i_high - i_low) / (c_high - c_low)) * (pm25 - c_low) + i_low)
    return 500


async def geocode_city(city: str) -> tuple[float, float, str]:
    """Resolve city name to (lat, lon, normalized_name)."""
    key = city.strip().lower()
    if key in CITY_PRESETS:
        lat, lon = CITY_PRESETS[key]
        return lat, lon, city.strip().title()

    url = "https://nominatim.openstreetmap.org/search"
    params = {"q": city, "format": "json", "limit": 1}
    headers = {"User-Agent": "ClearAirWindow-Hackathon/1.0"}
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.get(url, params=params, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        if not data:
            raise ValueError(f"Could not geocode city: {city}")
        return float(data[0]["lat"]), float(data[0]["lon"]), city.strip().title()


async def fetch_sports_grounds(lat: float, lon: float, radius_km: float = 5.0, city: str = "Unknown") -> list[dict[str, Any]]:
    """Fetch sports grounds from SQLite cache (24h TTL) or Overpass API."""
    norm_city = city.strip().title()
    with closing(get_connection()) as conn:
        rows = conn.execute(
            "SELECT osm_id, name, ground_type, lat, lon, cached_at FROM sports_grounds WHERE city = ? LIMIT 12",
            (norm_city,),
        ).fetchall()
        if rows:
            cached_dt = datetime.fromisoformat(rows[0]["cached_at"])
            if cached_dt.tzinfo is None:
                cached_dt = cached_dt.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) - cached_dt < timedelta(hours=24):
                return [
                    {"osm_id": r["osm_id"], "name": r["name"], "ground_type": r["ground_type"], "lat": r["lat"], "lon": r["lon"]}
                    for r in rows
                ]

    radius_m = int(radius_km * 1000)
    query = f"""
    [out:json][timeout:12];
    (
      way["leisure"~"pitch|stadium|sports_centre|track"]["name"](around:{radius_m},{lat},{lon});
      node["leisure"~"pitch|stadium|sports_centre|track"]["name"](around:{radius_m},{lat},{lon});
    );
    out center 12;
    """
    overpass_urls = [
        "https://overpass-api.de/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter",
    ]
    grounds: list[dict[str, Any]] = []
    fetched_ok = False
    async with httpx.AsyncClient(timeout=12.0) as client:
        for overpass_url in overpass_urls:
            try:
                resp = await client.post(overpass_url, data={"data": query})
                resp.raise_for_status()
                elements = resp.json().get("elements", [])
                for el in elements:
                    tags = el.get("tags", {})
                    name = tags.get("name")
                    if not name:
                        continue
                    # 'way' elements provide coordinates via 'center' because 'out center' is set
                    g_lat = el.get("lat") or (el.get("center") or {}).get("lat")
                    g_lon = el.get("lon") or (el.get("center") or {}).get("lon")
                    if g_lat is None or g_lon is None:
                        continue
                    grounds.append(
                        {
                            "osm_id": f"{el.get('type', 'node')}_{el.get('id')}",
                            "name": name,
                            "ground_type": tags.get("leisure", "pitch"),
                            "lat": float(g_lat),
                            "lon": float(g_lon),
                        }
                    )
                fetched_ok = True
                break
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                logger.warning("Overpass mirror %s failed (%s)", overpass_url, exc)

    if not fetched_ok:
        logger.warning("All Overpass mirrors failed for %s; returning fallback grounds without caching.", norm_city)
        return _fallback_grounds(lat, lon, norm_city)

    if not grounds:
        logger.info("Overpass returned 0 grounds for %s; returning empty list.", norm_city)
        return []

    now_iso = utc_now_iso()
    with closing(get_connection()) as conn:
        with conn:
            conn.execute("DELETE FROM sports_grounds WHERE city = ?", (norm_city,))
            for g in grounds:
                conn.execute(
                    """
                    INSERT INTO sports_grounds (osm_id, name, ground_type, lat, lon, city, cached_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (g["osm_id"], g["name"], g["ground_type"], g["lat"], g["lon"], norm_city, now_iso),
                )
    return grounds


async def fetch_weather(lat: float, lon: float) -> dict[str, Any]:
    """Fetch current + hourly weather from Open-Meteo with SQLite bucket caching."""
    lat_b, lon_b = round(lat * 100), round(lon * 100)
    with closing(get_connection()) as conn:
        row = conn.execute(
            """
            SELECT wind_speed, humidity, temperature, utc_offset_seconds,
                   hourly_forecast_json, fetched_at
            FROM weather_snapshots
            WHERE lat_bucket = ? AND lon_bucket = ?
            """,
            (lat_b, lon_b),
        ).fetchone()
        if row:
            fetched_dt = datetime.fromisoformat(row["fetched_at"])
            if fetched_dt.tzinfo is None:
                fetched_dt = fetched_dt.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) - fetched_dt < timedelta(minutes=15):
                return {
                    "source": "cache",
                    "wind_speed": row["wind_speed"],
                    "humidity": row["humidity"],
                    "temperature": row["temperature"],
                    "utc_offset_seconds": row["utc_offset_seconds"],
                    "hourly": json.loads(row["hourly_forecast_json"]),
                }

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m",
        "hourly": "relative_humidity_2m,wind_speed_10m",
        "forecast_days": 1,
        "timezone": "auto",
    }
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
            curr = data["current"]
            hourly_raw = data["hourly"]
            hourly = [
                {"hour": int(t.split("T")[1].split(":")[0]), "wind_speed": w, "humidity": h}
                for t, w, h in zip(hourly_raw["time"], hourly_raw["wind_speed_10m"], hourly_raw["relative_humidity_2m"])
            ]
            result = {
                "source": "live",
                "wind_speed": curr["wind_speed_10m"],
                "humidity": curr["relative_humidity_2m"],
                "temperature": curr["temperature_2m"],
                "utc_offset_seconds": int(data["utc_offset_seconds"]),
                "hourly": hourly,
            }
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        logger.warning("Open-Meteo API failed (%s); returning fallback weather without caching.", exc)
        return {
            "source": "fallback",
            "wind_speed": 6.0,
            "humidity": 72.0,
            "temperature": 14.0,
            "utc_offset_seconds": 0,
            "hourly": [
                {"hour": h, "wind_speed": 11.0 if 13 <= h <= 16 else 3.5, "humidity": 50.0 if 13 <= h <= 16 else 82.0}
                for h in range(24)
            ],
        }

    with closing(get_connection()) as conn:
        with conn:
            conn.execute(
                """
                INSERT INTO weather_snapshots
                    (lat_bucket, lon_bucket, wind_speed, humidity, temperature, utc_offset_seconds,
                     hourly_forecast_json, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(lat_bucket, lon_bucket) DO UPDATE SET
                    wind_speed=excluded.wind_speed,
                    humidity=excluded.humidity,
                    temperature=excluded.temperature,
                    utc_offset_seconds=excluded.utc_offset_seconds,
                    hourly_forecast_json=excluded.hourly_forecast_json,
                    fetched_at=excluded.fetched_at
                """,
                (
                    lat_b, lon_b, result["wind_speed"], result["humidity"], result["temperature"],
                    result["utc_offset_seconds"], json.dumps(result["hourly"]), utc_now_iso(),
                ),
            )
    return result


async def _fetch_location_pm25(
    client: httpx.AsyncClient,
    loc: dict[str, Any],
    headers: dict[str, str],
    sem: asyncio.Semaphore,
) -> float | None:
    """Fetch latest PM2.5 value for an OpenAQ v3 location."""
    pm25_sensor_ids = {
        s["id"]
        for s in (loc.get("sensors") or [])
        if (s.get("parameter") or {}).get("id") == 2 or (s.get("parameter") or {}).get("name") == "pm25"
    }
    if not pm25_sensor_ids:
        return None
    async with sem:
        try:
            resp = await client.get(f"https://api.openaq.org/v3/locations/{loc['id']}/latest", headers=headers)
            resp.raise_for_status()
            for item in resp.json().get("results", []):
                if item.get("sensorsId") in pm25_sensor_ids and item.get("value") is not None:
                    return float(item["value"])
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                logger.warning("OpenAQ 429 rate limit hit for location %s", loc.get("id"))
            else:
                logger.warning("OpenAQ /latest HTTP %s for location %s", exc.response.status_code, loc.get("id"))
            return None
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            logger.warning("OpenAQ /latest failed for location %s (%s)", loc.get("id"), exc)
            return None
    return None


_aqi_cache: dict[str, tuple[datetime, list[StationReading]]] = {}
AQI_CACHE_TTL = timedelta(minutes=10)


def _aqi_cache_key(lat: float, lon: float, radius_km: float) -> str:
    return f"{round(lat, 2)}:{round(lon, 2)}:{int(radius_km)}"


async def fetch_aqi_stations(lat: float, lon: float, radius_km: float = 15.0) -> tuple[list[StationReading], str]:
    """Return (stations, source) where source is 'cache', 'live', or 'fallback'."""
    key = _aqi_cache_key(lat, lon, radius_km)
    cached = _aqi_cache.get(key)
    if cached and datetime.now(timezone.utc) - cached[0] < AQI_CACHE_TTL:
        return cached[1], "cache"

    api_key = os.getenv("OPENAQ_API_KEY", "").strip()
    if not api_key or api_key == "your_openaq_api_key_here":
        logger.warning("OPENAQ_API_KEY not set; using fallback stations.")
        return _fallback_stations(lat, lon), "fallback"

    url = "https://api.openaq.org/v3/locations"
    params = {"coordinates": f"{lat},{lon}", "radius": int(radius_km * 1000), "limit": 15, "parameters_id": 2}
    headers = {"X-API-Key": api_key}
    stations: list[StationReading] = []
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url, params=params, headers=headers)
            resp.raise_for_status()
            locations = resp.json().get("results", [])
            if not locations:
                logger.warning("OpenAQ returned 0 locations near (%s, %s); using fallback stations.", lat, lon)
                return _fallback_stations(lat, lon), "fallback"

            sem = asyncio.Semaphore(5)
            pm25_values = await asyncio.gather(*[_fetch_location_pm25(client, loc, headers, sem) for loc in locations])
            now = datetime.now(timezone.utc)
            for loc, pm25 in zip(locations, pm25_values):
                coords = loc.get("coordinates") or {}
                s_lat, s_lon = coords.get("latitude"), coords.get("longitude")
                if s_lat is None or s_lon is None or pm25 is None:
                    continue
                dt_last = (loc.get("datetimeLast") or {}).get("utc")
                age_min = 60.0
                if dt_last:
                    try:
                        parsed = datetime.fromisoformat(dt_last.replace("Z", "+00:00"))
                        age_min = max(1.0, (now - parsed).total_seconds() / 60.0)
                    except ValueError:
                        logger.warning("Invalid datetimeLast '%s' for station %s", dt_last, loc.get("id"))
                stations.append(
                    StationReading(
                        station_id=str(loc["id"]),
                        name=loc.get("name", f"Station {loc['id']}"),
                        lat=float(s_lat),
                        lon=float(s_lon),
                        aqi=pm25_to_us_aqi(pm25),
                        pm25=pm25,
                        age_minutes=age_min,
                    )
                )
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        logger.warning("OpenAQ API failed (%s); using fallback stations.", exc)
        return _fallback_stations(lat, lon), "fallback"

    if not stations:
        logger.warning("OpenAQ returned %d locations but 0 valid PM2.5 readings; using fallback stations.", len(locations))
        return _fallback_stations(lat, lon), "fallback"
    _aqi_cache[key] = (datetime.now(timezone.utc), stations)
    return stations, "live"


PRESET_GROUNDS: dict[str, list[dict[str, Any]]] = {
    "Delhi": [
        {"osm_id": "preset_delhi_1", "name": "Jawaharlal Nehru Stadium", "ground_type": "stadium", "lat": 28.5828, "lon": 77.2344},
        {"osm_id": "preset_delhi_2", "name": "Major Dhyan Chand National Stadium", "ground_type": "stadium", "lat": 28.6125, "lon": 77.2373},
        {"osm_id": "preset_delhi_3", "name": "Arun Jaitley Stadium", "ground_type": "stadium", "lat": 28.6379, "lon": 77.2432},
        {"osm_id": "preset_delhi_4", "name": "Thyagaraj Sports Complex", "ground_type": "sports_centre", "lat": 28.5733, "lon": 77.2194},
    ],
    "Lahore": [
        {"osm_id": "preset_lhr_1", "name": "Gaddafi Stadium", "ground_type": "stadium", "lat": 31.5136, "lon": 74.3333},
        {"osm_id": "preset_lhr_2", "name": "Punjab Stadium", "ground_type": "stadium", "lat": 31.5112, "lon": 74.3360},
        {"osm_id": "preset_lhr_3", "name": "Model Town Cricket Ground", "ground_type": "pitch", "lat": 31.4836, "lon": 74.3257},
    ],
    "Bangalore": [
        {"osm_id": "preset_blr_1", "name": "M. Chinnaswamy Stadium", "ground_type": "stadium", "lat": 12.9788, "lon": 77.5996},
        {"osm_id": "preset_blr_2", "name": "Sree Kanteerava Stadium", "ground_type": "stadium", "lat": 12.9698, "lon": 77.5934},
        {"osm_id": "preset_blr_3", "name": "Bangalore Football Stadium", "ground_type": "stadium", "lat": 12.9692, "lon": 77.6095},
    ],
    "Salt Lake City": [
        {"osm_id": "preset_slc_1", "name": "Rice-Eccles Stadium", "ground_type": "stadium", "lat": 40.7600, "lon": -111.8488},
        {"osm_id": "preset_slc_2", "name": "Liberty Park Track & Fields", "ground_type": "track", "lat": 40.7458, "lon": -111.8744},
        {"osm_id": "preset_slc_3", "name": "Smith's Ballpark", "ground_type": "stadium", "lat": 40.7406, "lon": -111.8929},
    ],
}


def _fallback_grounds(lat: float, lon: float, city: str = "") -> list[dict[str, Any]]:
    if city in PRESET_GROUNDS:
        return PRESET_GROUNDS[city]
    return [
        {"osm_id": "demo_1", "name": "Central Athletics Stadium", "ground_type": "stadium", "lat": lat + 0.008, "lon": lon + 0.006},
        {"osm_id": "demo_2", "name": "East Park Cricket Ground", "ground_type": "pitch", "lat": lat - 0.012, "lon": lon + 0.014},
        {"osm_id": "demo_3", "name": "North Highway Sports Complex", "ground_type": "sports_centre", "lat": lat + 0.095, "lon": lon - 0.030},
    ]


def _fallback_stations(lat: float, lon: float) -> list[StationReading]:
    return [
        StationReading("fb_1", "City Center Reference", lat + 0.010, lon + 0.008, aqi=142, pm25=52.0, age_minutes=15),
        StationReading("fb_2", "East Park Monitor", lat - 0.010, lon + 0.012, aqi=136, pm25=49.5, age_minutes=22),
        StationReading("fb_3", "Outer Ring Station (Stale)", lat + 0.110, lon - 0.040, aqi=68, pm25=20.0, age_minutes=265),
    ]
