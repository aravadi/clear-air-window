# Clear Air Window

**Trust-aware outdoor sports ground selector for winter smog.**

Standard AQI apps show a single number without telling you if the nearest working sensor is 12 km away or 4 hours stale. **Clear Air Window** helps coaches and athletes compare nearby sports grounds by combining **estimated AQI (IDW)**, an explainable **0–100% Confidence Score**, and a **weather-driven Best Practice Window**.

## Architecture (Local-First MVP)
- **Backend:** Python + FastAPI + SQLite (WAL mode)
- **Frontend:** React + Vite + Tailwind CSS v4
- **Data Sources:**
  - Sports Grounds: OpenStreetMap (Overpass API) + Nominatim geocoding
  - Air Quality: OpenAQ v3 API (with automatic offline/demo fallback)
  - Weather & Dispersion Window: Open-Meteo API

## 2-Minute Local Setup (Windows PowerShell)

### 1. Backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```
*(Optional)* Copy `.env.example` to `backend/.env` and add a free `OPENAQ_API_KEY` for live OpenAQ station data. Without a key, the backend automatically uses realistic fallback stations.

API docs: `http://localhost:8000/docs`

### 2. Frontend (New Terminal)
```powershell
cd frontend
npm run dev
```
Open: `http://localhost:5173`

### 3. Run Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

## Confidence Score Formula
`Confidence = 0.40 * Proximity + 0.35 * Freshness + 0.15 * Sensor_Agreement + 0.10 * Weather_Stability`
*(Capped at 44% if the nearest reading is > 4 hours stale.)*

## AWS Migration Roadmap (Post-Hackathon)
- **Frontend:** S3 + CloudFront / AWS Amplify
- **Backend:** AWS App Runner / ECS Fargate
- **Database:** Amazon RDS (PostgreSQL + PostGIS) + ElastiCache (Redis)
- **Scheduled Ingestion:** EventBridge Scheduler + AWS Lambda
