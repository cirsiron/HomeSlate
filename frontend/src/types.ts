export type ItemType = "highlight" | "event" | "list" | "countdown";
export type RecurrenceType =
  | "none"
  | "daily"
  | "weekly"
  | "monthly"
  | "yearly"
  | "interval_days";
export type ItemStatus = "active" | "done" | "archived";
export type CountdownMode = "down" | "up";
export type CompletionSource = "tablet" | "voice" | "admin" | "feishu";

export interface CompletionLog {
  id: string;
  item_id: string;
  item_title: string;
  item_type: ItemType;
  completed_at: string;
  source: CompletionSource;
  reverted_at: string | null;
  note: string | null;
}

export interface BoardItem {
  id: string;
  type: ItemType;
  title: string;
  due_at: string | null;
  remind_at: string | null;
  recurrence_type: RecurrenceType;
  recurrence_val: string | null;
  is_lunar: boolean;
  countdown_mode: CountdownMode;
  remind_before_days: number;
  keep_active_on_complete: boolean;
  status: ItemStatus;
  source_raw: string | null;
  source_image?: string | null;
  source_channel?: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  archived_at: string | null;
  remind_notified_at: string | null;
  is_recurring: boolean;
  days_delta: number | null;
  countdown_text: string | null;
  alert_active: boolean;
  target_date: string | null;
  today_count: number;
  last_completed_at: string | null;
}

export interface DayCalendarInfo {
  date: string;
  holiday_name: string | null;
  is_workday_override: boolean | null;
  badge: "休" | "班" | null;
  solar_term: string | null;
}

export interface SolarTermInfo {
  name: string;
  date: string;
  days_away: number;
}

export interface MealDayEntry {
  date: string;
  meal: string;
}

export interface KidChore {
  id: string;
  title: string;
  assignee: string;
  stars: number;
  done_today: boolean;
}

export interface KidChoresState {
  stars_total: number;
  last_reset_date: string;
  chores: KidChore[];
}

export interface ExternalCalendarEvent {
  id: string;
  title: string;
  due_at: string;
  all_day: boolean;
  member: string;
  color: string;
  feed_id: string;
}

export interface IcsFeed {
  id: string;
  name: string;
  color: string;
  url: string;
}

export interface PluginManifest {
  id: string;
  name_zh: string;
  name_en: string;
  desc_zh: string;
  desc_en: string;
  category: string;
  regions: string[];
  default_enabled: boolean;
  configurable: boolean;
  enabled: boolean;
  config: Record<string, unknown>;
}

export interface PluginPreset {
  id: string;
  name_zh: string;
  name_en: string;
  desc_zh: string;
  desc_en: string;
  enabled_ids: string[];
}

export interface PluginsState {
  plugins: PluginManifest[];
  presets: PluginPreset[];
  enabled_plugins: string[];
}

export interface BoardResponse {
  now: string;
  window_start: string;
  window_end: string;
  revision: number;
  highlights: BoardItem[];
  countdowns: BoardItem[];
  events: BoardItem[];
  lists: BoardItem[];
  completed_today: CompletionLog[];
  calendar_days?: DayCalendarInfo[];
  next_solar_term?: SolarTermInfo | null;
  enabled_plugins?: string[];
  today_meal?: string | null;
  meal_plan?: MealDayEntry[];
  kid_chores?: KidChoresState | null;
  external_events?: ExternalCalendarEvent[];
  pending_count?: number;
}

export interface BriefingPreview {
  enabled: boolean;
  time: string;
  text: string;
}

export interface AlbumPhoto {
  id: string;
  original_name: string;
  url: string;
  imported_at: string;
}

export interface AlbumSettings {
  interval_seconds: number;
  photos: AlbumPhoto[];
}

export interface AlbumImportResult {
  imported: number;
  skipped: number;
}

export interface ItemPayload {
  type: ItemType;
  title: string;
  due_at?: string | null;
  remind_at?: string | null;
  recurrence_type: RecurrenceType;
  recurrence_val?: string | null;
  is_lunar: boolean;
  countdown_mode: CountdownMode;
  remind_before_days: number;
  keep_active_on_complete?: boolean;
  source_raw?: string | null;
}

export interface CompleteResponse {
  item: BoardItem;
  undo_token: string;
  log?: CompletionLog | null;
}

export interface UndoResponse {
  restored: boolean;
  item: BoardItem | null;
  message: string;
}

export interface PendingDiffField {
  field: string;
  before: unknown;
  after: unknown;
}

export interface PendingAction {
  id: string;
  action_kind: "create" | "update" | "delete_rule";
  target_item_id: string | null;
  target_item: BoardItem | null;
  payload: Record<string, unknown>;
  reasons: string[];
  risk_level: "low" | "medium" | "high";
  diff: PendingDiffField[];
  source_raw: string | null;
  source_image: string | null;
  source_channel: string;
  status: "pending" | "approved" | "kept_both" | "dismissed";
  created_at: string;
  resolved_at: string | null;
}

export interface PendingApproveResponse {
  ok: boolean;
  mode: string;
  item: BoardItem | null;
  pending: PendingAction;
}

export interface IngestResponse {
  intent: string;
  message: string;
  item: BoardItem | null;
  candidates: string[];
  needs_review?: boolean;
  pending_action?: PendingAction | null;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  app: string;
  locale?: string;
  time: string;
  revision: number;
  items_active: number;
  pending_count?: number;
  scheduler_running: boolean;
  llm_configured: boolean;
  songloft_configured: boolean;
  feishu_configured?: boolean;
  feishu_running?: boolean;
}

export interface WeatherForecastDay {
  date: string;
  week: string | null;
  temp_max: number | null;
  temp_min: number | null;
  weather_day: string | null;
  weather_night: string | null;
  sunrise: string | null;
  sunset: string | null;
  uv_index: number | null;
}

export interface WeatherAlert {
  id: string;
  title: string;
  kinds: Array<"cooling" | "rain" | "snow">;
  drop_c: number | null;
  condition: string | null;
}

export interface WeatherSnapshot {
  available: boolean;
  stale: boolean;
  in_active_window: boolean;
  fetched_at: string | null;
  report_time: string | null;
  refresh_minutes: number;
  active_window: string;
  alert_window?: string;
  alert_drop_c?: number;
  provider?: string;
  unit?: "C" | "F";
  morning_alert?: WeatherAlert | null;
  credits_remaining: number | null;
  province?: string | null;
  city?: string | null;
  district?: string | null;
  adcode?: string | null;
  weather?: string | null;
  weather_icon?: string | null;
  temperature?: number | null;
  temp_min?: number | null;
  temp_max?: number | null;
  wind_direction?: string | null;
  wind_power?: string | null;
  humidity?: number | null;
  forecast: WeatherForecastDay[];
}

export interface WebhookListResponse {
  configured: boolean;
  webhooks: Array<Record<string, unknown>>;
  error: string | null;
}

export interface WebhookRegisterResponse {
  ok: boolean;
  already_exists: boolean;
  message: string;
  webhook: Record<string, unknown> | null;
}

export interface RoutineTemplate {
  id: string;
  title: string;
  hint: string;
  type: ItemType;
  recurrence_type: RecurrenceType;
  recurrence_val?: string | null;
  remind_time?: string | null;
  due_time?: string | null;
  due_day_offset?: number | null;
  countdown_mode: CountdownMode;
  remind_before_days: number;
  keep_active_on_complete: boolean;
}

export interface HouseholdTemplates {
  shopping: string[];
  routines: RoutineTemplate[];
  is_custom: boolean;
}

export interface QuietHoursState {
  quiet_enabled: boolean;
  quiet_start: string;
  quiet_end: string;
  nap_enabled: boolean;
  nap_start: string;
  nap_end: string;
  max_tts_per_hour: number;
  daypart_focus_default: boolean;
  is_quiet_now: boolean;
  quiet_reason: string | null;
  tts_sent_last_hour: number;
}

export interface EmailIntakeConfig {
  enabled: boolean;
  imap_host: string;
  imap_port: number;
  username: string;
  has_password: boolean;
  folder: string;
  sender_filter: string;
  last_sync_at: string | null;
  last_count: number;
  last_error: string | null;
}

