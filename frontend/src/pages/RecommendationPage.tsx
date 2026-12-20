import React from "react";
import { ShieldAlert, CheckCircle2, AlertTriangle } from "lucide-react";
import { DashboardPayload } from "../types/api";
import { ConfidenceBadge, DecisionBadge, formatTimeShort } from "../components/Badges";

interface Props {
  data: DashboardPayload;
  selectedGroundId: string;
}

export const RecommendationPage: React.FC<Props> = ({ data, selectedGroundId }) => {
  const best = data.recommendations[0];
  const alternatives = data.recommendations.slice(1);
  const focused =
    data.recommendations.find((r) => r.ground_id === selectedGroundId) || best;

  if (!focused) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
        No recommendations available. Add a cricket ground to begin.
      </div>
    );
  }

  const allPostponed = data.recommendations.every((r) => r.decision === "POSTPONE");

  return (
    <div className="space-y-6">
      {allPostponed && (
        <div className="rounded-xl bg-rose-50 border border-rose-200 p-4 flex items-start gap-3">
          <ShieldAlert className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
          <div>
            <h3 className="text-sm font-semibold text-rose-900">
              Outdoor Practice Postponement Recommended
            </h3>
            <p className="text-xs text-rose-800 mt-1">
              All monitored grounds currently either exceed safe AQI limits or lack sufficient fresh,
              reliable station evidence. Move training indoors or postpone until fresh readings improve.
            </p>
          </div>
        </div>
      )}

      {/* Primary Recommendation Card */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-4">
          <div>
            <div className="text-xs font-medium text-slate-500 uppercase tracking-wide">
              {focused.ground_id === best?.ground_id ? "Top-Ranked Option" : "Selected Ground Evaluation"}
            </div>
            <h2 className="text-xl font-bold text-slate-900 mt-1">{focused.ground_name}</h2>
            <p className="text-sm text-slate-600 mt-1">
              Suggested Window:{" "}
              <span className="font-semibold text-slate-900">
                {formatTimeShort(focused.recommended_window.start)} –{" "}
                {formatTimeShort(focused.recommended_window.end)}
              </span>{" "}
              · Score: {focused.ranking_score.toFixed(1)}/100
            </p>
          </div>
          <div className="flex flex-col items-end gap-2">
            <DecisionBadge decision={focused.decision} />
            <ConfidenceBadge level={focused.confidence} score={focused.confidence_score} />
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 pt-5">
          <div>
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5 mb-2.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-600" />
              Why This Ground Was Ranked Here
            </h3>
            <ul className="space-y-2 text-xs text-slate-700">
              {focused.reasons.map((r, i) => (
                <li key={i} className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                  {r}
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5 mb-2.5">
              <AlertTriangle className="w-4 h-4 text-amber-500" />
              Warnings & Limitations
            </h3>
            {focused.warnings.length === 0 ? (
              <p className="text-xs text-slate-500">No warnings.</p>
            ) : (
              <ul className="space-y-2 text-xs text-amber-900">
                {focused.warnings.map((w, i) => (
                  <li key={i} className="p-2.5 rounded-lg bg-amber-50/70 border border-amber-200">
                    {w}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>

      {/* Alternative Grounds */}
      {alternatives.length > 0 && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">All Ground Rankings</h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {data.recommendations.map((rec, idx) => (
              <div key={rec.ground_id} className="p-4 rounded-lg border border-slate-200 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-400">#{idx + 1}</span>
                  <DecisionBadge decision={rec.decision} />
                </div>
                <div className="font-semibold text-sm text-slate-900">{rec.ground_name}</div>
                <div className="text-xs text-slate-600">
                  Est. AQI: {rec.estimated_conditions.estimated_aqi ?? "Unavailable"} (
                  {rec.estimated_conditions.aqi_category ?? "—"})
                </div>
                <ConfidenceBadge level={rec.confidence} score={rec.confidence_score} />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
