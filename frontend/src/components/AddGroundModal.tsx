import React, { useState } from "react";
import { X, Search } from "lucide-react";
import { createGround, discoverOsmGrounds } from "../api/client";

interface Props {
  open: boolean;
  onClose: () => void;
  onCreated: () => void;
}

export const AddGroundModal: React.FC<Props> = ({ open, onClose, onCreated }) => {
  const [name, setName] = useState("");
  const [latitude, setLatitude] = useState("11.0277");
  const [longitude, setLongitude] = useState("77.0274");
  const [city, setCity] = useState("Coimbatore");
  const [state, setState] = useState("Tamil Nadu");
  const [sportVerified, setSportVerified] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [discovering, setDiscovering] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [candidates, setCandidates] = useState<
    Array<{ osm_id: string; name: string; latitude: number; longitude: number; sport: string; sport_verified: boolean }>
  >([]);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await createGround({
        name,
        latitude: parseFloat(latitude),
        longitude: parseFloat(longitude),
        city,
        state,
        sport_verified: sportVerified,
        source: "manual",
      });
      onCreated();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add ground");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDiscover = async () => {
    setDiscovering(true);
    setError(null);
    try {
      const res = await discoverOsmGrounds();
      setCandidates(res.candidates || []);
      if (!res.candidates?.length) {
        setError("Overpass returned no new tagged cricket pitches in bbox; enter coordinates manually.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "OSM discovery failed");
    } finally {
      setDiscovering(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
      <div className="bg-white rounded-xl shadow-xl border border-slate-200 max-w-lg w-full p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold text-slate-900">Add Cricket Ground</h2>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="mb-4">
          <button
            type="button"
            onClick={handleDiscover}
            disabled={discovering}
            className="inline-flex items-center gap-2 text-xs font-medium px-3 py-1.5 rounded-lg border border-slate-300 text-slate-700 hover:bg-slate-50"
          >
            <Search className="w-3.5 h-3.5" />
            {discovering ? "Querying OpenStreetMap..." : "Discover via OpenStreetMap Overpass"}
          </button>
          {candidates.length > 0 && (
            <div className="mt-2 max-h-32 overflow-y-auto border border-slate-200 rounded-lg divide-y text-xs">
              {candidates.map((c) => (
                <button
                  key={c.osm_id}
                  type="button"
                  onClick={() => {
                    setName(c.name);
                    setLatitude(String(c.latitude));
                    setLongitude(String(c.longitude));
                    setSportVerified(c.sport_verified);
                  }}
                  className="w-full text-left px-3 py-2 hover:bg-slate-50 flex justify-between"
                >
                  <span className="font-medium text-slate-800">{c.name}</span>
                  <span className="text-slate-500">
                    {c.latitude.toFixed(4)}, {c.longitude.toFixed(4)}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>

        {error && (
          <div className="mb-3 p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3 text-sm">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Ground Name</label>
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. PSGIMS Cricket Ground"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Latitude</label>
              <input
                required
                type="number"
                step="any"
                value={latitude}
                onChange={(e) => setLatitude(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Longitude</label>
              <input
                required
                type="number"
                step="any"
                value={longitude}
                onChange={(e) => setLongitude(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">City</label>
              <input
                required
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">State</label>
              <input
                required
                value={state}
                onChange={(e) => setState(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-700 pt-1">
            <input
              type="checkbox"
              checked={sportVerified}
              onChange={(e) => setSportVerified(e.target.checked)}
              className="rounded border-slate-300"
            />
            Confirmed as suitable for cricket practice
          </label>
          <div className="flex justify-end gap-2 pt-3">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-lg border border-slate-300 text-slate-700 text-sm hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-4 py-2 rounded-lg bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-50"
            >
              {submitting ? "Saving..." : "Save Ground"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
