import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { Admin } from "./components/Admin";
import { Board } from "./components/Board";
import { QuickDrop } from "./components/QuickDrop";
import { DownloadIcon, XIcon } from "./components/Icons";
import { dropHref, IS_DEMO, isAdminRoute, isDropRoute } from "./demo/config";
import { getDemoPreset, resetDemoState } from "./demo/mockApi";
import {
  hasStoredLocaleOverride,
  normalizeLocale,
  useLocale,
} from "./i18n";
import {
  applyTheme,
  clearThemeQueryParam,
  readStoredTheme,
  resolveTheme,
  storeTheme,
} from "./theme";
import type { Theme } from "./theme";

const INSTALL_DISMISSED_KEY = "homeslate-install-dismissed";
const INSTALL_DONE_KEY = "homeslate-installed";
const DISMISS_TTL_MS = 30 * 86_400_000;

function isStandaloneOrKiosk(): boolean {
  if (typeof window === "undefined") return false;
  if ("fully" in window || /FullyKiosk/i.test(window.navigator.userAgent)) {
    return true;
  }
  const nav = window.navigator as Navigator & { standalone?: boolean };
  if (nav.standalone === true) return true;
  return (
    window.matchMedia("(display-mode: standalone)").matches ||
    window.matchMedia("(display-mode: fullscreen)").matches ||
    window.matchMedia("(display-mode: minimal-ui)").matches
  );
}

function shouldSuppressInstallPrompt(): boolean {
  if (isStandaloneOrKiosk()) return true;
  try {
    if (window.localStorage.getItem(INSTALL_DONE_KEY) === "1") return true;
    const dismissedAt = window.localStorage.getItem(INSTALL_DISMISSED_KEY);
    if (!dismissedAt) return false;
    return Date.now() - new Date(dismissedAt).getTime() < DISMISS_TTL_MS;
  } catch {
    return false;
  }
}

export default function App() {
  const { tr, setLocale } = useLocale();
  const [admin, setAdmin] = useState(isAdminRoute);
  const [drop, setDrop] = useState(isDropRoute);
  const [theme, setTheme] = useState<Theme>(() => resolveTheme(readStoredTheme()));
  const [demoPillOpen, setDemoPillOpen] = useState(IS_DEMO);
  const [demoPreset, setDemoPreset] = useState<"china" | "global">(() =>
    IS_DEMO ? getDemoPreset() : "china",
  );
  const [updateReady, setUpdateReady] = useState(false);
  const [waitingWorker, setWaitingWorker] = useState<ServiceWorker | null>(null);
  const [installPrompt, setInstallPrompt] = useState<
    (Event & {
      prompt: () => Promise<void>;
      userChoice?: Promise<{ outcome: "accepted" | "dismissed" }>;
    }) | null
  >(null);
  const [installVisible, setInstallVisible] = useState(false);

  useEffect(() => {
    if (hasStoredLocaleOverride()) return;
    void api
      .health()
      .then((res) => {
        const serverLocale = normalizeLocale(res.locale);
        if (serverLocale) setLocale(serverLocale, false);
      })
      .catch(() => undefined);
  }, [setLocale]);

  useEffect(() => {
    const onNav = () => {
      setAdmin(isAdminRoute());
      setDrop(isDropRoute());
    };
    window.addEventListener("popstate", onNav);
    window.addEventListener("hashchange", onNav);
    return () => {
      window.removeEventListener("popstate", onNav);
      window.removeEventListener("hashchange", onNav);
    };
  }, []);

  const switchDemoPreset = useCallback(
    (preset: "china" | "global") => {
      resetDemoState(preset);
      setDemoPreset(preset);
      setLocale(preset === "global" ? "en" : "zh-CN", true);
    },
    [setLocale],
  );

  const handleResetDemo = useCallback(() => {
    resetDemoState("china");
    setDemoPreset("china");
    setLocale("zh-CN", true);
  }, [setLocale]);

  useEffect(() => {
    if (!("serviceWorker" in navigator)) return;

    let hadController = Boolean(navigator.serviceWorker.controller);
    const onControllerChange = () => {
      if (hadController) {
        window.location.reload();
      }
    };

    const stateChangeListeners: Array<{
      worker: ServiceWorker;
      listener: EventListener;
    }> = [];

    const checkWaitingWorker = async () => {
      const registration = await navigator.serviceWorker.getRegistration();
      if (!registration) return;
      const observeWorker = (worker: ServiceWorker | null) => {
        if (!worker) return;
        const onStateChange = () => {
          if (worker.state === "installed" && navigator.serviceWorker.controller) {
            setWaitingWorker(worker);
            setUpdateReady(true);
          }
        };
        worker.addEventListener("statechange", onStateChange);
        stateChangeListeners.push({ worker, listener: onStateChange });
        if (worker.state === "installed" && navigator.serviceWorker.controller) {
          setWaitingWorker(worker);
          setUpdateReady(true);
        }
      };
      registration.addEventListener("updatefound", () => {
        observeWorker(registration.installing);
      });
      observeWorker(registration.installing);
      if (registration.waiting && navigator.serviceWorker.controller) {
        setWaitingWorker(registration.waiting);
        setUpdateReady(true);
      }
    };

    const onServiceWorkerMessage = (event: MessageEvent) => {
      if (event.data?.type === "SW_WAITING") {
        setWaitingWorker(event.data.worker);
        setUpdateReady(true);
      }
      void checkWaitingWorker();
    };

    navigator.serviceWorker.addEventListener("controllerchange", onControllerChange);
    navigator.serviceWorker.addEventListener("message", onServiceWorkerMessage);
    void checkWaitingWorker();

    return () => {
      for (const { worker, listener } of stateChangeListeners) {
        worker.removeEventListener("statechange", listener);
      }
      navigator.serviceWorker.removeEventListener("message", onServiceWorkerMessage);
      navigator.serviceWorker.removeEventListener(
        "controllerchange",
        onControllerChange,
      );
    };
  }, []);

  useEffect(() => {
    const syncTheme = () => {
      const now = new Date();
      const next = resolveTheme(readStoredTheme(now), now);
      applyTheme(next);
      setTheme((prev) => (prev === next ? prev : next));
    };
    const onVisibility = () => {
      if (document.visibilityState === "visible") {
        syncTheme();
      }
    };
    syncTheme();
    const timer = window.setInterval(syncTheme, 60_000);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, []);

  const toggleTheme = () => {
    const next: Theme = theme === "night" ? "day" : "night";
    clearThemeQueryParam();
    storeTheme(next, new Date());
    applyTheme(next);
    setTheme(next);
  };

  const applyUpdate = useCallback(() => {
    if (!waitingWorker) return;
    waitingWorker.postMessage({ type: "SKIP_WAITING" });
  }, [waitingWorker]);

  const dismissInstall = useCallback(() => {
    setInstallVisible(false);
    setInstallPrompt(null);
    try {
      window.localStorage.setItem(INSTALL_DISMISSED_KEY, new Date().toISOString());
    } catch {
      return;
    }
  }, []);

  const triggerInstall = useCallback(async () => {
    const promptEvent = installPrompt;
    setInstallVisible(false);
    setInstallPrompt(null);
    if (!promptEvent) return;
    try {
      await promptEvent.prompt();
      const choice = promptEvent.userChoice ? await promptEvent.userChoice : null;
      if (choice?.outcome === "accepted") {
        window.localStorage.setItem(INSTALL_DONE_KEY, "1");
      } else {
        window.localStorage.setItem(INSTALL_DISMISSED_KEY, new Date().toISOString());
      }
    } catch {
      try {
        window.localStorage.setItem(INSTALL_DISMISSED_KEY, new Date().toISOString());
      } catch {
        return;
      }
    }
  }, [installPrompt]);

  useEffect(() => {
    const onBeforeInstallPrompt = (event: Event) => {
      if (shouldSuppressInstallPrompt()) return;
      event.preventDefault();
      setInstallPrompt(
        event as Event & {
          prompt: () => Promise<void>;
          userChoice?: Promise<{ outcome: "accepted" | "dismissed" }>;
        },
      );
      setInstallVisible(true);
    };
    const onInstalled = () => {
      setInstallVisible(false);
      setInstallPrompt(null);
      try {
        window.localStorage.setItem(INSTALL_DONE_KEY, "1");
      } catch {
        return;
      }
    };
    window.addEventListener("beforeinstallprompt", onBeforeInstallPrompt);
    window.addEventListener("appinstalled", onInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstallPrompt);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  const demoBadge = IS_DEMO ? (
    demoPillOpen ? (
      <div
        className="demo-floating-bar"
        role="region"
        aria-label={tr("在线演示控制条", "Live demo bar")}
      >
        <span className="demo-dot" aria-hidden="true" />
        <span className="demo-label">
          {tr("交互演示 · 仅存浏览器本地", "Live Demo · Local browser state")}
        </span>
        <button
          type="button"
          className="demo-action-btn"
          onClick={() =>
            void switchDemoPreset(demoPreset === "china" ? "global" : "china")
          }
        >
          {demoPreset === "china"
            ? tr("体验海外预设", "Try Global preset")
            : tr("切回中国预设", "Try China preset")}
        </button>
        <button
          type="button"
          className="demo-action-btn"
          onClick={handleResetDemo}
        >
          {tr("重置", "Reset")}
        </button>
        <a className="demo-action-btn" href={dropHref()}>
          {tr("快捷投递", "Drop")}
        </a>
        <a
          className="demo-action-btn demo-repo-link"
          href="https://github.com/cirsiron/HomeSlate"
          target="_blank"
          rel="noreferrer"
        >
          GitHub ↗
        </a>
        <button
          type="button"
          className="demo-close-btn"
          onClick={() => setDemoPillOpen(false)}
          aria-label={tr("收起演示条", "Hide demo bar")}
        >
          <XIcon size={13} />
        </button>
      </div>
    ) : (
      <button
        type="button"
        className="demo-reopen-pill"
        onClick={() => setDemoPillOpen(true)}
      >
        <span className="demo-dot" aria-hidden="true" />
        {tr("演示控制", "Demo")}
      </button>
    )
  ) : null;

  return drop ? (
    <div className={IS_DEMO && demoPillOpen ? "demo-page-wrap" : undefined}>
      {demoBadge}
      <QuickDrop theme={theme} onToggleTheme={toggleTheme} />
    </div>
  ) : admin ? (
    <div className={IS_DEMO && demoPillOpen ? "demo-page-wrap" : undefined}>
      {demoBadge}
      <Admin theme={theme} onToggleTheme={toggleTheme} />
    </div>
  ) : (
    <div className={IS_DEMO && demoPillOpen ? "demo-page-wrap" : undefined}>
      {demoBadge}
      <Board theme={theme} onToggleTheme={toggleTheme} />
      {installVisible && installPrompt && (
        <div
          className="pwa-prompt"
          role="dialog"
          aria-label={tr("安装 HomeSlate", "Install HomeSlate")}
        >
          <div className="pwa-prompt-copy">
            <strong>{tr("安装 HomeSlate", "Install HomeSlate")}</strong>
            <span>
              {tr(
                "以独立窗口打开，离线时仍能看到看板外壳。",
                "Open in a standalone window with offline shell support.",
              )}
            </span>
          </div>
          <div className="pwa-prompt-actions">
            <button
              type="button"
              className="ghost-button"
              onClick={dismissInstall}
              aria-label={tr("暂不安装", "Not now")}
            >
              {tr("暂不", "Later")}
            </button>
            <button
              type="button"
              className="primary-button"
              onClick={() => void triggerInstall()}
            >
              <DownloadIcon size={16} />
              {tr("安装", "Install")}
            </button>
          </div>
          <button
            type="button"
            className="pwa-close"
            onClick={dismissInstall}
            aria-label={tr("关闭安装提示", "Dismiss install prompt")}
          >
            <XIcon size={16} />
          </button>
        </div>
      )}
      {updateReady && (
        <div className="pwa-update" role="status">
          <span>{tr("新版本已就绪", "Update available")}</span>
          <button type="button" className="ghost-button" onClick={applyUpdate}>
            {tr("立即更新", "Reload")}
          </button>
          <button
            type="button"
            className="ghost-button"
            onClick={() => setUpdateReady(false)}
            aria-label={tr("稍后更新", "Dismiss update")}
          >
            {tr("稍后", "Later")}
          </button>
        </div>
      )}
    </div>
  );
}

