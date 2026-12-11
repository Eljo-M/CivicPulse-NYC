import type {
  Borough,
  ChronicBuildingCluster,
  CorridorReliability,
  DistrictHotspot,
  TriageQueueItem,
} from "../types/civicpulse";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

async function apiFetch<T>(path: string, token?: string): Promise<T> {
  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, {
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`CivicPulse API ${res.status}: ${detail}`);
  }
  return (await res.json()) as T;
}

export async function fetchDistrictHotspots(borough?: Borough): Promise<DistrictHotspot[]> {
  const qs = borough ? `?borough=${encodeURIComponent(borough)}` : "";
  return apiFetch<DistrictHotspot[]>(`/api/v1/hotspots${qs}`);
}

export async function fetchChronicBuildings(
  borough?: Borough
): Promise<ChronicBuildingCluster[]> {
  const qs = borough ? `?borough=${encodeURIComponent(borough)}` : "";
  return apiFetch<ChronicBuildingCluster[]>(`/api/v1/housing/chronic-buildings${qs}`);
}

export async function fetchTransitCorridors(
  borough?: Borough
): Promise<CorridorReliability[]> {
  const qs = borough ? `?borough=${encodeURIComponent(borough)}` : "";
  return apiFetch<CorridorReliability[]>(`/api/v1/transit/corridors${qs}`);
}

export async function fetchTriageQueue(
  token: string,
  borough?: Borough
): Promise<TriageQueueItem[]> {
  const qs = borough ? `?borough=${encodeURIComponent(borough)}` : "";
  return apiFetch<TriageQueueItem[]>(`/api/v1/triage/queue${qs}`, token);
}
