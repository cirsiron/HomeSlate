export type Theme = "day" | "night";

const STORAGE_KEY = "homeslate-theme";

interface StoredThemeOverride {
  theme: Theme;
  cycle: string;
}

function pad2(value: number): string {
  return String(value).padStart(2, "0");
}

function localDayKey(date: Date): string {
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
}

export function getThemeCycle(now: Date = new Date()): {
  key: string;
  autoTheme: Theme;
} {
  const hour = now.getHours();
  if (hour >= 7 && hour < 23) {
    return { key: `${localDayKey(now)}:day`, autoTheme: "day" };
  }
  const nightStart = new Date(now);
  if (hour < 7) {
    nightStart.setDate(nightStart.getDate() - 1);
  }
  return { key: `${localDayKey(nightStart)}:night`, autoTheme: "night" };
}

export function readStoredTheme(now: Date = new Date()): Theme | null {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<StoredThemeOverride>;
    if (
      (parsed.theme === "day" || parsed.theme === "night") &&
      typeof parsed.cycle === "string"
    ) {
      if (parsed.cycle === getThemeCycle(now).key) {
        return parsed.theme;
      }
      // 周期已切换，清除上一周期的手动覆盖
      window.localStorage.removeItem(STORAGE_KEY);
      return null;
    }
    // 兼容旧版纯字符串存储：视为无周期信息，清理后按当前周期自动生效
    window.localStorage.removeItem(STORAGE_KEY);
    return null;
  } catch {
    return null;
  }
}

export function resolveTheme(
  override: Theme | null = null,
  now: Date = new Date(),
): Theme {
  const params = new URLSearchParams(window.location.search);
  const forced = params.get("theme");
  if (forced === "dark" || forced === "night") return "night";
  if (forced === "light" || forced === "day") return "day";
  if (override) return override;
  return getThemeCycle(now).autoTheme;
}

export function clearThemeQueryParam(): void {
  try {
    const url = new URL(window.location.href);
    if (!url.searchParams.has("theme")) return;
    url.searchParams.delete("theme");
    window.history.replaceState(null, "", url.pathname + url.search + url.hash);
  } catch {
    return;
  }
}

export function applyTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  const meta = document.querySelector('meta[name="color-scheme"]');
  if (meta) {
    meta.setAttribute("content", theme === "night" ? "only dark" : "only light");
  }
  const themeColor = document.querySelector('meta[name="theme-color"]');
  if (themeColor) {
    themeColor.setAttribute("content", theme === "night" ? "#111214" : "#F4F2ED");
  }
}

export function storeTheme(theme: Theme, now: Date = new Date()): void {
  try {
    const payload: StoredThemeOverride = {
      theme,
      cycle: getThemeCycle(now).key,
    };
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
  } catch {
    return;
  }
}
