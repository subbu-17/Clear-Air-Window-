import React from "react";
import { AlertTriangle, Clock, Info, Sun } from "lucide-react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  ComposedChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend,
} from "recharts";
import { DashboardPayload } from "../types/api";
import { ConfidenceBadge, GroundDecisionBadge, formatTimeShort } from "../components/Badges";

interface Props {
  data: DashboardPayload;
  selectedGroundId: string;
  onSelectGround: (groundId: string) => void;
  durationHours: number;
  onChangeDuration: (hours: number) => void;
  intervalMinutes: number;
  onChangeInterval: (mins: number) => void;
}

export const BestPracticeTimePage: React.FC<Props> = ({
  data,
  selectedGroundId,
  onSelectGround,
  durationHours,
  onChangeDuration,
  intervalMinutes,
  onChangeInterval,
}) => {
  const plan = data.practice_plans?.[selectedGroundId] || Object.values(data.practice_plans || {})[0];

  if (!plan) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
        No practice-time plan available.
      </div>
    );
  }

  const lineData = plan.hourly_timeline.map((pt) => ({
    hour: `${pt.hour_local}:00`,
    pm25: pt.predicted_pm25,
    pm10: pt.predicted_pm10,
    aqi: pt.predicted_aqi,
    decision: pt.decision,
  }));

  const histData = (plan.historical_pattern?.hourly_stats || []).map((h) => ({
    hour: `${h.hour_local}:00`,
    pm25_median: h.pm25_median,
    pm25_p25: h.pm25_p25,
    pm25_p75: h.pm25_p75,
    pm10_median: h.pm10_median,
    count: h.count,
  }));

  const hasHistPoints = histData.some((h) => h.pm25_median !== null || h.pm10_median !== null);

  return (
    <div className="space-y-6">
      {/* Controls & Daylight Header */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            Section B: Best Practice Time (Daylight Window)
          </h2>
          <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-600">
            <span className="inline-flex items-center gap-1">
              <Sun className="w-3.5 h-3.5 text-amber-500" />
              Daylight: {formatTimeShort(plan.daylight.sunrise)} – {formatTimeShort(plan.daylight.sunset)}
              {plan.daylight.is_fallback ? " (6 AM–6 PM fallback)" : " (Open-Meteo sunrise/sunset)"}
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs">
          <select
            value={plan.ground_id}
            onChange={(e) => onSelectGround(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
          >
            {data.grounds.map((g) => (
              <option key={g.ground_id} value={g.ground_id}>
                {g.name}
              </option>
            ))}
          </select>

          <select
            value={durationHours}
            onChange={(e) => onChangeDuration(Number(e.target.value))}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
          >
            <option value={1}>1 hour session</option>
            <option value={2}>2 hour session</option>
            <option value={3}>3 hour session</option>
          </select>

          <select
            value={intervalMinutes}
            onChange={(e) => onChangeInterval(Number(e.target.value))}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
          >
            <option value={30}>30 min intervals</option>
            <option value={60}>60 min intervals</option>
          </select>
        </div>
      </div>

      {/* Horizontal Daylight Timeline */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <h3 className="text-sm font-semibold text-slate-900 mb-3">
          Hourly Daylight Air-Quality Timeline ({plan.ground_name})
        </h3>
        <div className="grid grid-cols-4 sm:grid-cols-6 md:grid-cols-13 gap-1.5">
          {plan.hourly_timeline.map((pt) => {
            const color =
              pt.decision === "SUITABLE"
                ? "bg-emerald-50 border-emerald-300 text-emerald-900"
                : pt.decision === "CAUTION"
                ? "bg-amber-50 border-amber-300 text-amber-900"
                : pt.decision === "POSTPONE"
                ? "bg-rose-50 border-rose-300 text-rose-900"
                : "bg-slate-100 border-slate-200 text-slate-600";
            return (
              <div key={pt.hour_local} className={`p-2 rounded-lg border text-center ${color}`}>
                <div className="text-[11px] font-bold">{pt.hour_local}:00</div>
                <div className="text-xs font-semibold mt-0.5">
                  {pt.predicted_aqi !== null ? `AQI ${Math.round(pt.predicted_aqi)}` : "—"}
                </div>
                <div className="text-[10px] opacity-80">
                  {pt.predicted_pm25 !== null ? `${pt.predicted_pm25} µg` : "No data"}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Ranked Windows: BEST / SECOND-BEST / UNSUITABLE */}
      {plan.no_reliable_window ? (
        <div className="bg-rose-50 border border-rose-200 rounded-xl p-5 flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
          <div>
            <h3 className="text-sm font-bold text-rose-900">
              NO RELIABLE WINDOW AVAILABLE — {plan.overall_recommendation}
            </h3>
            <p className="text-xs text-rose-800 mt-1">
              No daylight {durationHours}-hour window meets air-quality and freshness criteria for{" "}
              {plan.ground_name}. Postpone outdoor practice or check another ground.
            </p>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {plan.best_window && (
            <div className="bg-white rounded-xl border-2 border-emerald-300 p-5 shadow-sm space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wide text-emerald-700">
                  Best Time Window
                </span>
                <GroundDecisionBadge decision={plan.best_window.decision} />
              </div>
              <div className="text-lg font-bold text-slate-900 flex items-center gap-2">
                <Clock className="w-4 h-4 text-emerald-600" />
                {formatTimeShort(plan.best_window.start)} – {formatTimeShort(plan.best_window.end)}
              </div>
              <div className="text-xs text-slate-600">
                Predicted AQI: <strong>{plan.best_window.predicted_aqi}</strong> ({plan.best_window.aqi_category}) ·
                PM2.5: <strong>{plan.best_window.predicted_pm25 ?? "—"}</strong> ·
                PM10: <strong>{plan.best_window.predicted_pm10 ?? "—"}</strong> µg/m³ · Trend:{" "}
                <strong>{plan.best_window.expected_trend}</strong>
              </div>
              <div className="flex items-center gap-2 pt-1">
                <ConfidenceBadge
                  level={plan.best_window.confidence_level}
                  score={plan.best_window.confidence_score}
                />
                <span className="text-[11px] px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                  {plan.best_window.classification}
                </span>
              </div>
              <p className="text-xs text-slate-700 pt-1">{plan.best_window.explanation}</p>
            </div>
          )}

          {plan.second_best_window && (
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wide text-slate-500">
                  Second-Best Time Window
                </span>
                <GroundDecisionBadge decision={plan.second_best_window.decision} />
              </div>
              <div className="text-lg font-bold text-slate-900 flex items-center gap-2">
                <Clock className="w-4 h-4 text-slate-500" />
                {formatTimeShort(plan.second_best_window.start)} – {formatTimeShort(plan.second_best_window.end)}
              </div>
              <div className="text-xs text-slate-600">
                Predicted AQI: <strong>{plan.second_best_window.predicted_aqi}</strong> (
                {plan.second_best_window.aqi_category}) · Trend:{" "}
                <strong>{plan.second_best_window.expected_trend}</strong>
              </div>
              <p className="text-xs text-slate-700 pt-1">{plan.second_best_window.explanation}</p>
            </div>
          )}
        </div>
      )}

      {/* Charts: Predicted Daylight PM2.5/PM10 + Historical Hourly Pattern */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">
            Predicted Daylight PM2.5 & PM10
          </h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={lineData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="hour" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} unit=" µg" />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="pm25" name="PM2.5 (µg/m³)" stroke="#059669" strokeWidth={2.5} />
                <Line type="monotone" dataKey="pm10" name="PM10 (µg/m³)" stroke="#475569" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900 mb-1">
            Historical Hourly Pollution Distribution (P25 / Median / P75)
          </h3>
          <p className="text-xs text-slate-500 mb-3">
            {plan.historical_pattern?.total_observations
              ? `Based on ${plan.historical_pattern.total_observations} real station observation(s).`
              : "No historical hourly observations available yet."}
          </p>
          {hasHistPoints ? (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={histData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="hour" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} unit=" µg" />
                  <Tooltip />
                  <Legend />
                  <Area type="monotone" dataKey="pm25_p75" name="PM2.5 P75" stroke="none" fill="#d1fae5" />
                  <Line type="monotone" dataKey="pm25_median" name="PM2.5 Median" stroke="#059669" strokeWidth={2} />
                  <Line type="monotone" dataKey="pm10_median" name="PM10 Median" stroke="#64748b" strokeWidth={1.5} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-60 flex items-center justify-center bg-slate-50 rounded-lg border border-dashed border-slate-200 text-xs text-slate-500 p-4 text-center">
              Insufficient historical hourly observations to plot distributions. Data accumulates automatically via EventBridge.
            </div>
          )}
        </div>
      </div>

      {/* Unsuitable Windows + Detailed Explanation */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">
            Unsuitable Time Windows ({plan.unsuitable_windows.length})
          </h3>
          {plan.unsuitable_windows.length === 0 ? (
            <p className="text-xs text-slate-500">All evaluated daylight windows are viable.</p>
          ) : (
            <div className="space-y-2 max-h-56 overflow-y-auto text-xs">
              {plan.unsuitable_windows.map((w, idx) => (
                <div key={idx} className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 flex items-center justify-between gap-2">
                  <div>
                    <span className="font-semibold text-slate-800">
                      {formatTimeShort(w.start)} – {formatTimeShort(w.end)}
                    </span>
                    <div className="text-slate-500">{w.explanation}</div>
                  </div>
                  <GroundDecisionBadge decision={w.decision} />
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3 text-xs text-slate-700">
          <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
            <Info className="w-4 h-4 text-emerald-600" />
            Explanation & Provenance
          </h3>
          <div>
            <strong>Weather influence:</strong> {plan.explanation_details.weather_influence}
          </div>
          <div>
            <strong>ML Forecasting Model:</strong>{" "}
            {plan.explanation_details.ml_model_trained
              ? "Trained Joblib model active"
              : "Not yet trained (using historical-pattern / dispersion baseline)"}
          </div>
          {plan.explanation_details.historical_support?.length ? (
            <div>
              <strong>Historical pattern check:</strong>{" "}
              {plan.explanation_details.historical_support.join(" ")}
            </div>
          ) : null}
          {plan.explanation_details.uncertainty_notes?.length ? (
            <div>
              <strong>Remaining uncertainty:</strong>
              <ul className="list-disc pl-4 mt-1 space-y-0.5 text-amber-800">
                {plan.explanation_details.uncertainty_notes.map((u, i) => (
                  <li key={i}>{u}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
};
