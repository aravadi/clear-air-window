import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  MapPin,
  Search,
  ShieldAlert,
  Wind,
} from 'lucide-react';

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000';
const DEMO_CITIES = ['Delhi', 'Lahore', 'Bangalore', 'Salt Lake City'];

const VERDICT_STYLES = {
  SAFE_AND_TRUSTED: {
    label: 'SAFE & TRUSTED',
    badge: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
    icon: CheckCircle2,
  },
  USE_CAUTION: {
    label: 'USE CAUTION',
    badge: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
    icon: AlertTriangle,
  },
  UNSAFE: {
    label: 'UNSAFE',
    badge: 'bg-rose-500/15 text-rose-300 border-rose-500/40',
    icon: ShieldAlert,
  },
  UNRELIABLE_DATA: {
    label: 'UNRELIABLE DATA',
    badge: 'bg-slate-700/60 text-slate-200 border-slate-500/50',
    icon: ShieldAlert,
  },
};

function confidenceColor(score) {
  if (score >= 75) return 'text-emerald-400';
  if (score >= 45) return 'text-amber-400';
  return 'text-rose-400';
}

function aqiColor(aqi) {
  if (aqi === null || aqi === undefined) return 'text-slate-400';
  if (aqi <= 100) return 'text-emerald-400';
  if (aqi <= 150) return 'text-amber-400';
  return 'text-rose-400';
}

function formatAge(mins) {
  if (mins === null || mins === undefined) return 'N/A';
  if (mins < 60) return `${mins}m ago`;
  return `${(mins / 60).toFixed(1)}h ago`;
}

export default function App() {
  const [cityInput, setCityInput] = useState('Delhi');
  const [demoMode, setDemoMode] = useState('live');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [expandedId, setExpandedId] = useState(null);

  // Tracks the latest request so a slower, older response can't overwrite newer results.
  const requestIdRef = useRef(0);

  const loadRecommendations = useCallback(async (targetCity, mode) => {
    const requestId = ++requestIdRef.current;
    setLoading(true);
    setError('');
    try {
      const url = `${API_BASE}/api/grounds/recommend?city=${encodeURIComponent(targetCity)}&demo_mode=${mode}`;
      const res = await fetch(url);
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Request failed (${res.status})`);
      }
      const json = await res.json();
      if (requestId !== requestIdRef.current) return;
      setData(json);
      setExpandedId(json.grounds?.[0]?.id ?? null);
    } catch (err) {
      if (requestId !== requestIdRef.current) return;
      setData(null);
      setError(err.message || `Could not reach the backend at ${API_BASE}.`);
    } finally {
      if (requestId === requestIdRef.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadRecommendations('Delhi', 'live');
  }, [loadRecommendations]);

  function handleSearch(e) {
    e.preventDefault();
    const trimmed = cityInput.trim();
    if (!trimmed) return;
    loadRecommendations(trimmed, demoMode);
  }

  function handleModeChange(mode) {
    setDemoMode(mode);
    const city = data?.city ?? cityInput.trim();
    if (city) loadRecommendations(city, mode);
  }

  function handleQuickSelect(city) {
    setCityInput(city);
    loadRecommendations(city, demoMode);
  }

  const isDemo = data?.data_sources?.aqi === 'demo_stale_trap';
  const bestWindow = data?.best_window;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <div className="max-w-4xl mx-auto px-4 py-8 space-y-6">
        {/* Header */}
        <header className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-800 pb-5">
          <div>
            <div className="flex items-center gap-2">
              <Wind className="w-6 h-6 text-emerald-400" aria-hidden="true" />
              <h1 className="text-2xl font-bold tracking-tight">Clear Air Window</h1>
            </div>
            <p className="text-sm text-slate-400 mt-1">
              Trust-aware sports ground selector for winter smog — AQI + sensor confidence.
            </p>
          </div>

          <div className="flex items-center gap-2 bg-slate-900 border border-slate-800 rounded-lg p-1 self-start" role="group" aria-label="Data mode">
            <button
              type="button"
              onClick={() => handleModeChange('live')}
              aria-pressed={demoMode === 'live'}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition ${
                demoMode === 'live' ? 'bg-emerald-500 text-slate-950' : 'text-slate-300 hover:text-white'
              }`}
            >
              Live Mode
            </button>
            <button
              type="button"
              onClick={() => handleModeChange('stale_trap')}
              aria-pressed={demoMode === 'stale_trap'}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition ${
                demoMode === 'stale_trap' ? 'bg-amber-400 text-slate-950' : 'text-slate-300 hover:text-white'
              }`}
            >
              Demo: Stale Trap
            </button>
          </div>
        </header>

        {/* Demo banner */}
        {isDemo && (
          <div className="bg-amber-500/10 border border-amber-500/40 text-amber-200 rounded-xl p-3 text-xs">
            Demo data: the weather, stations and one ground are synthetic, built to show how a stale sensor is handled. Not a live forecast.
          </div>
        )}

        {/* Search + Quick Cities */}
        <section className="space-y-3">
          <form onSubmit={handleSearch} className="flex gap-2">
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" aria-hidden="true" />
              <input
                type="text"
                value={cityInput}
                onChange={(e) => setCityInput(e.target.value)}
                placeholder="Enter city or neighborhood (e.g., Delhi, Lahore)..."
                aria-label="City or neighborhood"
                className="w-full bg-slate-900 border border-slate-800 rounded-lg pl-10 pr-4 py-2.5 text-sm focus:outline-none focus:border-emerald-500"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="px-5 py-2.5 bg-emerald-500 hover:bg-emerald-400 disabled:opacity-50 text-slate-950 font-semibold text-sm rounded-lg transition"
            >
              {loading ? 'Checking...' : 'Check Grounds'}
            </button>
          </form>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-slate-500">Quick select:</span>
            {DEMO_CITIES.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => handleQuickSelect(c)}
                className="px-2.5 py-1 rounded-full bg-slate-900 border border-slate-800 hover:border-slate-600 text-slate-300 transition"
              >
                {c}
              </button>
            ))}
          </div>
        </section>

        {/* Error */}
        {error && (
          <div role="alert" className="bg-rose-500/10 border border-rose-500/40 text-rose-200 rounded-xl p-4 text-sm">
            {error}
          </div>
        )}

        {/* Loading Skeleton */}
        {loading && !data && (
          <div className="space-y-3 animate-pulse" aria-label="Loading">
            <div className="h-24 bg-slate-900 rounded-xl" />
            <div className="h-32 bg-slate-900 rounded-xl" />
            <div className="h-32 bg-slate-900 rounded-xl" />
          </div>
        )}

        {/* Main Content */}
        {data && (
          <>
            {/* Best Time Window Banner */}
            {bestWindow && (
              <section className="bg-gradient-to-r from-emerald-950/60 to-slate-900 border border-emerald-500/30 rounded-xl p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                <div className="space-y-1">
                  <div className="flex items-center gap-2 text-xs uppercase tracking-wider text-emerald-400 font-semibold">
                    <Clock className="w-4 h-4" aria-hidden="true" />
                    Best Clear Air Window — {data.city}
                  </div>
                  <div className="text-xl font-bold text-white">{bestWindow.window}</div>
                  <p className="text-sm text-slate-300">{bestWindow.reason}</p>
                </div>
                <div className="text-xs text-slate-400 bg-slate-950/60 border border-slate-800 rounded-lg px-3.5 py-2.5 space-y-1 shrink-0">
                  <div>Temp: <span className="text-slate-200 font-medium">{data.weather.temperature_c}°C</span></div>
                  <div>Wind: <span className="text-slate-200 font-medium">{data.weather.wind_speed_kmh} km/h</span></div>
                  <div>Humidity: <span className="text-slate-200 font-medium">{data.weather.humidity_pct}%</span></div>
                </div>
              </section>
            )}

            {/* Data Sources Strip */}
            <div className="flex flex-wrap items-center justify-between text-xs text-slate-500 px-1">
              <span>Showing {data.grounds.length} nearby sports grounds (ranked by safety & confidence)</span>
              <span>
                Sources: AQI (<span className="text-slate-300">{data.data_sources.aqi}</span>) • Weather (
                <span className="text-slate-300">{data.data_sources.weather}</span>)
              </span>
            </div>

            {/* Empty state */}
            {data.grounds.length === 0 && (
              <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 text-sm text-slate-400">
                No sports grounds found within {data.radius_km ?? 'the search'} km of {data.city}. Try a different area.
              </div>
            )}

            {/* Ranked Ground Cards */}
            <section className="space-y-3">
              {data.grounds.map((g, idx) => {
                const verdict = VERDICT_STYLES[g.safety_verdict] || VERDICT_STYLES.UNRELIABLE_DATA;
                const VerdictIcon = verdict.icon;
                const isExpanded = expandedId === g.id;
                const tb = g.trust_breakdown;

                return (
                  <div
                    key={g.id}
                    className="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden transition hover:border-slate-700"
                  >
                    <div className="flex flex-wrap items-center gap-2 px-5 pt-5">
                      <span className="text-xs font-bold px-2 py-0.5 rounded bg-slate-800 text-slate-300">#{idx + 1}</span>
                      <h2 className="text-lg font-semibold text-white">{g.name}</h2>
                      <span className={`inline-flex items-center gap-1 text-xs font-semibold px-2.5 py-0.5 rounded-full border ${verdict.badge}`}>
                        <VerdictIcon className="w-3.5 h-3.5" aria-hidden="true" />
                        {verdict.label}
                      </span>
                    </div>

                    <button
                      type="button"
                      onClick={() => setExpandedId(isExpanded ? null : g.id)}
                      aria-expanded={isExpanded}
                      className="w-full text-left px-5 pb-5 pt-2 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                    >
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center gap-3 text-xs text-slate-400">
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="w-3.5 h-3.5" aria-hidden="true" />
                            {g.distance_from_center_km} km from center • {g.ground_type}
                          </span>
                          <span>•</span>
                          <span>
                            Nearest sensor: {tb.nearest_station_km !== null ? `${tb.nearest_station_km} km` : 'None'} • Updated {formatAge(tb.reading_age_minutes)}
                          </span>
                        </div>
                      </div>

                      <div className="flex items-center gap-5 shrink-0">
                        <div className="text-right">
                          <div className="text-[11px] uppercase tracking-wider text-slate-400">Est. AQI</div>
                          <div className={`text-2xl font-bold ${aqiColor(g.estimated_aqi)}`}>
                            {g.estimated_aqi ?? '—'}
                          </div>
                        </div>
                        <div className="text-right">
                          <div className="text-[11px] uppercase tracking-wider text-slate-400">Confidence</div>
                          <div className={`text-2xl font-bold ${confidenceColor(g.confidence_score)}`}>
                            {g.confidence_score}%
                          </div>
                        </div>
                        {isExpanded ? (
                          <ChevronUp className="w-5 h-5 text-slate-400" aria-hidden="true" />
                        ) : (
                          <ChevronDown className="w-5 h-5 text-slate-400" aria-hidden="true" />
                        )}
                      </div>
                    </button>

                    {isExpanded && (
                      <div className="border-t border-slate-800 bg-slate-950/50 p-5 space-y-4">
                        <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                          Why This Confidence Score? ({g.confidence_label})
                        </div>
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                          {[
                            { label: 'Proximity (40%)', val: tb.proximity_score },
                            { label: 'Freshness (35%)', val: tb.freshness_score },
                            { label: 'Agreement (15%)', val: tb.agreement_score },
                            { label: 'Weather (10%)', val: tb.weather_score },
                          ].map((item) => (
                            <div key={item.label} className="bg-slate-900 border border-slate-800 rounded-lg p-3">
                              <div className="text-xs text-slate-400">{item.label}</div>
                              <div className="text-lg font-bold text-slate-100 mt-0.5">{item.val}/100</div>
                              <div className="w-full h-1.5 bg-slate-800 rounded-full mt-2 overflow-hidden">
                                <div className="h-full bg-emerald-400 rounded-full" style={{ width: `${item.val}%` }} />
                              </div>
                            </div>
                          ))}
                        </div>

                        {g.stations_used.length > 0 && (
                          <div>
                            <div className="text-xs font-semibold text-slate-400 mb-2">
                              Stations Used ({g.stations_used.length})
                            </div>
                            <div className="grid sm:grid-cols-2 gap-2">
                              {g.stations_used.map((st, sIdx) => (
                                <div
                                  key={`${st.name}-${sIdx}`}
                                  className="flex items-center justify-between text-xs bg-slate-900 border border-slate-800 rounded-lg px-3 py-2"
                                >
                                  <span className="text-slate-200 truncate pr-2">{st.name}</span>
                                  <span className="text-slate-400 shrink-0">
                                    AQI {st.aqi} • {st.distance_km} km • {formatAge(st.age_minutes)}
                                  </span>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </section>
          </>
        )}
      </div>
    </div>
  );
}
