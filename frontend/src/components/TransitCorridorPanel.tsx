"use client";

import React from "react";
import type { CorridorReliability } from "../types/civicpulse";
import {
  formatBoroughName,
  formatHeadwayGap,
  formatPercent,
  gradeBadgeClass,
} from "../lib/formatters";

interface TransitCorridorPanelProps {
  corridors: CorridorReliability[];
}

export function TransitCorridorPanel({ corridors }: TransitCorridorPanelProps) {
  return (
    <section
      aria-labelledby="transit-corridors-heading"
      className="panel"
    >
      <div className="panel-header">
        <div>
          <h2 id="transit-corridors-heading">MTA Bus Corridor Reliability</h2>
          <p className="panel-subtitle">
            Headway bunching ratios, p95 gaps, and excess passenger wait times across Staten Island and outer-borough routes.
          </p>
        </div>
        <span className="pill">{corridors.length} corridors</span>
      </div>

      <div className="table-scroll" role="region" aria-label="MTA bus corridor metrics" tabIndex={0}>
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Route</th>
              <th scope="col">Borough</th>
              <th scope="col">Avg Headway</th>
              <th scope="col">p95 Gap</th>
              <th scope="col">Bunching</th>
              <th scope="col">Excess Wait</th>
              <th scope="col">Grade</th>
            </tr>
          </thead>
          <tbody>
            {corridors.map((c) => (
              <tr key={c.route_id}>
                <td>
                  <strong>{c.route_id}</strong>
                  <span className="muted-block">{c.corridor_name}</span>
                </td>
                <td>{formatBoroughName(c.borough)}</td>
                <td>{formatHeadwayGap(c.avg_actual_headway_min, c.avg_scheduled_headway_min)}</td>
                <td>{c.p95_actual_headway_min.toFixed(1)}m</td>
                <td>{formatPercent(c.bunching_ratio)}</td>
                <td>+{c.excess_wait_min.toFixed(1)}m</td>
                <td>
                  <span className={`badge ${gradeBadgeClass(c.reliability_grade)}`}>
                    Grade {c.reliability_grade}
                  </span>
                </td>
              </tr>
            ))}
            {corridors.length === 0 && (
              <tr>
                <td colSpan={7} className="empty-cell">
                  No MTA corridor telemetry available for this borough.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
