import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent } from "react";
import { api } from "../api";
import { boardHref } from "../demo/config";
import { useLocale } from "../i18n";
import { useLiveSync } from "../hooks/useLiveSync";
import { AlbumImportButton } from "./AlbumImportButton";
import { PluginsTab } from "./PluginsTab";
import { PendingInbox } from "./PendingInbox";
import type { Theme } from "../theme";
import type {
  AlbumSettings,
  BoardItem,
  BriefingPreview,
  CompletionLog,
  CountdownMode,
  HealthResponse,
  HouseholdTemplates,
  IngestResponse,
  ItemPayload,
  ItemStatus,
  ItemType,
  MealDayEntry,
  PendingAction,
  PluginManifest,
  PluginsState,
  QuietHoursState,
  RecurrenceType,
  RoutineTemplate,
  WeatherSnapshot,
} from "../types";
import {
  formatDate,
  formatTime,
  isoToLocalInput,
  pad2,
  recurrenceLabel,
  relativeAgoLabel,
  sourceLabel,
  typeLabel,
} from "../utils";
import {
  ArrowLeftIcon,
  CheckCircleIcon,
  CheckIcon,
  ClockIcon,
  CopyIcon,
  CpuIcon,
  DatabaseIcon,
  EditIcon,
  ImageIcon,
  MessageSquareIcon,
  MoonIcon,
  PaperclipIcon,
  PlusIcon,
  RadioIcon,
  RefreshIcon,
  RepeatIcon,
  RotateCcwIcon,
  SearchIcon,
  ServerIcon,
  SparkIcon,
  SunIcon,
  TrashIcon,
  UploadIcon,
  VolumeIcon,
  XIcon,
} from "./Icons";

type AdminTab = "console" | "album" | "plugins" | "system";
type FilterKey =
  | "pending"
  | "all"
  | "highlight"
  | "event"
  | "list"
  | "countdown"
  | "done"
  | "logs"
  | "archived";

interface ToastState {
  id: number;
  message: string;
  sub?: string;
  onUndo?: () => void;
}

interface FormState {
  type: ItemType;
  title: string;
  due_at: string; // datetime-local / date / lunar MM-DD
  remind_time: string; // HH:MM
  recurrence_type: RecurrenceType;
  weekdays: string[]; // "1".."7"
  month_day: string; // "1".."31"
  year_md: string; // "MM-DD"
  interval_days: string; // "3"
  is_lunar: boolean;
  countdown_mode: CountdownMode;
  remind_before_days: number;
  keep_active_on_complete: boolean;
  status: ItemStatus;
}

const AI_QUICK_EXAMPLES = [
  "周五下午3点打疫苗",
  "每周一三五20点浇花",
  "农历八月十五妈妈生日",
  "买牛奶和纸尿裤",
];

const WEEKDAY_ITEMS: Array<{ value: string; label: string }> = [
  { value: "1", label: "一" },
  { value: "2", label: "二" },
  { value: "3", label: "三" },
  { value: "4", label: "四" },
  { value: "5", label: "五" },
  { value: "6", label: "六" },
  { value: "7", label: "日" },
];

const TYPE_OPTIONS: Array<{ value: ItemType; label: string }> = [
  { value: "highlight", label: "强提醒" },
  { value: "event", label: "日程" },
  { value: "list", label: "清单" },
  { value: "countdown", label: "纪念日" },
];

const RECURRENCE_OPTIONS: Array<{ value: RecurrenceType; label: string }> = [
  { value: "none", label: "不重复" },
  { value: "daily", label: "每天" },
  { value: "weekly", label: "每周" },
  { value: "monthly", label: "每月" },
  { value: "interval_days", label: "间隔天" },
];

function blankForm(): FormState {
  return {
    type: "event",
    title: "",
    due_at: "",
    remind_time: "",
    recurrence_type: "none",
    weekdays: ["1", "3", "5"],
    month_day: "1",
    year_md: "",
    interval_days: "3",
    is_lunar: false,
    countdown_mode: "down",
    remind_before_days: 3,
    keep_active_on_complete: false,
    status: "active",
  };
}

function itemToForm(item: BoardItem): FormState {
  const localDue = isoToLocalInput(item.due_at);
  const dueValue =
    item.type === "countdown" && localDue.length >= 10
      ? localDue.slice(0, 10)
      : localDue;
  const localRemind = isoToLocalInput(item.remind_at);
  const remindTime = localRemind.length >= 16 ? localRemind.slice(11, 16) : "";
  const weekdays =
    item.recurrence_type === "weekly" && item.recurrence_val
      ? item.recurrence_val.split(",").filter(Boolean)
      : ["1", "3", "5"];

  return {
    type: item.type,
    title: item.title,
    due_at: dueValue,
    remind_time: remindTime,
    recurrence_type: item.recurrence_type,
    weekdays,
    month_day:
      item.recurrence_type === "monthly" && item.recurrence_val
        ? item.recurrence_val
        : "1",
    year_md:
      item.recurrence_type === "yearly" && item.recurrence_val
        ? item.recurrence_val
        : dueValue.length >= 10
          ? dueValue.slice(5, 10)
          : "",
    interval_days:
      item.recurrence_type === "interval_days" && item.recurrence_val
        ? item.recurrence_val
        : "3",
    is_lunar: item.is_lunar,
    countdown_mode: item.countdown_mode,
    remind_before_days: item.remind_before_days,
    keep_active_on_complete: Boolean(item.keep_active_on_complete),
    status: item.status,
  };
}

function buildPayload(form: FormState): {
  payload?: ItemPayload;
  error?: string;
} {
  const title = form.title.trim();
  if (!title) return { error: "请先填写事项标题" };

  if (form.type === "list") {
    return {
      payload: {
        type: "list",
        title,
        due_at: null,
        remind_at: null,
        recurrence_type: "none",
        recurrence_val: null,
        is_lunar: false,
        countdown_mode: "down",
        remind_before_days: 0,
        keep_active_on_complete: form.keep_active_on_complete,
      },
    };
  }

  let dueAt: string | null = null;
  let yearlyFromInput = "";
  const rawDue = form.due_at.trim();

  if (rawDue) {
    if (/^\d{1,2}[-/.]\d{1,2}$/.test(rawDue)) {
      const [m, d] = rawDue.split(/[-/.]/).map((n) => pad2(Number(n)));
      yearlyFromInput = `${m}-${d}`;
      dueAt = null;
    } else if (/^\d{4}-\d{2}-\d{2}$/.test(rawDue)) {
      dueAt = `${rawDue}T00:00:00`;
      yearlyFromInput = rawDue.slice(5, 10);
    } else {
      dueAt = rawDue;
      if (rawDue.length >= 10) yearlyFromInput = rawDue.slice(5, 10);
    }
  }

  let remindAt: string | null = null;
  if (form.remind_time.trim()) {
    const baseDate =
      rawDue && /^\d{4}-\d{2}-\d{2}/.test(rawDue)
        ? rawDue.slice(0, 10)
        : (() => {
            const now = new Date();
            return `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}`;
          })();
    remindAt = `${baseDate}T${form.remind_time.trim()}`;
  }

  let recurrenceType: RecurrenceType = form.recurrence_type;
  let recurrenceVal: string | null = null;

  if (form.type === "countdown") {
    if (form.is_lunar && recurrenceType === "none") {
      recurrenceType = "yearly";
    }
    if (recurrenceType === "yearly") {
      recurrenceVal = (form.year_md.trim() || yearlyFromInput) || null;
      if (!recurrenceVal && !dueAt) {
        return { error: "请填写纪念日日期（公历日期或农历 MM-DD）" };
      }
    }
  } else {
    if (recurrenceType === "weekly") {
      if (form.weekdays.length === 0) {
        return { error: "请至少选择一天作为每周重复日" };
      }
      recurrenceVal = [...form.weekdays].sort().join(",");
    } else if (recurrenceType === "monthly") {
      recurrenceVal = form.month_day.trim() || "1";
    } else if (recurrenceType === "yearly") {
      recurrenceVal = (form.year_md.trim() || yearlyFromInput) || null;
      if (!recurrenceVal) return { error: "请填写每年重复日期（MM-DD）" };
    } else if (recurrenceType === "interval_days") {
      const days = Number(form.interval_days);
      if (!days || days < 1) return { error: "间隔天数必须大于 0" };
      recurrenceVal = String(Math.floor(days));
    }
  }

  return {
    payload: {
      type: form.type,
      title,
      due_at: dueAt,
      remind_at: remindAt,
      recurrence_type: recurrenceType,
      recurrence_val: recurrenceVal,
      is_lunar: form.type === "countdown" ? form.is_lunar : false,
      countdown_mode: form.type === "countdown" ? form.countdown_mode : "down",
      remind_before_days:
        form.type === "countdown" ? Number(form.remind_before_days) || 0 : 0,
      keep_active_on_complete:
        form.type === "countdown" ? false : form.keep_active_on_complete,
    },
  };
}

function ItemDynamicFields({
  value,
  onChange,
  compact = false,
}: {
  value: FormState;
  onChange: (next: FormState) => void;
  compact?: boolean;
}) {
  const { tr } = useLocale();
  const patch = (partial: Partial<FormState>) => onChange({ ...value, ...partial });

  const toggleWeekday = (day: string) => {
    const exists = value.weekdays.includes(day);
    const next = exists
      ? value.weekdays.filter((item) => item !== day)
      : [...value.weekdays, day];
    patch({ weekdays: next });
  };

  return (
    <div className="adm-form-stack">
      {/* 类型 4 分段胶囊 */}
      <div className="adm-seg-4" role="group" aria-label={tr("事项类型", "Item type")}>
        {TYPE_OPTIONS.map((option) => (
          <button
            type="button"
            key={option.value}
            className={value.type === option.value ? "is-active" : ""}
            onClick={() => {
              const next: Partial<FormState> = { type: option.value };
              if (option.value === "countdown") {
                next.recurrence_type = value.is_lunar ? "yearly" : "none";
                if (value.remind_before_days === 0) next.remind_before_days = 3;
              }
              if (option.value === "list") {
                next.recurrence_type = "none";
              }
              patch(next);
            }}
          >
            {tr(
              option.label,
              option.value === "highlight"
                ? "Alert"
                : option.value === "event"
                  ? "Event"
                  : option.value === "list"
                    ? "List"
                    : "Countdown",
            )}
          </button>
        ))}
      </div>

      {/* 标题输入 */}
      <input
        type="text"
        className="adm-input"
        value={value.title}
        onChange={(event) => patch({ title: event.target.value })}
        placeholder={
          value.type === "list"
            ? tr("例如：买全脂牛奶、补货纸尿裤", "e.g. Whole milk, diapers")
            : value.type === "countdown"
              ? tr("例如：妈妈生日、结婚纪念日", "e.g. Mom's birthday, anniversary")
              : tr("例如：周六上午带娃体检", "e.g. Pediatrician visit Sat morning")
        }
        autoFocus={!compact}
        required
      />

      {/* 动态字段 1：日程 / 强提醒 */}
      {(value.type === "event" || value.type === "highlight") && (
        <>
          <div className="adm-grid-2">
            <label className="adm-field">
              <span>{tr("日期时间", "Date & time")}</span>
              <input
                type="datetime-local"
                className="adm-input adm-input-sm adm-tabular"
                value={value.due_at}
                onChange={(event) => patch({ due_at: event.target.value })}
              />
            </label>
            <label className="adm-field">
              <span>{tr("小爱播报时间（可选）", "Voice reminder (optional)")}</span>
              <input
                type="time"
                className="adm-input adm-input-sm adm-tabular"
                value={value.remind_time}
                onChange={(event) => patch({ remind_time: event.target.value })}
              />
            </label>
          </div>

          <div className="adm-field">
            <span>{tr("重复规则", "Repeat")}</span>
            <div className="adm-chip-row">
              {RECURRENCE_OPTIONS.map((opt) => (
                <button
                  type="button"
                  key={opt.value}
                  className={`adm-rec-chip ${
                    value.recurrence_type === opt.value ? "is-active" : ""
                  }`}
                  onClick={() => patch({ recurrence_type: opt.value })}
                >
                  {tr(
                    opt.label,
                    opt.value === "none"
                      ? "Once"
                      : opt.value === "daily"
                        ? "Daily"
                        : opt.value === "weekly"
                          ? "Weekly"
                          : opt.value === "monthly"
                            ? "Monthly"
                            : "Interval",
                  )}
                </button>
              ))}
            </div>

            {value.recurrence_type === "weekly" && (
              <div className="adm-weekday-row">
                {WEEKDAY_ITEMS.map((day) => (
                  <button
                    type="button"
                    key={day.value}
                    className={`adm-weekday-btn ${
                      value.weekdays.includes(day.value) ? "is-active" : ""
                    }`}
                    onClick={() => toggleWeekday(day.value)}
                  >
                    {day.label}
                  </button>
                ))}
              </div>
            )}

            {value.recurrence_type === "monthly" && (
              <div className="adm-inline-rule">
                <span>每月第</span>
                <input
                  type="number"
                  min={1}
                  max={31}
                  value={value.month_day}
                  onChange={(event) => patch({ month_day: event.target.value })}
                  className="adm-input adm-input-num adm-tabular"
                />
                <span>日自动重复</span>
              </div>
            )}

            {value.recurrence_type === "interval_days" && (
              <div className="adm-inline-rule">
                <span>每隔</span>
                <input
                  type="number"
                  min={1}
                  max={365}
                  value={value.interval_days}
                  onChange={(event) => patch({ interval_days: event.target.value })}
                  className="adm-input adm-input-num adm-tabular"
                />
                <span>天自动重置</span>
              </div>
            )}
          </div>
        </>
      )}

      {/* 动态字段 2：纪念日 */}
      {value.type === "countdown" && (
        <div className="adm-form-stack">
          <div className="adm-toggle-pair">
            <div className="adm-seg-2">
              {[
                { val: false, label: "公历" },
                { val: true, label: "农历" },
              ].map((opt) => (
                <button
                  type="button"
                  key={String(opt.val)}
                  className={value.is_lunar === opt.val ? "is-active" : ""}
                  onClick={() =>
                    patch({
                      is_lunar: opt.val,
                      recurrence_type: opt.val ? "yearly" : value.recurrence_type,
                    })
                  }
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <div className="adm-seg-2">
              {[
                { val: "down" as CountdownMode, label: "倒数日" },
                { val: "up" as CountdownMode, label: "正数日" },
              ].map((opt) => (
                <button
                  type="button"
                  key={opt.val}
                  className={value.countdown_mode === opt.val ? "is-active" : ""}
                  onClick={() => patch({ countdown_mode: opt.val })}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <div className="adm-grid-2">
            <label className="adm-field">
              <span>{value.is_lunar ? "农历日期（MM-DD）" : "公历日期"}</span>
              <input
                type={value.is_lunar ? "text" : "date"}
                className="adm-input adm-input-sm adm-tabular"
                value={value.is_lunar ? value.year_md || value.due_at : value.due_at}
                onChange={(event) =>
                  value.is_lunar
                    ? patch({
                        year_md: event.target.value,
                        due_at: /^\d{4}-\d{2}-\d{2}/.test(event.target.value)
                          ? event.target.value
                          : "",
                      })
                    : patch({ due_at: event.target.value })
                }
                placeholder={value.is_lunar ? "例如 08-15 或 11-26" : undefined}
              />
            </label>
            <label className="adm-field">
              <span>提前预警天数</span>
              <div className="adm-input-unit-wrap">
                <input
                  type="number"
                  min={0}
                  max={365}
                  className="adm-input adm-input-sm adm-tabular"
                  value={value.remind_before_days}
                  onChange={(event) =>
                    patch({ remind_before_days: Number(event.target.value) })
                  }
                />
                <span>天</span>
              </div>
            </label>
          </div>

          {!value.is_lunar && (
            <label className="adm-inline-rule adm-check-row">
              <input
                type="checkbox"
                checked={value.recurrence_type === "yearly"}
                onChange={(event) =>
                  patch({
                    recurrence_type: event.target.checked ? "yearly" : "none",
                    year_md:
                      event.target.checked && value.due_at.length >= 10
                        ? value.due_at.slice(5, 10)
                        : value.year_md,
                  })
                }
              />
              <span>每年自动循环</span>
            </label>
          )}
        </div>
      )}

      {/* 动态字段 3：清单 */}
      {value.type === "list" && (
        <p className="adm-hint-line">
          常驻清单项会固定展示在客厅看板右下角，长按 0.5 秒划掉；清空后自动切换居家瞬间画廊。
        </p>
      )}

      {/* 一天多次看护计次开关（除纪念日外） */}
      {value.type !== "countdown" && (
        <label className="adm-inline-rule adm-check-row">
          <input
            type="checkbox"
            checked={value.keep_active_on_complete}
            onChange={(event) =>
              patch({ keep_active_on_complete: event.target.checked })
            }
          />
          <span>
            {tr(
              "一天多次记录（完成后不消失，适合喂奶 / 用药等高频看护）",
              "Multi-dose log (stays on board after each check-off)",
            )}
          </span>
        </label>
      )}
    </div>
  );
}

export function Admin({
  theme,
  onToggleTheme,
}: {
  theme: Theme;
  onToggleTheme: () => void;
}) {
  const { locale, isEn, toggleLocale, tr } = useLocale();
  const [activeTab, setActiveTab] = useState<AdminTab>("console");
  const [isRefreshing, setIsRefreshing] = useState(false);

  const [items, setItems] = useState<BoardItem[]>([]);
  const [pendingActions, setPendingActions] = useState<PendingAction[]>([]);
  const [pendingBusyId, setPendingBusyId] = useState<string | null>(null);
  const [provenanceItem, setProvenanceItem] = useState<BoardItem | null>(null);
  const [lightboxImage, setLightboxImage] = useState<{ url: string; label: string } | null>(null);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [filterKey, setFilterKey] = useState<FilterKey>("all");

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [weather, setWeather] = useState<WeatherSnapshot | null>(null);
  const [briefingPreview, setBriefingPreview] = useState<BriefingPreview | null>(null);
  const [pluginsState, setPluginsState] = useState<PluginsState | null>(null);
  const [quietHours, setQuietHours] = useState<QuietHoursState | null>(null);
  const [quietBusy, setQuietBusy] = useState(false);
  const [album, setAlbum] = useState<AlbumSettings | null>(null);
  const [albumInterval, setAlbumInterval] = useState(10);
  const [albumBusy, setAlbumBusy] = useState(false);

  // Songloft Webhook 一键检测/注册
  const [webhookUrl, setWebhookUrl] = useState(
    () => `${window.location.origin}/api/xiaoai/webhook`,
  );
  const [webhookBusy, setWebhookBusy] = useState(false);
  const [webhookStatus, setWebhookStatus] = useState<string | null>(null);
  const [webhookList, setWebhookList] = useState<string[]>([]);

  // 智能录入
  const [ingestText, setIngestText] = useState("");
  const [ingestFile, setIngestFile] = useState<File | null>(null);
  const [ingestPreviewUrl, setIngestPreviewUrl] = useState<string | null>(null);
  const [ingesting, setIngesting] = useState(false);
  const [ingestResult, setIngestResult] = useState<IngestResponse | null>(null);
  const aiFileInputRef = useRef<HTMLInputElement | null>(null);

  // 手动新建
  const [addForm, setAddForm] = useState<FormState>(blankForm);
  const [adding, setAdding] = useState(false);

  // 内置采购与长周期模板（默认收起 + 可自定义替换）
  const [templates, setTemplates] = useState<HouseholdTemplates>({
    shopping: [],
    routines: [],
    is_custom: false,
  });
  const [templatesOpen, setTemplatesOpen] = useState(false);
  const [activeTemplateId, setActiveTemplateId] = useState<string | null>(null);
  const [quickAddingTitle, setQuickAddingTitle] = useState<string | null>(null);
  const [tplModalOpen, setTplModalOpen] = useState(false);
  const [tplShoppingText, setTplShoppingText] = useState("");
  const [tplRoutinesDraft, setTplRoutinesDraft] = useState<RoutineTemplate[]>([]);
  const [tplBusy, setTplBusy] = useState(false);

  // 编辑弹窗
  const [editing, setEditing] = useState<BoardItem | null>(null);
  const [editForm, setEditForm] = useState<FormState>(blankForm);
  const [savingEdit, setSavingEdit] = useState(false);

  // 留痕时间线与补录
  const todayInputValue = () => {
    const now = new Date();
    return `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}`;
  };
  const nowLocalInputValue = () => {
    const now = new Date();
    return `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}T${pad2(now.getHours())}:${pad2(now.getMinutes())}`;
  };
  const [logsDate, setLogsDate] = useState<string>(todayInputValue);
  const [logs, setLogs] = useState<CompletionLog[]>([]);
  const [todayLogsCount, setTodayLogsCount] = useState(0);
  const [logsLoading, setLogsLoading] = useState(false);
  const [logItemId, setLogItemId] = useState("");
  const [logTime, setLogTime] = useState<string>(nowLocalInputValue);
  const [logNote, setLogNote] = useState("");
  const [logBusy, setLogBusy] = useState(false);
  const [editingLog, setEditingLog] = useState<CompletionLog | null>(null);
  const [editLogTime, setEditLogTime] = useState("");
  const [editLogNote, setEditLogNote] = useState("");

  // 错误与 Toast
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<ToastState | null>(null);
  const toastTimerRef = useRef<number | undefined>(undefined);

  const notify = useCallback(
    (message: string, sub?: string, onUndo?: () => void) => {
      if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
      setToast({ id: Date.now(), message, sub, onUndo });
      toastTimerRef.current = window.setTimeout(() => setToast(null), 4500);
    },
    [],
  );

  useEffect(
    () => () => {
      if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    },
    [],
  );

  useEffect(() => {
    if (!ingestFile) {
      setIngestPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(ingestFile);
    setIngestPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [ingestFile]);

  const loadItems = useCallback(async () => {
    try {
      const next = await api.getItems({
        include_done: true,
        include_archived: true,
      });
      setItems(next);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "读取事项失败");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadHealth = useCallback(async () => {
    try {
      setHealth(await api.health());
    } catch {
      setHealth(null);
    }
  }, []);

  const loadWeather = useCallback(async () => {
    try {
      setWeather(await api.getWeather());
    } catch {
      setWeather(null);
    }
  }, []);

  const loadAlbum = useCallback(async () => {
    try {
      const next = await api.getAlbumSettings();
      setAlbum(next);
      setAlbumInterval(next.interval_seconds);
    } catch {
      setAlbum(null);
    }
  }, []);

  const loadLogs = useCallback(async () => {
    setLogsLoading(true);
    try {
      const today = todayInputValue();
      const [selectedLogs, todayLogs] = await Promise.all([
        api.getLogs({ date: logsDate }),
        logsDate === today ? Promise.resolve(null) : api.getLogs({ date: today }),
      ]);
      setLogs(selectedLogs);
      setTodayLogsCount(todayLogs ? todayLogs.length : selectedLogs.length);
    } catch {
      setLogs([]);
    } finally {
      setLogsLoading(false);
    }
  }, [logsDate]);

  const loadTemplates = useCallback(async () => {
    try {
      setTemplates(await api.getTemplates());
    } catch {
      // 忽略临时失败，保持已有模板
    }
  }, []);

  const loadBriefingPreview = useCallback(async () => {
    try {
      setBriefingPreview(await api.getBriefingPreview());
    } catch {
      setBriefingPreview(null);
    }
  }, []);

  const loadPlugins = useCallback(async () => {
    try {
      setPluginsState(await api.getPlugins());
    } catch {
      setPluginsState(null);
    }
  }, []);

  const loadPending = useCallback(async () => {
    try {
      setPendingActions(await api.getPending("pending"));
    } catch {
      setPendingActions([]);
    }
  }, []);

  const loadQuietHours = useCallback(async () => {
    try {
      setQuietHours(await api.getQuietHours());
    } catch {
      setQuietHours(null);
    }
  }, []);

  const refreshAll = useCallback(() => {
    void loadItems();
    void loadPending();
    void loadHealth();
    void loadWeather();
    void loadAlbum();
    void loadLogs();
    void loadTemplates();
    void loadBriefingPreview();
    void loadPlugins();
    void loadQuietHours();
  }, [
    loadAlbum,
    loadBriefingPreview,
    loadHealth,
    loadItems,
    loadLogs,
    loadPending,
    loadPlugins,
    loadQuietHours,
    loadTemplates,
    loadWeather,
  ]);

  const hasPlugin = useCallback(
    (id: string) =>
      !pluginsState || pluginsState.enabled_plugins.includes(id),
    [pluginsState],
  );

  useLiveSync(refreshAll);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  const handleManualRefresh = () => {
    setIsRefreshing(true);
    Promise.all([loadItems(), loadHealth(), loadWeather(), loadAlbum(), loadLogs()]).finally(
      () => {
        window.setTimeout(() => setIsRefreshing(false), 320);
        notify("已同步最新状态");
      },
    );
  };

  // 计数与过滤
  const counts = useMemo(() => {
    const active = items.filter((i) => i.status === "active");
    return {
      pending: pendingActions.length,
      all: active.length,
      highlight: active.filter((i) => i.type === "highlight").length,
      event: active.filter((i) => i.type === "event").length,
      list: active.filter((i) => i.type === "list").length,
      countdown: active.filter((i) => i.type === "countdown").length,
      done: items.filter((i) => i.status === "done").length,
      logs: todayLogsCount,
      archived: items.filter((i) => i.status === "archived").length,
    };
  }, [items, pendingActions.length, todayLogsCount]);

  const filteredItems = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    return items.filter((item) => {
      const matchTab =
        filterKey === "done"
          ? item.status === "done"
          : filterKey === "archived"
            ? item.status === "archived"
            : filterKey === "all"
              ? item.status === "active"
              : item.status === "active" && item.type === filterKey;
      const matchSearch = !query || item.title.toLowerCase().includes(query);
      return matchTab && matchSearch;
    });
  }, [items, filterKey, searchQuery]);

  // AI 智能录入
  const handleIngest = async (event?: FormEvent) => {
    event?.preventDefault();
    if (!ingestText.trim() && !ingestFile) {
      notify("请输入一句话或上传一张通知截图");
      return;
    }
    setIngesting(true);
    setError(null);
    setIngestResult(null);
    try {
      const result = await api.ingest(ingestText, ingestFile);
      setIngestResult(result);
      if (result.item) {
        setIngestText("");
        setIngestFile(null);
        notify(
          `已解析并上屏：${result.item.title}`,
          `归类为「${typeLabel(result.item.type)}」${
            result.item.is_recurring ? ` · ${recurrenceLabel(result.item)}` : ""
          }${result.item.is_lunar ? " · 农历" : ""}${
            result.item.keep_active_on_complete ? " · 多次计次" : ""
          }`,
        );
        await Promise.all([loadItems(), loadHealth(), loadPending()]);
      } else if (result.needs_review) {
        setIngestText("");
        setIngestFile(null);
        notify(result.message, tr("请在「待确认」中核对后上屏", "Verify in Review Inbox"));
        await Promise.all([loadPending(), loadHealth()]);
      } else {
        notify(result.message);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "智能录入失败");
    } finally {
      setIngesting(false);
    }
  };

  // 手动新建
  const handleAdd = async (event: FormEvent) => {
    event.preventDefault();
    const { payload, error: validationError } = buildPayload(addForm);
    if (!payload) {
      notify(validationError || "请检查表单内容");
      return;
    }
    setAdding(true);
    setError(null);
    try {
      const created = await api.createItem(payload);
      setAddForm(blankForm());
      setActiveTemplateId(null);
      notify(`已添加到看板：${created.title}`, "已通过 SSE 实时同步至客厅看板");
      await loadItems();
      await loadHealth();
    } catch (err) {
      setError(err instanceof Error ? err.message : "添加失败");
    } finally {
      setAdding(false);
    }
  };

  // 模板：采购一键直加（防重复 + 撤销）
  const activeListTitles = useMemo(
    () =>
      new Set(
        items
          .filter((i) => i.status === "active" && i.type === "list")
          .map((i) => i.title.trim()),
      ),
    [items],
  );

  const handleQuickAddShopping = async (title: string) => {
    const cleaned = title.trim();
    if (!cleaned || activeListTitles.has(cleaned) || quickAddingTitle) return;
    setQuickAddingTitle(cleaned);
    setError(null);
    try {
      const created = await api.createItem({
        type: "list",
        title: cleaned,
        due_at: null,
        remind_at: null,
        recurrence_type: "none",
        recurrence_val: null,
        is_lunar: false,
        countdown_mode: "down",
        remind_before_days: 0,
        keep_active_on_complete: false,
      });
      await Promise.all([loadItems(), loadHealth()]);
      notify(`已加入清单：${created.title}`, "点击右侧可撤销", () => {
        setToast(null);
        void api.deleteItem(created.id, true).then(() => {
          void loadItems();
          void loadHealth();
        });
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "加入清单失败");
    } finally {
      setQuickAddingTitle(null);
    }
  };

  // 模板：长周期与看护预填确认
  const applyRoutineTemplate = (tpl: RoutineTemplate) => {
    let dueValue = "";
    if (tpl.type !== "countdown" && tpl.due_day_offset !== null && tpl.due_day_offset !== undefined) {
      const target = new Date();
      target.setDate(target.getDate() + tpl.due_day_offset);
      const clockText = tpl.due_time || "09:00";
      dueValue = `${target.getFullYear()}-${pad2(target.getMonth() + 1)}-${pad2(target.getDate())}T${clockText}`;
    }
    const nextForm: FormState = {
      ...blankForm(),
      type: tpl.type,
      title: tpl.title,
      due_at: dueValue,
      remind_time: tpl.remind_time || "",
      recurrence_type: tpl.recurrence_type,
      weekdays:
        tpl.recurrence_type === "weekly" && tpl.recurrence_val
          ? tpl.recurrence_val.split(",").filter(Boolean)
          : ["1", "3", "5"],
      month_day:
        tpl.recurrence_type === "monthly" && tpl.recurrence_val
          ? tpl.recurrence_val
          : "1",
      year_md:
        tpl.recurrence_type === "yearly" && tpl.recurrence_val
          ? tpl.recurrence_val
          : "",
      interval_days:
        tpl.recurrence_type === "interval_days" && tpl.recurrence_val
          ? tpl.recurrence_val
          : "30",
      countdown_mode: tpl.countdown_mode || "down",
      remind_before_days: tpl.remind_before_days ?? 0,
      keep_active_on_complete: Boolean(tpl.keep_active_on_complete),
    };
    setAddForm(nextForm);
    setActiveTemplateId(tpl.id);
  };

  const openTemplateEditor = () => {
    setTplShoppingText(templates.shopping.join("\n"));
    setTplRoutinesDraft(templates.routines.map((r) => ({ ...r })));
    setTplModalOpen(true);
  };

  const addRoutineDraft = () => {
    setTplRoutinesDraft((prev) => [
      ...prev,
      {
        id: `tpl-${Date.now().toString(36)}`,
        title: "",
        hint: "",
        type: "event",
        recurrence_type: "interval_days",
        recurrence_val: "30",
        remind_time: "",
        due_time: "09:00",
        due_day_offset: 0,
        countdown_mode: "down",
        remind_before_days: 0,
        keep_active_on_complete: false,
      },
    ]);
  };

  const handleSaveTemplates = async (event: FormEvent) => {
    event.preventDefault();
    const shopping = tplShoppingText
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean);
    const routines = tplRoutinesDraft
      .filter((r) => r.title.trim())
      .map((r) => ({ ...r, title: r.title.trim(), hint: r.hint.trim() }));
    setTplBusy(true);
    setError(null);
    try {
      const saved = await api.saveTemplates({
        shopping,
        routines,
        is_custom: true,
      });
      setTemplates(saved);
      setTplModalOpen(false);
      notify("已保存自定义模板", "其他家庭设备打开后台将自动同步");
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存模板失败");
    } finally {
      setTplBusy(false);
    }
  };

  const handleResetTemplates = async () => {
    setTplBusy(true);
    setError(null);
    try {
      const defaults = await api.resetTemplates();
      setTemplates(defaults);
      setTplShoppingText(defaults.shopping.join("\n"));
      setTplRoutinesDraft(defaults.routines.map((r) => ({ ...r })));
      notify("已恢复默认模板");
    } catch (err) {
      setError(err instanceof Error ? err.message : "恢复默认模板失败");
    } finally {
      setTplBusy(false);
    }
  };

  // 行内操作
  const handleCompleteOrRestore = async (item: BoardItem) => {
    try {
      if (item.status === "active") {
        const result = await api.completeItem(item.id, "admin");
        const msg = result.item.keep_active_on_complete
          ? `已记下「${item.title}」· 今日第 ${result.item.today_count} 次`
          : `已完成「${item.title}」`;
        notify(msg, undefined, () => {
          setToast(null);
          void api.undo(result.undo_token).then(() => {
            void loadItems();
            void loadLogs();
          });
        });
      } else {
        await api.updateItem(item.id, { status: "active" });
        notify(`已恢复「${item.title}」`);
      }
      await Promise.all([loadItems(), loadHealth(), loadLogs()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "操作失败");
    }
  };

  const shiftLogsDate = (delta: number) => {
    const [y, m, d] = logsDate.split("-").map(Number);
    const next = new Date(y, (m || 1) - 1, (d || 1) + delta);
    setLogsDate(
      `${next.getFullYear()}-${pad2(next.getMonth() + 1)}-${pad2(next.getDate())}`,
    );
  };

  const defaultBackfillItemId = useMemo(() => {
    const active = items.filter((i) => i.status === "active");
    return (
      active.find((i) => i.keep_active_on_complete)?.id ||
      active.find((i) => i.type === "event")?.id ||
      active[0]?.id ||
      ""
    );
  }, [items]);

  const handleCreateLog = async (event: FormEvent) => {
    event.preventDefault();
    const targetId = logItemId || defaultBackfillItemId;
    if (!targetId) {
      notify("请先选择一个事项");
      return;
    }
    setLogBusy(true);
    setError(null);
    try {
      await api.createLog({
        item_id: targetId,
        completed_at: logTime || undefined,
        source: "admin",
        note: logNote.trim() || null,
      });
      setLogNote("");
      setLogTime(nowLocalInputValue());
      notify("已补录完成记录");
      await Promise.all([loadLogs(), loadItems()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "补录失败");
    } finally {
      setLogBusy(false);
    }
  };

  const openEditLog = (log: CompletionLog) => {
    setEditingLog(log);
    setEditLogTime(isoToLocalInput(log.completed_at));
    setEditLogNote(log.note || "");
  };

  const handleSaveEditLog = async (event: FormEvent) => {
    event.preventDefault();
    if (!editingLog) return;
    setLogBusy(true);
    setError(null);
    try {
      await api.updateLog(editingLog.id, {
        completed_at: editLogTime || undefined,
        note: editLogNote.trim() || null,
      });
      setEditingLog(null);
      notify("已更新留痕记录");
      await Promise.all([loadLogs(), loadItems()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存记录失败");
    } finally {
      setLogBusy(false);
    }
  };

  const handleDeleteLog = async (log: CompletionLog) => {
    setLogBusy(true);
    setError(null);
    try {
      await api.deleteLog(log.id);
      notify(`已撤销「${log.item_title}」的这条记录`);
      await Promise.all([loadLogs(), loadItems()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "撤销记录失败");
    } finally {
      setLogBusy(false);
    }
  };

  const handleArchive = async (item: BoardItem) => {
    try {
      if (item.status === "archived") {
        await api.deleteItem(item.id, true);
        notify(`已永久删除「${item.title}」`);
      } else {
        await api.deleteItem(item.id, false);
        notify(`已归档「${item.title}」`, "可在「已归档」分类中恢复");
      }
      await loadItems();
      await loadHealth();
    } catch (err) {
      setError(err instanceof Error ? err.message : "删除失败");
    }
  };

  const openEdit = (item: BoardItem) => {
    setEditing(item);
    setEditForm(itemToForm(item));
  };

  const handleSaveEdit = async (event: FormEvent) => {
    event.preventDefault();
    if (!editing) return;
    const { payload, error: validationError } = buildPayload(editForm);
    if (!payload) {
      notify(validationError || "请检查表单内容");
      return;
    }
    setSavingEdit(true);
    setError(null);
    try {
      const updated = await api.updateItem(editing.id, {
        ...payload,
        status: editForm.status,
      });
      setEditing(null);
      notify(`已更新「${updated.title}」`);
      await loadItems();
      await loadHealth();
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存失败");
    } finally {
      setSavingEdit(false);
    }
  };

  const handleHardDelete = async () => {
    if (!editing) return;
    setSavingEdit(true);
    try {
      await api.deleteItem(editing.id, true);
      setEditing(null);
      notify("已永久删除");
      await loadItems();
      await loadHealth();
    } catch (err) {
      setError(err instanceof Error ? err.message : "删除失败");
    } finally {
      setSavingEdit(false);
    }
  };

  // 相册操作
  const saveAlbumInterval = async () => {
    setAlbumBusy(true);
    try {
      const next = await api.updateAlbumInterval(albumInterval);
      setAlbum(next);
      setAlbumInterval(next.interval_seconds);
      notify(`已保存相册轮换间隔：${next.interval_seconds} 秒`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存相册设置失败");
    } finally {
      setAlbumBusy(false);
    }
  };

  const importAlbum = async (files: FileList | null) => {
    if (!files?.length) return;
    setAlbumBusy(true);
    try {
      const result = await api.importAlbumPhotos(files);
      notify(
        result.imported
          ? `已导入 ${result.imported} 张家庭照片`
          : `跳过 ${result.skipped} 张照片`,
        "已保存至本地 data/album",
      );
      await loadAlbum();
    } catch (err) {
      setError(err instanceof Error ? err.message : "导入相册失败");
    } finally {
      setAlbumBusy(false);
    }
  };

  const deleteAlbumPhoto = async (id: string, name: string) => {
    setAlbumBusy(true);
    try {
      setAlbum(await api.deleteAlbumPhoto(id));
      notify(`已删除照片「${name}」`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "删除照片失败");
    } finally {
      setAlbumBusy(false);
    }
  };

  const icsUrl = `${window.location.origin}/api/calendar.ics`;
  const copyIcsUrl = () => {
    void navigator.clipboard?.writeText(icsUrl);
    notify("已复制 .ics 日历订阅链接");
  };

  const handleCheckWebhooks = async () => {
    setWebhookBusy(true);
    try {
      const res = await api.listSongloftWebhooks();
      if (!res.configured) {
        setWebhookList([]);
        setWebhookStatus("尚未配置 SONGLOFT_TOKEN");
        notify("尚未配置 SONGLOFT_TOKEN");
        return;
      }
      if (res.error) {
        setWebhookList([]);
        setWebhookStatus(`查询失败：${res.error}`);
        notify("查询 Webhook 失败", res.error);
        return;
      }
      const urls = res.webhooks
        .map((w) => String(w.url || ""))
        .filter(Boolean);
      setWebhookList(urls);
      setWebhookStatus(
        urls.length > 0
          ? `已注册 ${urls.length} 个 Webhook`
          : "暂未注册任何 Webhook",
      );
      notify(
        urls.length > 0
          ? `检测到 ${urls.length} 个已注册 Webhook`
          : "Songloft 中暂未注册 Webhook",
      );
    } catch (err) {
      setWebhookStatus(err instanceof Error ? err.message : "查询失败");
    } finally {
      setWebhookBusy(false);
    }
  };

  const handleRegisterWebhook = async () => {
    if (!webhookUrl.trim()) {
      notify("请先填写 Webhook 地址");
      return;
    }
    setWebhookBusy(true);
    try {
      const res = await api.registerSongloftWebhook(webhookUrl.trim());
      setWebhookStatus(res.message);
      notify(res.message, webhookUrl.trim());
      const listed = await api.listSongloftWebhooks();
      setWebhookList(
        listed.webhooks.map((w) => String(w.url || "")).filter(Boolean),
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : "注册失败";
      setWebhookStatus(msg);
      notify("Webhook 注册失败", msg);
    } finally {
      setWebhookBusy(false);
    }
  };

  return (
    <div className="adm-shell">
      {/* 顶部导航栏：左返回+标题 / 中三标签分段器 / 右聚合状态胶囊+主题+刷新 */}
      <header className="adm-header">
        <div className="adm-header-inner">
          <div className="adm-header-left">
            <a className="adm-back-pill" href={boardHref()}>
              <ArrowLeftIcon size={14} />
              <span>{tr("返回看板", "Board")}</span>
            </a>
            <h1>{tr("HomeSlate 控制台", "HomeSlate Console")}</h1>
          </div>

          <nav className="adm-tabs" role="tablist" aria-label={tr("控制台视图", "Console views")}>
            {(
              [
                ["console", tr("事项控制台", "Items")],
                ...(hasPlugin("home-moments")
                  ? [["album", tr("家庭相册", "Album")] as [AdminTab, string]]
                  : []),
                ["plugins", tr("插件中心", "Plugins")],
                ["system", tr("系统与小爱", "System")],
              ] as Array<[AdminTab, string]>
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={activeTab === id}
                className={activeTab === id ? "is-active" : ""}
                onClick={() => setActiveTab(id)}
              >
                {label}
              </button>
            ))}
          </nav>

          <div className="adm-header-right">
            {health && (
              <button
                type="button"
                className="adm-status-pill"
                title={tr("点击查看系统与小爱详情", "View system details")}
                onClick={() => setActiveTab("system")}
              >
                <span className="adm-status-item">
                  <i className={health.scheduler_running ? "is-on" : ""} />
                  {tr("调度器", "Scheduler")}
                </span>
                <span className="adm-status-sep">·</span>
                <span className="adm-status-item">
                  <i className={health.llm_configured ? "is-on" : ""} />
                  LLM
                </span>
                <span className="adm-status-sep">·</span>
                <span className="adm-status-item">
                  <i className={health.songloft_configured ? "is-on" : ""} />
                  Songloft
                </span>
                <span className="adm-status-sep">·</span>
                <span className="adm-status-item">
                  <i className={health.feishu_running ? "is-on" : ""} />
                  {tr("飞书", "Feishu")}
                </span>
              </button>
            )}

            <button
              type="button"
              className="adm-circle-btn adm-lang-btn"
              onClick={toggleLocale}
              aria-label={tr("切换语言", "Switch language")}
              title={tr("Switch to English", "切换为中文")}
            >
              {isEn ? "中" : "EN"}
            </button>

            <button
              type="button"
              className="adm-circle-btn"
              onClick={onToggleTheme}
              aria-label={tr("切换明暗主题", "Toggle theme")}
              title={
                theme === "night"
                  ? tr("切换微暖杏浅色", "Switch to light mode")
                  : tr("切换夜间暗色", "Switch to night mode")
              }
            >
              {theme === "night" ? <SunIcon size={16} /> : <MoonIcon size={16} />}
            </button>

            <button
              type="button"
              className="adm-circle-btn"
              onClick={handleManualRefresh}
              aria-label="刷新数据"
              title="刷新数据"
            >
              <RefreshIcon
                size={16}
                className={isRefreshing ? "adm-spin" : ""}
              />
            </button>
          </div>
        </div>
      </header>

      {error && (
        <div className="inline-error" role="alert">
          <span>{error}</span>
          <button type="button" onClick={() => setError(null)}>
            关闭
          </button>
        </div>
      )}

      <main className="adm-main">
        {/* ======================== TAB 1: 事项控制台 ======================== */}
        {activeTab === "console" && (
          <div className="adm-console-grid">
            {/* 左栏 (5/12)：AI 智能录入 Hero 卡 + 手动新建卡 */}
            <div className="adm-console-left">
              <section className="adm-hero-card">
                <div className="adm-card-head">
                  <div className="adm-card-title">
                    <SparkIcon size={16} className="adm-terracotta-icon" />
                    <h2>{tr("智能录入", "Smart Capture")}</h2>
                  </div>
                  <span className="adm-hero-badge">
                    {tr("LLM 解析 · 强 Schema 校验", "LLM + Strict Schema")}
                  </span>
                </div>

                <form onSubmit={(e) => void handleIngest(e)}>
                  <textarea
                    rows={3}
                    className="adm-hero-textarea"
                    value={ingestText}
                    onChange={(event) => setIngestText(event.target.value)}
                    placeholder={tr(
                      "直接说或粘贴：例如“周六上午10点带娃体检，提前1小时播报”或“农历八月十五妈妈生日”...",
                      "Type or paste a notice, e.g. 'Pediatrician visit Sat 10am' or 'Buy milk & diapers'...",
                    )}
                  />

                  <div className="adm-example-row">
                    {(isEn
                      ? [
                          "Pediatrician visit Fri 3pm",
                          "Water plants Mon Wed Fri 8pm",
                          "Mom's birthday Oct 12",
                          "Buy milk and diapers",
                        ]
                      : AI_QUICK_EXAMPLES
                    ).map((example) => (
                      <button
                        key={example}
                        type="button"
                        className="adm-example-chip"
                        onClick={() => setIngestText(example)}
                      >
                        {example}
                      </button>
                    ))}
                  </div>

                  {ingestFile && (
                    <div className="adm-upload-preview">
                      <div className="adm-upload-preview-main">
                        {ingestPreviewUrl && (
                          <img src={ingestPreviewUrl} alt="预览" />
                        )}
                        <div>
                          <strong>{ingestFile.name}</strong>
                          <span>将结合多模态模型提取关键日程</span>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setIngestFile(null)}
                        aria-label="移除图片"
                      >
                        <XIcon size={15} />
                      </button>
                    </div>
                  )}

                  <div className="adm-hero-actions">
                    <input
                      ref={aiFileInputRef}
                      type="file"
                      accept="image/*"
                      className="adm-hidden-input"
                      onChange={(event) => {
                        setIngestFile(event.target.files?.[0] || null);
                        event.target.value = "";
                      }}
                    />
                    <button
                      type="button"
                      className="adm-attach-btn"
                      onClick={() => aiFileInputRef.current?.click()}
                    >
                      <PaperclipIcon size={14} />
                      <span>{tr("上传通知 / 药盒截图", "Upload notice / pill box")}</span>
                    </button>

                    <button
                      type="submit"
                      className="adm-btn-terracotta"
                      disabled={ingesting}
                    >
                      <SparkIcon
                        size={14}
                        className={ingesting ? "adm-spin" : ""}
                      />
                      <span>
                        {ingesting
                          ? tr("正在解析...", "Parsing...")
                          : tr("智能解析并上屏", "Parse & add")}
                      </span>
                    </button>
                  </div>
                </form>

                {ingestResult && !ingestResult.item && (
                  <div
                    className={`adm-ingest-note ${ingestResult.needs_review ? "is-review" : ""}`}
                  >
                    <strong>{ingestResult.message}</strong>
                    {ingestResult.needs_review && (
                      <button
                        type="button"
                        className="adm-btn-sage adm-btn-sm"
                        onClick={() => setFilterKey("pending")}
                      >
                        {tr(
                          `去确认 (${Math.max(1, counts.pending)})`,
                          `Review (${Math.max(1, counts.pending)})`,
                        )}
                      </button>
                    )}
                    {ingestResult.candidates.length > 0 && (
                      <span>候选：{ingestResult.candidates.join("、")}</span>
                    )}
                  </div>
                )}
              </section>

              <section className="adm-card">
                <div className="adm-card-head">
                  <div className="adm-card-title">
                    <PlusIcon size={16} className="adm-sage-icon" />
                    <h2>{tr("手动新建", "Add Item")}</h2>
                  </div>
                  <span className="adm-card-sub">
                    {tr("确定性直写 SQLite", "Direct write to SQLite")}
                  </span>
                </div>

                {/* 内置采购与长周期模板（默认收起 + 用户可自定义替换，由 templates 插件控制） */}
                {hasPlugin("templates") && (
                <div className="adm-tpl-box">
                  <div className="adm-tpl-head">
                    <div className="adm-tpl-head-left">
                      <strong>{tr("常用模板", "Templates")}</strong>
                      <span className="adm-tpl-count adm-tabular">
                        {tr(
                          `${templates.shopping.length} 采购 · ${templates.routines.length} 维护`,
                          `${templates.shopping.length} shopping · ${templates.routines.length} routines`,
                        )}
                      </span>
                    </div>
                    <div className="adm-tpl-head-actions">
                      {templatesOpen && (
                        <button
                          type="button"
                          className="adm-tpl-toggle is-subtle"
                          onClick={openTemplateEditor}
                        >
                          {tr("编辑模板", "Edit")}
                        </button>
                      )}
                      <button
                        type="button"
                        className="adm-tpl-toggle"
                        onClick={() => setTemplatesOpen((v) => !v)}
                        aria-expanded={templatesOpen}
                      >
                        {templatesOpen
                          ? tr("收起模板", "Hide")
                          : tr("展开模板", "Show")}
                      </button>
                    </div>
                  </div>

                  {templatesOpen && (
                    <div className="adm-tpl-body">
                      <div className="adm-tpl-group">
                        <span className="adm-tpl-group-label">
                          厨房缺货接力（点击直接入清单）
                        </span>
                        <div className="adm-tpl-chip-row">
                          {templates.shopping.map((title) => {
                            const added = activeListTitles.has(title);
                            return (
                              <button
                                key={title}
                                type="button"
                                className={`adm-tpl-shop-chip ${added ? "is-added" : ""}`}
                                disabled={added || quickAddingTitle === title}
                                onClick={() => void handleQuickAddShopping(title)}
                              >
                                {added && <CheckIcon size={12} strokeWidth={2.8} />}
                                <span>{title}</span>
                              </button>
                            );
                          })}
                          {templates.shopping.length === 0 && (
                            <span className="adm-tpl-count">
                              暂无采购模板，可点右上「编辑模板」添加
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="adm-tpl-group">
                        <span className="adm-tpl-group-label">
                          长周期与看护（点击预填规则，确认后上屏）
                        </span>
                        <div className="adm-tpl-routine-grid">
                          {templates.routines.map((tpl) => (
                            <button
                              key={tpl.id}
                              type="button"
                              className={`adm-tpl-routine-card ${
                                activeTemplateId === tpl.id ? "is-active" : ""
                              }`}
                              onClick={() => applyRoutineTemplate(tpl)}
                            >
                              <strong>{tpl.title}</strong>
                              <span>{tpl.hint || typeLabel(tpl.type)}</span>
                            </button>
                          ))}
                          {templates.routines.length === 0 && (
                            <span className="adm-tpl-count">
                              暂无维护模板，可点右上「编辑模板」添加
                            </span>
                          )}
                        </div>
                      </div>
                    </div>
                  )}
                </div>
                )}

                {activeTemplateId && (() => {
                  const activeTpl = templates.routines.find((r) => r.id === activeTemplateId);
                  if (!activeTpl) return null;
                  return (
                    <div className="adm-tpl-loaded" role="status">
                      <span>
                        已载入「{activeTpl.title} · {activeTpl.hint}」，确认日期后点击添加
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          setActiveTemplateId(null);
                          setAddForm(blankForm());
                        }}
                      >
                        清除
                      </button>
                    </div>
                  );
                })()}

                <form onSubmit={(e) => void handleAdd(e)} className="adm-form-stack">
                  <ItemDynamicFields value={addForm} onChange={setAddForm} compact />
                  <div className="adm-form-footer">
                    <button
                      type="submit"
                      className="adm-btn-sage"
                      disabled={adding}
                    >
                      <PlusIcon size={15} />
                      <span>
                        {adding
                          ? tr("正在保存...", "Saving...")
                          : tr("添加到看板", "Add to board")}
                      </span>
                    </button>
                  </div>
                </form>
              </section>
            </div>

            {/* 右栏 (7/12)：看板事项管理中心 */}
            <section className="adm-card adm-console-right">
              <div className="adm-list-head">
                <div className="adm-list-title-group">
                  <h2>{tr("看板事项", "Items")}</h2>
                  <span className="adm-active-badge adm-tabular">
                    {tr(`${counts.all} 项活跃`, `${counts.all} active`)}
                  </span>
                </div>

                <div className="adm-search-wrap">
                  <SearchIcon size={14} />
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(event) => setSearchQuery(event.target.value)}
                    placeholder={tr("搜索事项...", "Search items...")}
                  />
                </div>
              </div>

              <div className="adm-filter-row" role="tablist" aria-label={tr("事项筛选", "Filter items")}>
                {(
                  [
                    ["pending", tr("待确认", "Review")],
                    ["all", tr("全部", "All")],
                    ["highlight", tr("强提醒", "Alerts")],
                    ["event", tr("日程", "Events")],
                    ["list", tr("清单", "Lists")],
                    ["countdown", tr("纪念日", "Countdowns")],
                    ["done", tr("已完成", "Done")],
                    ["logs", tr("留痕记录", "Logs")],
                    ["archived", tr("已归档", "Archived")],
                  ] as Array<[FilterKey, string]>
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    role="tab"
                    aria-selected={filterKey === key}
                    className={`adm-filter-pill ${filterKey === key ? "is-active" : ""} ${
                      key === "pending" && counts.pending > 0 ? "is-pending-alert" : ""
                    }`}
                    onClick={() => setFilterKey(key)}
                  >
                    <span>{label}</span>
                    <em className="adm-tabular">{counts[key]}</em>
                  </button>
                ))}
              </div>

              {filterKey === "pending" ? (
                <PendingInbox
                  pending={pendingActions}
                  busyId={pendingBusyId}
                  onApprove={async (id, mode, override) => {
                    setPendingBusyId(id);
                    try {
                      const res = await api.approvePending(id, { mode, payload: override });
                      await Promise.all([loadPending(), loadItems(), loadHealth()]);
                      notify(
                        mode === "apply" && res.pending.action_kind === "update"
                          ? tr(`已合并更新：${res.item?.title || ""}`, `Merged: ${res.item?.title || ""}`)
                          : mode === "keep_both"
                            ? tr(`已保留两条并上屏：${res.item?.title || ""}`, `Kept both: ${res.item?.title || ""}`)
                            : tr(`已确认上屏：${res.item?.title || ""}`, `Approved: ${res.item?.title || ""}`),
                      );
                    } catch (err) {
                      setError(err instanceof Error ? err.message : tr("操作失败", "Failed"));
                    } finally {
                      setPendingBusyId(null);
                    }
                  }}
                  onDismiss={async (id) => {
                    setPendingBusyId(id);
                    try {
                      await api.dismissPending(id);
                      await Promise.all([loadPending(), loadHealth()]);
                      notify(tr("已忽略该待确认记录", "Dismissed draft"));
                    } catch (err) {
                      setError(err instanceof Error ? err.message : tr("操作失败", "Failed"));
                    } finally {
                      setPendingBusyId(null);
                    }
                  }}
                  onOpenImage={(url, label) => setLightboxImage({ url, label })}
                />
              ) : filterKey === "logs" ? (
                <div className="adm-logs-panel">
                  <div className="adm-logs-toolbar">
                    <div className="adm-logs-date-nav">
                      <button
                        type="button"
                        className="adm-btn-soft adm-btn-sm"
                        onClick={() => shiftLogsDate(-1)}
                        aria-label="前一天"
                      >
                        ‹
                      </button>
                      <input
                        type="date"
                        className="adm-input adm-input-sm adm-tabular"
                        value={logsDate}
                        onChange={(event) => setLogsDate(event.target.value)}
                      />
                      <button
                        type="button"
                        className="adm-btn-soft adm-btn-sm"
                        onClick={() => shiftLogsDate(1)}
                        aria-label="后一天"
                      >
                        ›
                      </button>
                      {logsDate !== todayInputValue() && (
                        <button
                          type="button"
                          className="adm-btn-soft adm-btn-sm"
                          onClick={() => setLogsDate(todayInputValue())}
                        >
                          今天
                        </button>
                      )}
                    </div>
                    <span className="adm-logs-count adm-tabular">
                      共 {logs.length} 条记录
                    </span>
                  </div>

                  <form
                    className="adm-logs-add-form"
                    onSubmit={(e) => void handleCreateLog(e)}
                  >
                    <select
                      className="adm-input adm-input-sm"
                      value={logItemId || defaultBackfillItemId}
                      onChange={(event) => setLogItemId(event.target.value)}
                      aria-label="选择补录事项"
                    >
                      {items
                        .filter((i) => i.status !== "archived")
                        .map((i) => (
                          <option key={i.id} value={i.id}>
                            {i.title}
                            {i.keep_active_on_complete ? "（多次）" : ""}
                          </option>
                        ))}
                    </select>
                    <input
                      type="datetime-local"
                      className="adm-input adm-input-sm adm-tabular"
                      value={logTime}
                      onChange={(event) => setLogTime(event.target.value)}
                      aria-label="完成时间"
                    />
                    <input
                      type="text"
                      className="adm-input adm-input-sm"
                      value={logNote}
                      onChange={(event) => setLogNote(event.target.value)}
                      placeholder="备注如 120ml / 5ml"
                    />
                    <button
                      type="submit"
                      className="adm-btn-sage adm-btn-sm"
                      disabled={logBusy}
                    >
                      补录
                    </button>
                  </form>

                  <div className="adm-items-list">
                    {logsLoading ? (
                      <div className="adm-empty-box">正在读取留痕记录…</div>
                    ) : logs.length === 0 ? (
                      <div className="adm-empty-box">
                        <strong>{formatDate(logsDate)} 暂无完成记录</strong>
                        <span>可在上方补录，或在平板长按 / 喊小爱完成</span>
                      </div>
                    ) : (
                      logs
                        .filter(
                          (log) =>
                            !searchQuery.trim() ||
                            log.item_title
                              .toLowerCase()
                              .includes(searchQuery.trim().toLowerCase()) ||
                            (log.note || "")
                              .toLowerCase()
                              .includes(searchQuery.trim().toLowerCase()),
                        )
                        .map((log) => (
                          <div key={log.id} className="adm-log-row">
                            <div className="adm-log-row-main">
                              <div className="adm-log-time adm-tabular">
                                <strong>{formatTime(log.completed_at)}</strong>
                                <span>
                                  {relativeAgoLabel(log.completed_at, new Date())}
                                </span>
                              </div>
                              <div className="adm-item-content">
                                <div className="adm-item-title-line">
                                  <strong>{log.item_title}</strong>
                                  <span
                                    className={`adm-type-badge type-${log.item_type}`}
                                  >
                                    {typeLabel(log.item_type)}
                                  </span>
                                  <span className="adm-mini-badge is-sage">
                                    {sourceLabel(log.source)}
                                  </span>
                                </div>
                                {log.note && (
                                  <div className="adm-item-meta">
                                    <span>备注：{log.note}</span>
                                  </div>
                                )}
                              </div>
                            </div>
                            <div className="adm-item-actions">
                              <button
                                type="button"
                                onClick={() => openEditLog(log)}
                                title="修改时间或备注"
                                aria-label={`编辑记录 ${log.item_title}`}
                              >
                                <EditIcon size={15} />
                              </button>
                              <button
                                type="button"
                                className="is-danger-hover"
                                onClick={() => void handleDeleteLog(log)}
                                disabled={logBusy}
                                title="撤销此条记录"
                                aria-label={`撤销记录 ${log.item_title}`}
                              >
                                <TrashIcon size={15} />
                              </button>
                            </div>
                          </div>
                        ))
                    )}
                  </div>
                </div>
              ) : (
              <div className="adm-items-list">
                {loading ? (
                  <div className="adm-empty-box">正在读取事项…</div>
                ) : filteredItems.length === 0 ? (
                  <div className="adm-empty-box">
                    <strong>当前分类下暂无事项</strong>
                    <span>可在左侧智能录入或直接对客厅小爱说「看板记一下…」</span>
                  </div>
                ) : (
                  filteredItems.map((item) => {
                    const isDone = item.status === "done";
                    const isArchived = item.status === "archived";
                    const dueLabel = item.due_at
                      ? item.is_lunar
                        ? `${tr("农历", "Lunar")} ${formatDate(item.due_at, false, locale)}`
                        : item.type === "countdown"
                          ? formatDate(item.due_at, true, locale)
                          : `${formatDate(item.due_at, false, locale)} ${formatTime(item.due_at)}`.trim()
                      : item.target_date
                        ? `${item.is_lunar ? `${tr("农历", "Lunar")} ` : ""}${formatDate(item.target_date, false, locale)}`
                        : null;

                    return (
                      <div
                        key={item.id}
                        className={`adm-item-row ${
                          isDone || isArchived ? "is-muted" : ""
                        }`}
                      >
                        <div className="adm-item-main">
                          <span
                            className={`adm-type-dot type-${item.type} ${
                              isDone || isArchived ? "is-done" : ""
                            }`}
                          />
                          <div className="adm-item-content">
                            <div className="adm-item-title-line">
                              <strong className={isDone ? "is-strike" : ""}>
                                {item.title}
                              </strong>
                              <span className={`adm-type-badge type-${item.type}`}>
                                {typeLabel(item.type, locale)}
                              </span>
                              {item.is_lunar && (
                                <span className="adm-mini-badge">
                                  {tr("农历", "Lunar")}
                                </span>
                              )}
                              {item.keep_active_on_complete && (
                                <span className="adm-mini-badge is-sage">
                                  {tr("多次计次", "Multi-dose")}
                                </span>
                              )}
                            </div>

                            {(dueLabel ||
                              item.countdown_text ||
                              item.is_recurring ||
                              item.remind_at ||
                              item.completed_at ||
                              (item.keep_active_on_complete &&
                                item.last_completed_at)) && (
                              <div className="adm-item-meta adm-tabular">
                                {dueLabel && (
                                  <span>
                                    <ClockIcon size={12} />
                                    {dueLabel}
                                  </span>
                                )}
                                {isDone && item.completed_at && (
                                  <span className="adm-meta-sage">
                                    <CheckIcon size={12} />
                                    {tr("已完成", "Done")} · {formatDate(item.completed_at, false, locale)}{" "}
                                    {formatTime(item.completed_at)}
                                  </span>
                                )}
                                {item.keep_active_on_complete &&
                                  (item.last_completed_at || item.today_count > 0) && (
                                    <span className="adm-meta-sage">
                                      <CheckIcon size={12} />
                                      {item.last_completed_at
                                        ? `${tr("上次", "Last")} ${formatTime(item.last_completed_at)}`
                                        : ""}
                                      {item.today_count > 0
                                        ? tr(
                                            ` · 今日 ${item.today_count} 次`,
                                            ` · ${item.today_count}x today`,
                                          )
                                        : ""}
                                    </span>
                                  )}
                                {item.countdown_text && (
                                  <span className="adm-meta-terracotta">
                                    {isEn && item.days_delta !== null
                                      ? item.days_delta === 0
                                        ? "Today"
                                        : item.days_delta > 0
                                          ? `In ${item.days_delta}d`
                                          : `${Math.abs(item.days_delta)}d ago`
                                      : item.countdown_text}
                                  </span>
                                )}
                                {item.is_recurring && (
                                  <span className="adm-meta-sage">
                                    <RepeatIcon size={12} />
                                    {recurrenceLabel(item, locale)}
                                  </span>
                                )}
                                {item.remind_at && (
                                  <span>
                                    <VolumeIcon size={12} />
                                    {formatTime(item.remind_at)} 播报
                                  </span>
                                )}
                              </div>
                            )}
                          </div>
                        </div>

                        <div className="adm-item-actions">
                          {(item.source_raw || item.source_image) && (
                            <button
                              type="button"
                              className="adm-provenance-btn"
                              onClick={() => setProvenanceItem(item)}
                              title={tr("查看原始依据", "View source")}
                            >
                              {tr("依据", "Src")}
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => openEdit(item)}
                            title="编辑事项"
                            aria-label={`编辑 ${item.title}`}
                          >
                            <EditIcon size={15} />
                          </button>
                          <button
                            type="button"
                            className={
                              item.status === "active"
                                ? "is-sage-hover"
                                : "is-sage"
                            }
                            onClick={() => void handleCompleteOrRestore(item)}
                            title={item.status === "active" ? "标为已完成" : "恢复为活跃"}
                            aria-label={
                              item.status === "active"
                                ? `完成 ${item.title}`
                                : `恢复 ${item.title}`
                            }
                          >
                            {item.status === "active" ? (
                              <CheckIcon size={15} />
                            ) : (
                              <RotateCcwIcon size={15} />
                            )}
                          </button>
                          <button
                            type="button"
                            className="is-danger-hover"
                            onClick={() => void handleArchive(item)}
                            title={isArchived ? "永久删除" : "归档事项"}
                            aria-label={
                              isArchived
                                ? `永久删除 ${item.title}`
                                : `归档 ${item.title}`
                            }
                          >
                            <TrashIcon size={15} />
                          </button>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
              )}
            </section>
          </div>
        )}

        {/* ======================== TAB 2: 家庭相册 ======================== */}
        {activeTab === "album" && (
          <div className="adm-album-tab">
            <section className="adm-card adm-album-bar">
              <div className="adm-album-bar-left">
                <div className="adm-album-icon">
                  <ImageIcon size={18} />
                </div>
                <div>
                  <div className="adm-album-title-row">
                    <h2>{tr("居家瞬间相册", "Family Album")}</h2>
                    <span className="adm-tabular">
                      {tr(`共 ${album?.photos.length || 0} 张`, `${album?.photos.length || 0} photos`)}
                    </span>
                  </div>
                  <p>
                    本地目录：<code>data/album</code> · 适配平板 16:10 宽幅画廊
                  </p>
                </div>
              </div>

              <div className="adm-album-bar-right">
                <div className="adm-interval-pill">
                  <span>轮换间隔</span>
                  <input
                    type="number"
                    min={3}
                    max={3600}
                    value={albumInterval}
                    onChange={(event) => setAlbumInterval(Number(event.target.value))}
                    className="adm-tabular"
                  />
                  <span>秒</span>
                </div>
                <button
                  type="button"
                  className="adm-btn-soft"
                  onClick={() => void saveAlbumInterval()}
                  disabled={albumBusy}
                >
                  保存
                </button>
                <AlbumImportButton onFiles={(files) => void importAlbum(files)}>
                  <span className="adm-btn-terracotta adm-btn-inline">
                    <UploadIcon size={14} />
                    上传图片
                  </span>
                </AlbumImportButton>
                <AlbumImportButton
                  folder
                  onFiles={(files) => void importAlbum(files)}
                >
                  <span className="adm-btn-soft adm-btn-inline">选择文件夹</span>
                </AlbumImportButton>
              </div>
            </section>

            <div className="adm-album-grid">
              {album?.photos.map((photo) => (
                <div className="adm-photo-card" key={photo.id}>
                  <img
                    src={photo.url}
                    alt={photo.original_name}
                    loading="lazy"
                  />
                  <div className="adm-photo-overlay">
                    <strong>{photo.original_name}</strong>
                    <div className="adm-photo-overlay-foot">
                      <span>{formatDate(photo.imported_at, true)}</span>
                      <button
                        type="button"
                        onClick={() =>
                          void deleteAlbumPhoto(photo.id, photo.original_name)
                        }
                        disabled={albumBusy}
                      >
                        删除
                      </button>
                    </div>
                  </div>
                </div>
              ))}

              <AlbumImportButton onFiles={(files) => void importAlbum(files)}>
                <div className="adm-photo-add">
                  <div className="adm-photo-add-circle">
                    <PlusIcon size={20} />
                  </div>
                  <span>点击添加家庭照片</span>
                </div>
              </AlbumImportButton>
            </div>
          </div>
        )}

        {/* ======================== TAB 3: 插件中心 ======================== */}
        {activeTab === "plugins" && (
          <PluginsTab
            state={pluginsState}
            onChanged={async () => {
              await loadPlugins();
              await loadItems();
              await loadWeather();
            }}
            notify={notify}
          />
        )}

        {/* ======================== TAB 4: 系统与小爱 ======================== */}
        {activeTab === "system" && (
          <div className="adm-system-tab">
            <div className="adm-service-grid">
              {[
                {
                  name: "定时调度器",
                  status: health?.scheduler_running ? "运行中" : "未启用",
                  healthy: Boolean(health?.scheduler_running),
                  detail: "每日 00:05 轮转 · 60s 到期提醒巡检",
                  icon: <ServerIcon size={16} />,
                },
                {
                  name: "LLM 结构化引擎",
                  status: health?.llm_configured ? "已配置" : "确定式模式",
                  healthy: Boolean(health?.llm_configured),
                  detail: health?.llm_configured
                    ? "Pydantic 强校验 · 支持图文录入"
                    : "未配置 API Key，使用规则解析",
                  icon: <CpuIcon size={16} />,
                },
                {
                  name: "Songloft 语音网关",
                  status: health?.songloft_configured ? "已连接" : "未配置 Token",
                  healthy: Boolean(health?.songloft_configured),
                  detail: "接收小爱语音指令与定时 TTS 播报",
                  icon: <RadioIcon size={16} />,
                },
                {
                  name: "飞书长连接",
                  status: health?.feishu_running
                    ? "长连接中"
                    : health?.feishu_configured
                      ? "未启动"
                      : "未启用",
                  healthy: Boolean(health?.feishu_running),
                  detail: health?.feishu_running
                    ? "WebSocket 远程录入在线"
                    : "外出远程录入可选通道",
                  icon: <MessageSquareIcon size={16} />,
                },
              ].map((svc) => (
                <div className="adm-card adm-service-card" key={svc.name}>
                  <div className="adm-service-top">
                    <div className="adm-service-icon">{svc.icon}</div>
                    <span
                      className={`adm-service-badge ${svc.healthy ? "is-on" : ""}`}
                    >
                      <i />
                      {svc.status}
                    </span>
                  </div>
                  <div>
                    <h3>{svc.name}</h3>
                    <p>{svc.detail}</p>
                  </div>
                </div>
              ))}
            </div>

            <div className="adm-system-lower">
              <section className="adm-hero-card adm-system-hero">
                <div>
                  <div className="adm-card-head">
                    <div className="adm-card-title">
                      <VolumeIcon size={16} className="adm-terracotta-icon" />
                      <h3>{tr("小爱语音触发与天气服务", "Voice & Weather Services")}</h3>
                    </div>
                    <span className="adm-card-sub">
                      {weather?.available
                        ? `${weather.city || ""}${weather.district || ""} · ${weather.weather || ""} ${Math.round(weather.temperature ?? 0)}°${weather.unit || "C"}`
                        : tr("等待天气缓存", "Waiting for weather cache")}
                    </span>
                  </div>

                  <div className="adm-trigger-box">
                    <p>Songloft 拦截触发词速查（已隔离听歌与小米原生闹钟）</p>
                    <div className="adm-trigger-grid">
                      <div>
                        <strong className="is-terracotta">新增：</strong>
                        <span>看板记一下…</span>
                      </div>
                      <div>
                        <strong className="is-sage">销项：</strong>
                        <span>看板完成了 / 划掉…</span>
                      </div>
                      <div>
                        <strong className="is-blue">撤销：</strong>
                        <span>看板撤销上一条</span>
                      </div>
                      <div>
                        <strong className="is-amber">查询：</strong>
                        <span>看板降压药吃了吗 / 要带伞吗</span>
                      </div>
                    </div>
                  </div>

                  <div className="adm-webhook-box">
                    <div className="adm-webhook-head">
                      <span>Webhook 一键注册 / 检测</span>
                      <div className="adm-webhook-presets">
                        <button
                          type="button"
                          onClick={() =>
                            setWebhookUrl("http://homeslate:8000/api/xiaoai/webhook")
                          }
                        >
                          Compose 同网
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            setWebhookUrl(
                              "http://host.docker.internal:8000/api/xiaoai/webhook",
                            )
                          }
                        >
                          宿主机
                        </button>
                      </div>
                    </div>
                    <div className="adm-webhook-row">
                      <input
                        type="url"
                        className="adm-input adm-input-sm"
                        value={webhookUrl}
                        onChange={(event) => setWebhookUrl(event.target.value)}
                        placeholder="http://homeslate:8000/api/xiaoai/webhook"
                      />
                      <button
                        type="button"
                        className="adm-btn-soft adm-btn-sm"
                        onClick={() => void handleCheckWebhooks()}
                        disabled={webhookBusy}
                      >
                        检测
                      </button>
                      <button
                        type="button"
                        className="adm-btn-terracotta adm-btn-sm"
                        onClick={() => void handleRegisterWebhook()}
                        disabled={webhookBusy || !health?.songloft_configured}
                        title={
                          health?.songloft_configured
                            ? "幂等注册，已存在不会重复添加"
                            : "请先在 .env 配置 SONGLOFT_TOKEN"
                        }
                      >
                        {webhookBusy ? "处理中..." : "一键注册"}
                      </button>
                    </div>
                    {(webhookStatus || webhookList.length > 0) && (
                      <div className="adm-webhook-status">
                        {webhookStatus && <span>{webhookStatus}</span>}
                        {webhookList.map((u) => (
                          <code key={u}>{u}</code>
                        ))}
                      </div>
                    )}
                  </div>
                </div>

                {weather && (
                  <div className="adm-weather-meta adm-tabular">
                    <span>
                      {tr(
                        `天气源：${weather.provider === "open-meteo" ? "Open-Meteo" : "UAPI"} · 单位 °${weather.unit || "C"}`,
                        `Provider: ${weather.provider === "open-meteo" ? "Open-Meteo" : "UAPI"} · °${weather.unit || "C"}`,
                      )}
                    </span>
                    <span>
                      {tr(
                        `活跃时段：${weather.active_window}（每 ${weather.refresh_minutes} 分钟）`,
                        `Active: ${weather.active_window} (every ${weather.refresh_minutes}m)`,
                      )}
                    </span>
                    {weather.alert_window && (
                      <span>
                        {tr(
                          `早间关怀：${weather.alert_window}（降温 ≥ ${weather.alert_drop_c ?? 6}°C 或雨雪）`,
                          `Morning alert: ${weather.alert_window} (drop ≥ ${weather.alert_drop_c ?? 6}°C or precip)`,
                        )}
                      </span>
                    )}
                    {weather.credits_remaining !== null && (
                      <span>UAPI 剩余积分：{weather.credits_remaining}</span>
                    )}
                    {weather.fetched_at && (
                      <span>
                        {tr("上次同步：", "Last sync: ")}
                        {formatDate(weather.fetched_at, false, locale)} {formatTime(weather.fetched_at)}
                      </span>
                    )}
                    {briefingPreview && (
                      <span>
                        {tr(
                          `晨间播报（${briefingPreview.time}${briefingPreview.enabled ? "" : " · 已关"}）：`,
                          `Morning briefing (${briefingPreview.time}${briefingPreview.enabled ? "" : " · off"}): `,
                        )}
                        {briefingPreview.text}
                      </span>
                    )}
                    <span>
                      {tr(
                        "定位不准可在 .env 设 WEATHER_CITY / WEATHER_ADCODE",
                        "Set WEATHER_CITY / WEATHER_LAT & WEATHER_LON in .env if location is inaccurate",
                      )}
                    </span>
                  </div>
                )}
              </section>

              <section className="adm-card adm-system-data">
                <div>
                  <div className="adm-card-head">
                    <div className="adm-card-title">
                      <DatabaseIcon size={16} className="adm-sage-icon" />
                      <h3>数据与日历订阅</h3>
                    </div>
                  </div>

                  <div className="adm-db-box">
                    <div>
                      <strong>homeslate.db</strong>
                      <span className="adm-tabular">
                        活跃事项 {health?.items_active ?? counts.all} · 版本 r
                        {health?.revision ?? 0} · 每日 03:00 自动备份
                      </span>
                    </div>
                    <button
                      type="button"
                      className="adm-btn-sage adm-btn-sm"
                      onClick={handleManualRefresh}
                    >
                      刷新状态
                    </button>
                  </div>
                </div>

                <div>
                  <p className="adm-ics-label">{tr("手机快捷投递页（扫码 / PWA 分享直达）", "Mobile Quick Drop (/drop & Share Target)")}</p>
                  <div className="adm-ics-box">
                    <code>{`${window.location.origin}${window.location.pathname.includes("#") ? "#/drop" : "/drop"}`}</code>
                    <button
                      type="button"
                      onClick={() => {
                        void navigator.clipboard?.writeText(`${window.location.origin}/drop`);
                        notify(tr("已复制快捷投递地址", "Copied Quick Drop URL"));
                      }}
                    >
                      <CopyIcon size={13} />
                      <span>{tr("复制", "Copy")}</span>
                    </button>
                  </div>
                </div>

                <div>
                  <p className="adm-ics-label">{tr("手机系统日历只读订阅（.ics）", "Read-only calendar feed (.ics)")}</p>
                  <div className="adm-ics-box">
                    <code>{icsUrl}</code>
                    <button type="button" onClick={copyIcsUrl}>
                      <CopyIcon size={13} />
                      <span>{tr("复制", "Copy")}</span>
                    </button>
                  </div>
                </div>
              </section>

              {quietHours && (
                <section className="adm-card adm-quiet-card">
                  <div className="adm-card-head">
                    <div className="adm-card-title">
                      <VolumeIcon size={16} className="adm-sage-icon" />
                      <h3>{tr("免打扰与播报节制", "Quiet Hours & TTS Cap")}</h3>
                    </div>
                    <span
                      className={`adm-status-chip ${quietHours.is_quiet_now ? "is-amber" : "is-sage"}`}
                    >
                      {quietHours.is_quiet_now
                        ? tr("免打扰生效中", "Quiet active")
                        : tr("正常播报时段", "Active")}
                    </span>
                  </div>
                  <div className="adm-quiet-grid">
                    <label className="adm-check-inline">
                      <input
                        type="checkbox"
                        checked={quietHours.quiet_enabled}
                        onChange={(e) =>
                          setQuietHours({ ...quietHours, quiet_enabled: e.target.checked })
                        }
                      />
                      <span>{tr("夜间免打扰", "Night quiet hours")}</span>
                    </label>
                    <div className="adm-quiet-range">
                      <input
                        type="time"
                        className="adm-input adm-input-sm adm-tabular"
                        value={quietHours.quiet_start}
                        onChange={(e) =>
                          setQuietHours({ ...quietHours, quiet_start: e.target.value })
                        }
                      />
                      <span>–</span>
                      <input
                        type="time"
                        className="adm-input adm-input-sm adm-tabular"
                        value={quietHours.quiet_end}
                        onChange={(e) =>
                          setQuietHours({ ...quietHours, quiet_end: e.target.value })
                        }
                      />
                    </div>

                    <label className="adm-check-inline">
                      <input
                        type="checkbox"
                        checked={quietHours.nap_enabled}
                        onChange={(e) =>
                          setQuietHours({ ...quietHours, nap_enabled: e.target.checked })
                        }
                      />
                      <span>{tr("午休免打扰", "Nap quiet window")}</span>
                    </label>
                    <div className="adm-quiet-range">
                      <input
                        type="time"
                        className="adm-input adm-input-sm adm-tabular"
                        value={quietHours.nap_start}
                        onChange={(e) =>
                          setQuietHours({ ...quietHours, nap_start: e.target.value })
                        }
                      />
                      <span>–</span>
                      <input
                        type="time"
                        className="adm-input adm-input-sm adm-tabular"
                        value={quietHours.nap_end}
                        onChange={(e) =>
                          setQuietHours({ ...quietHours, nap_end: e.target.value })
                        }
                      />
                    </div>

                    <label className="adm-quiet-cap">
                      <span>{tr("每小时主动播报上限", "Max TTS reminders / hour")}</span>
                      <input
                        type="number"
                        min={1}
                        max={30}
                        className="adm-input adm-input-sm adm-tabular"
                        value={quietHours.max_tts_per_hour}
                        onChange={(e) =>
                          setQuietHours({
                            ...quietHours,
                            max_tts_per_hour: Number(e.target.value) || 4,
                          })
                        }
                      />
                    </label>
                  </div>
                  <div className="adm-plugin-config-foot">
                    <span className="adm-plugin-note">
                      {tr(
                        `过去 1 小时已播报 ${quietHours.tts_sent_last_hour} 次 · iOS 快捷指令可 POST 至 /api/ingest`,
                        `${quietHours.tts_sent_last_hour} TTS sent in last hour · iOS Shortcuts can POST to /api/ingest`,
                      )}
                    </span>
                    <button
                      type="button"
                      className="adm-btn-sage adm-btn-sm"
                      disabled={quietBusy}
                      onClick={async () => {
                        setQuietBusy(true);
                        try {
                          const saved = await api.updateQuietHours(quietHours);
                          setQuietHours(saved);
                          notify(tr("已保存免打扰设置", "Quiet hours saved"));
                        } catch (err) {
                          setError(err instanceof Error ? err.message : tr("保存失败", "Failed"));
                        } finally {
                          setQuietBusy(false);
                        }
                      }}
                    >
                      {tr("保存策略", "Save")}
                    </button>
                  </div>
                </section>
              )}
            </div>
          </div>
        )}
      </main>

      {/* 编辑弹窗 */}
      {editing && (
        <div
          className="modal-backdrop"
          role="presentation"
          onClick={() => setEditing(null)}
        >
          <form
            onSubmit={(e) => void handleSaveEdit(e)}
            className="adm-card adm-edit-modal"
            role="dialog"
            aria-modal="true"
            aria-label={`编辑 ${editing.title}`}
            onClick={(event) => event.stopPropagation()}
          >
            <div className="adm-card-head">
              <h3>编辑事项</h3>
              <button
                type="button"
                className="adm-modal-close"
                onClick={() => setEditing(null)}
                aria-label="关闭"
              >
                <XIcon size={16} />
              </button>
            </div>

            <div className="adm-form-stack">
              <ItemDynamicFields value={editForm} onChange={setEditForm} />

              <label className="adm-field">
                <span>状态</span>
                <select
                  className="adm-input adm-input-sm"
                  value={editForm.status}
                  onChange={(event) =>
                    setEditForm({
                      ...editForm,
                      status: event.target.value as ItemStatus,
                    })
                  }
                >
                  <option value="active">待处理</option>
                  <option value="done">已完成</option>
                  <option value="archived">已归档</option>
                </select>
              </label>

              <div className="adm-modal-actions">
                <button
                  type="button"
                  className="danger-button"
                  onClick={() => void handleHardDelete()}
                  disabled={savingEdit}
                >
                  <TrashIcon size={15} />
                  <span>永久删除</span>
                </button>
                <div className="adm-modal-actions-right">
                  <button
                    type="button"
                    className="adm-btn-soft"
                    onClick={() => setEditing(null)}
                  >
                    取消
                  </button>
                  <button
                    type="submit"
                    className="adm-btn-terracotta"
                    disabled={savingEdit}
                  >
                    {savingEdit ? "正在保存..." : "保存修改"}
                  </button>
                </div>
              </div>
            </div>
          </form>
        </div>
      )}

      {/* 编辑留痕记录弹窗 */}
      {editingLog && (
        <div
          className="modal-backdrop"
          role="presentation"
          onClick={() => setEditingLog(null)}
        >
          <form
            onSubmit={(e) => void handleSaveEditLog(e)}
            className="adm-card adm-edit-modal"
            role="dialog"
            aria-modal="true"
            aria-label={`编辑记录 ${editingLog.item_title}`}
            onClick={(event) => event.stopPropagation()}
          >
            <div className="adm-card-head">
              <h3>编辑留痕：{editingLog.item_title}</h3>
              <button
                type="button"
                className="adm-modal-close"
                onClick={() => setEditingLog(null)}
                aria-label="关闭"
              >
                <XIcon size={16} />
              </button>
            </div>
            <div className="adm-form-stack">
              <label className="adm-field">
                <span>完成时间</span>
                <input
                  type="datetime-local"
                  className="adm-input adm-input-sm adm-tabular"
                  value={editLogTime}
                  onChange={(event) => setEditLogTime(event.target.value)}
                  required
                />
              </label>
              <label className="adm-field">
                <span>备注（可选，如剂量 / 奶量）</span>
                <input
                  type="text"
                  className="adm-input adm-input-sm"
                  value={editLogNote}
                  onChange={(event) => setEditLogNote(event.target.value)}
                  placeholder="例如：120ml、退烧药 5ml"
                />
              </label>
              <div className="adm-modal-actions">
                <span />
                <div className="adm-modal-actions-right">
                  <button
                    type="button"
                    className="adm-btn-soft"
                    onClick={() => setEditingLog(null)}
                  >
                    取消
                  </button>
                  <button
                    type="submit"
                    className="adm-btn-terracotta"
                    disabled={logBusy}
                  >
                    {logBusy ? "正在保存..." : "保存修改"}
                  </button>
                </div>
              </div>
            </div>
          </form>
        </div>
      )}

      {/* 编辑常用模板弹窗 */}
      {tplModalOpen && (
        <div
          className="modal-backdrop"
          role="presentation"
          onClick={() => setTplModalOpen(false)}
        >
          <form
            onSubmit={(e) => void handleSaveTemplates(e)}
            className="adm-card adm-tpl-modal"
            role="dialog"
            aria-modal="true"
            aria-label="编辑常用模板"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="adm-card-head">
              <h3>编辑常用模板</h3>
              <button
                type="button"
                className="adm-modal-close"
                onClick={() => setTplModalOpen(false)}
                aria-label="关闭"
              >
                <XIcon size={16} />
              </button>
            </div>

            <div className="adm-form-stack">
              <label className="adm-field">
                <span>厨房缺货接力（每行一个，点击一键加入常驻清单）</span>
                <textarea
                  rows={4}
                  className="adm-hero-textarea"
                  value={tplShoppingText}
                  onChange={(event) => setTplShoppingText(event.target.value)}
                  placeholder={"买生抽\n买鲜牛奶\n买鸡蛋"}
                />
              </label>

              <div className="adm-tpl-edit-head">
                <span className="adm-tpl-group-label">长周期与看护模板</span>
                <button
                  type="button"
                  className="adm-tpl-toggle"
                  onClick={addRoutineDraft}
                >
                  + 新增模板
                </button>
              </div>

              <div className="adm-tpl-edit-list">
                {tplRoutinesDraft.map((tpl, idx) => {
                  const updateDraft = (patch: Partial<RoutineTemplate>) => {
                    setTplRoutinesDraft((prev) =>
                      prev.map((row, i) => (i === idx ? { ...row, ...patch } : row)),
                    );
                  };
                  return (
                    <div className="adm-tpl-edit-row" key={tpl.id}>
                      <div className="adm-tpl-edit-grid">
                        <input
                          type="text"
                          className="adm-input adm-input-sm"
                          value={tpl.title}
                          onChange={(e) => updateDraft({ title: e.target.value })}
                          placeholder="模板标题，如净水器换滤芯"
                        />
                        <input
                          type="text"
                          className="adm-input adm-input-sm"
                          value={tpl.hint}
                          onChange={(e) => updateDraft({ hint: e.target.value })}
                          placeholder="短说明（留空自动生成）"
                        />
                        <select
                          className="adm-input adm-input-sm"
                          value={tpl.type}
                          onChange={(e) =>
                            updateDraft({ type: e.target.value as ItemType })
                          }
                        >
                          <option value="event">日程</option>
                          <option value="highlight">强提醒</option>
                          <option value="countdown">纪念日</option>
                          <option value="list">清单</option>
                        </select>
                        <button
                          type="button"
                          className="adm-modal-close"
                          onClick={() =>
                            setTplRoutinesDraft((prev) =>
                              prev.filter((_, i) => i !== idx),
                            )
                          }
                          aria-label={`删除模板 ${tpl.title || idx + 1}`}
                        >
                          <TrashIcon size={15} />
                        </button>
                      </div>

                      {tpl.type !== "list" && (
                        <div className="adm-tpl-edit-subgrid">
                          <select
                            className="adm-input adm-input-sm"
                            value={tpl.recurrence_type}
                            onChange={(e) =>
                              updateDraft({
                                recurrence_type: e.target.value as RecurrenceType,
                              })
                            }
                          >
                            <option value="none">不重复</option>
                            <option value="daily">每天</option>
                            <option value="weekly">每周</option>
                            <option value="monthly">每月</option>
                            <option value="yearly">每年</option>
                            <option value="interval_days">间隔天</option>
                          </select>

                          {(tpl.recurrence_type === "interval_days" ||
                            tpl.recurrence_type === "monthly" ||
                            tpl.recurrence_type === "weekly" ||
                            tpl.recurrence_type === "yearly") && (
                            <input
                              type="text"
                              className="adm-input adm-input-sm adm-tabular"
                              value={tpl.recurrence_val || ""}
                              onChange={(e) =>
                                updateDraft({ recurrence_val: e.target.value })
                              }
                              placeholder={
                                tpl.recurrence_type === "interval_days"
                                  ? "天数如 180"
                                  : tpl.recurrence_type === "monthly"
                                    ? "日期如 1"
                                    : tpl.recurrence_type === "weekly"
                                      ? "如 1,3,5"
                                      : "如 05-20"
                              }
                            />
                          )}

                          {tpl.type === "countdown" ? (
                            <input
                              type="number"
                              min={0}
                              max={365}
                              className="adm-input adm-input-sm adm-tabular"
                              value={tpl.remind_before_days}
                              onChange={(e) =>
                                updateDraft({
                                  remind_before_days: Number(e.target.value) || 0,
                                })
                              }
                              placeholder="提前天数"
                            />
                          ) : (
                            <>
                              <input
                                type="time"
                                className="adm-input adm-input-sm adm-tabular"
                                value={tpl.remind_time || ""}
                                onChange={(e) =>
                                  updateDraft({ remind_time: e.target.value || null })
                                }
                                title="默认播报时间"
                              />
                              <label className="adm-inline-rule adm-check-row">
                                <input
                                  type="checkbox"
                                  checked={tpl.keep_active_on_complete}
                                  onChange={(e) =>
                                    updateDraft({
                                      keep_active_on_complete: e.target.checked,
                                    })
                                  }
                                />
                                <span>多次计次</span>
                              </label>
                            </>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>

              <div className="adm-modal-actions">
                <button
                  type="button"
                  className="adm-btn-soft"
                  onClick={() => void handleResetTemplates()}
                  disabled={tplBusy}
                >
                  恢复默认
                </button>
                <div className="adm-modal-actions-right">
                  <button
                    type="button"
                    className="adm-btn-soft"
                    onClick={() => setTplModalOpen(false)}
                  >
                    取消
                  </button>
                  <button
                    type="submit"
                    className="adm-btn-terracotta"
                    disabled={tplBusy}
                  >
                    {tplBusy ? "正在保存..." : "保存模板"}
                  </button>
                </div>
              </div>
            </div>
          </form>
        </div>
      )}

      {/* 原始依据溯源弹窗 */}
      {provenanceItem && (
        <div
          className="modal-backdrop"
          onClick={() => setProvenanceItem(null)}
        >
          <div
            className="modal-card adm-provenance-modal"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal-head">
              <h3>{tr("原始依据溯源", "Source Provenance")}</h3>
              <button
                type="button"
                className="ghost-button"
                onClick={() => setProvenanceItem(null)}
              >
                <XIcon size={16} />
              </button>
            </div>
            <div className="adm-prov-body">
              <div className="adm-prov-meta">
                <strong>{provenanceItem.title}</strong>
                {provenanceItem.source_channel && (
                  <span className="adm-pending-channel">
                    {provenanceItem.source_channel === "voice"
                      ? tr("小爱语音", "Xiaoai")
                      : provenanceItem.source_channel === "feishu"
                        ? tr("飞书", "Feishu")
                        : tr("控制台", "Admin")}
                  </span>
                )}
              </div>
              {provenanceItem.source_raw && (
                <pre className="adm-prov-raw">{provenanceItem.source_raw}</pre>
              )}
              {provenanceItem.source_image && (
                <img
                  className="adm-prov-img"
                  src={api.uploadImageUrl(provenanceItem.source_image)}
                  alt={provenanceItem.title}
                />
              )}
            </div>
          </div>
        </div>
      )}

      {/* 原图放大预览 */}
      {lightboxImage && (
        <div
          className="modal-backdrop"
          onClick={() => setLightboxImage(null)}
        >
          <div
            className="modal-card adm-provenance-modal"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal-head">
              <h3>{lightboxImage.label || tr("原始截图", "Original image")}</h3>
              <button
                type="button"
                className="ghost-button"
                onClick={() => setLightboxImage(null)}
              >
                <XIcon size={16} />
              </button>
            </div>
            <img
              className="adm-prov-img"
              src={lightboxImage.url}
              alt={lightboxImage.label}
            />
          </div>
        </div>
      )}

      {/* 底部浮动 Toast（支持撤销操作） */}
      {toast && (
        <div key={toast.id} className="adm-toast" role="status">
          <CheckCircleIcon size={16} className="adm-toast-icon" />
          <div className="adm-toast-copy">
            <strong>{toast.message}</strong>
            {toast.sub && <span>{toast.sub}</span>}
          </div>
          {toast.onUndo && (
            <button type="button" onClick={toast.onUndo}>
              <RotateCcwIcon size={14} />
              <span>撤销</span>
            </button>
          )}
        </div>
      )}
    </div>
  );
}
