export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface StreamProfile {
  id?: number;
  kind: "main" | "sub";
  codec: string;
  resolution: string;
  fps: number;
  bitrate_kbps: number;
  rtsp_transport: string;
}

export interface PlaybackUrls {
  webrtc: string;
  hls: string;
  rtsp: string;
}

export interface Camera {
  id: number;
  organization_id: number;
  name: string;
  location: string;
  enabled: boolean;
  protocol: string;
  host: string;
  port: number;
  path: string;
  rtsp_url: string;
  username: string;
  password?: string;
  onvif_host: string;
  onvif_port: number;
  onvif_service: string;
  rtsp_transport: string;
  onvif_enabled: boolean;
  manufacturer: string;
  model: string;
  device_protocol: string;
  nvr_channel: number | null;
  status: "online" | "offline" | "unknown" | "disabled";
  last_seen: string | null;
  ptz_enabled: boolean;
  thumbnail: string | null;
  is_recording: boolean;
  recording_active: boolean;
  stream_profiles: StreamProfile[];
  ptz_presets: { id: number; name: string; token: string }[];
  playback: PlaybackUrls;
}

export interface RecordingSchedule {
  id: number;
  camera: number;
  camera_name?: string;
  mode: "off" | "continuous" | "motion" | "scheduled";
  weekly: Record<string, unknown>;
  retention_days: number;
  segment_seconds: number;
  pre_event_seconds: number;
  post_event_seconds: number;
}

export interface Recording {
  id: number;
  camera: number;
  camera_name: string;
  start: string;
  end: string | null;
  duration: number;
  size: number;
  status: number;
  has_motion: boolean;
  stream_url: string;
}

export interface VmsEvent {
  id: number;
  camera: number | null;
  camera_name: string | null;
  type: string;
  severity: "info" | "warning" | "critical";
  details: Record<string, unknown>;
  snapshot: string | null;
  clip_status?: "" | "pending" | "ready" | "failed";
  ts: string;
  acknowledged: boolean;
  ack_by_name?: string;
  cleared: boolean;
}

export interface Role {
  id: number;
  name: string;
  description: string;
  permissions: string[];
  is_system: boolean;
  user_count: number;
}

export interface AppUser {
  id: number;
  username: string;
  email: string;
  display_name: string;
  phone: string;
  role: number | null;
  role_name?: string;
  is_active: boolean;
  is_superuser: boolean;
  permissions: string[];
  password?: string;
}

// ---- Phase 2 ----
export interface AnalyticsRule {
  id: number;
  camera: number;
  camera_name?: string;
  kind: "motion" | "object" | "alpr" | "fire" | "smoke" | "tripwire" | "offline" | "external" | "object_change";
  enabled: boolean;
  config: Record<string, unknown>;
  interval_seconds: number;
  reference_ready?: boolean;
}

export interface PlateRead {
  id: number;
  camera: number;
  camera_name: string;
  plate: string;
  confidence: number;
  country: string;
  snapshot: string | null;
  watchlist_hit: boolean;
  ts: string;
}

export interface ObjectDetection {
  id: number;
  camera: number;
  camera_name: string;
  label: string;
  confidence: number;
  bbox: number[];
  snapshot: string | null;
  ts: string;
}

export interface PlateWatchlistItem {
  id: number;
  plate: string;
  reason: string;
  active: boolean;
}

export interface Door {
  id: number;
  name: string;
  location: string;
  controller_url: string;
  relay: number;
  unlock_seconds: number;
  state: "locked" | "unlocked" | "held" | "offline";
  camera: number | null;
  camera_name?: string;
}

export interface Credential {
  id: number;
  cardholder: number;
  kind: "card" | "pin" | "plate";
  value: string;
  active: boolean;
}

export interface Cardholder {
  id: number;
  first_name: string;
  last_name: string;
  employee_id: string;
  active: boolean;
  photo: string | null;
  credentials: Credential[];
}

export interface AccessEvent {
  id: number;
  door: number;
  door_name: string;
  cardholder_name: string;
  credential_value: string;
  decision: "granted" | "denied";
  reason: string;
  ts: string;
}

export interface MapMarker {
  id: number;
  site_map: number;
  kind: "camera" | "door";
  object_id: number;
  label: string;
  x: number;
  y: number;
  rotation: number;
}

export interface SiteMap {
  id: number;
  name: string;
  image: string;
  order: number;
  markers: MapMarker[];
}

export interface FederatedServer {
  id: number;
  name: string;
  base_url: string;
  username: string;
  status: "online" | "offline" | "unknown";
  last_sync: string | null;
  camera_count: number;
  enabled: boolean;
  remote_cameras: {
    id: number;
    remote_id: number;
    name: string;
    status: string;
    webrtc_url: string;
    hls_url: string;
  }[];
}

export interface EvidenceItem {
  id: number;
  kind: "recording" | "export" | "snapshot" | "note";
  camera_name?: string;
  recording: number | null;
  sha256: string;
  note: string;
  added_by_name?: string;
  added_at: string;
}

export interface EvidenceCase {
  id: number;
  case_number: string;
  title: string;
  description: string;
  status: "open" | "closed" | "archived";
  created_by_name?: string;
  item_count: number;
  items: EvidenceItem[];
  custody: { id: number; username: string; action: string; note: string; ts: string }[];
  created_at: string;
}

export interface HeatmapData {
  w: number;
  h: number;
  grid: number[][];
  max: number;
  samples: number;
  days: number;
}

export interface AutomationRule {
  id: number;
  name: string;
  enabled: boolean;
  event_type: string;
  min_severity: "info" | "warning" | "critical";
  camera: number | null;
  camera_name?: string;
  action: "webhook" | "unlock_door" | "lock_door" | "set_threat" | "send_sms" | "voice_call";
  params: Record<string, unknown>;
  last_run: string | null;
  run_count: number;
}

export interface SystemHealth {
  services: { database: boolean; redis: boolean; mediamtx: boolean; celery: boolean };
  disk: { total: number; used: number; free: number };
  recordings: { count: number; bytes: number };
  cameras: Record<string, number>;
  time: string;
}

export interface Bookmark {
  id: number;
  camera: number;
  camera_name?: string;
  start: string;
  end: string | null;
  note: string;
  created_at: string;
}

export interface DashboardSummary {
  threat_level: "green" | "yellow" | "red";
  cameras: {
    total: number;
    online: number;
    offline: number;
    disabled: number;
    recording: number;
  };
  events_24h: number;
  unacknowledged: number;
  recordings_total: number;
  storage_bytes: number;
}
