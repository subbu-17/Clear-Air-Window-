import React from "react";
import { ConfidenceLevel, FreshnessStatus, GroundDecisionType, RecommendationDecision } from "../types/api";

export const GroundDecisionBadge: React.FC<{ decision: GroundDecisionType }> = ({ decision }) => {
  const styles: Record<GroundDecisionType, string> = {
    SUITABLE: "bg-emerald-50 text-emerald-700 border-emerald-200",
    CAUTION: "bg-amber-50 text-amber-700 border-amber-200",
    POSTPONE: "bg-rose-50 text-rose-700 border-rose-200",
    "INSUFFICIENT DATA": "bg-slate-100 text-slate-700 border-slate-300",
  };
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${styles[decision]}`}>
      {decision}
    </span>
  );
};

export const DecisionBadge: React.FC<{ decision: RecommendationDecision }> = ({ decision }) => {
  const styles: Record<RecommendationDecision, string> = {
    RECOMMENDED: "bg-emerald-50 text-emerald-700 border-emerald-200",
    CAUTION: "bg-amber-50 text-amber-700 border-amber-200",
    POSTPONE: "bg-rose-50 text-rose-700 border-rose-200",
  };
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${styles[decision]}`}>
      {decision}
    </span>
  );
};

export const FreshnessBadge: React.FC<{ freshness: FreshnessStatus }> = ({ freshness }) => {
  const styles: Record<FreshnessStatus, string> = {
    Fresh: "bg-emerald-50 text-emerald-700 border-emerald-200",
    Aging: "bg-amber-50 text-amber-700 border-amber-200",
    Stale: "bg-rose-50 text-rose-700 border-rose-200",
    Unavailable: "bg-slate-100 text-slate-600 border-slate-200",
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium border ${styles[freshness]}`}>
      {freshness}
    </span>
  );
};

export const ConfidenceBadge: React.FC<{ level: ConfidenceLevel; score?: number }> = ({ level, score }) => {
  const styles: Record<ConfidenceLevel, string> = {
    High: "bg-emerald-50 text-emerald-700 border-emerald-200",
    Medium: "bg-amber-50 text-amber-700 border-amber-200",
    Low: "bg-rose-50 text-rose-700 border-rose-200",
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium border ${styles[level]}`}>
      {level} Confidence{score !== undefined ? ` (${Math.round(score * 100)}%)` : ""}
    </span>
  );
};

export function formatAge(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return "Unknown";
  if (minutes < 60) return `${Math.round(minutes)}m ago`;
  const hrs = Math.floor(minutes / 60);
  const rem = Math.round(minutes % 60);
  return `${hrs}h ${rem}m ago`;
}

export function formatTimeShort(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  } catch {
    return iso;
  }
}
