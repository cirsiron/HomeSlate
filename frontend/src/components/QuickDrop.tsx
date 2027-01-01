import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { api } from "../api";
import { adminHref, boardHref } from "../demo/config";
import { useLocale } from "../i18n";
import type { Theme } from "../theme";
import type { IngestResponse } from "../types";
import {
  ArrowLeftIcon,
  CheckCircleIcon,
  MoonIcon,
  PaperclipIcon,
  SparkIcon,
  SunIcon,
  XIcon,
} from "./Icons";

interface QuickDropProps {
  theme: Theme;
  onToggleTheme: () => void;
}

export function QuickDrop({ theme, onToggleTheme }: QuickDropProps) {
  const { tr, locale, toggleLocale } = useLocale();
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<IngestResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  // Pre-fill from Android PWA Share Target or iOS Shortcut query parameters
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const shared = [params.get("title"), params.get("text"), params.get("url")]
      .map((s) => (s || "").trim())
      .filter(Boolean)
      .join("\n");
    if (shared) {
      setText(shared);
    }
  }, []);

  useEffect(() => {
    if (!file) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!text.trim() && !file) {
      setError(tr("请粘贴一段文字或拍一张照片", "Paste a message or add a photo"));
      return;
    }
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const res = await api.ingest(text, file);
      setResult(res);
      setText("");
      setFile(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : tr("投递失败，请重试", "Failed to send"));
    } finally {
      setBusy(false);
    }
  };

  const quickExamples = [
    {
      label: tr("取件码短信", "Parcel SMS"),
      sample: tr(
        "【菜鸟驿站】您的包裹已到，凭取件码 12-3-4567 领取",
        "Package arrived at Locker A-04-12",
      ),
    },
    {
      label: tr("群通知", "Group notice"),
      sample: tr("明天下午3点带娃去社区打疫苗", "School field trip Friday 9am"),
    },
    {
      label: tr("厨房缺货", "Grocery"),
      sample: tr("买生抽", "Buy organic milk"),
    },
    {
      label: tr("改期通知", "Reschedule"),
      sample: tr("社区儿保体检改到明天上午9点", "Pediatrician checkup moved to Fri 10am"),
    },
  ];

  return (
    <div className="drop-shell">
      <header className="drop-header">
        <a className="adm-back-pill" href={boardHref()}>
          <ArrowLeftIcon size={14} />
          <span>{tr("客厅看板", "Board")}</span>
        </a>
        <div className="drop-header-actions">
          <button type="button" className="hero-icon-btn" onClick={toggleLocale}>
            {locale === "en" ? "中" : "EN"}
          </button>
          <button
            type="button"
            className="hero-icon-btn"
            onClick={onToggleTheme}
            aria-label={tr("切换主题", "Toggle theme")}
          >
            {theme === "night" ? <SunIcon size={16} /> : <MoonIcon size={16} />}
          </button>
        </div>
      </header>

      <main className="drop-main">
        <div className="drop-hero">
          <div className="drop-mark">HS</div>
          <h1>{tr("快捷投递到客厅", "Drop to Living Room")}</h1>
          <p>
            {tr(
              "不用进后台。粘贴取件码、群通知或拍张药盒照片，自动上屏或进入「待确认」核对。",
              "Paste a flyer, SMS, or snap a pill-box photo. Safe lists go straight up; sensitive items wait for review.",
            )}
          </p>
        </div>

        <form className="drop-card" onSubmit={(e) => void handleSubmit(e)}>
          <textarea
            className="drop-textarea"
            rows={4}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={tr(
              "粘贴微信群通知、菜鸟/丰巢取件码短信，或随手写一句「买生抽」…",
              "Paste a school message, grocery item, or reschedule note…",
            )}
          />

          <div className="drop-chips">
            {quickExamples.map((ex) => (
              <button
                key={ex.label}
                type="button"
                className="drop-chip"
                onClick={() => {
                  setText(ex.sample);
                  setError(null);
                  setResult(null);
                }}
              >
                {ex.label}
              </button>
            ))}
          </div>

          {previewUrl && (
            <div className="drop-preview">
              <img src={previewUrl} alt="preview" />
              <button
                type="button"
                className="drop-preview-remove"
                onClick={() => setFile(null)}
                aria-label={tr("移除图片", "Remove photo")}
              >
                <XIcon size={14} />
              </button>
            </div>
          )}

          <div className="drop-actions">
            <input
              ref={fileRef}
              type="file"
              accept="image/*"
              capture="environment"
              className="adm-hidden-input"
              onChange={(e) => {
                setFile(e.target.files?.[0] || null);
                e.target.value = "";
              }}
            />
            <button
              type="button"
              className="drop-btn-attach"
              onClick={() => fileRef.current?.click()}
            >
              <PaperclipIcon size={17} />
              <span>{tr("拍照 / 传截图", "Photo / Flyer")}</span>
            </button>

            <button type="submit" className="drop-btn-submit" disabled={busy}>
              <SparkIcon size={17} className={busy ? "adm-spin" : ""} />
              <span>
                {busy
                  ? tr("正在处理…", "Sending…")
                  : tr("投递到客厅屏", "Send to board")}
              </span>
            </button>
          </div>
        </form>

        {error && <div className="drop-feedback is-error">{error}</div>}

        {result && (
          <div
            className={`drop-feedback ${result.needs_review ? "is-review" : "is-ok"}`}
            role="status"
          >
            <CheckCircleIcon size={20} />
            <div className="drop-feedback-copy">
              <strong>
                {result.needs_review
                  ? tr("已放入「待确认」收件箱", "Sent to Review Inbox")
                  : tr("已上屏！客厅实时可见", "Added to the board!")}
              </strong>
              <span>{result.message}</span>
            </div>
            <a className="drop-feedback-link" href={result.needs_review ? adminHref() : boardHref()}>
              {result.needs_review ? tr("去核对", "Review") : tr("看看板", "View")}
            </a>
          </div>
        )}
      </main>
    </div>
  );
}
