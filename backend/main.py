import asyncio
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from db import init_db
from services.ingestion import fetch_aqi_stations, fetch_sports_grounds, fetch_weather, geocode_city
from services.scoring import StationReading, haversine_km, rank_grounds, recommend_best_window, score_ground

load_dotenv()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Clear Air Window API", version="0.1.0", lifespan=lifespan)

_raw_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
_allowed_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/grounds/recommend")
async def recommend_grounds(
    city: str = Query(default="Delhi", description="City or neighborhood name"),
    radius_km: float = Query(default=10.0, ge=1.0, le=25.0),
    demo_mode: str = Query(default="live", pattern="^(live|stale_trap)$"),
) -> dict[str, Any]:
    try:
        lat, lon, norm_city = await geocode_city(city)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="Geocoding service temporarily unavailable") from exc

    if demo_mode == "stale_trap":
        aqi_source = "demo_stale_trap"
        weather = {
            "source": "demo_stale_trap",
            "wind_speed": 4.2,
            "humidity": 86.0,
            "temperature": 11.0,
            "utc_offset_seconds": 0,
            "hourly": [
                {"hour": h, "wind_speed": 11.5 if 13 <= h <= 16 else 3.5, "humidity": 48.0 if 13 <= h <= 16 else 86.0}
                for h in range(24)
            ],
        }
        grounds = [
            {"osm_id": "trap_a", "name": "North Highway Ground (Trap)", "ground_type": "pitch", "lat": lat + 0.16, "lon": lon - 0.04},
            {"osm_id": "safe_b", "name": "Central Athletics Stadium", "ground_type": "stadium", "lat": lat + 0.008, "lon": lon + 0.006},
            {"osm_id": "park_c", "name": "East Park Cricket Ground", "ground_type": "pitch", "lat": lat - 0.015, "lon": lon + 0.014},
        ]
        stations = [
            StationReading("trap_s1", "Outer Ring Station (Stale)", lat + 0.25, lon - 0.06, aqi=130, pm25=47.0, age_minutes=215),
            StationReading("safe_s1", "City Center Reference", lat + 0.010, lon + 0.008, aqi=148, pm25=54.0, age_minutes=14),
            StationReading("safe_s2", "East Park Monitor", lat - 0.012, lon + 0.012, aqi=144, pm25=52.5, age_minutes=18),
        ]
    else:
        grounds, (stations, aqi_source), weather = await asyncio.gather(
            fetch_sports_grounds(lat, lon, radius_km=radius_km, city=norm_city),
            fetch_aqi_stations(lat, lon, radius_km=15.0),
            fetch_weather(lat, lon),
        )

    scored: list[dict[str, Any]] = []
    for g in grounds:
        s = score_ground(
            ground_lat=g["lat"],
            ground_lon=g["lon"],
            stations=stations,
            wind_speed_kmh=weather["wind_speed"],
            humidity=weather["humidity"],
        )
        scored.append(
            {
                "id": g["osm_id"],
                "name": g["name"],
                "ground_type": g["ground_type"],
                "lat": g["lat"],
                "lon": g["lon"],
                "distance_from_center_km": round(haversine_km(lat, lon, g["lat"], g["lon"]), 2),
                **s,
            }
        )

    ranked = rank_grounds(scored)
    local_now = datetime.now(timezone.utc) + timedelta(seconds=weather.get("utc_offset_seconds", 0))
    best_window = recommend_best_window(weather["hourly"], current_hour=local_now.hour)

    return {
        "city": norm_city,
        "radius_km": radius_km,
        "center": {"lat": lat, "lon": lon},
        "data_sources": {
            "aqi": aqi_source,
            "weather": weather.get("source", "unknown"),
        },
        "weather": {
            "wind_speed_kmh": weather["wind_speed"],
            "humidity_pct": weather["humidity"],
            "temperature_c": weather["temperature"],
        },
        "best_window": best_window,
        "grounds": ranked,
    }
