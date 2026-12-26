export type UserRole = "user" | "admin";

export interface AuthUser {
  id: number;
  username: string;
  role: UserRole;
}

export interface AppMeta {
  app_name: string;
  brand_name: string;
  version: string;
  allowed_extensions: string[];
  max_upload_mb: number;
  model_name: string;
  tracker_name: string;
  ocr_engine: string;
  anpr_mode: string;
  plate_model_loaded: boolean;
  ffmpeg_available: boolean;
  frame_skip: number;
  process_width: number;
  public_registration_enabled: boolean;
  default_speed_limit_kmh: number;
  fine_amounts: Record<string, number>;
}

export interface JobAlert {
  type: string;
  severity?: "INFO" | "WARNING" | "CRITICAL" | string;
  message: string;
}

export interface FineRecord {
  id?: number;
  username?: string;
  filename?: string;
  track_id: number;
  vehicle_type: string;
  plate: string;
  plate_confidence?: number;
  speed_kmh: number;
  speed_limit: number;
  fine_amount: number;
  status: "PENDING_REVIEW" | "APPROVED" | "UNPAID" | "PAID" | "DISPUTED" | "DISMISSED" | string;
  created_at?: string;
  job_id?: string | null;
  has_evidence?: boolean;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  remarks?: string;
}

export interface JobSummary {
  job_id: string;
  frames_processed: number;
  total_detections: {
    Car: number;
    Motorcycle: number;
    Bus: number;
    Truck: number;
  };
  class_breakdown?: Record<string, number>;
  avg_speed_kmh: number;
  entries: number;
  exits: number;
  congestion_level: "LOW" | "MODERATE" | "HIGH" | string;
  lighting_mode: "DAY" | "NIGHT" | string;
  duplicate_events: string[];
  alerts: JobAlert[];
  detected_plates: Record<string, string>;
  fines: FineRecord[];
  total_fine_amount: number;
  download_url: string;
  report_url: string;
}

export interface JobRecord {
  job_id: string;
  username: string;
  original_filename: string;
  status: "QUEUED" | "RUNNING" | "COMPLETED" | "FAILED" | string;
  progress: number;
  stage: string;
  error_message?: string | null;
  summary?: JobSummary | null;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface AnalyticsOverview {
  total_analyses: number;
  total_vehicles: number;
  avg_speed_kmh: number | null;
  total_entries: number;
  total_exits: number;
  total_plates: number;
  total_alerts: number;
  total_fines_records: number;
  total_fine_amount: number;
  pending_reviews: number;
  active_operators: number | null;
  failed_jobs: number;
  vehicle_distribution: Record<string, number>;
  congestion_distribution: Record<string, number>;
  alert_categories: Record<string, number>;
  recent_alerts: Array<{
    log_id: number;
    filename: string;
    type: string;
    severity: string;
    message: string;
    created_at: string;
  }>;
  history_series: Array<{
    label: string;
    filename: string;
    vehicles: number;
    avg_speed: number;
    entries: number;
    exits: number;
    alerts: number;
  }>;
}

export interface PlateRecord {
  log_id: number;
  username: string;
  filename: string;
  track_id: string;
  plate: string;
  created_at: string;
}

export interface AdminUserRecord {
  id: number;
  serial_no: number;
  username: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  total_runs: number;
}

export interface DetectionLogRecord {
  id: number;
  job_id?: string | null;
  username: string;
  filename: string;
  cars: number;
  motorcycles: number;
  buses: number;
  trucks: number;
  avg_speed: number;
  entries: number;
  exits: number;
  congestion_level: string;
  lighting_mode: string;
  duplicate_count: number;
  plates: Record<string, string>;
  alerts: JobAlert[];
  total_fines: number;
  created_at: string;
}

export interface SystemHealth {
  api_status: string;
  db_status: string;
  yolo_loaded: boolean;
  ocr_loaded: boolean;
  plate_model_loaded: boolean;
  ffmpeg_available: boolean;
  jobs: Record<string, number>;
  artifacts_storage_bytes: number;
  http_requests_total: number;
  last_job_fps: number;
  version: string;
}

export interface JobConfigPayload {
  speed_limit_kmh?: number;
  flow_direction?: "DOWN" | "UP" | "AUTO" | "ANY";
  plate_region?: "IN" | "PH" | "GENERIC";
  alert_persistence_frames?: number;
  min_track_age?: number;
  pixels_per_meter?: number;
  roi_polygon?: number[][];
  counting_line?: number[][];
  homography_src?: number[][];
  homography_dst?: number[][];
}
