export type Theme = "day" | "night";

const STORAGE_KEY = "homeslate-theme";

export function readStoredTheme(): Theme | null {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY);
    return value === "day" || value === "night" ? value : null;
  } catch {
    return null;
  }
}

export function resolveTheme(override: Theme | null): Theme {
  const params = new URLSearchParams(window.location.search);
  const forced = params.get("theme");
  if (forced === "dark" || forced === "night") return "night";
  if (forced === "light" || forced === "day") return "day";
  if (override) return override;
  const hour = new Date().getHours();
  return hour >= 23 || hour < 7 ? "night" : "day";
}

export function applyTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
}

export function storeTheme(theme: Theme): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    return;
  }
}
