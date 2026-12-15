from fastapi.testclient import TestClient

from main import app


def test_health():
    with TestClient(app) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


def test_recommend_stale_trap_demo_mode():
    with TestClient(app) as client:
        resp = client.get("/api/grounds/recommend?city=Delhi&demo_mode=stale_trap")
        assert resp.status_code == 200
        data = resp.json()
        assert data["city"] == "Delhi"
        assert data["data_sources"]["aqi"] == "demo_stale_trap"
        assert len(data["grounds"]) == 3
        trap = data["grounds"][-1]
        assert trap["name"] == "North Highway Ground (Trap)"
        assert trap["safety_verdict"] == "UNRELIABLE_DATA"
        assert 0 < trap["confidence_score"] < 60
        assert trap["trust_breakdown"]["nearby_station_count"] == 0
        assert len(trap["stations_used"]) == 1
        assert trap["stations_used"][0]["name"] == "Outer Ring Station (Stale)"
        assert data["grounds"][0]["name"] != "North Highway Ground (Trap)"
