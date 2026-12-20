import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  CheckSquare,
  Clock,
  Database,
  LayoutDashboard,
  Map as MapIcon,
  RefreshCw,
  Wind,
} from "lucide-react";
import { fetchDashboard, toggleMockData, triggerCollection } from "./api/client";
import { AddGroundModal } from "./components/AddGroundModal";
import { BestPracticeTimePage } from "./pages/BestPracticeTimePage";
import { ComparisonPage } from "./pages/ComparisonPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DataQualityPage } from "./pages/DataQualityPage";
import { ForecastPage } from "./pages/ForecastPage";
import { MapPage } from "./pages/MapPage";
import { RecommendationPage } from "./pages/RecommendationPage";
import { DashboardPayload } from "./types/api";

const TABS = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "comparison", label: "Ground Decision", icon: BarChart3 },
  { id: "practice_time", label: "Best Practice Time", icon: Clock },
  { id: "map", label: "Interactive Map", icon: MapIcon },
  { id: "forecast", label: "Forecast", icon: Activity },
  { id: "recommendation", label: "Recommendation", icon: CheckSquare },
  { id: "quality", label: "Data Quality", icon: Database },
];

export function App() {
  const [activeTab, setActiveTab] = useState("dashboard");
  const [data, setData] = useState<DashboardPayload | null>(null);
  const [selectedGroundId, setSelectedGroundId] = useState("G001");
  const [durationHours, setDurationHours] = useState(2);
  const [intervalMinutes, setIntervalMinutes] = useState(30);
  const [loading, setLoading] = useState(true);
  const [collecting, setCollecting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [addOpen, setAddOpen] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      const payload = await fetchDashboard(undefined, durationHours, intervalMinutes);
      setData(payload);
      if (payload.grounds.length && !payload.grounds.some((g) => g.ground_id === selectedGroundId)) {
        setSelectedGroundId(payload.grounds[0].ground_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard data");
    } finally {
      setLoading(false);
    }
  }, [selectedGroundId, durationHours, intervalMinutes]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCollect = async () => {
    setCollecting(true);
    try {
      await triggerCollection();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Collection failed");
    } finally {
      setCollecting(false);
    }
  };

  const handleToggleMock = async () => {
    if (!data) return;
    await toggleMockData(!data.summary.contains_mock_data);
    await load();
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      {/* Header */}
      <header className="bg-white border-b border-slate-200 sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-emerald-600 text-white flex items-center justify-center">
              <Wind className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-base font-bold text-slate-900 leading-tight">Clear Air Window</h1>
              <p className="text-[11px] text-slate-500">
                Confidence-Aware Cricket Practice Planner · Coimbatore
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {data?.summary.contains_mock_data && (
              <span className="px-2.5 py-1 rounded-full bg-purple-50 border border-purple-200 text-purple-700 text-xs font-semibold">
                MOCK DEV DATA ACTIVE
              </span>
            )}
            <button
              onClick={handleToggleMock}
              className="hidden sm:inline-flex px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              {data?.summary.contains_mock_data ? "Clear Mock Data" : "Load Mock Dev Data"}
            </button>
            <button
              onClick={load}
              className="p-2 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50"
              title="Refresh"
            >
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="max-w-7xl mx-auto px-4 sm:px-6 flex gap-1 overflow-x-auto border-t border-slate-100">
          {TABS.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center gap-1.5 px-3.5 py-2.5 text-xs font-medium border-b-2 whitespace-nowrap transition ${
                  active
                    ? "border-emerald-600 text-emerald-700"
                    : "border-transparent text-slate-600 hover:text-slate-900"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {tab.label}
              </button>
            );
          })}
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
        {loading ? (
          <div className="py-16 text-center text-sm text-slate-500">
            Loading air-quality intelligence...
          </div>
        ) : error ? (
          <div className="bg-rose-50 border border-rose-200 rounded-xl p-5 text-sm text-rose-800">
            <div className="font-semibold">Backend Connection Error</div>
            <p className="text-xs mt-1">{error}</p>
            <button
              onClick={load}
              className="mt-3 px-3 py-1.5 rounded-lg bg-rose-600 text-white text-xs font-medium"
            >
              Retry
            </button>
          </div>
        ) : data ? (
          <>
            {activeTab === "dashboard" && (
              <DashboardPage
                data={data}
                onSelectGround={setSelectedGroundId}
                onNavigate={setActiveTab}
              />
            )}
            {activeTab === "comparison" && (
              <ComparisonPage
                data={data}
                onAddGround={() => setAddOpen(true)}
                onSelectGround={(id) => {
                  setSelectedGroundId(id);
                  setActiveTab("practice_time");
                }}
              />
            )}
            {activeTab === "practice_time" && (
              <BestPracticeTimePage
                data={data}
                selectedGroundId={selectedGroundId}
                onSelectGround={setSelectedGroundId}
                durationHours={durationHours}
                onChangeDuration={setDurationHours}
                intervalMinutes={intervalMinutes}
                onChangeInterval={setIntervalMinutes}
              />
            )}
            {activeTab === "map" && (
              <MapPage
                data={data}
                selectedGroundId={selectedGroundId}
                onSelectGround={setSelectedGroundId}
              />
            )}
            {activeTab === "forecast" && (
              <ForecastPage
                data={data}
                selectedGroundId={selectedGroundId}
                onSelectGround={setSelectedGroundId}
              />
            )}
            {activeTab === "recommendation" && (
              <RecommendationPage data={data} selectedGroundId={selectedGroundId} />
            )}
            {activeTab === "quality" && (
              <DataQualityPage
                data={data}
                onRefreshCollection={handleCollect}
                collecting={collecting}
              />
            )}
          </>
        ) : null}
      </main>

      <AddGroundModal open={addOpen} onClose={() => setAddOpen(false)} onCreated={load} />
    </div>
  );
}

export default App;
