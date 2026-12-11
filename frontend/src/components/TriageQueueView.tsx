"use client";

import React, { useState } from "react";
import type { Role, TriageQueueItem } from "../types/civicpulse";
import { canExportSanitizedReport, canViewTriageQueue } from "../lib/rbac";
import { buildPiiSafeCsv } from "../lib/piiSafeExport";
import { formatBbl, formatBoroughName } from "../lib/formatters";

interface TriageQueueViewProps {
  role: Role;
  items: TriageQueueItem[];
}

export function TriageQueueView({ role, items }: TriageQueueViewProps) {
  const [selectedCategory, setSelectedCategory] = useState<string>("ALL");
  const [exportStatus, setExportStatus] = useState<string>("");

  const allowedView = canViewTriageQueue(role);
  const allowedExport = canExportSanitizedReport(role);

  const visibleItems =
    selectedCategory === "ALL"
      ? items
      : items.filter((item) => item.category === selectedCategory);

  function handleSanitizedCsvDownload() {
    if (!allowedExport) {
      return;
    }
    const flatRows = visibleItems.map((item) => ({
      triage_id: item.triage_id,
      category: item.category,
      urgency: item.urgency,
      priority_score: item.priority_score,
      borough: item.borough,
      community_district: item.community_district,
      bbl: item.bbl ?? "",
      route_id: item.route_id ?? "",
      summary: item.summary,
      recommended_action: item.recommended_action,
    }));
    const csv = buildPiiSafeCsv(flatRows);
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "civicpulse_triage_sanitized.csv";
    link.click();
    URL.revokeObjectURL(url);
    setExportStatus(`Exported ${flatRows.length} PII-sanitized triage rows.`);
  }

  return (
    <section aria-labelledby="triage-queue-heading" className="panel">
      <div className="panel-header">
        <div>
          <h2 id="triage-queue-heading">Nonprofit Intake Triage Queue</h2>
          <p className="panel-subtitle">
            Prioritized outreach queue for legal-aid, tenant advocacy, and Staten Island mutual-aid caseworkers.
          </p>
        </div>
        <div className="toolbar" role="group" aria-label="Triage queue controls">
          <label htmlFor="triage-category-filter" className="sr-only">
            Filter triage queue by category
          </label>
          <select
            id="triage-category-filter"
            value={selectedCategory}
            onChange={(e) => setSelectedCategory(e.target.value)}
            disabled={!allowedView}
          >
            <option value="ALL">All Categories</option>
            <option value="HOUSING_ENFORCEMENT">Housing Enforcement</option>
            <option value="DISTRICT_SURGE">District 311 Surge</option>
            <option value="TRANSIT_BOTTLENECK">Transit Bottleneck</option>
          </select>

          <button
            type="button"
            className="primary-button"
            disabled={!allowedExport || visibleItems.length === 0}
            onClick={handleSanitizedCsvDownload}
          >
            Export PII-Safe CSV
          </button>
        </div>
      </div>

      {exportStatus && (
        <p role="status" aria-live="polite" className="status-banner">
          {exportStatus}
        </p>
      )}

      {!allowedView ? (
        <div role="alert" className="rbac-notice">
          <strong>Access restricted ({role}):</strong> Switch to a Nonprofit Caseworker or Org Admin
          session to inspect the prioritized intake queue and download PII-redacted casework reports.
        </div>
      ) : (
        <ol className="triage-list" aria-label="Prioritized nonprofit triage items">
          {visibleItems.map((item) => (
            <li key={item.triage_id} className="triage-item" tabIndex={0}>
              <div className="alert-card-top">
                <div>
                  <span className="pill">{item.category.replace("_", " ")}</span>{" "}
                  <strong>
                    {formatBoroughName(item.borough)} · {item.community_district}
                  </strong>
                  {item.bbl && (
                    <span className="muted-inline"> · BBL {formatBbl(item.bbl)}</span>
                  )}
                  {item.route_id && (
                    <span className="muted-inline"> · Route {item.route_id}</span>
                  )}
                </div>
                <span className="badge badge-high">
                  {item.urgency} ({item.priority_score.toFixed(1)})
                </span>
              </div>
              <p className="triage-summary">{item.summary}</p>
              <p className="triage-action">
                <strong>Next step:</strong> {item.recommended_action}
              </p>
            </li>
          ))}
          {visibleItems.length === 0 && (
            <li className="empty-cell">No triage items match the selected category.</li>
          )}
        </ol>
      )}
    </section>
  );
}
