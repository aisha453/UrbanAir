export type AgeGroup = "adult" | "child" | "elderly";
export type MaskType = "none" | "surgical" | "n95";

export interface HouseholdMember {
  name: string;
  age_group: AgeGroup;
  asthma: boolean;
  knee_pain: boolean;
  max_walk_m: number;
}

export interface HouseholdProfile {
  city: string;
  default_origin: string | null;
  has_car: boolean;
  has_n95: boolean;
  members: HouseholdMember[];
}

export interface ChoreographRequest {
  prompt: string;
  city?: string;
  origin?: string;
  destination?: string;
  departure_hour?: number;
  use_saved_household?: boolean;
}

export interface MemberDose {
  member_name: string;
  dose_ug: number;
}

export interface LegResult {
  label: string;
  mode: string;
  mask: MaskType;
  duration_min: number;
  distance_km: number;
  corridor_pm25: number;
  dose_by_member: MemberDose[];
}

export interface RoutineCard {
  id: "baseline" | "low_dose_swap" | "low_emission_swap";
  title: string;
  summary: string;
  departure_time: string;
  total_duration_min: number;
  total_dose_ug: number;
  dose_by_member: MemberDose[];
  dose_reduction_pct: number;
  tailpipe_co2_g: number;
  tailpipe_pm25_g: number;
  co2_avoided_g: number;
  pm25_avoided_g: number;
  legs: LegResult[];
  tags: string[];
}

export interface HourlyPoint {
  hour: number;
  time_label: string;
  pm25_ug_m3: number;
  boundary_layer_m: number;
  inversion_risk: "high" | "moderate" | "low";
}

export interface ParsedConstraints {
  city: string;
  first_leg_km: number;
  second_leg_km: number;
  departure_hour: number;
  departure_minute: number;
  flexible_second_leg: boolean;
  has_car: boolean;
  metro_walk_m: number;
  members: HouseholdMember[];
}

export interface ChoreographResponse {
  city: string;
  parsed_constraints: ParsedConstraints;
  llm_provider_used: string;
  hourly_curve: HourlyPoint[];
  cards: RoutineCard[];
  explanation: string;
}

export interface CommitTripRequest {
  routine_id: "baseline" | "low_dose_swap" | "low_emission_swap";
  title: string;
  baseline_dose_ug: number;
  chosen_dose_ug: number;
  co2_avoided_g: number;
  pm25_avoided_g: number;
}

export interface TripLogItem {
  id: number;
  routine_id: string;
  title: string;
  dose_avoided_ug: number;
  co2_avoided_g: number;
  pm25_avoided_g: number;
  created_at: string;
}

export interface TripSummaryResponse {
  days: number;
  trips_count: number;
  total_dose_avoided_ug: number;
  total_co2_avoided_g: number;
  total_pm25_avoided_g: number;
  recent_trips: TripLogItem[];
}

export type RouteTravelMode = "car" | "pedestrian" | "bicycle";

export interface PlaceSuggestion {
  id: string;
  label: string;
  address: string;
  lat: number;
  lon: number;
}

export interface OptimizeRouteRequest {
  origin: string;
  destination: string;
  origin_lat?: number;
  origin_lon?: number;
  dest_lat?: number;
  dest_lon?: number;
  travel_mode: RouteTravelMode;
  past_days: number;
  has_n95: boolean;
  ac_recirculate: boolean;
  use_saved_household?: boolean;
  members?: HouseholdMember[];
}

export interface TrafficSegment {
  start_index: number;
  end_index: number;
  delay_seconds: number;
  magnitude: number;
  category: string;
  effective_speed_kmh: number | null;
}

export interface GuidanceStep {
  offset_m: number;
  travel_time_s: number;
  lat: number;
  lon: number;
  message: string;
  street: string | null;
}

export interface RouteAirStats {
  current_us_aqi: number;
  current_pm25: number;
  avg_us_aqi_past_n_days: number;
  avg_pm25_past_n_days: number;
  avg_pm10_past_n_days: number;
  avg_no2_past_n_days: number;
  max_sample_aqi: number;
  peak_lat: number;
  peak_lon: number;
  sampled_points: number;
}

export interface CandidateRoute {
  route_id: string;
  label: string;
  is_optimal: boolean;
  distance_km: number;
  travel_time_min: number;
  traffic_delay_min: number;
  traffic_length_km: number;
  departure_time: string | null;
  arrival_time: string | null;
  coordinates: [number, number][];
  traffic_segments: TrafficSegment[];
  instructions: GuidanceStep[];
  air: RouteAirStats;
  inhaled_dose_ug: number;
  dose_by_member: MemberDose[];
  health_traffic_score: number;
  source: "tomtom" | "osrm_fallback";
}

export interface OptimizeRouteResponse {
  origin: PlaceSuggestion;
  destination: PlaceSuggestion;
  travel_mode: RouteTravelMode;
  past_days: number;
  optimal_route_id: string;
  ai_provider_used: string;
  summary_text: string;
  routes: CandidateRoute[];
}
