import React, { useState } from "react";
import { Search, Plus } from "lucide-react";
import { DashboardPayload } from "../types/api";
import { ConfidenceBadge, FreshnessBadge, GroundDecisionBadge, formatTimeShort } from "../components/Badges";

interface Props {
  data: DashboardPayload;
  onAddGround: () => void;
  onSelectGround: (groundId: string) => void;
}

export const ComparisonPage: React.FC<Props> = ({ data, onAddGround, onSelectGround }) => {
  const [query, setQuery] = useState("");

  const decisions = (data.ground_decisions || []).filter((gd) =>
    gd.ground_name.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Section A: Ground Suitability Decision</h2>
          <p className="text-xs text-slate-500">
            Current ground-level air-quality suitability based strictly on fresh nearby observations and confidence.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="relative min-w-[200px]">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search cricket grounds..."
              className="w-full pl-9 pr-3 py-2 text-sm bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
            />
          </div>
          <button
            onClick={onAddGround}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700"
          >
            <Plus className="w-4 h-4" />
            Add Ground
          </button>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-x-auto">
        <table className="w-full text-left border-collapse text-sm">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
              <th className="py-3 px-4">Ground</th>
              <th className="py-3 px-4">Ground Decision</th>
              <th className="py-3 px-4">Current Est. AQI / PM</th>
              <th className="py-3 px-4">Nearest Station</th>
              <th className="py-3 px-4">Last Observation</th>
              <th className="py-3 px-4">Stations (Fresh / Total)</th>
              <th className="py-3 px-4">Confidence</th>
              <th className="py-3 px-4">Decision Reason</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {decisions.map((gd) => (
              <tr
                key={gd.ground_id}
                onClick={() => onSelectGround(gd.ground_id)}
                className="hover:bg-slate-50 cursor-pointer align-top"
              >
                <td className="py-3 px-4">
                  <div className="font-semibold text-slate-900">{gd.ground_name}</div>
                  <div className="text-[11px] text-slate-500">{gd.classification}</div>
                </td>
                <td className="py-3 px-4">
                  <GroundDecisionBadge decision={gd.decision} />
                </td>
                <td className="py-3 px-4">
                  {gd.estimated_aqi !== null ? (
                    <div>
                      <span className="font-semibold text-slate-900">AQI {gd.estimated_aqi}</span>{" "}
                      <span className="text-xs text-slate-500">({gd.aqi_category})</span>
                      <div className="text-xs text-slate-500">
                        PM2.5: {gd.pm25 ?? "—"} · PM10: {gd.pm10 ?? "—"} µg/m³
                      </div>
                    </div>
                  ) : (
                    <span className="text-xs text-slate-500">Unavailable</span>
                  )}
                </td>
                <td className="py-3 px-4">
                  {gd.nearest_station_name ? (
                    <div>
                      <div className="text-xs font-medium text-slate-800">{gd.nearest_station_name}</div>
                      <div className="text-xs text-slate-500">
                        {gd.nearest_station_distance_km?.toFixed(1) ?? "—"} km away
                      </div>
                    </div>
                  ) : (
                    <span className="text-xs text-slate-400">None within radius</span>
                  )}
                </td>
                <td className="py-3 px-4">
                  <div className="flex flex-col gap-1 items-start">
                    <FreshnessBadge freshness={gd.freshness} />
                    <span className="text-xs text-slate-500">
                      {gd.last_observation_at ? formatTimeShort(gd.last_observation_at) : "—"}
                    </span>
                  </div>
                </td>
                <td className="py-3 px-4 text-xs text-slate-700">
                  {gd.fresh_stations} fresh / {gd.stations_considered} considered
                </td>
                <td className="py-3 px-4">
                  <ConfidenceBadge level={gd.confidence_level} score={gd.confidence_score} />
                </td>
                <td className="py-3 px-4 text-xs text-slate-600 max-w-xs">
                  {gd.reasons[0] || "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
