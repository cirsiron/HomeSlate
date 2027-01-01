import type { Locale } from "./i18n";
import type { BoardItem, CompletionSource, RecurrenceType } from "./types";

export function pad2(value: number): string {
  return String(value).padStart(2, "0");
}

export function parseDateKey(value: string): Date {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, (month || 1) - 1, day || 1);
}

export function dateKey(value: Date): string {
  return `${value.getFullYear()}-${pad2(value.getMonth() + 1)}-${pad2(value.getDate())}`;
}

export function addDays(value: Date, days: number): Date {
  const next = new Date(value);
  next.setDate(next.getDate() + days);
  return next;
}

export function formatTime(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return `${pad2(date.getHours())}:${pad2(date.getMinutes())}`;
}

export function formatDate(
  value: string | null,
  withYear = false,
  locale: Locale = "zh-CN",
): string {
  if (!value) return locale === "en" ? "TBD" : "未定日期";
  const date = /^\d{4}-\d{2}-\d{2}$/.test(value)
    ? parseDateKey(value)
    : new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  if (locale === "en") {
    return date.toLocaleDateString("en-US", {
      month: "short",
      day: "numeric",
      ...(withYear ? { year: "numeric" } : {}),
    });
  }
  const month = date.getMonth() + 1;
  const day = date.getDate();
  return withYear
    ? `${date.getFullYear()}年${month}月${day}日`
    : `${month}月${day}日`;
}

export function relativeDayLabel(date: Date, today: Date, locale: Locale = "zh-CN"): string {
  const diff = Math.round(
    (new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime() -
      new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime()) /
      86_400_000,
  );
  if (locale === "en") {
    if (diff === 0) return "Today";
    if (diff === 1) return "Tomorrow";
    if (diff === -1) return "Yesterday";
    return `In ${diff}d`;
  }
  if (diff === 0) return "今天";
  if (diff === 1) return "明天";
  if (diff === 2) return "后天";
  if (diff === -1) return "昨天";
  return `${diff} 天后`;
}

export function weekdayLabel(date: Date, locale: Locale = "zh-CN"): string {
  if (locale === "en") {
    return ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][date.getDay()];
  }
  return ["周日", "周一", "周二", "周三", "周四", "周五", "周六"][date.getDay()];
}

export function shortWeekdayDate(value: string | null, locale: Locale = "zh-CN"): string {
  if (!value) return locale === "en" ? "TBD" : "待定";
  const date = /^\d{4}-\d{2}-\d{2}$/.test(value)
    ? parseDateKey(value)
    : new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return `${weekdayLabel(date, locale)} ${date.getMonth() + 1}/${date.getDate()}`;
}

export function greetingForHour(hour: number, locale: Locale = "zh-CN"): string {
  if (locale === "en") {
    if (hour < 6) return "Good night";
    if (hour < 12) return "Good morning";
    if (hour < 18) return "Good afternoon";
    return "Good evening";
  }
  if (hour < 6) return "夜深了";
  if (hour < 9) return "早安";
  if (hour < 12) return "上午好";
  if (hour < 14) return "午安";
  if (hour < 18) return "下午好";
  if (hour < 22) return "晚上好";
  return "夜安";
}

const LUNAR_DIGITS = ["", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十"];

function lunarDayText(day: number): string {
  if (day <= 0 || day > 30) return "";
  if (day <= 10) return `初${LUNAR_DIGITS[day]}`;
  if (day < 20) return `十${LUNAR_DIGITS[day - 10]}`;
  if (day === 20) return "二十";
  if (day < 30) return `廿${LUNAR_DIGITS[day - 20]}`;
  return "三十";
}

export function lunarDateLabel(date: Date): string {
  try {
    const parts = new Intl.DateTimeFormat("zh-CN-u-ca-chinese", {
      month: "long",
      day: "numeric",
    }).formatToParts(date);
    const rawMonth = parts.find((part) => part.type === "month")?.value || "";
    const rawDay = Number(parts.find((part) => part.type === "day")?.value || "0");
    if (!rawMonth || !rawDay) return "";
    const month = rawMonth.replace("十一月", "冬月");
    return `农历${month}${lunarDayText(rawDay)}`;
  } catch {
    return "";
  }
}

export function recurrenceLabel(item: BoardItem, locale: Locale = "zh-CN"): string {
  if (locale === "en") {
    switch (item.recurrence_type) {
      case "daily":
        return "Daily";
      case "weekly": {
        const map: Record<string, string> = {
          "1": "Mon",
          "2": "Tue",
          "3": "Wed",
          "4": "Thu",
          "5": "Fri",
          "6": "Sat",
          "7": "Sun",
        };
        const days = (item.recurrence_val || "")
          .split(",")
          .filter(Boolean)
          .map((day) => map[day] || day)
          .join(", ");
        return days ? `Every ${days}` : "Weekly";
      }
      case "monthly":
        return `Monthly · ${item.recurrence_val || ""}`;
      case "yearly":
        return item.is_lunar
          ? `Lunar yearly · ${item.recurrence_val || ""}`
          : `Yearly · ${item.recurrence_val || ""}`;
      case "interval_days":
        return `Every ${item.recurrence_val || ""}d`;
      default:
        return "";
    }
  }
  switch (item.recurrence_type) {
    case "daily":
      return "每天";
    case "weekly": {
      const map: Record<string, string> = {
        "1": "周一",
        "2": "周二",
        "3": "周三",
        "4": "周四",
        "5": "周五",
        "6": "周六",
        "7": "周日",
      };
      const days = (item.recurrence_val || "")
        .split(",")
        .filter(Boolean)
        .map((day) => map[day] || day)
        .join("、");
      return days ? `每${days}` : "每周";
    }
    case "monthly":
      return `每月 ${item.recurrence_val || ""} 日`;
    case "yearly":
      return item.is_lunar
        ? `农历每年 ${item.recurrence_val || ""}`
        : `每年 ${item.recurrence_val || ""}`;
    case "interval_days":
      return `每 ${item.recurrence_val || ""} 天`;
    default:
      return "";
  }
}

export function typeLabel(type: BoardItem["type"], locale: Locale = "zh-CN"): string {
  if (locale === "en") {
    return {
      highlight: "Alert",
      event: "Event",
      list: "List",
      countdown: "Countdown",
    }[type];
  }
  return {
    highlight: "强提醒",
    event: "日程",
    list: "清单",
    countdown: "纪念日",
  }[type];
}

export function statusLabel(status: BoardItem["status"], locale: Locale = "zh-CN"): string {
  if (locale === "en") {
    return {
      active: "Active",
      done: "Done",
      archived: "Archived",
    }[status];
  }
  return {
    active: "待处理",
    done: "已完成",
    archived: "已归档",
  }[status];
}

export function sourceLabel(source: CompletionSource, locale: Locale = "zh-CN"): string {
  if (locale === "en") {
    return {
      tablet: "Tablet",
      voice: "Voice",
      admin: "Admin",
      feishu: "Feishu",
    }[source];
  }
  return {
    tablet: "平板",
    voice: "小爱",
    admin: "后台",
    feishu: "飞书",
  }[source];
}

export function relativeAgoLabel(
  value: string | null,
  now: Date,
  locale: Locale = "zh-CN",
): string {
  if (!value) return "";
  const dt = new Date(value);
  if (Number.isNaN(dt.getTime())) return "";
  const diffMin = Math.floor((now.getTime() - dt.getTime()) / 60_000);
  if (locale === "en") {
    if (diffMin < 1) return "just now";
    if (diffMin < 60) return `${diffMin}m ago`;
    const hours = Math.floor(diffMin / 60);
    const mins = diffMin % 60;
    if (hours < 24) {
      return mins > 0 ? `${hours}h ${mins}m ago` : `${hours}h ago`;
    }
    const days = Math.floor(hours / 24);
    if (days === 1) return `Yesterday ${formatTime(value)}`;
    return `${days}d ago`;
  }
  if (diffMin < 1) return "刚刚";
  if (diffMin < 60) return `${diffMin}分钟前`;
  const hours = Math.floor(diffMin / 60);
  const mins = diffMin % 60;
  if (hours < 24) {
    return mins > 0 ? `${hours}小时${mins}分前` : `${hours}小时前`;
  }
  const days = Math.floor(hours / 24);
  if (days === 1) return `昨天 ${formatTime(value)}`;
  return `${days}天前`;
}

export function isoToLocalInput(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}T${pad2(
    date.getHours(),
  )}:${pad2(date.getMinutes())}`;
}

export function emptyRecurrenceHint(type: RecurrenceType, locale: Locale = "zh-CN"): string {
  if (locale === "en") {
    switch (type) {
      case "weekly":
        return "e.g. 1,3,5 (Mon, Wed, Fri)";
      case "monthly":
        return "e.g. 15";
      case "yearly":
        return "e.g. 05-20";
      case "interval_days":
        return "e.g. 3";
      default:
        return "";
    }
  }
  switch (type) {
    case "weekly":
      return "例如 1,3,5（周一、三、五）";
    case "monthly":
      return "例如 15";
    case "yearly":
      return "例如 05-20";
    case "interval_days":
      return "例如 3";
    default:
      return "";
  }
}

