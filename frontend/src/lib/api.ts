import { auth } from "./firebase";
import type {
  ChoreographRequest,
  ChoreographResponse,
  CommitTripRequest,
  HouseholdProfile,
  OptimizeRouteRequest,
  OptimizeRouteResponse,
  PlaceSuggestion,
  TripLogItem,
  TripSummaryResponse,
} from "../types/api";

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const user = auth?.currentUser;
  if (!user) {
    throw new Error("Not signed in");
  }

  const doFetch = async (forceRefresh: boolean) => {
    const token = await user.getIdToken(forceRefresh);
    return fetch(`${BASE_URL}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
        ...(init.headers || {}),
      },
    });
  };

  let resp = await doFetch(false);
  if (resp.status === 401) {
    resp = await doFetch(true);
  }
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ detail: resp.statusText }));
    const msg = Array.isArray(err.detail)
      ? err.detail.map((d: { msg?: string }) => d.msg || "Invalid input").join("; ")
      : typeof err.detail === "string"
        ? err.detail
        : `Something went wrong (error ${resp.status}).`;
    throw new Error(msg);
  }
  return (await resp.json()) as T;
}

export const api = {
  getHousehold: () => request<HouseholdProfile>("/api/me/household"),
  saveHousehold: (profile: HouseholdProfile) =>
    request<HouseholdProfile>("/api/me/household", {
      method: "PUT",
      body: JSON.stringify(profile),
    }),
  choreograph: (payload: ChoreographRequest) =>
    request<ChoreographResponse>("/api/choreograph", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  commitTrip: (payload: CommitTripRequest) =>
    request<TripLogItem>("/api/trips/commit", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getTripSummary: (days = 7) => request<TripSummaryResponse>(`/api/trips/summary?days=${days}`),
  autocompletePlaces: (q: string) =>
    request<PlaceSuggestion[]>(`/api/places/autocomplete?q=${encodeURIComponent(q)}`),
  optimizeRoute: (payload: OptimizeRouteRequest) =>
    request<OptimizeRouteResponse>("/api/routes/optimize", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
