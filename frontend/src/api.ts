import { IS_DEMO } from "./demo/config";
import { demoApi } from "./demo/mockApi";
import type {
  AlbumImportResult,
  AlbumSettings,
  BoardItem,
  BoardResponse,
  BriefingPreview,
  CompleteResponse,
  CompletionLog,
  CompletionSource,
  EmailIntakeConfig,
  HealthResponse,
  HouseholdTemplates,
  IcsFeed,
  IngestResponse,
  ItemPayload,
  ItemStatus,
  KidChoresState,
  MealDayEntry,
  PendingAction,
  PendingApproveResponse,
  PluginManifest,
  PluginsState,
  QuietHoursState,
  UndoResponse,
  WeatherSnapshot,
  WebhookListResponse,
  WebhookRegisterResponse,
} from "./types";

async function request<T>(input: RequestInfo | URL, init?: RequestInit): Promise<T> {
  const response = await fetch(input, init);
  if (!response.ok) {
    let detail = `请求失败 (${response.status})`;
    const text = await response.text();
    try {
      const body = JSON.parse(text);
      if (typeof body.detail === "string") {
        detail = body.detail;
      } else if (Array.isArray(body.detail)) {
        detail = body.detail.map((part: { msg?: string }) => part.msg).filter(Boolean).join("；");
      }
    } catch {
      if (text) detail = text;
    }
    throw new Error(detail);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export interface ItemQuery {
  status?: ItemStatus;
  include_done?: boolean;
  include_archived?: boolean;
}

const realApi = {
  getBoard(): Promise<BoardResponse> {
    return request<BoardResponse>("/api/board");
  },

  getItems(params: ItemQuery = {}): Promise<BoardItem[]> {
    const search = new URLSearchParams();
    if (params.status) search.set("status", params.status);
    if (params.include_done) search.set("include_done", "true");
    if (params.include_archived) search.set("include_archived", "true");
    const query = search.toString();
    return request<BoardItem[]>(`/api/items${query ? `?${query}` : ""}`);
  },

  createItem(payload: ItemPayload): Promise<BoardItem> {
    return request<BoardItem>("/api/items", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  updateItem(id: string, payload: Partial<ItemPayload> & { status?: ItemStatus }): Promise<BoardItem> {
    return request<BoardItem>(`/api/items/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  deleteItem(id: string, hard = false): Promise<{ ok: boolean; id: string; hard: boolean }> {
    return request(`/api/items/${id}?hard=${hard ? "true" : "false"}`, { method: "DELETE" });
  },

  completeItem(id: string, source: CompletionSource = "tablet"): Promise<CompleteResponse> {
    return request<CompleteResponse>(
      `/api/items/${id}/complete?source=${encodeURIComponent(source)}`,
      { method: "POST" },
    );
  },

  getLogs(params: {
    date?: string;
    days?: number;
    item_id?: string;
    include_reverted?: boolean;
  } = {}): Promise<CompletionLog[]> {
    const search = new URLSearchParams();
    if (params.date) search.set("date", params.date);
    if (params.days !== undefined) search.set("days", String(params.days));
    if (params.item_id) search.set("item_id", params.item_id);
    if (params.include_reverted) search.set("include_reverted", "true");
    const query = search.toString();
    return request<CompletionLog[]>(`/api/logs${query ? `?${query}` : ""}`);
  },

  createLog(payload: {
    item_id: string;
    completed_at?: string | null;
    source?: CompletionSource;
    note?: string | null;
  }): Promise<CompletionLog> {
    return request<CompletionLog>("/api/logs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  updateLog(
    id: string,
    payload: { completed_at?: string | null; note?: string | null },
  ): Promise<CompletionLog> {
    return request<CompletionLog>(`/api/logs/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  deleteLog(id: string, hard = false): Promise<{ ok: boolean; id: string; hard: boolean }> {
    return request(`/api/logs/${id}?hard=${hard ? "true" : "false"}`, { method: "DELETE" });
  },

  undo(token: string): Promise<UndoResponse> {
    return request<UndoResponse>(`/api/undo/${token}`, { method: "POST" });
  },

  health(): Promise<HealthResponse> {
    return request<HealthResponse>("/api/health");
  },

  getWeather(): Promise<WeatherSnapshot> {
    return request<WeatherSnapshot>("/api/weather");
  },

  getBriefingPreview(): Promise<BriefingPreview> {
    return request<BriefingPreview>("/api/briefing/preview");
  },

  listSongloftWebhooks(): Promise<WebhookListResponse> {
    return request<WebhookListResponse>("/api/songloft/webhooks");
  },

  registerSongloftWebhook(
    url: string,
    name = "HomeSlate",
  ): Promise<WebhookRegisterResponse> {
    return request<WebhookRegisterResponse>("/api/songloft/webhooks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, name }),
    });
  },

  getAlbumSettings(): Promise<AlbumSettings> {
    return request<AlbumSettings>("/api/album/settings");
  },

  updateAlbumInterval(intervalSeconds: number): Promise<AlbumSettings> {
    return request<AlbumSettings>("/api/album/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ interval_seconds: intervalSeconds, photos: [] }),
    });
  },

  importAlbumPhotos(files: FileList): Promise<AlbumImportResult> {
    const form = new FormData();
    for (const file of Array.from(files)) form.append("files", file);
    return request<AlbumImportResult>("/api/album/photos", {
      method: "POST",
      body: form,
    });
  },

  deleteAlbumPhoto(id: string): Promise<AlbumSettings> {
    return request<AlbumSettings>(`/api/album/photos/${id}`, { method: "DELETE" });
  },

  ingest(text: string, image: File | null): Promise<IngestResponse> {
    const form = new FormData();
    if (text.trim()) form.append("text", text.trim());
    if (image) form.append("image", image);
    return request<IngestResponse>("/api/ingest", {
      method: "POST",
      body: form,
    });
  },

  getTemplates(): Promise<HouseholdTemplates> {
    return request<HouseholdTemplates>("/api/templates");
  },

  saveTemplates(payload: HouseholdTemplates): Promise<HouseholdTemplates> {
    return request<HouseholdTemplates>("/api/templates", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  resetTemplates(): Promise<HouseholdTemplates> {
    return request<HouseholdTemplates>("/api/templates/reset", {
      method: "POST",
    });
  },

  getPlugins(): Promise<PluginsState> {
    return request<PluginsState>("/api/plugins");
  },

  togglePlugin(pluginId: string, enabled: boolean): Promise<PluginManifest> {
    return request<PluginManifest>(`/api/plugins/${pluginId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled }),
    });
  },

  applyPluginPreset(presetId: string): Promise<PluginsState> {
    return request<PluginsState>(`/api/plugins/preset/${presetId}`, {
      method: "POST",
    });
  },

  getMealPlan(): Promise<{ enabled: boolean; today_meal: string | null; week: MealDayEntry[] }> {
    return request("/api/plugins/meal-plan");
  },

  updateMealPlan(entries: MealDayEntry[]): Promise<{ enabled: boolean; today_meal: string | null; week: MealDayEntry[] }> {
    return request("/api/plugins/meal-plan", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entries }),
    });
  },

  getKidChores(): Promise<KidChoresState> {
    return request<KidChoresState>("/api/plugins/kid-chores");
  },

  addKidChore(payload: { title: string; assignee?: string; stars?: number }): Promise<KidChoresState> {
    return request<KidChoresState>("/api/plugins/kid-chores", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  toggleKidChore(id: string): Promise<KidChoresState> {
    return request<KidChoresState>(`/api/plugins/kid-chores/${id}/toggle`, {
      method: "POST",
    });
  },

  deleteKidChore(id: string): Promise<KidChoresState> {
    return request<KidChoresState>(`/api/plugins/kid-chores/${id}`, {
      method: "DELETE",
    });
  },

  resetKidStars(): Promise<KidChoresState> {
    return request<KidChoresState>("/api/plugins/kid-chores/reset-stars", {
      method: "POST",
    });
  },

  getIcsImport(): Promise<{ enabled: boolean; feeds: IcsFeed[]; events: Array<Record<string, unknown>> }> {
    return request("/api/plugins/ics-import");
  },

  saveIcsFeeds(feeds: Array<Omit<IcsFeed, "id"> & { id?: string }>): Promise<{ feeds: IcsFeed[] }> {
    return request("/api/plugins/ics-import/feeds", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ feeds }),
    });
  },

  syncIcsFeeds(): Promise<{ count: number; errors: string[] }> {
    return request("/api/plugins/ics-import/sync", {
      method: "POST",
    });
  },

  getPending(status: "pending" | "all" = "pending"): Promise<PendingAction[]> {
    return request<PendingAction[]>(`/api/pending?status=${status}`);
  },

  getPendingCount(): Promise<{ pending: number }> {
    return request<{ pending: number }>("/api/pending/count");
  },

  approvePending(
    id: string,
    body: { mode?: "apply" | "keep_both"; payload?: Record<string, unknown> } = {},
  ): Promise<PendingApproveResponse> {
    return request<PendingApproveResponse>(`/api/pending/${id}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },

  dismissPending(id: string): Promise<PendingAction> {
    return request<PendingAction>(`/api/pending/${id}/dismiss`, {
      method: "POST",
    });
  },

  uploadImageUrl(filename: string): string {
    return `/api/uploads/${encodeURIComponent(filename)}`;
  },

  getQuietHours(): Promise<QuietHoursState> {
    return request<QuietHoursState>("/api/quiet-hours");
  },

  updateQuietHours(payload: Partial<QuietHoursState>): Promise<QuietHoursState> {
    return request<QuietHoursState>("/api/quiet-hours", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  getEmailIntake(): Promise<EmailIntakeConfig> {
    return request<EmailIntakeConfig>("/api/plugins/email-intake");
  },

  saveEmailIntake(
    payload: Partial<EmailIntakeConfig> & { password?: string },
  ): Promise<EmailIntakeConfig> {
    return request<EmailIntakeConfig>("/api/plugins/email-intake", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  syncEmailIntake(): Promise<EmailIntakeConfig & { ok: boolean; fetched: number; queued: number }> {
    return request("/api/plugins/email-intake/sync", { method: "POST" });
  },
};

export const api: typeof realApi = IS_DEMO ? (demoApi as typeof realApi) : realApi;

