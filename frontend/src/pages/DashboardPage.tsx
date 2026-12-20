import React from "react";
import { AlertTriangle, CheckCircle2, Clock, MapPin, Wind } from "lucide-react";
import { ResponsiveContainer, AreaChart, Area, XAxis, YAxis, Tooltip, CartesianGrid } from "recharts";
import { DashboardPayload } from "../types/api";
import { ConfidenceBadge, DecisionBadge, formatAge, formatTimeShort } from "../components/Badges";

interface Props {
  data: DashboardPayload;
  onSelectGround: (groundId: string) => void;
  onNavigate: (tab: string) => void;
}

export const DashboardPage: React.FC<Props> = ({ data, onSelectGround, onNavigate }) => {
  const bestRec = data.recommendations[0];
  const bestEstimate = bestRec
    ? data.estimates.find((e) => e.ground_id === bestRec.ground_id)
    : data.estimates[0];
  const bestForecast = bestRec ? data.forecasts[bestRec.ground_id] : undefined;

  const chartData = (bestForecast?.points || []).map((p) => ({
    time: formatTimeShort(p.target_time),
    pm25: p.predicted_pm25,
    pm10: p.predicted_pm10,
    aqi: p.predicted_aqi,
  }));

  const alerts: string[] = [];
  data.estimates.forEach((e) => {
    e.limitations.forEach((lim) => {
      if (!alerts.includes(`${e.ground_name}: ${lim}`)) {
        alerts.push(`${e.ground_name}: ${lim}`);
      }
    });
  });

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Monitored Grounds</span>
            <MapPin className="w-4 h-4 text-slate-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{data.summary.monitored_grounds}</div>
          <div className="mt-1 text-xs text-slate-500">{data.city} deployment scope</div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Station Coverage</span>
            <Clock className="w-4 h-4 text-slate-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-emerald-600">{data.summary.fresh_stations}</span>
            <span className="text-xs text-slate-500">Fresh</span>
            <span className="text-lg font-semibold text-amber-600">{data.summary.aging_stations}</span>
            <span className="text-xs text-slate-500">Aging</span>
            <span className="text-lg font-semibold text-rose-600">{data.summary.stale_stations}</span>
            <span className="text-xs text-slate-500">Stale</span>
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Fresh &le; {data.thresholds.fresh_minutes}m | Stale &gt; {data.thresholds.aging_minutes}m
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Best Practice Option</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-500" />
          </div>
          {bestRec ? (
            <>
              <div className="mt-2 text-base font-semibold text-slate-900 truncate">
                {bestRec.ground_name}
              </div>
              <div className="mt-1.5 flex items-center gap-2">
                <DecisionBadge decision={bestRec.decision} />
                <span className="text-xs text-slate-600">
                  {formatTimeShort(bestRec.recommended_window.start)}–{formatTimeShort(bestRec.recommended_window.end)}
                </span>
              </div>
            </>
          ) : (
            <div className="mt-2 text-sm text-slate-500">No grounds available</div>
          )}
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Local Weather</span>
            <Wind className="w-4 h-4 text-slate-400" />
          </div>
          {bestEstimate?.weather ? (
            <>
              <div className="mt-2 text-2xl font-bold text-slate-900">
                {bestEstimate.weather.temperature_c ?? "—"}°C
              </div>
              <div className="mt-1 text-xs text-slate-500">
                RH {bestEstimate.weather.relative_humidity_pct ?? "—"}% · Wind{" "}
                {bestEstimate.weather.wind_speed_kmh ?? "—"} km/h
              </div>
            </>
          ) : (
            <div className="mt-2 text-sm text-slate-500">Weather unavailable</div>
          )}
        </div>
      </div>

      {/* Main Content Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Best Supported Ground & Forecast */}
        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                {bestRec ? `Upcoming Pollution Forecast — ${bestRec.ground_name}` : "Pollution Forecast"}
              </h2>
              <p className="text-xs text-slate-500">
                {bestForecast?.notice || "6-hour horizon PM2.5 & PM10 trend"}
              </p>
            </div>
            {bestRec && <ConfidenceBadge level={bestRec.confidence} score={bestRec.confidence_score} />}
          </div>

          {chartData.length > 0 ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="time" tick={{ fontSize: 12 }} />
                  <YAxis tick={{ fontSize: 12 }} unit=" µg" />
                  <Tooltip />
                  <Area type="monotone" dataKey="pm10" name="PM10 (µg/m³)" stroke="#64748b" fill="#f1f5f9" />
                  <Area type="monotone" dataKey="pm25" name="PM2.5 (µg/m³)" stroke="#059669" fill="#d1fae5" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-64 flex flex-col items-center justify-center bg-slate-50 rounded-lg border border-dashed border-slate-200 text-center p-6">
              <p className="text-sm font-medium text-slate-700">No forecast data available yet</p>
              <p className="text-xs text-slate-500 mt-1 max-w-md">
                Live air-quality observations are required to anchor ground-level forecasts. Configure
                OpenAQ/CPCB API keys or load mock dev data from the top bar to test the full pipeline.
              </p>
            </div>
          )}
        </div>

        {/* Alerts & Ground Quick List */}
        <div className="space-y-4">
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
                <AlertTriangle className="w-4 h-4 text-amber-500" />
                Evidence & Safety Alerts
              </h3>
              <span className="text-xs text-slate-500">{alerts.length}</span>
            </div>
            {alerts.length === 0 ? (
              <p className="text-xs text-slate-500">No active data-quality or exposure warnings.</p>
            ) : (
              <ul className="space-y-2 max-h-44 overflow-y-auto text-xs text-slate-700">
                {alerts.slice(0, 6).map((a, i) => (
                  <li key={i} className="p-2 rounded-lg bg-amber-50/70 border border-amber-100">
                    {a}
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-semibold text-slate-900">Ground Overview</h3>
              <button
                onClick={() => onNavigate("comparison")}
                className="text-xs font-medium text-emerald-700 hover:underline"
              >
                Compare all
              </button>
            </div>
            <div className="space-y-2">
              {data.recommendations.map((r) => {
                const est = data.estimates.find((e) => e.ground_id === r.ground_id);
                return (
                  <button
                    key={r.ground_id}
                    onClick={() => {
                      onSelectGround(r.ground_id);
                      onNavigate("recommendation");
                    }}
                    className="w-full text-left p-2.5 rounded-lg border border-slate-200 hover:border-emerald-300 hover:bg-slate-50 transition"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-900 truncate">{r.ground_name}</span>
                      <DecisionBadge decision={r.decision} />
                    </div>
                    <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
                      <span>
                        Est. AQI: {est?.estimated_aqi ?? "Unavailable"} ({est?.aqi_category ?? "—"})
                      </span>
                      <span>
                        {est?.nearest_station
                          ? `${est.nearest_station.distance_km.toFixed(1)} km · ${formatAge(est.nearest_station.age_minutes)}`
                          : "No station"}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
