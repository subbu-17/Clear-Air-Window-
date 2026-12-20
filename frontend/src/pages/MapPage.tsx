import React, { useEffect, useRef } from "react";
import L from "leaflet";
import { DashboardPayload } from "../types/api";
import { FreshnessBadge, formatAge } from "../components/Badges";

interface Props {
  data: DashboardPayload;
  selectedGroundId: string;
  onSelectGround: (groundId: string) => void;
}

export const MapPage: React.FC<Props> = ({ data, selectedGroundId, onSelectGround }) => {
  const mapRef = useRef<HTMLDivElement | null>(null);
  const leafletMapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  const selectedGround =
    data.grounds.find((g) => g.ground_id === selectedGroundId) || data.grounds[0];
  const selectedEstimate = data.estimates.find((e) => e.ground_id === selectedGround?.ground_id);

  useEffect(() => {
    if (!mapRef.current || leafletMapRef.current) return;
    const map = L.map(mapRef.current).setView([11.02, 77.0], 12);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);
    leafletMapRef.current = map;
    layerGroupRef.current = L.layerGroup().addTo(map);

    return () => {
      map.remove();
      leafletMapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = leafletMapRef.current;
    const group = layerGroupRef.current;
    if (!map || !group) return;
    group.clearLayers();

    // Draw ground-to-station lines for selected ground
    if (selectedGround && selectedEstimate) {
      selectedEstimate.nearby_stations.forEach((st) => {
        L.polyline(
          [
            [selectedGround.latitude, selectedGround.longitude],
            [st.latitude, st.longitude],
          ],
          { color: "#64748b", weight: 1.5, dashArray: "4 4", opacity: 0.7 }
        ).addTo(group);
      });
    }

    // Station markers colored by freshness
    data.stations.forEach((st) => {
      const color =
        st.freshness === "Fresh"
          ? "#10b981"
          : st.freshness === "Aging"
          ? "#f59e0b"
          : "#ef4444";

      L.circleMarker([st.latitude, st.longitude], {
        radius: 8,
        color: "#ffffff",
        weight: 2,
        fillColor: color,
        fillOpacity: 0.9,
      })
        .bindPopup(
          `<strong>${st.station_name}</strong><br/>Source: ${st.source}${st.is_mock ? " (MOCK)" : ""}<br/>Freshness: ${st.freshness} (${formatAge(st.age_minutes)})<br/>PM2.5: ${st.pollutants?.pm25 ?? "—"} µg/m³`
        )
        .addTo(group);
    });

    // Cricket ground markers
    data.grounds.forEach((g) => {
      const isSelected = g.ground_id === selectedGround?.ground_id;
      const marker = L.circleMarker([g.latitude, g.longitude], {
        radius: isSelected ? 11 : 8,
        color: isSelected ? "#0f172a" : "#1e293b",
        weight: isSelected ? 3 : 2,
        fillColor: "#2563eb",
        fillOpacity: 0.95,
      })
        .bindPopup(`<strong>${g.name}</strong><br/>${g.city}, ${g.state}<br/>OSM: ${g.osm_id || g.source}`)
        .on("click", () => onSelectGround(g.ground_id));
      marker.addTo(group);
    });

    if (selectedGround) {
      map.setView([selectedGround.latitude, selectedGround.longitude], 12);
    }
  }, [data, selectedGround, selectedEstimate, onSelectGround]);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
      <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 overflow-hidden shadow-sm">
        <div ref={mapRef} className="h-[480px] w-full" />
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
        <div>
          <label className="block text-xs font-medium text-slate-500 mb-1">Selected Cricket Ground</label>
          <select
            value={selectedGround?.ground_id || ""}
            onChange={(e) => onSelectGround(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          >
            {data.grounds.map((g) => (
              <option key={g.ground_id} value={g.ground_id}>
                {g.name}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap gap-3 text-xs text-slate-600 border-y border-slate-100 py-2.5">
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-blue-600 inline-block" /> Cricket Ground
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-emerald-500 inline-block" /> Fresh Station
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-amber-500 inline-block" /> Aging
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-rose-500 inline-block" /> Stale
          </span>
        </div>

        <div>
          <h3 className="text-sm font-semibold text-slate-900 mb-2">
            Nearby Stations ({selectedEstimate?.nearby_stations.length || 0})
          </h3>
          {selectedEstimate?.nearby_stations.length ? (
            <div className="space-y-2 max-h-72 overflow-y-auto">
              {selectedEstimate.nearby_stations.map((st) => (
                <div key={st.station_id} className="p-2.5 rounded-lg border border-slate-200 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-800">{st.station_name}</span>
                    <FreshnessBadge freshness={st.freshness} />
                  </div>
                  <div className="mt-1 text-slate-500 flex justify-between">
                    <span>{st.distance_km.toFixed(1)} km · {formatAge(st.age_minutes)}</span>
                    <span>Quality: {(st.quality_score * 100).toFixed(0)}%</span>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-500">
              No monitoring stations reported within {data.thresholds.search_radius_km} km.
            </p>
          )}
        </div>
      </div>
    </div>
  );
};
