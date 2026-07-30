/* Typed fetch client for the FastAPI backend. */

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json();
}

export const get = <T>(path: string) => request<T>(path);
export const post = <T>(path: string, body?: unknown) =>
  request<T>(path, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
  });

/* ── Types mirroring backend responses ─────────────────────── */

export interface DashboardSummary {
  totalEquipment: number;
  activeRentals: number;
  overdueCount: number;
  totalCO2Tonnes: number;
  totalFuelLiters: number;
  overduePenaltyTotal: number;
  avgUtilization: number;
  alertsUnresolved: number;
  totalRentals: number;
}

export interface MapMarker {
  equipmentId: string;
  type: string | null;
  model: string | null;
  status: string;
  rentalStatus: string;
  gpsLat: number;
  gpsLng: number;
  siteLat: number | null;
  siteLng: number | null;
  deviationKm: number | null;
  siteId: string | null;
  siteCity: string | null;
  operatorAssigned: boolean;
}

export interface EquipmentItem {
  id: string;
  type: string;
  model: string;
  dailyRateInr: number;
  oemFuelRateLph: number;
  currentStatus: string;
}

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
}

export interface RentalRecord {
  id: string;
  equipment_id: string;
  site_id: string | null;
  operator_id: string | null;
  operator_assigned: boolean;
  checkout_date: string | null;
  expected_return_date: string | null;
  actual_return_date: string | null;
  rental_days: number;
  status: string;
  checkout_method: string;
  engine_hours_per_day: number;
  idle_hours_per_day: number;
  utilization_pct: number;
  fuel_consumed_total_liters: number;
  fuel_rate_lph_actual: number;
  fuel_efficiency_ratio: number;
  daily_rate_inr: number;
  total_cost_inr: number;
  overdue_days: number;
  overdue_penalty_inr: number;
  co2_emission_kg: number;
  gps_deviation_km: number | null;
  vibration_avg_mms: number;
  equipment_type?: string;
  model?: string;
  site_city?: string;
  project_type?: string;
}

export interface EquipmentDetail extends EquipmentItem {
  stats: {
    rentalCount: number;
    totalRevenueInr: number;
    totalCo2Kg: number;
    avgUtilizationPct: number;
  };
  rentalHistory: RentalRecord[];
  anomalies: AnomalyRecord[];
}

export interface AlertRecord {
  id: string;
  rental_id: string;
  alert_type: string;
  severity: "low" | "medium" | "high" | "critical";
  message: string;
  trigger_date: string | null;
  is_resolved: boolean;
  resolved_date: string | null;
  equipment_id?: string;
  site_id?: string | null;
}

export interface AnomalyRecord {
  id: string;
  equipment_id: string;
  anomaly_type: string;
  severity: number;
  description: string;
  detected_at: string | null;
  is_acknowledged: boolean;
  features_json: string;
  equipment_type?: string;
  model?: string;
}

export interface UsageAnalytics {
  rentalCount: number;
  avgEngineHrs: number;
  avgIdleHrs: number;
  avgUtilization: number;
  fuelConsumedTotal: number;
  topIdlers: UsageEntry[];
  topPerformers: UsageEntry[];
}

export interface UsageEntry {
  equipmentId: string;
  type: string | null;
  siteId: string | null;
  siteCity: string | null;
  utilizationPct: number;
  engineHoursPerDay: number;
  idleHoursPerDay: number;
  idleCostEstimateInr: number;
}

export interface FuelEntry {
  equipmentId: string;
  type: string | null;
  actualRate: number;
  oemRate: number;
  efficiencyRatio: number;
  anomalyFlag: boolean;
}

export interface OverdueRisk {
  rentalId: string;
  equipmentId: string;
  equipmentType: string | null;
  siteId: string | null;
  operatorId: string | null;
  expectedReturnDate: string | null;
  risk_pct: number;
  risk_level: "low" | "medium" | "high";
  contributing_factors: string[];
}

export interface ForecastResponse {
  siteId: string;
  city: string;
  projectType: string;
  equipmentType: string | null;
  fit: {
    params: number[];
    r_squared: number;
    weeks_of_data: number;
    avg_weekly_demand: number;
    model: string;
  } | null;
  predictions: { week_offset: number; predicted_demand: number; confidence: number }[];
  similarSites: {
    site_id: string;
    city: string;
    project_type: string;
    correlation: number;
    similarity_score: number;
    rental_count: number;
  }[];
  seasonalPattern: { week_offset: number; actual_demand: number }[];
  insufficientData: boolean;
}

export interface CarbonSummary {
  total_co2_kg: number;
  total_co2_tonnes: number;
  total_fuel_liters: number;
  avg_co2_per_rental_kg: number;
  avg_co2_per_engine_hour_kg: number;
  idle_waste_co2_kg: number;
  idle_waste_pct: number;
  green_fleet_score: number;
  car_trip_equivalent: number;
  co2_by_type: Record<string, number>;
}

export interface CarbonSite {
  site_id: string;
  city: string | null;
  project_type: string | null;
  total_co2_kg: number;
  total_fuel_liters: number;
  rental_count: number;
  avg_utilization: number;
  co2_per_rental: number;
}

export interface CarbonWastage {
  idleEmissionsKg: number;
  idleMachineCount: number;
  idleCostEstimateInr: number;
  equivalentCarTrips: number;
  potentialSavingsKg: number;
}

export type RecommendationType =
  | "rebalance_transfer"
  | "add_capacity"
  | "deploy_yard_stock"
  | "recall_idle"
  | "reduce_idle"
  | "service_inefficient_unit"
  | "prevent_overdue_penalty"
  | "investigate_deviation";

export interface RecommendationAction {
  verb: string;
  equipmentId: string | null;
  equipmentType: string | null;
  fromSiteId: string | null;
  toSiteId: string | null;
  siteId: string | null;
  distanceKm: number | null;
}

export interface SavingsLineItem {
  label: string;
  amountInr: number;
}

export interface RecommendationImpact {
  netSavingsInr: number;
  savingsBreakdown: SavingsLineItem[];
  utilizationDeltaPct: number;
  co2ReductionKg: number;
  idleHoursRecoveredPerDay: number;
  workloadReductionPct?: number;
}

export interface EvidenceMetric {
  label: string;
  value: number | string | null;
  unit: string;
  source: string;
}

export interface RecommendationEvidence {
  window: { asOf: string; days: number | null; rentalCount: number; widened: boolean };
  metrics: EvidenceMetric[];
  rentalIds: string[];
  formula: string;
  assumptions: Record<string, number>;
}

export interface Recommendation {
  id: string;
  type: RecommendationType;
  priority: "high" | "medium" | "low";
  score: number;
  title: string;
  reason: string;
  action: RecommendationAction;
  impact: RecommendationImpact;
  evidence: RecommendationEvidence;
  confidence: number;
  confidenceBasis: string;
  alsoFlagged: string[];
  generatedBy: string;
}

export interface AdvisorWindow {
  days: number | null;
  rentalCount: number;
  widened: boolean;
}

export interface AdvisorTotals {
  netSavingsInr: number;
  co2ReductionKg: number;
  recommendationCount: number;
  byPriority: { high: number; medium: number; low: number };
}

export interface AdvisorResponse {
  asOf: string | null;
  window: AdvisorWindow;
  totals: AdvisorTotals;
  totalsBeforeFilters: AdvisorTotals;
  assumptions: Record<string, number>;
  recommendations: Recommendation[];
}

export interface AdvisorSummary {
  asOf: string;
  window: AdvisorWindow;
  totals: AdvisorTotals;
  byType: Record<string, number>;
  assumptions: Record<string, number>;
  top: Recommendation[];
}

export interface SearchResponse {
  query: string;
  parsedFilters: Record<string, unknown>;
  resultCount: number;
  results: RentalRecord[];
}

export interface CheckoutResponse {
  rentalId: string;
  equipmentId: string;
  siteId: string | null;
  operatorId: string | null;
  status: string;
  checkoutDate: string;
  expectedReturnDate: string;
  dailyRateInr: number;
}

export interface CheckinResponse {
  rentalId: string;
  equipmentId: string;
  status: string;
  actualReturnDate: string;
  rentalDays: number;
  overdueDays: number;
  overduePenaltyInr: number;
  totalCostInr: number;
  returnCondition: string | null;
}
