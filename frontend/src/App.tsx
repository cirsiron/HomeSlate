import { useCallback, useEffect, useState } from "react";
import { Admin } from "./components/Admin";
import { Board } from "./components/Board";
import { DownloadIcon } from "./components/Icons";
import { XIcon } from "./components/Icons";
import { applyTheme, readStoredTheme, resolveTheme, storeTheme } from "./theme";
import type { Theme } from "./theme";

function isAdminRoute(): boolean {
  return window.location.pathname.startsWith("/admin");
}

export default function App() {
  const [admin, setAdmin] = useState(isAdminRoute);
  const [theme, setTheme] = useState<Theme>(() => resolveTheme(readStoredTheme()));
  const [updateReady, setUpdateReady] = useState(false);
  const [waitingWorker, setWaitingWorker] = useState<ServiceWorker | null>(null);
  const [installPrompt, setInstallPrompt] = useState<
    (Event & { prompt: () => Promise<void> }) | null
  >(null);
  const [installVisible, setInstallVisible] = useState(false);

  useEffect(() => {
    const onPopState = () => setAdmin(isAdminRoute());
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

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
      const next = resolveTheme(readStoredTheme());
      applyTheme(next);
      setTheme(next);
    };
    syncTheme();
    const timer = window.setInterval(syncTheme, 60_000);
    return () => window.clearInterval(timer);
  }, []);

  const toggleTheme = () => {
    const next: Theme = theme === "night" ? "day" : "night";
    storeTheme(next);
    applyTheme(next);
    setTheme(next);
  };

  const applyUpdate = useCallback(() => {
    if (!waitingWorker) return;
    waitingWorker.postMessage({ type: "SKIP_WAITING" });
  }, [waitingWorker]);

  const dismissInstall = useCallback(() => {
    setInstallVisible(false);
    try {
      window.localStorage.setItem("homeslate-install-dismissed", new Date().toISOString());
    } catch {
      return;
    }
  }, []);

  useEffect(() => {
    const onBeforeInstallPrompt = (event: Event) => {
      event.preventDefault();
      setInstallPrompt(event as Event & { prompt: () => Promise<void> });
      try {
        const dismissedAt = window.localStorage.getItem("homeslate-install-dismissed");
        const dismissed =
          dismissedAt && Date.now() - new Date(dismissedAt).getTime() < 14 * 86400000;
        if (!dismissed) setInstallVisible(true);
      } catch {
        setInstallVisible(true);
      }
    };
    const onInstalled = () => {
      setInstallVisible(false);
      setInstallPrompt(null);
    };
    window.addEventListener("beforeinstallprompt", onBeforeInstallPrompt);
    window.addEventListener("appinstalled", onInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstallPrompt);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  return admin ? (
    <Admin theme={theme} onToggleTheme={toggleTheme} />
  ) : (
    <>
      <Board theme={theme} onToggleTheme={toggleTheme} />
      {installVisible && installPrompt && (
        <div className="pwa-prompt" role="dialog" aria-label="安装 HomeSlate">
          <div className="pwa-prompt-copy">
            <strong>安装 HomeSlate</strong>
            <span>以独立窗口打开，离线时仍能看到看板外壳。</span>
          </div>
          <div className="pwa-prompt-actions">
            <button
              type="button"
              className="ghost-button"
              onClick={dismissInstall}
              aria-label="暂不安装"
            >
              暂不
            </button>
            <button
              type="button"
              className="primary-button"
              onClick={() => {
                void installPrompt.prompt();
                setInstallVisible(false);
              }}
            >
              <DownloadIcon size={16} />
              安装
            </button>
          </div>
          <button
            type="button"
            className="pwa-close"
            onClick={dismissInstall}
            aria-label="关闭安装提示"
          >
            <XIcon size={16} />
          </button>
        </div>
      )}
      {updateReady && (
        <div className="pwa-update" role="status">
          <span>新版本已就绪</span>
          <button type="button" className="ghost-button" onClick={applyUpdate}>
            立即更新
          </button>
          <button
            type="button"
            className="ghost-button"
            onClick={() => setUpdateReady(false)}
            aria-label="稍后更新"
          >
            稍后
          </button>
        </div>
      )}
    </>
  );
}

