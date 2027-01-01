import type {
  AlbumImportResult,
  AlbumPhoto,
  AlbumSettings,
  BoardItem,
  BoardResponse,
  BriefingPreview,
  CompleteResponse,
  CompletionLog,
  CompletionSource,
  DayCalendarInfo,
  ExternalCalendarEvent,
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
  PluginPreset,
  PluginsState,
  QuietHoursState,
  EmailIntakeConfig,
  SolarTermInfo,
  UndoResponse,
  WeatherSnapshot,
  WebhookListResponse,
  WebhookRegisterResponse,
} from "../types";

const STORAGE_KEY = "homeslate-demo-state-v1";

interface DemoUndoRecord {
  item: BoardItem;
  logId?: string;
}

interface DemoState {
  revision: number;
  items: BoardItem[];
  logs: CompletionLog[];
  enabledPlugins: string[];
  templates: HouseholdTemplates;
  mealPlan: Record<string, string>;
  kidChores: KidChoresState;
  icsFeeds: IcsFeed[];
  externalEvents: ExternalCalendarEvent[];
  albumInterval: number;
  albumPhotos: AlbumPhoto[];
  pending: PendingAction[];
  quietHours?: QuietHoursState;
  emailIntake?: EmailIntakeConfig;
  undoStack: Record<string, DemoUndoRecord>;
}

const PLUGIN_MANIFESTS: Omit<PluginManifest, "enabled" | "config">[] = [
  {
    id: "calendar-cn",
    name_zh: "农历 · 节气 · 调休",
    name_en: "Lunar, Solar Terms & CN Holidays",
    desc_zh: "在看板展示农历日期、二十四节气倒计时与法定节假日「休 / 班」调休角标。",
    desc_en: "Shows lunar dates, 24 solar terms, and China statutory holiday/makeup badges.",
    category: "locale",
    regions: ["zh-CN"],
    default_enabled: true,
    configurable: false,
  },
  {
    id: "weather",
    name_zh: "实时天气与早间关怀",
    name_en: "Weather & Morning Alerts",
    desc_zh: "支持 UAPI（国内）与 Open-Meteo（全球免费），早间降温/降雨顶部强提醒。",
    desc_en: "Supports UAPI (China) and Open-Meteo (global free), with morning drop/rain banner.",
    category: "widget",
    regions: ["*"],
    default_enabled: true,
    configurable: false,
  },
  {
    id: "care-logs",
    name_zh: "看护留痕与多次计次",
    name_en: "Care Logs & Multi-Dose",
    desc_zh: "保留当日已完成记录与时间戳，支持喂奶、退烧药等一天多次记录不消失。",
    desc_en: "Tracks completion timestamps and multi-dose items (feeding, meds) without disappearing.",
    category: "widget",
    regions: ["*"],
    default_enabled: true,
    configurable: false,
  },
  {
    id: "home-moments",
    name_zh: "居家瞬间相册",
    name_en: "Home Moments Gallery",
    desc_zh: "清单清空后自动轮播家庭照片，或切换 3 套暖调矢量场景。",
    desc_en: "Rotates local family photos or warm SVG scenes when the checklist is clear.",
    category: "widget",
    regions: ["*"],
    default_enabled: true,
    configurable: false,
  },
  {
    id: "templates",
    name_zh: "采购与长周期模板",
    name_en: "Shopping & Routine Templates",
    desc_zh: "在后台提供默认收起、可自定义替换的一键采购与长周期维护模板。",
    desc_en: "Collapsible customizable presets for quick shopping items and long-cycle chores.",
    category: "productivity",
    regions: ["*"],
    default_enabled: true,
    configurable: false,
  },
  {
    id: "morning-briefing",
    name_zh: "晨间语音简报",
    name_en: "Morning Voice Briefing",
    desc_zh: "每日早晨汇总天气、节日/节气与重点待办，通过小爱播报一次。",
    desc_en: "Daily spoken summary combining weather alerts, holidays, and top events.",
    category: "automation",
    regions: ["*"],
    default_enabled: true,
    configurable: false,
  },
  {
    id: "voice-xiaoai",
    name_zh: "小爱语音（Songloft）",
    name_en: "Xiaoai Voice (Songloft)",
    desc_zh: "接收小爱语音新增、销项、撤销与只读查询，并执行定时 TTS 播报。",
    desc_en: "Handles Xiaoai voice commands, read-only queries, and scheduled TTS via Songloft.",
    category: "channel",
    regions: ["zh-CN"],
    default_enabled: true,
    configurable: false,
  },
  {
    id: "channel-feishu",
    name_zh: "飞书机器人",
    name_en: "Feishu Bot",
    desc_zh: "通过 WebSocket 长连接收发文字、通知截图与药盒照片。",
    desc_en: "WebSocket long-connection bot for remote text, flyers, and pill-box photos.",
    category: "channel",
    regions: ["zh-CN"],
    default_enabled: true,
    configurable: false,
  },
  {
    id: "ics-import",
    name_zh: "外部日历订阅（.ics）",
    name_en: "External .ics Calendar Import",
    desc_zh: "只读同步 Google / Apple iCloud / Outlook 或学校课表，按家庭成员分色展示。",
    desc_en: "Sync read-only Google, iCloud, Outlook, or school .ics feeds with member color coding.",
    category: "calendar",
    regions: ["*"],
    default_enabled: false,
    configurable: true,
  },
  {
    id: "meal-plan",
    name_zh: "本周晚餐菜单",
    name_en: "Weekly Meal Plan",
    desc_zh: "解决「今晚吃什么」：在看板展示今日晚餐并可弹出查看一周菜单。",
    desc_en: "Answers 'What's for dinner?' with a compact today pill and 7-day meal modal.",
    category: "family",
    regions: ["*"],
    default_enabled: false,
    configurable: true,
  },
  {
    id: "kid-chores",
    name_zh: "儿童习惯与星星激励",
    name_en: "Kid Chores & Rewards",
    desc_zh: "海外家庭高频场景：日常习惯打卡与星星计数。中国家庭默认关闭以避免内耗。",
    desc_en: "Interactive kid routine checklist with star rewards. Off by default for China preset.",
    category: "family",
    regions: ["global"],
    default_enabled: false,
    configurable: true,
  },
];

const PLUGIN_PRESETS: PluginPreset[] = [
  {
    id: "china",
    name_zh: "中国家庭推荐",
    name_en: "China Family",
    desc_zh: "农历节气调休 · 天气关怀 · 看护留痕 · 相册 · 模板 · 小爱 · 飞书（关闭打卡积分）",
    desc_en: "Lunar & holidays, weather alerts, care logs, album, templates, Xiaoai & Feishu.",
    enabled_ids: [
      "calendar-cn",
      "weather",
      "care-logs",
      "home-moments",
      "templates",
      "morning-briefing",
      "voice-xiaoai",
      "channel-feishu",
    ],
  },
  {
    id: "global",
    name_zh: "海外家庭推荐",
    name_en: "Global Family",
    desc_zh: "天气关怀 · 外部 .ics 分色日历 · 本周晚餐菜单 · 儿童家务与星星 · 相册 · 模板",
    desc_en: "Weather, color-coded .ics feeds, meal plan, kid chores & stars, album & templates.",
    enabled_ids: [
      "weather",
      "home-moments",
      "templates",
      "ics-import",
      "meal-plan",
      "kid-chores",
    ],
  },
  {
    id: "minimal",
    name_zh: "极简纯净模式",
    name_en: "Minimal Core",
    desc_zh: "仅保留核心看板（日程 + 清单 + 倒计时），关闭所有可选扩展插件。",
    desc_en: "Core board only (events, checklist, countdowns) with all optional plugins disabled.",
    enabled_ids: [],
  },
];

const DEFAULT_TEMPLATES: HouseholdTemplates = {
  shopping: ["生抽", "牛奶", "鸡蛋", "纸尿裤", "卫生纸", "洗衣液", "酸奶", "水果"],
  routines: [
    {
      id: "tpl-filter",
      title: "更换净水器滤芯",
      hint: "每 90 天",
      type: "event",
      recurrence_type: "interval_days",
      recurrence_val: "90",
      due_time: "10:00",
      due_day_offset: 0,
      countdown_mode: "down",
      remind_before_days: 3,
      keep_active_on_complete: false,
    },
    {
      id: "tpl-ac",
      title: "清洗空调滤网",
      hint: "每 180 天",
      type: "event",
      recurrence_type: "interval_days",
      recurrence_val: "180",
      due_time: "10:00",
      due_day_offset: 0,
      countdown_mode: "down",
      remind_before_days: 7,
      keep_active_on_complete: false,
    },
    {
      id: "tpl-deworm",
      title: "宠物驱虫",
      hint: "每月 1 日",
      type: "event",
      recurrence_type: "monthly",
      recurrence_val: "1",
      due_time: "20:00",
      due_day_offset: 0,
      countdown_mode: "down",
      remind_before_days: 3,
      keep_active_on_complete: false,
    },
    {
      id: "tpl-insurance",
      title: "车险续保与年检",
      hint: "每年一次",
      type: "countdown",
      recurrence_type: "yearly",
      recurrence_val: "10-15",
      due_time: "09:00",
      due_day_offset: 30,
      countdown_mode: "down",
      remind_before_days: 14,
      keep_active_on_complete: false,
    },
  ],
  is_custom: false,
};

const listeners = new Set<() => void>();

export function onDemoChange(fn: () => void): () => void {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}

function notify() {
  for (const fn of listeners) fn();
}

function uid(prefix: string): string {
  return `${prefix}-${Math.random().toString(36).slice(2, 10)}`;
}

function pad2(n: number): string {
  return String(n).padStart(2, "0");
}

function isoDate(d: Date): string {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}

function isoAt(d: Date, hour: number, minute: number): string {
  return `${isoDate(d)}T${pad2(hour)}:${pad2(minute)}:00+08:00`;
}

function addDays(base: Date, days: number): Date {
  const next = new Date(base.getFullYear(), base.getMonth(), base.getDate());
  next.setDate(next.getDate() + days);
  return next;
}

function diffDays(targetIso: string | null): number | null {
  if (!targetIso) return null;
  const match = targetIso.slice(0, 10);
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const [y, m, d] = match.split("-").map(Number);
  if (!y || !m || !d) return null;
  const target = new Date(y, m - 1, d);
  return Math.round((target.getTime() - today.getTime()) / 86_400_000);
}

function buildInitialState(): DemoState {
  const now = new Date();
  const todayStr = isoDate(now);
  const created = isoAt(now, 7, 0);

  const feedId = "demo-feed";
  const bpId = "demo-bp";
  const items: BoardItem[] = [
    {
      id: feedId,
      type: "event",
      title: "宝宝喂奶",
      due_at: isoAt(now, 7, 0),
      remind_at: null,
      recurrence_type: "daily",
      recurrence_val: null,
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: 0,
      keep_active_on_complete: true,
      status: "active",
      source_raw: "演示数据",
      created_at: created,
      updated_at: created,
      completed_at: null,
      archived_at: null,
      remind_notified_at: null,
      is_recurring: true,
      days_delta: 0,
      countdown_text: null,
      alert_active: false,
      target_date: todayStr,
      today_count: 2,
      last_completed_at: isoAt(now, Math.min(now.getHours(), 11), 20),
    },
    {
      id: bpId,
      type: "event",
      title: "提醒老人吃降压药",
      due_at: isoAt(now, 8, 0),
      remind_at: isoAt(now, 8, 0),
      recurrence_type: "daily",
      recurrence_val: null,
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: 0,
      keep_active_on_complete: false,
      status: "done",
      source_raw: "演示数据",
      created_at: created,
      updated_at: created,
      completed_at: isoAt(now, Math.max(now.getHours() - 1, 8), 10),
      archived_at: null,
      remind_notified_at: null,
      is_recurring: true,
      days_delta: 0,
      countdown_text: null,
      alert_active: false,
      target_date: todayStr,
      today_count: 1,
      last_completed_at: isoAt(now, Math.max(now.getHours() - 1, 8), 10),
    },
    {
      id: "demo-parcel",
      type: "event",
      title: "取顺丰生鲜快递",
      due_at: isoAt(now, 16, 30),
      remind_at: null,
      recurrence_type: "none",
      recurrence_val: null,
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: 0,
      keep_active_on_complete: false,
      status: "active",
      source_raw: null,
      created_at: created,
      updated_at: created,
      completed_at: null,
      archived_at: null,
      remind_notified_at: null,
      is_recurring: false,
      days_delta: 0,
      countdown_text: null,
      alert_active: false,
      target_date: todayStr,
      today_count: 0,
      last_completed_at: null,
    },
    {
      id: "demo-plant",
      type: "event",
      title: "给阳台绿植浇水",
      due_at: isoAt(addDays(now, 1), 20, 0),
      remind_at: null,
      recurrence_type: "weekly",
      recurrence_val: "1,3,5",
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: 0,
      keep_active_on_complete: false,
      status: "active",
      source_raw: null,
      created_at: created,
      updated_at: created,
      completed_at: null,
      archived_at: null,
      remind_notified_at: null,
      is_recurring: true,
      days_delta: 1,
      countdown_text: null,
      alert_active: false,
      target_date: isoDate(addDays(now, 1)),
      today_count: 0,
      last_completed_at: null,
    },
    {
      id: "demo-filter",
      type: "event",
      title: "更换净水器滤芯",
      due_at: isoAt(addDays(now, 2), 10, 0),
      remind_at: null,
      recurrence_type: "interval_days",
      recurrence_val: "90",
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: 3,
      keep_active_on_complete: false,
      status: "active",
      source_raw: null,
      created_at: created,
      updated_at: created,
      completed_at: null,
      archived_at: null,
      remind_notified_at: null,
      is_recurring: true,
      days_delta: 2,
      countdown_text: null,
      alert_active: false,
      target_date: isoDate(addDays(now, 2)),
      today_count: 0,
      last_completed_at: null,
    },
    {
      id: "demo-checkup",
      type: "event",
      title: "社区儿保体检",
      due_at: isoAt(addDays(now, 4), 14, 30),
      remind_at: null,
      recurrence_type: "none",
      recurrence_val: null,
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: 0,
      keep_active_on_complete: false,
      status: "active",
      source_raw: null,
      created_at: created,
      updated_at: created,
      completed_at: null,
      archived_at: null,
      remind_notified_at: null,
      is_recurring: false,
      days_delta: 4,
      countdown_text: null,
      alert_active: false,
      target_date: isoDate(addDays(now, 4)),
      today_count: 0,
      last_completed_at: null,
    },
    {
      id: "demo-mom-bday",
      type: "countdown",
      title: "妈妈生日",
      due_at: isoAt(addDays(now, 5), 9, 0),
      remind_at: null,
      recurrence_type: "yearly",
      recurrence_val: `${pad2(addDays(now, 5).getMonth() + 1)}-${pad2(addDays(now, 5).getDate())}`,
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: 3,
      keep_active_on_complete: false,
      status: "active",
      source_raw: null,
      created_at: created,
      updated_at: created,
      completed_at: null,
      archived_at: null,
      remind_notified_at: null,
      is_recurring: true,
      days_delta: 5,
      countdown_text: "还有 5 天",
      alert_active: false,
      target_date: isoDate(addDays(now, 5)),
      today_count: 0,
      last_completed_at: null,
    },
    {
      id: "demo-anniv",
      type: "countdown",
      title: "结婚纪念日",
      due_at: isoAt(addDays(now, 18), 9, 0),
      remind_at: null,
      recurrence_type: "yearly",
      recurrence_val: `${pad2(addDays(now, 18).getMonth() + 1)}-${pad2(addDays(now, 18).getDate())}`,
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: 7,
      keep_active_on_complete: false,
      status: "active",
      source_raw: null,
      created_at: created,
      updated_at: created,
      completed_at: null,
      archived_at: null,
      remind_notified_at: null,
      is_recurring: true,
      days_delta: 18,
      countdown_text: "还有 18 天",
      alert_active: false,
      target_date: isoDate(addDays(now, 18)),
      today_count: 0,
      last_completed_at: null,
    },
  ];

  const logs: CompletionLog[] = [
    {
      id: "log-1",
      item_id: feedId,
      item_title: "宝宝喂奶",
      item_type: "event",
      completed_at: isoAt(now, 7, 35),
      source: "tablet",
      reverted_at: null,
      note: "150ml",
    },
    {
      id: "log-2",
      item_id: feedId,
      item_title: "宝宝喂奶",
      item_type: "event",
      completed_at: isoAt(now, Math.min(now.getHours(), 11), 20),
      source: "voice",
      reverted_at: null,
      note: "160ml",
    },
    {
      id: "log-3",
      item_id: bpId,
      item_title: "提醒老人吃降压药",
      item_type: "event",
      completed_at: isoAt(now, Math.max(now.getHours() - 1, 8), 10),
      source: "voice",
      reverted_at: null,
      note: null,
    },
  ];

  const mealPlan: Record<string, string> = {
    [todayStr]: "Tacos & Avocado Salad",
    [isoDate(addDays(now, 1))]: "Lemon Herb Salmon",
    [isoDate(addDays(now, 2))]: "Homemade Pizza Night",
    [isoDate(addDays(now, 3))]: "Chicken Stir-Fry",
    [isoDate(addDays(now, 4))]: "Tomato Soup & Grilled Cheese",
  };

  return {
    revision: 1,
    items,
    logs,
    enabledPlugins: [...PLUGIN_PRESETS[0].enabled_ids],
    templates: structuredClone(DEFAULT_TEMPLATES),
    mealPlan,
    kidChores: {
      stars_total: 2,
      last_reset_date: todayStr,
      chores: [
        { id: "ch-1", title: "Brush teeth & make bed", assignee: "Alice", stars: 2, done_today: true },
        { id: "ch-2", title: "Feed the dog", assignee: "Leo", stars: 1, done_today: false },
        { id: "ch-3", title: "Read for 20 minutes", assignee: "Alice", stars: 2, done_today: false },
      ],
    },
    icsFeeds: [
      { id: "f1", name: "Alice", color: "#3b82f6", url: "https://calendar.example.com/alice.ics" },
      { id: "f2", name: "Leo", color: "#d96b43", url: "https://calendar.example.com/leo.ics" },
    ],
    externalEvents: [
      {
        id: "ext:f1:soccer",
        title: "Soccer practice",
        due_at: isoAt(now, 16, 0),
        all_day: false,
        member: "Alice",
        color: "#3b82f6",
        feed_id: "f1",
      },
      {
        id: "ext:f2:piano",
        title: "Piano lesson",
        due_at: isoAt(addDays(now, 1), 15, 30),
        all_day: false,
        member: "Leo",
        color: "#d96b43",
        feed_id: "f2",
      },
    ],
    albumInterval: 10,
    albumPhotos: [],
    pending: [
      {
        id: "demo-pend-1",
        action_kind: "update",
        target_item_id: "demo-checkup",
        target_item: null,
        payload: {
          type: "event",
          title: "社区儿保体检",
          due_at: isoAt(addDays(now, 5), 9, 30),
          remind_at: isoAt(addDays(now, 5), 8, 30),
          recurrence_type: "none",
          recurrence_val: null,
          is_lunar: false,
          countdown_mode: "down",
          remind_before_days: 0,
          keep_active_on_complete: false,
        },
        reasons: ["reschedule_detected", "duplicate_match"],
        risk_level: "high",
        diff: [],
        source_raw: "家长群通知：原定社区儿保体检改到周六上午 9:30，提前 1 小时提醒。",
        source_image: null,
        source_channel: "feishu",
        status: "pending",
        created_at: isoAt(now, Math.max(now.getHours() - 1, 9), 15),
        resolved_at: null,
      },
      {
        id: "demo-pend-2",
        action_kind: "create",
        target_item_id: null,
        target_item: null,
        payload: {
          type: "event",
          title: "布洛芬混悬液（每次5ml 每4-6小时）",
          due_at: isoAt(now, Math.min(now.getHours() + 2, 21), 0),
          remind_at: null,
          recurrence_type: "daily",
          recurrence_val: null,
          is_lunar: false,
          countdown_mode: "down",
          remind_before_days: 0,
          keep_active_on_complete: true,
        },
        reasons: ["medical_dosage", "image_extract"],
        risk_level: "high",
        diff: [],
        source_raw: "药盒识别示例：布洛芬混悬液，儿童每次 5ml，间隔 4-6 小时按需使用。",
        source_image: null,
        source_channel: "admin",
        status: "pending",
        created_at: isoAt(now, now.getHours(), Math.max(now.getMinutes() - 12, 0)),
        resolved_at: null,
      },
    ],
    undoStack: {},
  };
}

function loadState(): DemoState {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw) {
      return JSON.parse(raw) as DemoState;
    }
  } catch {
    // ignore corrupt localStorage
  }
  const initial = buildInitialState();
  saveState(initial, false);
  return initial;
}

function saveState(state: DemoState, emit = true) {
  state.revision += 1;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // ignore quota issues
  }
  if (emit) notify();
}

function buildGlobalItems(): BoardItem[] {
  const now = new Date();
  const todayStr = isoDate(now);
  const created = isoAt(now, 7, 0);
  return [
    {
      id: "demo-school",
      type: "event",
      title: "School drop-off",
      due_at: isoAt(now, 8, 15),
      remind_at: null,
      recurrence_type: "weekly",
      recurrence_val: "1,2,3,4,5",
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: 0,
      keep_active_on_complete: false,
      status: "active",
      source_raw: null,
      created_at: created,
      updated_at: created,
      completed_at: null,
      archived_at: null,
      remind_notified_at: null,
      is_recurring: true,
      days_delta: 0,
      countdown_text: null,
      alert_active: false,
      target_date: todayStr,
      today_count: 0,
      last_completed_at: null,
    },
    {
      id: "demo-peds",
      type: "event",
      title: "Pediatrician checkup",
      due_at: isoAt(addDays(now, 3), 10, 30),
      remind_at: null,
      recurrence_type: "none",
      recurrence_val: null,
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: 0,
      keep_active_on_complete: false,
      status: "active",
      source_raw: null,
      created_at: created,
      updated_at: created,
      completed_at: null,
      archived_at: null,
      remind_notified_at: null,
      is_recurring: false,
      days_delta: 3,
      countdown_text: null,
      alert_active: false,
      target_date: isoDate(addDays(now, 3)),
      today_count: 0,
      last_completed_at: null,
    },
    {
      id: "demo-milk",
      type: "list",
      title: "Organic milk & eggs",
      due_at: null,
      remind_at: null,
      recurrence_type: "none",
      recurrence_val: null,
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: 0,
      keep_active_on_complete: false,
      status: "active",
      source_raw: null,
      created_at: created,
      updated_at: created,
      completed_at: null,
      archived_at: null,
      remind_notified_at: null,
      is_recurring: false,
      days_delta: null,
      countdown_text: null,
      alert_active: false,
      target_date: null,
      today_count: 0,
      last_completed_at: null,
    },
    {
      id: "demo-berries",
      type: "list",
      title: "Fresh berries & sourdough",
      due_at: null,
      remind_at: null,
      recurrence_type: "none",
      recurrence_val: null,
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: 0,
      keep_active_on_complete: false,
      status: "active",
      source_raw: null,
      created_at: created,
      updated_at: created,
      completed_at: null,
      archived_at: null,
      remind_notified_at: null,
      is_recurring: false,
      days_delta: null,
      countdown_text: null,
      alert_active: false,
      target_date: null,
      today_count: 0,
      last_completed_at: null,
    },
    {
      id: "demo-rinse",
      type: "list",
      title: "Dishwasher rinse aid",
      due_at: null,
      remind_at: null,
      recurrence_type: "none",
      recurrence_val: null,
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: 0,
      keep_active_on_complete: false,
      status: "active",
      source_raw: null,
      created_at: created,
      updated_at: created,
      completed_at: null,
      archived_at: null,
      remind_notified_at: null,
      is_recurring: false,
      days_delta: null,
      countdown_text: null,
      alert_active: false,
      target_date: null,
      today_count: 0,
      last_completed_at: null,
    },
    {
      id: "demo-en-mom",
      type: "countdown",
      title: "Mom's Birthday",
      due_at: isoAt(addDays(now, 6), 9, 0),
      remind_at: null,
      recurrence_type: "yearly",
      recurrence_val: `${pad2(addDays(now, 6).getMonth() + 1)}-${pad2(addDays(now, 6).getDate())}`,
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: 3,
      keep_active_on_complete: false,
      status: "active",
      source_raw: null,
      created_at: created,
      updated_at: created,
      completed_at: null,
      archived_at: null,
      remind_notified_at: null,
      is_recurring: true,
      days_delta: 6,
      countdown_text: "In 6 d",
      alert_active: false,
      target_date: isoDate(addDays(now, 6)),
      today_count: 0,
      last_completed_at: null,
    },
    {
      id: "demo-en-ski",
      type: "countdown",
      title: "Family Ski Trip",
      due_at: isoAt(addDays(now, 21), 9, 0),
      remind_at: null,
      recurrence_type: "none",
      recurrence_val: null,
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: 7,
      keep_active_on_complete: false,
      status: "active",
      source_raw: null,
      created_at: created,
      updated_at: created,
      completed_at: null,
      archived_at: null,
      remind_notified_at: null,
      is_recurring: false,
      days_delta: 21,
      countdown_text: "In 21 d",
      alert_active: false,
      target_date: isoDate(addDays(now, 21)),
      today_count: 0,
      last_completed_at: null,
    },
  ];
}

export function getDemoPreset(): "china" | "global" {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const state = JSON.parse(raw) as DemoState;
      return isGlobalActive(state) ? "global" : "china";
    }
  } catch {
    // ignore
  }
  return "china";
}

export function resetDemoState(preset: "china" | "global" = "china") {
  const initial = buildInitialState();
  if (preset === "global") {
    initial.enabledPlugins = [...PLUGIN_PRESETS[1].enabled_ids];
    initial.items = buildGlobalItems();
    initial.logs = [];
  }
  saveState(initial, true);
}

function enrichItem(state: DemoState, item: BoardItem): BoardItem {
  const todayStr = isoDate(new Date());
  const todayLogs = state.logs.filter(
    (l) => !l.reverted_at && l.item_id === item.id && l.completed_at.startsWith(todayStr),
  );
  const delta = diffDays(item.due_at);
  const lastLog = todayLogs
    .slice()
    .sort((a, b) => b.completed_at.localeCompare(a.completed_at))[0];
  return {
    ...item,
    is_recurring: item.recurrence_type !== "none",
    days_delta: delta,
    countdown_text:
      item.type === "countdown" && delta !== null
        ? delta === 0
          ? "就是今天"
          : delta > 0
            ? `还有 ${delta} 天`
            : `已过 ${Math.abs(delta)} 天`
        : null,
    target_date: item.due_at ? item.due_at.slice(0, 10) : null,
    today_count: todayLogs.length,
    last_completed_at: lastLog?.completed_at ?? item.last_completed_at ?? null,
  };
}

function isGlobalActive(state: DemoState): boolean {
  return (
    !state.enabledPlugins.includes("calendar-cn") &&
    (state.enabledPlugins.includes("meal-plan") ||
      state.enabledPlugins.includes("kid-chores") ||
      state.enabledPlugins.includes("ics-import"))
  );
}

function buildCalendarDays(state: DemoState): DayCalendarInfo[] {
  if (!state.enabledPlugins.includes("calendar-cn")) return [];
  const now = new Date();
  return Array.from({ length: 7 }, (_, i) => {
    const d = addDays(now, i);
    const isWeekend = d.getDay() === 0 || d.getDay() === 6;
    const isNewYear = d.getMonth() === 0 && d.getDate() === 1;
    return {
      date: isoDate(d),
      holiday_name: isNewYear ? "元旦" : null,
      is_workday_override: null,
      badge: isNewYear || (i < 3 && isWeekend) ? "休" : null,
      solar_term: d.getMonth() === 0 && d.getDate() === 5 ? "小寒" : null,
    };
  });
}

function buildNextSolarTerm(state: DemoState): SolarTermInfo | null {
  if (!state.enabledPlugins.includes("calendar-cn")) return null;
  const target = addDays(new Date(), 4);
  return { name: "小寒", date: isoDate(target), days_away: 4 };
}

function buildWeekMeals(state: DemoState): MealDayEntry[] {
  const now = new Date();
  return Array.from({ length: 7 }, (_, i) => {
    const d = isoDate(addDays(now, i));
    return { date: d, meal: state.mealPlan[d] ?? "" };
  });
}

function buildPluginsState(state: DemoState): PluginsState {
  const enabled = new Set(state.enabledPlugins);
  return {
    plugins: PLUGIN_MANIFESTS.map((m) => ({
      ...m,
      enabled: enabled.has(m.id),
      config: {},
    })),
    presets: PLUGIN_PRESETS,
    enabled_plugins: [...state.enabledPlugins],
  };
}

export const demoApi = {
  async getBoard(): Promise<BoardResponse> {
    const state = loadState();
    const now = new Date();
    const todayStr = isoDate(now);
    const endStr = isoDate(addDays(now, 6));
    const active = state.items
      .filter((i) => i.status === "active")
      .map((i) => enrichItem(state, i));
    const careLogsEnabled = state.enabledPlugins.includes("care-logs");
    const completedToday = careLogsEnabled
      ? state.logs
          .filter((l) => !l.reverted_at && l.completed_at.startsWith(todayStr))
          .sort((a, b) => b.completed_at.localeCompare(a.completed_at))
      : [];
    return {
      now: isoAt(now, now.getHours(), now.getMinutes()),
      window_start: todayStr,
      window_end: endStr,
      revision: state.revision,
      highlights: active.filter((i) => i.type === "highlight"),
      countdowns: active
        .filter((i) => i.type === "countdown")
        .sort((a, b) => (a.days_delta ?? 999) - (b.days_delta ?? 999)),
      events: active
        .filter((i) => i.type === "event")
        .sort((a, b) => (a.due_at ?? "").localeCompare(b.due_at ?? "")),
      lists: active.filter((i) => i.type === "list"),
      completed_today: completedToday,
      calendar_days: buildCalendarDays(state),
      next_solar_term: buildNextSolarTerm(state),
      enabled_plugins: [...state.enabledPlugins],
      today_meal: state.enabledPlugins.includes("meal-plan")
        ? state.mealPlan[todayStr] || null
        : null,
      meal_plan: state.enabledPlugins.includes("meal-plan") ? buildWeekMeals(state) : [],
      kid_chores: state.enabledPlugins.includes("kid-chores") ? state.kidChores : null,
      external_events: state.enabledPlugins.includes("ics-import")
        ? state.externalEvents
        : [],
      pending_count: (state.pending || []).filter((p) => p.status === "pending").length,
    };
  },

  async getItems(
    params: { status?: ItemStatus; include_done?: boolean; include_archived?: boolean } = {},
  ): Promise<BoardItem[]> {
    const state = loadState();
    return state.items
      .filter((i) => {
        if (params.status) return i.status === params.status;
        if (i.status === "done" && !params.include_done) return false;
        if (i.status === "archived" && !params.include_archived) return false;
        return true;
      })
      .map((i) => enrichItem(state, i));
  },

  async createItem(payload: ItemPayload): Promise<BoardItem> {
    const state = loadState();
    const nowIso = isoAt(new Date(), new Date().getHours(), new Date().getMinutes());
    const item: BoardItem = {
      id: uid("item"),
      type: payload.type,
      title: payload.title.trim(),
      due_at: payload.due_at ?? null,
      remind_at: payload.remind_at ?? null,
      recurrence_type: payload.recurrence_type ?? "none",
      recurrence_val: payload.recurrence_val ?? null,
      is_lunar: Boolean(payload.is_lunar),
      countdown_mode: payload.countdown_mode ?? "down",
      remind_before_days: payload.remind_before_days ?? 0,
      keep_active_on_complete: Boolean(payload.keep_active_on_complete),
      status: "active",
      source_raw: payload.source_raw ?? null,
      created_at: nowIso,
      updated_at: nowIso,
      completed_at: null,
      archived_at: null,
      remind_notified_at: null,
      is_recurring: (payload.recurrence_type ?? "none") !== "none",
      days_delta: diffDays(payload.due_at ?? null),
      countdown_text: null,
      alert_active: false,
      target_date: payload.due_at ? payload.due_at.slice(0, 10) : null,
      today_count: 0,
      last_completed_at: null,
    };
    state.items.unshift(item);
    saveState(state);
    return enrichItem(state, item);
  },

  async updateItem(
    id: string,
    payload: Partial<ItemPayload> & { status?: ItemStatus },
  ): Promise<BoardItem> {
    const state = loadState();
    const idx = state.items.findIndex((i) => i.id === id);
    if (idx < 0) throw new Error("事项不存在");
    const updated: BoardItem = {
      ...state.items[idx],
      ...payload,
      updated_at: isoAt(new Date(), new Date().getHours(), new Date().getMinutes()),
    };
    state.items[idx] = updated;
    saveState(state);
    return enrichItem(state, updated);
  },

  async deleteItem(
    id: string,
    hard = false,
  ): Promise<{ ok: boolean; id: string; hard: boolean }> {
    const state = loadState();
    if (hard) {
      state.items = state.items.filter((i) => i.id !== id);
    } else {
      const target = state.items.find((i) => i.id === id);
      if (target) {
        target.status = "archived";
        target.archived_at = isoAt(new Date(), new Date().getHours(), new Date().getMinutes());
      }
    }
    saveState(state);
    return { ok: true, id, hard };
  },

  async completeItem(
    id: string,
    source: CompletionSource = "tablet",
  ): Promise<CompleteResponse> {
    const state = loadState();
    const item = state.items.find((i) => i.id === id);
    if (!item) throw new Error("事项不存在");
    const prev = structuredClone(item);
    const now = new Date();
    const nowIso = isoAt(now, now.getHours(), now.getMinutes());
    const log: CompletionLog = {
      id: uid("log"),
      item_id: item.id,
      item_title: item.title,
      item_type: item.type,
      completed_at: nowIso,
      source,
      reverted_at: null,
      note: null,
    };
    state.logs.unshift(log);
    if (!item.keep_active_on_complete) {
      item.status = "done";
      item.completed_at = nowIso;
    }
    item.last_completed_at = nowIso;
    item.updated_at = nowIso;
    const undoToken = uid("undo");
    state.undoStack[undoToken] = { item: prev, logId: log.id };
    saveState(state);
    return { item: enrichItem(state, item), undo_token: undoToken, log };
  },

  async getLogs(
    params: { date?: string; days?: number; item_id?: string; include_reverted?: boolean } = {},
  ): Promise<CompletionLog[]> {
    const state = loadState();
    return state.logs
      .filter((l) => {
        if (!params.include_reverted && l.reverted_at) return false;
        if (params.item_id && l.item_id !== params.item_id) return false;
        if (params.date && !l.completed_at.startsWith(params.date)) return false;
        return true;
      })
      .sort((a, b) => b.completed_at.localeCompare(a.completed_at));
  },

  async createLog(payload: {
    item_id: string;
    completed_at?: string | null;
    source?: CompletionSource;
    note?: string | null;
  }): Promise<CompletionLog> {
    const state = loadState();
    const item = state.items.find((i) => i.id === payload.item_id);
    if (!item) throw new Error("事项不存在");
    const now = new Date();
    const log: CompletionLog = {
      id: uid("log"),
      item_id: item.id,
      item_title: item.title,
      item_type: item.type,
      completed_at: payload.completed_at || isoAt(now, now.getHours(), now.getMinutes()),
      source: payload.source || "admin",
      reverted_at: null,
      note: payload.note || null,
    };
    state.logs.unshift(log);
    saveState(state);
    return log;
  },

  async updateLog(
    id: string,
    payload: { completed_at?: string | null; note?: string | null },
  ): Promise<CompletionLog> {
    const state = loadState();
    const log = state.logs.find((l) => l.id === id);
    if (!log) throw new Error("记录不存在");
    if (payload.completed_at) log.completed_at = payload.completed_at;
    if (payload.note !== undefined) log.note = payload.note;
    saveState(state);
    return log;
  },

  async deleteLog(
    id: string,
    hard = false,
  ): Promise<{ ok: boolean; id: string; hard: boolean }> {
    const state = loadState();
    if (hard) {
      state.logs = state.logs.filter((l) => l.id !== id);
    } else {
      const log = state.logs.find((l) => l.id === id);
      if (log) log.reverted_at = isoAt(new Date(), new Date().getHours(), new Date().getMinutes());
    }
    saveState(state);
    return { ok: true, id, hard };
  },

  async undo(token: string): Promise<UndoResponse> {
    const state = loadState();
    const rec = state.undoStack[token];
    if (!rec) return { restored: false, item: null, message: "撤销已过期" };
    const idx = state.items.findIndex((i) => i.id === rec.item.id);
    if (idx >= 0) state.items[idx] = rec.item;
    if (rec.logId) {
      const log = state.logs.find((l) => l.id === rec.logId);
      if (log) log.reverted_at = isoAt(new Date(), new Date().getHours(), new Date().getMinutes());
    }
    delete state.undoStack[token];
    saveState(state);
    return { restored: true, item: enrichItem(state, rec.item), message: "已撤销" };
  },

  async health(): Promise<HealthResponse> {
    const state = loadState();
    const now = new Date();
    return {
      status: "ok",
      app: "HomeSlate (Demo)",
      locale: isGlobalActive(state) ? "en" : "zh-CN",
      time: isoAt(now, now.getHours(), now.getMinutes()),
      revision: state.revision,
      items_active: state.items.filter((i) => i.status === "active").length,
      pending_count: (state.pending || []).filter((p) => p.status === "pending").length,
      scheduler_running: true,
      llm_configured: false,
      songloft_configured: false,
      feishu_configured: false,
      feishu_running: false,
    };
  },

  async getWeather(): Promise<WeatherSnapshot> {
    const state = loadState();
    const now = new Date();
    const todayStr = isoDate(now);
    const nowIso = isoAt(now, now.getHours(), now.getMinutes());
    if (isGlobalActive(state)) {
      return {
        available: true,
        stale: false,
        in_active_window: true,
        fetched_at: nowIso,
        report_time: nowIso,
        refresh_minutes: 45,
        active_window: "07:00–23:00",
        alert_window: "06:00–12:00",
        alert_drop_c: 6,
        provider: "open-meteo",
        unit: "F",
        morning_alert: null,
        credits_remaining: null,
        city: "Seattle",
        district: "WA",
        weather: "Partly Cloudy",
        temperature: 52,
        temp_min: 39,
        temp_max: 55,
        forecast: [
          {
            date: todayStr,
            week: null,
            temp_max: 55,
            temp_min: 39,
            weather_day: "Partly Cloudy",
            weather_night: "Clear",
            sunrise: null,
            sunset: null,
            uv_index: null,
          },
        ],
      };
    }
    return {
      available: true,
      stale: false,
      in_active_window: true,
      fetched_at: nowIso,
      report_time: nowIso,
      refresh_minutes: 45,
      active_window: "07:00–23:00",
      alert_window: "06:00–12:00",
      alert_drop_c: 6,
      provider: "uapi",
      unit: "C",
      morning_alert: {
        id: `demo-alert-${todayStr}`,
        title: "今日较昨日降温 8°C 且有小雨（2°/10°），出门记得添衣带伞",
        kinds: ["cooling", "rain"],
        drop_c: 8,
        condition: "小雨",
      },
      credits_remaining: 1480,
      city: "北京市",
      district: "朝阳区",
      weather: "小雨",
      temperature: 7,
      temp_min: 2,
      temp_max: 10,
      forecast: [
        {
          date: todayStr,
          week: null,
          temp_max: 10,
          temp_min: 2,
          weather_day: "小雨",
          weather_night: "阴",
          sunrise: null,
          sunset: null,
          uv_index: null,
        },
      ],
    };
  },

  async getBriefingPreview(): Promise<BriefingPreview> {
    const state = loadState();
    const activeEvents = state.items.filter((i) => i.status === "active" && i.type === "event");
    return {
      enabled: state.enabledPlugins.includes("morning-briefing"),
      time: "08:30",
      text: isGlobalActive(state)
        ? `Good morning! Partly cloudy in Seattle today (39°–55°F). You have ${activeEvents.length} scheduled items.`
        : `早上好，今天元旦节，降温8度有小雨，出门添衣带伞。今日共 ${activeEvents.length} 件事，先是 07点00 宝宝喂奶。`,
    };
  },

  async listSongloftWebhooks(): Promise<WebhookListResponse> {
    return {
      configured: false,
      webhooks: [],
      error: "在线演示模式（本地部署后连接 Songloft）",
    };
  },

  async registerSongloftWebhook(url: string): Promise<WebhookRegisterResponse> {
    return {
      ok: true,
      already_exists: false,
      message: `演示模式已模拟注册：${url}`,
      webhook: { url },
    };
  },

  async getAlbumSettings(): Promise<AlbumSettings> {
    const state = loadState();
    return { interval_seconds: state.albumInterval, photos: state.albumPhotos };
  },

  async updateAlbumInterval(intervalSeconds: number): Promise<AlbumSettings> {
    const state = loadState();
    state.albumInterval = Math.max(3, Math.min(300, intervalSeconds));
    saveState(state);
    return { interval_seconds: state.albumInterval, photos: state.albumPhotos };
  },

  async importAlbumPhotos(files: FileList): Promise<AlbumImportResult> {
    const state = loadState();
    let imported = 0;
    for (const file of Array.from(files).slice(0, 6)) {
      const dataUrl = await new Promise<string>((resolve) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ""));
        reader.readAsDataURL(file);
      });
      if (dataUrl) {
        state.albumPhotos.push({
          id: uid("photo"),
          original_name: file.name,
          url: dataUrl,
          imported_at: isoAt(new Date(), new Date().getHours(), new Date().getMinutes()),
        });
        imported += 1;
      }
    }
    saveState(state);
    return { imported, skipped: Math.max(0, files.length - imported) };
  },

  async deleteAlbumPhoto(id: string): Promise<AlbumSettings> {
    const state = loadState();
    state.albumPhotos = state.albumPhotos.filter((p) => p.id !== id);
    saveState(state);
    return { interval_seconds: state.albumInterval, photos: state.albumPhotos };
  },

  async ingest(text: string, image: File | null): Promise<IngestResponse> {
    const clean = text.trim() || (image ? `药盒识别示例（${image.name}）：维生素 D3 每次1粒` : "");
    if (!clean) {
      return { intent: "noop", message: "请输入文字或选择图片", item: null, candidates: [] };
    }
    const parcelMatch = /(取件码|提货码|取货码|菜鸟驿站|丰巢|兔喜|快递柜)[^\w]{0,6}([A-Za-z0-9](?:[A-Za-z0-9-]{2,14}[A-Za-z0-9]))/.exec(clean);
    if (!image && parcelMatch) {
      const code = parcelMatch[2].toUpperCase();
      const station = clean.includes("丰巢") ? "丰巢快递柜" : clean.includes("菜鸟") ? "菜鸟驿站" : "驿站";
      const item = await demoApi.createItem({
        type: "list",
        title: `取件码 ${code} · ${station}`,
        due_at: null,
        recurrence_type: "none",
        is_lunar: false,
        countdown_mode: "down",
        remind_before_days: 0,
        keep_active_on_complete: false,
        source_raw: clean,
      });
      return {
        intent: "parcel_created",
        message: `已识别并上屏：${item.title}`,
        item,
        candidates: [],
      };
    }
    const isList = /^(买|采购|buy\s)/i.test(clean);
    const isCountdown = /(生日|纪念日|birthday|anniversary)/i.test(clean);
    const now = new Date();
    const item = await demoApi.createItem({
      type: isList ? "list" : isCountdown ? "countdown" : "event",
      title: clean.slice(0, 40),
      due_at: isList ? null : isoAt(addDays(now, isCountdown ? 7 : 1), isCountdown ? 9 : 15, 0),
      recurrence_type: image ? "daily" : "none",
      is_lunar: false,
      countdown_mode: "down",
      remind_before_days: isCountdown ? 3 : 0,
      keep_active_on_complete: Boolean(image),
      source_raw: clean,
    });
    return {
      intent: "create",
      message: image
        ? `演示模式已模拟识别药盒并创建每日多次提醒：${item.title}`
        : `演示模式已解析并添加到看板：${item.title}`,
      item,
      candidates: [],
    };
  },

  async getTemplates(): Promise<HouseholdTemplates> {
    return structuredClone(loadState().templates);
  },

  async saveTemplates(payload: HouseholdTemplates): Promise<HouseholdTemplates> {
    const state = loadState();
    state.templates = { ...payload, is_custom: true };
    saveState(state);
    return structuredClone(state.templates);
  },

  async resetTemplates(): Promise<HouseholdTemplates> {
    const state = loadState();
    state.templates = structuredClone(DEFAULT_TEMPLATES);
    saveState(state);
    return structuredClone(state.templates);
  },

  async getPlugins(): Promise<PluginsState> {
    return buildPluginsState(loadState());
  },

  async togglePlugin(pluginId: string, enabled: boolean): Promise<PluginManifest> {
    const state = loadState();
    const manifest = PLUGIN_MANIFESTS.find((m) => m.id === pluginId);
    if (!manifest) throw new Error("插件不存在");
    const set = new Set(state.enabledPlugins);
    if (enabled) set.add(pluginId);
    else set.delete(pluginId);
    state.enabledPlugins = PLUGIN_MANIFESTS.map((m) => m.id).filter((id) => set.has(id));
    saveState(state);
    return { ...manifest, enabled, config: {} };
  },

  async applyPluginPreset(presetId: string): Promise<PluginsState> {
    const state = loadState();
    const preset = PLUGIN_PRESETS.find((p) => p.id === presetId);
    if (!preset) throw new Error("预设不存在");
    state.enabledPlugins = [...preset.enabled_ids];
    saveState(state);
    return buildPluginsState(state);
  },

  async getMealPlan(): Promise<{ enabled: boolean; today_meal: string | null; week: MealDayEntry[] }> {
    const state = loadState();
    return {
      enabled: state.enabledPlugins.includes("meal-plan"),
      today_meal: state.mealPlan[isoDate(new Date())] || null,
      week: buildWeekMeals(state),
    };
  },

  async updateMealPlan(
    entries: MealDayEntry[],
  ): Promise<{ enabled: boolean; today_meal: string | null; week: MealDayEntry[] }> {
    const state = loadState();
    for (const e of entries) {
      if (e.meal.trim()) state.mealPlan[e.date] = e.meal.trim();
      else delete state.mealPlan[e.date];
    }
    saveState(state);
    return {
      enabled: state.enabledPlugins.includes("meal-plan"),
      today_meal: state.mealPlan[isoDate(new Date())] || null,
      week: buildWeekMeals(state),
    };
  },

  async getKidChores(): Promise<KidChoresState> {
    return structuredClone(loadState().kidChores);
  },

  async addKidChore(payload: {
    title: string;
    assignee?: string;
    stars?: number;
  }): Promise<KidChoresState> {
    const state = loadState();
    state.kidChores.chores.push({
      id: uid("ch"),
      title: payload.title.trim(),
      assignee: (payload.assignee || "").trim(),
      stars: payload.stars || 1,
      done_today: false,
    });
    saveState(state);
    return structuredClone(state.kidChores);
  },

  async toggleKidChore(id: string): Promise<KidChoresState> {
    const state = loadState();
    const chore = state.kidChores.chores.find((c) => c.id === id);
    if (!chore) throw new Error("任务不存在");
    chore.done_today = !chore.done_today;
    state.kidChores.stars_total = Math.max(
      0,
      state.kidChores.stars_total + (chore.done_today ? chore.stars : -chore.stars),
    );
    saveState(state);
    return structuredClone(state.kidChores);
  },

  async deleteKidChore(id: string): Promise<KidChoresState> {
    const state = loadState();
    state.kidChores.chores = state.kidChores.chores.filter((c) => c.id !== id);
    saveState(state);
    return structuredClone(state.kidChores);
  },

  async resetKidStars(): Promise<KidChoresState> {
    const state = loadState();
    state.kidChores.stars_total = 0;
    for (const c of state.kidChores.chores) c.done_today = false;
    saveState(state);
    return structuredClone(state.kidChores);
  },

  async getIcsImport(): Promise<{
    enabled: boolean;
    feeds: IcsFeed[];
    events: Array<Record<string, unknown>>;
  }> {
    const state = loadState();
    return {
      enabled: state.enabledPlugins.includes("ics-import"),
      feeds: state.icsFeeds,
      events: state.externalEvents as unknown as Array<Record<string, unknown>>,
    };
  },

  async saveIcsFeeds(
    feeds: Array<Omit<IcsFeed, "id"> & { id?: string }>,
  ): Promise<{ feeds: IcsFeed[] }> {
    const state = loadState();
    state.icsFeeds = feeds.map((f) => ({
      id: f.id || uid("feed"),
      name: f.name,
      color: f.color,
      url: f.url,
    }));
    saveState(state);
    return { feeds: state.icsFeeds };
  },

  async syncIcsFeeds(): Promise<{ count: number; errors: string[] }> {
    const state = loadState();
    return { count: state.externalEvents.length, errors: [] };
  },

  async getPending(status: "pending" | "all" = "pending"): Promise<PendingAction[]> {
    const state = loadState();
    const list = state.pending || [];
    return list
      .filter((p) => (status === "all" ? true : p.status === status))
      .map((p) => {
        if (!p.target_item_id) return p;
        const target = state.items.find((i) => i.id === p.target_item_id) || null;
        if (!target) return { ...p, target_item: null, diff: [] };
        const diff = [];
        for (const k of ["title", "due_at", "remind_at", "recurrence_type", "keep_active_on_complete"] as const) {
          const oldVal = (target as unknown as Record<string, unknown>)[k];
          const newVal = p.payload[k];
          if (String(oldVal ?? "") !== String(newVal ?? "")) {
            diff.push({ field: k, before: oldVal ?? null, after: newVal ?? null });
          }
        }
        return { ...p, target_item: enrichItem(state, target), diff };
      });
  },

  async getPendingCount(): Promise<{ pending: number }> {
    const state = loadState();
    return { pending: (state.pending || []).filter((p) => p.status === "pending").length };
  },

  async approvePending(
    id: string,
    body: { mode?: "apply" | "keep_both"; payload?: Record<string, unknown> } = {},
  ): Promise<PendingApproveResponse> {
    const state = loadState();
    state.pending = state.pending || [];
    const entry = state.pending.find((p) => p.id === id);
    if (!entry) throw new Error("待确认记录不存在");
    const merged = { ...entry.payload, ...(body.payload || {}) };
    const mode = body.mode || "apply";
    const nowIso = isoAt(new Date(), new Date().getHours(), new Date().getMinutes());
    let committed: BoardItem | null = null;
    if (mode === "apply" && entry.action_kind === "update" && entry.target_item_id) {
      const target = state.items.find((i) => i.id === entry.target_item_id);
      if (target) {
        Object.assign(target, merged, {
          source_raw: entry.source_raw,
          source_channel: entry.source_channel,
          updated_at: nowIso,
        });
        committed = enrichItem(state, target);
      }
    }
    if (!committed) {
      const created: BoardItem = {
        id: uid("item"),
        type: (merged.type as BoardItem["type"]) || "event",
        title: String(merged.title || ""),
        due_at: (merged.due_at as string | null) ?? null,
        remind_at: (merged.remind_at as string | null) ?? null,
        recurrence_type: (merged.recurrence_type as BoardItem["recurrence_type"]) || "none",
        recurrence_val: (merged.recurrence_val as string | null) ?? null,
        is_lunar: Boolean(merged.is_lunar),
        countdown_mode: (merged.countdown_mode as BoardItem["countdown_mode"]) || "down",
        remind_before_days: Number(merged.remind_before_days || 0),
        keep_active_on_complete: Boolean(merged.keep_active_on_complete),
        status: "active",
        source_raw: entry.source_raw,
        source_channel: entry.source_channel,
        created_at: nowIso,
        updated_at: nowIso,
        completed_at: null,
        archived_at: null,
        remind_notified_at: null,
        is_recurring: ((merged.recurrence_type as string) || "none") !== "none",
        days_delta: diffDays((merged.due_at as string | null) ?? null),
        countdown_text: null,
        alert_active: false,
        target_date: merged.due_at ? String(merged.due_at).slice(0, 10) : null,
        today_count: 0,
        last_completed_at: null,
      };
      state.items.unshift(created);
      committed = enrichItem(state, created);
    }
    entry.status = mode === "keep_both" ? "kept_both" : "approved";
    entry.resolved_at = nowIso;
    saveState(state);
    return { ok: true, mode, item: committed, pending: entry };
  },

  async dismissPending(id: string): Promise<PendingAction> {
    const state = loadState();
    state.pending = state.pending || [];
    const entry = state.pending.find((p) => p.id === id);
    if (!entry) throw new Error("待确认记录不存在");
    entry.status = "dismissed";
    entry.resolved_at = isoAt(new Date(), new Date().getHours(), new Date().getMinutes());
    saveState(state);
    return entry;
  },

  uploadImageUrl(filename: string): string {
    return `./${encodeURIComponent(filename)}`;
  },

  async getQuietHours(): Promise<QuietHoursState> {
    const state = loadState();
    return (
      state.quietHours || {
        quiet_enabled: true,
        quiet_start: "22:00",
        quiet_end: "07:30",
        nap_enabled: false,
        nap_start: "13:00",
        nap_end: "14:30",
        max_tts_per_hour: 4,
        daypart_focus_default: false,
        is_quiet_now: false,
        quiet_reason: null,
        tts_sent_last_hour: 0,
      }
    );
  },

  async updateQuietHours(payload: Partial<QuietHoursState>): Promise<QuietHoursState> {
    const state = loadState();
    const current = await demoApi.getQuietHours();
    state.quietHours = { ...current, ...payload };
    saveState(state);
    return state.quietHours;
  },

  async getEmailIntake(): Promise<EmailIntakeConfig> {
    const state = loadState();
    return (
      state.emailIntake || {
        enabled: state.enabledPlugins.includes("email-intake"),
        imap_host: "",
        imap_port: 993,
        username: "",
        has_password: false,
        folder: "INBOX",
        sender_filter: "",
        last_sync_at: null,
        last_count: 0,
        last_error: null,
      }
    );
  },

  async saveEmailIntake(payload: Partial<EmailIntakeConfig> & { password?: string }): Promise<EmailIntakeConfig> {
    const state = loadState();
    const current = await demoApi.getEmailIntake();
    state.emailIntake = {
      ...current,
      imap_host: payload.imap_host ?? current.imap_host,
      imap_port: payload.imap_port ?? current.imap_port,
      username: payload.username ?? current.username,
      has_password: Boolean(payload.password) || current.has_password,
      folder: payload.folder ?? current.folder,
      sender_filter: payload.sender_filter ?? current.sender_filter,
    };
    saveState(state);
    return state.emailIntake;
  },

  async syncEmailIntake(): Promise<EmailIntakeConfig & { ok: boolean; fetched: number; queued: number }> {
    const current = await demoApi.getEmailIntake();
    return { ...current, ok: true, fetched: 0, queued: 0 };
  },
};
