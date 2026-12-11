"use client";

import React from "react";
import type { DistrictHotspot } from "../types/civicpulse";
import { formatBoroughName, severityBadgeClass } from "../lib/formatters";

interface BoroughOverviewProps {
  hotspots: DistrictHotspot[];
  selectedDistrict: string | null;
  onSelectDistrict: (cd: string) => void;
}

export function BoroughOverview({
  hotspots,
  selectedDistrict,
  onSelectDistrict,
}: BoroughOverviewProps) {
  return (
    <section
      aria-labelledby="district-hotspots-heading"
      className="panel"
    >
      <div className="panel-header">
        <div>
          <h2 id="district-hotspots-heading">Community District Bottlenecks (7d / 30d)</h2>
          <p className="panel-subtitle">
            Rolling 311 heat/water, street flooding, sanitation, and open Class C HPD surge scores.
          </p>
        </div>
        <span className="pill" aria-live="polite">
          {hotspots.length} districts tracked
        </span>
      </div>

      <div className="table-scroll" role="region" aria-label="Community District hotspot table" tabIndex={0}>
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">District</th>
              <th scope="col">Borough</th>
              <th scope="col">7d / 30d 311</th>
              <th scope="col">Open Heat/Water</th>
              <th scope="col">Class C HPD</th>
              <th scope="col">Surge</th>
              <th scope="col">Score</th>
            </tr>
          </thead>
          <tbody>
            {hotspots.map((item) => {
              const isSelected = selectedDistrict === item.community_district;
              return (
                <tr
                  key={item.community_district}
                  className={isSelected ? "row-selected" : undefined}
                >
                  <td>
                    <button
                      type="button"
                      className="link-button"
                      aria-pressed={isSelected}
                      onClick={() => onSelectDistrict(item.community_district)}
                    >
                      <strong>{item.community_district}</strong>
                      <span className="muted-block">{item.district_label}</span>
                    </button>
                  </td>
                  <td>{formatBoroughName(item.borough)}</td>
                  <td>
                    {item.requests_7d} / {item.requests_30d}
                  </td>
                  <td>{item.open_heat_water_7d}</td>
                  <td>{item.open_class_c_violations}</td>
                  <td>{item.surge_ratio.toFixed(2)}x</td>
                  <td>
                    <span className={`badge ${severityBadgeClass(item.severity_tier)}`}>
                      {item.hotspot_score.toFixed(1)} · {item.severity_tier}
                    </span>
                  </td>
                </tr>
              );
            })}
            {hotspots.length === 0 && (
              <tr>
                <td colSpan={7} className="empty-cell">
                  No Community District hotspots match the active filter.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
