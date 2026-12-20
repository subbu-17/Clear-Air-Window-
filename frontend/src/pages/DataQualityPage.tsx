import React from "react";
import { RefreshCw } from "lucide-react";
import { DashboardPayload } from "../types/api";
import { FreshnessBadge, formatAge } from "../components/Badges";

interface Props {
  data: DashboardPayload;
  onRefreshCollection: () => void;
  collecting: boolean;
}

export const DataQualityPage: React.FC<Props> = ({ data, onRefreshCollection, collecting }) => {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Data Quality & Provider Diagnostics</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Transparent audit of external providers, station freshness, missing pollutants, and statistical anomalies.
          </p>
        </div>
        <button
          onClick={onRefreshCollection}
          disabled={collecting}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-900 text-white text-xs font-medium hover:bg-slate-800 disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${collecting ? "animate-spin" : ""}`} />
          {collecting ? "Collecting..." : "Run Collection Now"}
        </button>
      </div>

      {/* Provider Health */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {data.provider_health.length === 0 ? (
          <div className="col-span-3 bg-white rounded-xl border border-slate-200 p-5 text-xs text-slate-500">
            No provider collection runs recorded yet. Click "Run Collection Now" or configure EventBridge.
          </div>
        ) : (
          data.provider_health.map((ph) => {
            const badgeStyle: Record<string, string> = {
              SUCCESS: "bg-emerald-50 text-emerald-700 border-emerald-200",
              PARTIAL_DATA: "bg-amber-50 text-amber-700 border-amber-200",
              EMPTY_DATASET: "bg-slate-100 text-slate-700 border-slate-300",
              TIMEOUT: "bg-rose-50 text-rose-700 border-rose-200",
              AUTHENTICATION_ERROR: "bg-rose-50 text-rose-700 border-rose-200",
              RATE_LIMITED: "bg-amber-50 text-amber-800 border-amber-200",
              SERVICE_UNAVAILABLE: "bg-rose-50 text-rose-700 border-rose-200",
              CONFIGURATION_ERROR: "bg-slate-100 text-slate-600 border-slate-200",
            };
            const showCounts =
              ph.status === "SUCCESS" ||
              ph.status === "PARTIAL_DATA" ||
              ph.status === "EMPTY_DATASET" ||
              ph.status === "ok";

            return (
              <div key={ph.provider} className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-slate-900 uppercase">{ph.provider}</span>
                  <span
                    className={`text-[11px] font-semibold px-2 py-0.5 rounded-full border ${
                      badgeStyle[ph.status] || "bg-slate-100 text-slate-700 border-slate-200"
                    }`}
                  >
                    {ph.status}
                  </span>
                </div>

                {showCounts ? (
                  <div className="mt-2 text-xs text-slate-600">
                    Stations: {ph.stations_returned} · Observations: {ph.observations_returned}
                    {ph.response_time_ms != null && (
                      <span className="text-slate-400"> · {Math.round(ph.response_time_ms)}ms</span>
                    )}
                  </div>
                ) : (
                  <div className="mt-2 text-xs text-slate-500">
                    Retrieval failed — station counts not inferred as zero.
                  </div>
                )}

                {ph.last_success_at && (
                  <div className="mt-1 text-[11px] text-slate-500">
                    Last success: {new Date(ph.last_success_at).toLocaleString()}
                  </div>
                )}

                {ph.last_error && (
                  <div className="mt-2 text-[11px] text-amber-800 bg-amber-50 p-2 rounded">
                    {ph.last_error}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* Station Audit Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-x-auto">
        <table className="w-full text-left border-collapse text-xs">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50 font-semibold text-slate-600">
              <th className="py-3 px-4">Station</th>
              <th className="py-3 px-4">Source</th>
              <th className="py-3 px-4">Freshness</th>
              <th className="py-3 px-4">Observed</th>
              <th className="py-3 px-4">PM2.5 / PM10 / NO2</th>
              <th className="py-3 px-4">Quality Score</th>
              <th className="py-3 px-4">Flags</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.stations.length === 0 ? (
              <tr>
                <td colSpan={7} className="py-6 text-center text-slate-500">
                  No station observations in store.
                </td>
              </tr>
            ) : (
              data.stations.map((st) => (
                <tr key={st.station_id}>
                  <td className="py-3 px-4 font-medium text-slate-900">
                    {st.station_name}
                    {st.is_mock && (
                      <span className="ml-1.5 px-1.5 py-0.5 rounded bg-purple-100 text-purple-700 text-[10px] font-semibold">
                        MOCK
                      </span>
                    )}
                  </td>
                  <td className="py-3 px-4 text-slate-600">{st.source}</td>
                  <td className="py-3 px-4">
                    <FreshnessBadge freshness={st.freshness} />
                  </td>
                  <td className="py-3 px-4 text-slate-600">{formatAge(st.age_minutes)}</td>
                  <td className="py-3 px-4 text-slate-700">
                    {st.pollutants?.pm25 ?? "—"} / {st.pollutants?.pm10 ?? "—"} / {st.pollutants?.no2 ?? "—"}
                  </td>
                  <td className="py-3 px-4 font-semibold">{(st.quality_score * 100).toFixed(0)}%</td>
                  <td className="py-3 px-4">
                    {st.anomaly_flagged ? (
                      <span className="px-2 py-0.5 rounded bg-rose-50 text-rose-700 font-medium">
                        Anomaly Flagged
                      </span>
                    ) : (
                      <span className="text-slate-400">Normal</span>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
