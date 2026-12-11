import type { Borough, CorridorReliability, DistrictHotspot } from "../types/civicpulse";

const BOROUGH_SHORT: Record<Borough, string> = {
  "STATEN ISLAND": "Staten Island",
  BROOKLYN: "Brooklyn",
  BRONX: "Bronx",
  QUEENS: "Queens",
  MANHATTAN: "Manhattan",
};

export function formatBoroughName(borough: Borough): string {
  return BOROUGH_SHORT[borough] ?? borough;
}

/**
 * Format a 10-digit NYC Borough-Block-Lot (BBL) identifier into human-readable
 * segments (B-BBBBB-LLLL) without altering the underlying 10-digit canonical value.
 */
export function formatBbl(bbl: string): string {
  const digits = bbl.replace(/\D/g, "");
  if (digits.length !== 10) {
    return bbl;
  }
  return `${digits.slice(0, 1)}-${digits.slice(1, 6)}-${digits.slice(6, 10)}`;
}

export function formatPercent(ratio: number, digits = 1): string {
  if (!Number.isFinite(ratio)) {
    return "0.0%";
  }
  return `${(ratio * 100).toFixed(digits)}%`;
}

export function formatHeadwayGap(actualMin: number, scheduledMin: number): string {
  const delta = actualMin - scheduledMin;
  const sign = delta >= 0 ? "+" : "";
  return `${actualMin.toFixed(1)}m (${sign}${delta.toFixed(1)}m vs sched)`;
}

export function severityBadgeClass(tier: DistrictHotspot["severity_tier"]): string {
  switch (tier) {
    case "CRITICAL":
      return "badge-critical";
    case "HIGH":
      return "badge-high";
    case "MODERATE":
      return "badge-moderate";
    default:
      return "badge-low";
  }
}

export function gradeBadgeClass(grade: CorridorReliability["reliability_grade"]): string {
  switch (grade) {
    case "F":
      return "badge-critical";
    case "D":
      return "badge-high";
    case "C":
      return "badge-moderate";
    default:
      return "badge-low";
  }
}
