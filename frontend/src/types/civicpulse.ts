export type Borough =
  | "STATEN ISLAND"
  | "BROOKLYN"
  | "BRONX"
  | "QUEENS"
  | "MANHATTAN";

export type Role = "public_viewer" | "nonprofit_caseworker" | "org_admin";

export type Permission =
  | "read:public_analytics"
  | "read:triage_queue"
  | "export:sanitized_reports"
  | "write:ingest_open_data"
  | "read:audit_logs";

export interface DistrictHotspot {
  borough: Borough;
  community_district: string;
  district_label: string;
  requests_7d: number;
  requests_30d: number;
  open_heat_water_7d: number;
  flooding_sanitation_7d: number;
  open_class_c_violations: number;
  surge_ratio: number;
  hotspot_score: number;
  severity_tier: "CRITICAL" | "HIGH" | "MODERATE" | "LOW";
}

export interface ChronicBuildingCluster {
  bbl: string;
  building_address: string;
  landlord_entity: string;
  borough: Borough;
  community_district: string;
  total_violations: number;
  open_violations: number;
  class_c_count: number;
  related_311_count: number;
  risk_score: number;
  latest_inspection: string | null;
}

export interface CorridorReliability {
  route_id: string;
  corridor_name: string;
  borough: Borough;
  community_district: string;
  sample_count: number;
  avg_scheduled_headway_min: number;
  avg_actual_headway_min: number;
  p95_actual_headway_min: number;
  bunching_ratio: number;
  excess_wait_min: number;
  reliability_grade: "A" | "B" | "C" | "D" | "F";
}

export interface TriageQueueItem {
  triage_id: string;
  category: "HOUSING_ENFORCEMENT" | "DISTRICT_SURGE" | "TRANSIT_BOTTLENECK";
  borough: Borough;
  community_district: string;
  bbl?: string | null;
  route_id?: string | null;
  priority_score: number;
  urgency: "IMMEDIATE" | "HIGH" | "ELEVATED" | "MONITOR";
  summary: string;
  recommended_action: string;
  supporting_count: number;
  created_at: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  has_next: boolean;
}
