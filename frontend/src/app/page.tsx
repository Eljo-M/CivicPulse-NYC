"use client";

import React, { useEffect, useState } from "react";
import { BoroughOverview } from "../components/BoroughOverview";
import { ChronicBuildingAlerts } from "../components/ChronicBuildingAlerts";
import { TransitCorridorPanel } from "../components/TransitCorridorPanel";
import { TriageQueueView } from "../components/TriageQueueView";
import {
  fetchChronicBuildings,
  fetchDistrictHotspots,
  fetchTransitCorridors,
} from "../lib/api";
import type {
  Borough,
  ChronicBuildingCluster,
  CorridorReliability,
  DistrictHotspot,
  Role,
  TriageQueueItem,
} from "../types/civicpulse";

const BOROUGHS: Array<{ label: string; value: Borough | "" }> = [
  { label: "All NYC Boroughs", value: "" },
  { label: "Staten Island", value: "STATEN ISLAND" },
  { label: "Brooklyn", value: "BROOKLYN" },
  { label: "Bronx", value: "BRONX" },
  { label: "Queens", value: "QUEENS" },
  { label: "Manhattan", value: "MANHATTAN" },
];

export default function DashboardPage() {
  const [borough, setBorough] = useState<Borough | "">("STATEN ISLAND");
  const [role, setRole] = useState<Role>("nonprofit_caseworker");
  const [selectedDistrict, setSelectedDistrict] = useState<string | null>(null);
  const [hotspots, setHotspots] = useState<DistrictHotspot[]>([]);
  const [clusters, setClusters] = useState<ChronicBuildingCluster[]>([]);
  const [corridors, setCorridors] = useState<CorridorReliability[]>([]);
  const [triageItems, setTriageItems] = useState<TriageQueueItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const filter = borough === "" ? undefined : borough;

    Promise.all([
      fetchDistrictHotspots(filter),
      fetchChronicBuildings(filter),
      fetchTransitCorridors(filter),
    ])
      .then(([hs, cl, co]) => {
        if (!active) return;
        setHotspots(hs);
        setClusters(cl);
        setCorridors(co);
        setTriageItems(
          cl.slice(0, 6).map((b) => ({
            triage_id: `TRIAGE-BBL-${b.bbl}`,
            category: "HOUSING_ENFORCEMENT",
            borough: b.borough,
            community_district: b.community_district,
            bbl: b.bbl,
            priority_score: b.risk_score,
            urgency: b.risk_score >= 80 ? "IMMEDIATE" : "HIGH",
            summary: `${b.building_address} (${b.landlord_entity}): ${b.open_violations} open HPD violations (${b.class_c_count} Class C).`,
            recommended_action: `Assign housing caseworker for tenant outreach referencing BBL ${b.bbl}.`,
            supporting_count: b.open_violations + b.related_311_count,
            created_at: b.latest_inspection ?? new Date().toISOString(),
          }))
        );
        setError(null);
      })
      .catch((err: Error) => {
        if (!active) return;
        setError(err.message);
      });

    return () => {
      active = false;
    };
  }, [borough]);

  return (
    <main id="main-dashboard" className="container">
      <header className="hero">
        <div>
          <h1>CivicPulse-NYC</h1>
          <p className="panel-subtitle">
            Staten Island &amp; NYC Nonprofit 311, Housing &amp; Transit Bottleneck Tracker
          </p>
        </div>

        <div className="controls">
          <label htmlFor="borough-filter">Borough</label>
          <select
            id="borough-filter"
            value={borough}
            onChange={(e) => {
              setBorough(e.target.value as Borough | "");
              setSelectedDistrict(null);
            }}
          >
            {BOROUGHS.map((b) => (
              <option key={b.label} value={b.value}>
                {b.label}
              </option>
            ))}
          </select>

          <label htmlFor="role-selector">RBAC Role</label>
          <select
            id="role-selector"
            value={role}
            onChange={(e) => setRole(e.target.value as Role)}
          >
            <option value="public_viewer">Public Viewer</option>
            <option value="nonprofit_caseworker">Nonprofit Caseworker</option>
            <option value="org_admin">Org Admin</option>
          </select>
        </div>
      </header>

      {error && (
        <div role="alert" className="rbac-notice">
          Unable to reach CivicPulse API: {error}
        </div>
      )}

      <BoroughOverview
        hotspots={hotspots}
        selectedDistrict={selectedDistrict}
        onSelectDistrict={(cd) =>
          setSelectedDistrict((prev) => (prev === cd ? null : cd))
        }
      />

      <div className="grid-two">
        <ChronicBuildingAlerts
          clusters={
            selectedDistrict
              ? clusters.filter((c) => c.community_district === selectedDistrict)
              : clusters
          }
        />
        <TransitCorridorPanel corridors={corridors} />
      </div>

      <TriageQueueView role={role} items={triageItems} />
    </main>
  );
}
