import { useCallback, useEffect, useRef, useState } from "react";
import { IS_DEMO } from "../demo/config";
import { onDemoChange } from "../demo/mockApi";

export function useLiveSync(onChange: () => void) {
  const [connected, setConnected] = useState(false);
  const callbackRef = useRef(onChange);
  callbackRef.current = onChange;

  const connect = useCallback((): (() => void) => {
    if (IS_DEMO) {
      setConnected(true);
      callbackRef.current();
      return onDemoChange(() => callbackRef.current());
    }
    let source: EventSource | null = null;
    let reconnectTimer: number | undefined;
    let watchdog: number | undefined;
    let lastSignal = Date.now();
    let closed = false;

    const teardown = () => {
      if (watchdog) window.clearInterval(watchdog);
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      source?.close();
    };

    const scheduleReconnect = (delay = 1200) => {
      if (closed || reconnectTimer) return;
      reconnectTimer = window.setTimeout(() => {
        reconnectTimer = undefined;
        boot();
      }, delay);
    };

    const boot = () => {
      if (closed) return;
      source = new EventSource("/api/events");
      source.onopen = () => {
        lastSignal = Date.now();
        setConnected(true);
        callbackRef.current();
      };
      source.addEventListener("ready", () => {
        lastSignal = Date.now();
        callbackRef.current();
      });
      source.addEventListener("heartbeat", () => {
        lastSignal = Date.now();
      });
      source.addEventListener("items_changed", () => {
        lastSignal = Date.now();
        callbackRef.current();
      });
      source.addEventListener("weather_updated", () => {
        lastSignal = Date.now();
        callbackRef.current();
      });
      source.addEventListener("pending_changed", () => {
        lastSignal = Date.now();
        callbackRef.current();
      });
      source.onerror = () => {
        setConnected(false);
        source?.close();
        scheduleReconnect();
      };
    };

    watchdog = window.setInterval(() => {
      if (Date.now() - lastSignal > 60_000) {
        setConnected(false);
        source?.close();
        lastSignal = Date.now();
        boot();
      }
    }, 5_000);

    const onVisibility = () => {
      if (document.visibilityState === "visible") {
        callbackRef.current();
        if (source?.readyState !== EventSource.OPEN) {
          source?.close();
          boot();
        }
      }
    };
    const onOnline = () => {
      callbackRef.current();
      source?.close();
      boot();
    };
    const onOffline = () => setConnected(false);

    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    boot();

    return () => {
      closed = true;
      teardown();
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  useEffect(() => {
    const cleanup = connect();
    return cleanup;
  }, [connect]);

  return connected;
}

