"use client";

import React from "react";
import type { ChronicBuildingCluster } from "../types/civicpulse";
import { formatBbl, formatBoroughName } from "../lib/formatters";

interface ChronicBuildingAlertsProps {
  clusters: ChronicBuildingCluster[];
}

export function ChronicBuildingAlerts({ clusters }: ChronicBuildingAlertsProps) {
  return (
    <section
      aria-labelledby="chronic-buildings-heading"
      className="panel"
    >
      <div className="panel-header">
        <div>
          <h2 id="chronic-buildings-heading">Chronic Building &amp; Landlord Clusters</h2>
          <p className="panel-subtitle">
            Repeat HPD violations joined to 311 complaints via canonical 10-digit NYC BBL.
          </p>
        </div>
        <span className="pill">{clusters.length} flagged BBLs</span>
      </div>

      <ul className="card-list" aria-label="Flagged chronic buildings">
        {clusters.map((cluster) => (
          <li key={cluster.bbl} className="alert-card">
            <div className="alert-card-top">
              <div>
                <h3>{cluster.building_address}</h3>
                <p className="muted-line">
                  {cluster.landlord_entity} · {formatBoroughName(cluster.borough)} ({cluster.community_district})
                </p>
              </div>
              <span className="badge badge-critical" aria-label={`Risk score ${cluster.risk_score}`}>
                Risk {cluster.risk_score.toFixed(1)}
              </span>
            </div>

            <dl className="metric-grid">
              <div>
                <dt>BBL</dt>
                <dd>
                  <code>{formatBbl(cluster.bbl)}</code>
                </dd>
              </div>
              <div>
                <dt>Open HPD</dt>
                <dd>
                  {cluster.open_violations} / {cluster.total_violations}
                </dd>
              </div>
              <div>
                <dt>Class C</dt>
                <dd>{cluster.class_c_count}</dd>
              </div>
              <div>
                <dt>Linked 311</dt>
                <dd>{cluster.related_311_count}</dd>
              </div>
            </dl>
          </li>
        ))}
        {clusters.length === 0 && (
          <li className="empty-cell">No chronic building clusters found for this filter.</li>
        )}
      </ul>
    </section>
  );
}
