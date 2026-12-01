export type VerificationDecision = "pending_verification" | "verified" | "rejected" | "needs_review";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: string;
  permissions: string[];
}

export interface IncidentItem {
  id: string;
  title: string;
  disaster_type: string;
  description: string;
  status: string;
  severity: string;
  center_lat: number | null;
  center_lon: number | null;
  aoi_geojson: Record<string, unknown> | null;
  is_demonstration: boolean;
  created_at: string;
  updated_at: string;
}

export interface EvidenceItem {
  id: string;
  incident_id: string;
  filename: string;
  media_type: string;
  mime_type: string;
  sha256: string;
  size_bytes: number;
  processed_path: string | null;
  extracted_metadata: Record<string, unknown>;
  gnss_lat: number | null;
  gnss_lon: number | null;
  altitude_m: number | null;
  camera_roll_deg: number | null;
  camera_pitch_deg: number | null;
  camera_yaw_deg: number | null;
  is_demonstration: boolean;
  uploaded_at: string;
}

export interface SurvivorCandidateItem {
  id: string;
  incident_id: string;
  source_file: string;
  detection_ids: string[];
  tracking_ids: string[];
  group_size: number;
  is_rooftop: boolean;
  is_flood_isolated: boolean;
  surrounded_by_water: boolean;
  inaccessible_location: boolean;
  near_damaged_building: boolean;
  thermal_anomaly_present: boolean;
  latitude: number | null;
  longitude: number | null;
  uncertainty_meters: number | null;
  confidence: number;
  contextual_summary: string;
  recommended_response: string;
  verification_priority: string;
  verification_status: VerificationDecision;
  visual_evidence_path: string | null;
  terminology_label: string;
  created_at: string;
}

export interface SatelliteDatasetItem {
  id: string;
  dataset_name: string;
  sensor_type: string;
  acquisition_start: string | null;
  acquisition_end: string | null;
  cloud_coverage_pct: number | null;
  is_sar_preferred: boolean;
  is_demonstration_data: boolean;
  source_attribution: string;
  limitations: string[];
  before_image_path: string | null;
  after_image_path: string | null;
  overlay_raster_path: string | null;
  created_at: string;
}

export interface FloodAssessmentItem {
  id: string;
  satellite_dataset_id: string | null;
  estimated_area_sq_km: number;
  projected_crs: string;
  resolution_meters: number;
  uncertainty_pct: number;
  flood_geojson: GeoJSON.Geometry | null;
  exposed_structures_count: number;
  isolated_locations_count: number;
  elevation_context: Record<string, unknown>;
  assessed_at: string;
}

export interface DamageAssessmentItem {
  id: string;
  structure_id: string | null;
  damage_category: string;
  confidence: number;
  latitude: number | null;
  longitude: number | null;
  source_imagery: string;
  evidence_thumbnail_path: string | null;
  verification_status: VerificationDecision;
  notes: string;
  assessed_at: string;
}

export interface RouteAssessmentItem {
  id: string;
  origin_label: string;
  destination_label: string;
  destination_type: string;
  distance_km: number | null;
  estimated_travel_minutes: number | null;
  route_geojson: GeoJSON.Geometry | null;
  known_hazards: string[];
  flood_intersection_count: number;
  road_closures_detected: number;
  data_freshness: string;
  accessibility_confidence: number;
  operationally_accessible: boolean;
  verification_status: VerificationDecision;
  route_source: string;
  assessed_at: string;
}

export interface ResourceRecommendationItem {
  id: string;
  resource_id: string | null;
  resource_type: string;
  recommended_quantity: number;
  target_sector: string;
  target_lat: number | null;
  target_lon: number | null;
  priority_rank: number;
  rationale: string;
  approval_status: VerificationDecision;
  created_at: string;
}

export interface RiskAssessmentItem {
  id: string;
  numerical_score: number;
  risk_level: string;
  calculation_method: string;
  input_evidence: Record<string, unknown>;
  factor_breakdown: Record<string, number>;
  confidence: number;
  explanation: string;
  human_verification_status: VerificationDecision;
  assessed_at: string;
}

export interface AgentSpecItem {
  agent_id: string;
  agent_name: string;
  responsibility: string;
  dependencies: string[];
  allowed_tools: string[];
}

export interface AgentTraceItem {
  id: string;
  execution_id: string;
  agent_id: string;
  agent_name: string;
  responsibility: string;
  status: string;
  dependencies: string[];
  tool_calls: Record<string, unknown>[];
  input_summary: Record<string, unknown>;
  output_summary: Record<string, unknown>;
  duration_ms: number;
  retries: number;
  validation_failures: string[];
  evidence_references: string[];
  confidence: number | null;
  started_at: string;
  completed_at: string | null;
}

export interface AlertItem {
  id: string;
  incident_id?: string;
  alert_type: string;
  severity: string;
  title: string;
  message: string;
  acknowledged: boolean;
  created_at: string;
}

export interface GeoIntelligencePayload {
  affected_area_sq_km: number | null;
  projected_crs: string;
  exposed_buildings_count: number;
  exposed_roads_count: number;
  isolated_survivors_count: number;
  nearby_hospitals: Array<{
    id: string;
    name: string;
    latitude: number;
    longitude: number;
    distance_km: number;
    flood_exposed: boolean;
  }>;
  nearby_shelters: Array<{
    id: string;
    name: string;
    latitude: number;
    longitude: number;
    distance_km: number;
    flood_exposed: boolean;
  }>;
  spatial_intersections: Array<Record<string, unknown>>;
  mean_location_uncertainty_m: number | null;
  geojson_feature_collection: GeoJSON.FeatureCollection;
}

export interface OverviewPayload {
  active_incidents_count: number;
  total_incidents_count: number;
  has_demonstration_data: boolean;
  severity_distribution: Record<string, number>;
  potential_survivors_count: number;
  raw_detections_count: number;
  verification_distribution: Record<string, number>;
  total_flood_extent_sq_km: number;
  damage_statistics: Record<string, number>;
  available_resource_units: number;
  resources: Array<{
    id: string;
    name: string;
    resource_type: string;
    quantity_available: number;
    unit: string;
    status: string;
  }>;
  incidents: IncidentItem[];
  critical_alerts: AlertItem[];
  recent_agent_executions: Array<{
    id: string;
    execution_id: string;
    incident_id: string;
    agent_id: string;
    agent_name: string;
    status: string;
    duration_ms: number;
    started_at: string;
  }>;
  processing_jobs: Array<{
    id: string;
    incident_id: string;
    job_type: string;
    status: string;
    progress_pct: number;
    error_message: string | null;
    created_at: string;
  }>;
  recent_reports: Array<{
    id: string;
    incident_id: string;
    report_type: string;
    executive_summary: string;
    created_at: string;
  }>;
  latest_risk: {
    incident_id: string;
    numerical_score: number;
    risk_level: string;
    human_verification_status: string;
  } | null;
}
