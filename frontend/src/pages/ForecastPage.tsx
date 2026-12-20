import React from "react";
import {
  ResponsiveContainer,
  ComposedChart,
  Line,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend,
} from "recharts";
import { DashboardPayload } from "../types/api";
import { formatTimeShort } from "../components/Badges";

interface Props {
  data: DashboardPayload;
  selectedGroundId: string;
  onSelectGround: (groundId: string) => void;
}

export const ForecastPage: React.FC<Props> = ({ data, selectedGroundId, onSelectGround }) => {
  const ground = data.grounds.find((g) => g.ground_id === selectedGroundId) || data.grounds[0];
  const estimate = data.estimates.find((e) => e.ground_id === ground?.ground_id);
  const forecast = ground ? data.forecasts[ground.ground_id] : undefined;

  const chartData = [
    ...(estimate && estimate.pm25 !== null
      ? [
          {
            time: "Now (Est.)",
            pm25: estimate.pm25,
            pm10: estimate.pm10,
            pm25Range: [estimate.pm25, estimate.pm25],
          },
        ]
      : []),
    ...(forecast?.points || []).map((p) => ({
      time: formatTimeShort(p.target_time),
      pm25: p.predicted_pm25,
      pm10: p.predicted_pm10,
      lower_pm25: p.lower_pm25,
      upper_pm25: p.upper_pm25,
      aqi: p.predicted_aqi,
      category: p.aqi_category,
    })),
  ];

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">PM2.5 & PM10 Pollution Forecast</h2>
          <p className="text-xs text-slate-500 mt-0.5">{forecast?.notice || "Select a ground to inspect forecast."}</p>
        </div>
        <select
          value={ground?.ground_id || ""}
          onChange={(e) => onSelectGround(e.target.value)}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        >
          {data.grounds.map((g) => (
            <option key={g.ground_id} value={g.ground_id}>
              {g.name}
            </option>
          ))}
        </select>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">
            6-Hour Trend & Uncertainty Bounds
          </h3>
          {chartData.length > 0 ? (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="time" tick={{ fontSize: 12 }} />
                  <YAxis tick={{ fontSize: 12 }} unit=" µg" />
                  <Tooltip />
                  <Legend />
                  <Area type="monotone" dataKey="upper_pm25" name="PM2.5 Upper Bound" stroke="none" fill="#d1fae5" fillOpacity={0.5} />
                  <Line type="monotone" dataKey="pm25" name="PM2.5 (µg/m³)" stroke="#059669" strokeWidth={2.5} dot={{ r: 4 }} />
                  <Line type="monotone" dataKey="pm10" name="PM10 (µg/m³)" stroke="#475569" strokeWidth={2} dot={{ r: 3 }} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-72 flex items-center justify-center bg-slate-50 rounded-lg border border-dashed border-slate-200 text-sm text-slate-500">
              Forecasting unavailable: no baseline observations for this ground.
            </div>
          )}
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
          <h3 className="text-sm font-semibold text-slate-900">Model & Evaluation Status</h3>
          <div className="text-xs space-y-2 text-slate-700">
            <div className="flex justify-between py-1.5 border-b border-slate-100">
              <span className="text-slate-500">ML Model Trained</span>
              <span className="font-semibold">
                {forecast?.ml_model_trained ? "Yes (Joblib)" : "No (Persistence Baseline)"}
              </span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-slate-100">
              <span className="text-slate-500">Model Version</span>
              <span className="font-mono">{forecast?.model_version || "—"}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-slate-100">
              <span className="text-slate-500">Data Classification</span>
              <span className="font-medium">Model prediction</span>
            </div>
          </div>

          {!forecast?.ml_model_trained && (
            <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800">
              Per Clear Air Window safety rules, ML models are not trained on fabricated data. Run{" "}
              <code className="font-mono">python clear_air/ml/train.py</code> once EventBridge collects
              &ge; 48 real historical observations.
            </div>
          )}

          {forecast?.points.length ? (
            <div className="space-y-1.5 pt-2">
              <h4 className="text-xs font-semibold text-slate-700">Hourly Windows</h4>
              {forecast.points.map((p) => (
                <div key={p.horizon_hours} className="flex items-center justify-between text-xs py-1 border-b border-slate-100">
                  <span className="text-slate-600">+{p.horizon_hours}h ({formatTimeShort(p.target_time)})</span>
                  <span className="font-medium text-slate-900">
                    PM2.5: {p.predicted_pm25 ?? "—"} · AQI: {p.predicted_aqi ?? "—"} ({p.aqi_category})
                  </span>
                </div>
              ))}
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
};
