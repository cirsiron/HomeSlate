import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import type { ReactNode } from "react";

export type Locale = "zh-CN" | "en";

const LOCALE_STORAGE_KEY = "homeslate-locale";

export function normalizeLocale(raw: string | null | undefined): Locale | null {
  if (!raw) return null;
  const value = raw.trim().toLowerCase();
  if (value.startsWith("en")) return "en";
  if (value.startsWith("zh")) return "zh-CN";
  return null;
}

export function readInitialLocale(): Locale {
  if (typeof window === "undefined") return "zh-CN";
  const params = new URLSearchParams(window.location.search);
  const fromQuery = normalizeLocale(params.get("lang"));
  if (fromQuery) return fromQuery;
  try {
    const stored = normalizeLocale(window.localStorage.getItem(LOCALE_STORAGE_KEY));
    if (stored) return stored;
  } catch {
    return "zh-CN";
  }
  return "zh-CN";
}

export function hasStoredLocaleOverride(): boolean {
  if (typeof window === "undefined") return false;
  const params = new URLSearchParams(window.location.search);
  if (normalizeLocale(params.get("lang"))) return true;
  try {
    return Boolean(normalizeLocale(window.localStorage.getItem(LOCALE_STORAGE_KEY)));
  } catch {
    return false;
  }
}

interface LocaleContextValue {
  locale: Locale;
  isEn: boolean;
  setLocale: (next: Locale, persist?: boolean) => void;
  toggleLocale: () => void;
  tr: (zh: string, en: string) => string;
}

const LocaleContext = createContext<LocaleContextValue>({
  locale: "zh-CN",
  isEn: false,
  setLocale: () => undefined,
  toggleLocale: () => undefined,
  tr: (zh) => zh,
});

export function LocaleProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(readInitialLocale);

  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);

  const setLocale = useCallback((next: Locale, persist = true) => {
    setLocaleState(next);
    if (!persist) return;
    try {
      window.localStorage.setItem(LOCALE_STORAGE_KEY, next);
      const url = new URL(window.location.href);
      if (url.searchParams.has("lang")) {
        url.searchParams.delete("lang");
        window.history.replaceState(null, "", url.pathname + url.search + url.hash);
      }
    } catch {
      return;
    }
  }, []);

  const toggleLocale = useCallback(() => {
    setLocale(locale === "en" ? "zh-CN" : "en", true);
  }, [locale, setLocale]);

  const tr = useCallback(
    (zh: string, en: string) => (locale === "en" ? en : zh),
    [locale],
  );

  const value = useMemo<LocaleContextValue>(
    () => ({
      locale,
      isEn: locale === "en",
      setLocale,
      toggleLocale,
      tr,
    }),
    [locale, setLocale, toggleLocale, tr],
  );

  return (
    <LocaleContext.Provider value={value}>{children}</LocaleContext.Provider>
  );
}

export function useLocale(): LocaleContextValue {
  return useContext(LocaleContext);
}
