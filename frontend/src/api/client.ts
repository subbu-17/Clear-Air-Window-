import { DashboardPayload, Ground } from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");
const API_TOKEN = import.meta.env.VITE_API_AUTH_TOKEN || "";

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init?.headers as Record<string, string> | undefined),
  };
  if (API_TOKEN) {
    headers["Authorization"] = `Bearer ${API_TOKEN}`;
  }
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export function fetchDashboard(
  city?: string,
  durationHours = 2,
  intervalMinutes = 30
): Promise<DashboardPayload> {
  const params = new URLSearchParams();
  if (city) params.set("city", city);
  params.set("duration_hours", String(durationHours));
  params.set("interval_minutes", String(intervalMinutes));
  return apiFetch<DashboardPayload>(`/api/dashboard?${params.toString()}`);
}

export function triggerCollection(): Promise<unknown> {
  return apiFetch("/api/collect", { method: "POST" });
}

export function toggleMockData(enable: boolean): Promise<{ mock_enabled: boolean; observations_loaded: number }> {
  return apiFetch(`/api/dev/mock?enable=${enable}`, { method: "POST" });
}

export function createGround(payload: {
  name: string;
  latitude: number;
  longitude: number;
  city: string;
  state: string;
  sport_verified: boolean;
  source?: string;
}): Promise<Ground> {
  return apiFetch<Ground>("/api/grounds", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function discoverOsmGrounds(): Promise<{
  candidates: Array<{
    osm_id: string;
    name: string;
    latitude: number;
    longitude: number;
    sport: string;
    sport_verified: boolean;
  }>;
}> {
  return apiFetch("/api/grounds/discover");
}
