import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";
import { api } from "../api";
import { adminHref } from "../demo/config";
import { useLocale } from "../i18n";
import type { Locale } from "../i18n";
import { useLiveSync } from "../hooks/useLiveSync";
import { AlbumImportButton } from "./AlbumImportButton";
import type { Theme } from "../theme";
import type {
  AlbumSettings,
  BoardItem,
  BoardResponse,
  WeatherSnapshot,
} from "../types";
import {
  addDays,
  dateKey,
  formatDate,
  formatTime,
  greetingForHour,
  lunarDateLabel,
  parseDateKey,
  recurrenceLabel,
  relativeAgoLabel,
  shortWeekdayDate,
  sourceLabel,
  typeLabel,
  weekdayLabel,
} from "../utils";
import {
  AlertIcon,
  CakeIcon,
  CheckIcon,
  ChevronRightIcon,
  HeartIcon,
  ImageIcon,
  ListTodoIcon,
  MoonIcon,
  PlaneIcon,
  RotateCcwIcon,
  SlidersHorizontalIcon,
  SparkIcon,
  SunIcon,
  ThermometerSnowflakeIcon,
  UmbrellaIcon,
  WifiOffIcon,
  XIcon,
} from "./Icons";

interface UndoToast {
  token: string;
  message: string;
}

type MomentSceneId = "album" | "ginkgo" | "hills" | "cove";

const LONG_PRESS_MS = 500;
const PRESS_RADIUS = 12;
const PRESS_CIRCUMFERENCE = 2 * Math.PI * PRESS_RADIUS;

const ART_SCENES: Array<{
  id: Exclude<MomentSceneId, "album">;
  label: string;
  subtitle: string;
}> = [
  { id: "ginkgo", label: "秋日银杏", subtitle: "金秋暖阳 · 银杏落叶" },
  { id: "hills", label: "暖阳山丘", subtitle: "周末公园 · 落日微风" },
  { id: "cove", label: "静谧海湾", subtitle: "傍晚海岸 · 温柔暮色" },
];

// ============================================================================
// 子组件：整行 0.5 秒长按完成（含圆环进度 + 行背景进度扫过，兼容触控滚动与鼠标）
// ============================================================================

const SCROLL_CANCEL_PX = 10;

function LongPressRow({
  className,
  label,
  disabled,
  onComplete,
  children,
}: {
  className: string;
  label: string;
  disabled?: boolean;
  onComplete: () => void;
  children: React.ReactNode;
}) {
  const [progress, setProgress] = useState(0);
  const [pressing, setPressing] = useState(false);
  const [completed, setCompleted] = useState(false);
  const rafRef = useRef<number | null>(null);
  const startRef = useRef<number | null>(null);
  const originRef = useRef<{ x: number; y: number } | null>(null);
  const resetTimerRef = useRef<number | null>(null);

  const cancel = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    startRef.current = null;
    originRef.current = null;
    setPressing(false);
    setProgress(0);
  }, []);

  useEffect(
    () => () => {
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
      if (resetTimerRef.current !== null) {
        window.clearTimeout(resetTimerRef.current);
      }
    },
    [],
  );

  const start = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (disabled || (event.pointerType === "mouse" && event.button !== 0)) return;
    cancel();
    setCompleted(false);
    if (resetTimerRef.current !== null) {
      window.clearTimeout(resetTimerRef.current);
      resetTimerRef.current = null;
    }
    originRef.current = { x: event.clientX, y: event.clientY };
    setPressing(true);
    startRef.current = performance.now();

    const tick = (now: number) => {
      if (startRef.current === null) return;
      const ratio = Math.max(0, Math.min((now - startRef.current) / LONG_PRESS_MS, 1));
      setProgress(ratio);
      if (ratio >= 1) {
        rafRef.current = null;
        startRef.current = null;
        originRef.current = null;
        setPressing(false);
        setProgress(0);
        setCompleted(true);
        onComplete();
        resetTimerRef.current = window.setTimeout(() => {
          setCompleted(false);
          resetTimerRef.current = null;
        }, 700);
        return;
      }
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
  };

  const handleMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!originRef.current) return;
    const dx = Math.abs(event.clientX - originRef.current.x);
    const dy = Math.abs(event.clientY - originRef.current.y);
    if (dx > SCROLL_CANCEL_PX || dy > SCROLL_CANCEL_PX) {
      cancel();
    }
  };

  return (
    <div
      role="button"
      tabIndex={disabled ? -1 : 0}
      aria-disabled={disabled || undefined}
      aria-label={label}
      title="长按 0.5 秒完成"
      className={`${className} long-press-row ${pressing ? "is-pressing" : ""} ${
        completed ? "is-complete" : ""
      } ${disabled ? "is-disabled" : ""}`}
      onPointerDown={start}
      onPointerMove={handleMove}
      onPointerUp={cancel}
      onPointerLeave={cancel}
      onPointerCancel={cancel}
      onContextMenu={(event) => event.preventDefault()}
    >
      {/* 行背景柔和进度条 */}
      {(pressing || completed) && (
        <span
          className="long-press-row-fill"
          aria-hidden="true"
          style={{
            transform: `scaleX(${completed ? 1 : progress})`,
          }}
        />
      )}
      <span
        className={`long-press ${pressing ? "is-pressing" : ""} ${
          completed ? "is-complete" : ""
        }`}
        aria-hidden="true"
      >
        <svg viewBox="0 0 32 32">
          <circle cx="16" cy="16" r={PRESS_RADIUS} className="long-press-track" />
          {pressing && progress > 0 && (
            <circle
              cx="16"
              cy="16"
              r={PRESS_RADIUS}
              className="long-press-progress"
              strokeDasharray={PRESS_CIRCUMFERENCE}
              strokeDashoffset={PRESS_CIRCUMFERENCE * (1 - progress)}
            />
          )}
        </svg>
        <span className="long-press-icon">
          <CheckIcon size={14} strokeWidth={3} />
        </span>
      </span>
      {children}
    </div>
  );
}

// ============================================================================
// 子组件：宽幅「居家瞬间」全出血画廊（支持真实家庭相册 + 3 套暖调矢量场景）
// ============================================================================

function HomeMomentsGallery({
  theme,
  album,
  isEmptyChecklist,
  onAlbumChanged,
}: {
  theme: Theme;
  album: AlbumSettings;
  isEmptyChecklist: boolean;
  onAlbumChanged: () => Promise<void>;
}) {
  const { tr } = useLocale();
  const isDark = theme === "night";
  const photos = album.photos;
  const hasPhotos = photos.length > 0;

  const [scene, setScene] = useState<MomentSceneId>(hasPhotos ? "album" : "ginkgo");
  const [userPickedScene, setUserPickedScene] = useState(false);
  const [photoIndex, setPhotoIndex] = useState(0);
  const [showChooser, setShowChooser] = useState(false);
  const [chooserBusy, setChooserBusy] = useState(false);
  const [chooserMessage, setChooserMessage] = useState<string | null>(null);

  useEffect(() => {
    if (userPickedScene) return;
    setScene(hasPhotos ? "album" : "ginkgo");
  }, [hasPhotos, userPickedScene]);

  useEffect(() => {
    if (scene === "album" && !hasPhotos) {
      setScene("ginkgo");
    }
  }, [scene, hasPhotos]);

  useEffect(() => {
    if (scene !== "album" || photos.length <= 1) return;
    const timer = window.setInterval(() => {
      setPhotoIndex((current) => (current + 1) % photos.length);
    }, Math.max(album.interval_seconds, 3) * 1000);
    return () => window.clearInterval(timer);
  }, [scene, album.interval_seconds, photos.length]);

  const currentPhoto = photos[photoIndex % Math.max(photos.length, 1)];
  const activeArtMeta = ART_SCENES.find((s) => s.id === scene) || ART_SCENES[0];

  const handleSelectScene = (next: MomentSceneId) => {
    setUserPickedScene(true);
    setScene(next);
  };

  const chooseAlbum = async (files: FileList) => {
    if (!files?.length) return;
    try {
      setChooserBusy(true);
      const result = await api.importAlbumPhotos(files);
      setChooserMessage(
        result.imported
          ? `已导入 ${result.imported} 张照片`
          : `跳过 ${result.skipped} 张照片`,
      );
      await onAlbumChanged();
      setUserPickedScene(true);
      setScene("album");
      setShowChooser(false);
    } finally {
      setChooserBusy(false);
    }
  };

  const titleText =
    scene === "album" && currentPhoto
      ? tr("家庭相册", "Family Album")
      : activeArtMeta.subtitle;
  const subText = isEmptyChecklist
    ? tr("常驻清单已清空，享受惬意居家时光", "Checklist clear — enjoy the calm")
    : scene === "album" && hasPhotos
      ? tr(
          `${photos.length} 张照片 · 每 ${album.interval_seconds} 秒轮换`,
          `${photos.length} photos · every ${album.interval_seconds}s`,
        )
      : tr("居家瞬间 · 暖调画廊", "Home Moments · Gallery");

  return (
    <div className="moments-frame">
      {scene === "album" && currentPhoto ? (
        <img
          key={currentPhoto.id}
          className="moments-photo"
          src={currentPhoto.url}
          alt={currentPhoto.original_name || "家庭相册"}
        />
      ) : scene === "ginkgo" ? (
        <svg viewBox="0 0 720 300" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
          <defs>
            <linearGradient id="ginkgoSky" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor={isDark ? "#3B2F22" : "#FDF4DF"} />
              <stop offset="55%" stopColor={isDark ? "#4F3B24" : "#F8DC9F"} />
              <stop offset="100%" stopColor={isDark ? "#2B2219" : "#EAB869"} />
            </linearGradient>
            <radialGradient id="ginkgoSun" cx="72%" cy="32%" r="38%">
              <stop offset="0%" stopColor="#FFFDF2" stopOpacity="0.95" />
              <stop offset="45%" stopColor="#FFE29A" stopOpacity="0.5" />
              <stop offset="100%" stopColor="#EAB869" stopOpacity="0" />
            </radialGradient>
            <linearGradient id="ginkgoGround" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor={isDark ? "#544024" : "#D99E46"} />
              <stop offset="100%" stopColor={isDark ? "#2E2314" : "#B5772B"} />
            </linearGradient>
          </defs>
          <rect width="720" height="300" fill="url(#ginkgoSky)" />
          <rect width="720" height="300" fill="url(#ginkgoSun)" />
          <circle cx="518" cy="96" r="34" fill="#FFF9E6" opacity="0.92" />
          <path
            d="M0 218 Q180 170 360 205 T720 185 L720 300 L0 300 Z"
            fill={isDark ? "#42331E" : "#E6B86A"}
            opacity="0.7"
          />
          <path
            d="M0 242 Q210 208 420 236 T720 220 L720 300 L0 300 Z"
            fill="url(#ginkgoGround)"
          />
          <g opacity="0.94">
            <path
              d="M95 290 C102 220, 112 170, 145 110 M114 195 C145 170, 175 155, 205 140 M108 165 C82 145, 62 135, 38 122"
              stroke={isDark ? "#261D15" : "#63462D"}
              strokeWidth="9"
              strokeLinecap="round"
              fill="none"
            />
            <circle cx="145" cy="108" r="56" fill={isDark ? "#8C6829" : "#F3C14B"} opacity="0.92" />
            <circle cx="96" cy="126" r="44" fill={isDark ? "#A37B31" : "#F7D269"} opacity="0.9" />
            <circle cx="195" cy="136" r="42" fill={isDark ? "#785721" : "#E3A939"} opacity="0.88" />
            <circle cx="142" cy="76" r="38" fill={isDark ? "#B88E3B" : "#FAE089"} opacity="0.85" />
          </g>
          <g fill={isDark ? "#F2C96B" : "#F6C84C"} opacity="0.9">
            <path d="M290 120 C298 106, 314 106, 316 122 C308 126, 298 126, 290 120 Z" transform="rotate(24 303 118)" />
            <path d="M360 162 C367 150, 381 150, 383 164 C376 168, 367 168, 360 162 Z" transform="rotate(-18 371 160)" />
            <path d="M430 135 C436 125, 448 125, 450 137 C444 140, 436 140, 430 135 Z" transform="rotate(38 440 133)" />
            <path d="M265 190 C271 180, 283 180, 285 192 C279 195, 271 195, 265 190 Z" transform="rotate(-32 275 188)" />
            <path d="M565 170 C572 158, 586 158, 588 172 C581 176, 572 176, 565 170 Z" transform="rotate(15 576 168)" />
          </g>
          <g transform="translate(335, 212)" fill={isDark ? "#211912" : "#573D27"} opacity="0.82">
            <rect x="0" y="0" width="66" height="5" rx="2" />
            <rect x="0" y="8" width="66" height="5" rx="2" />
            <rect x="10" y="13" width="4.5" height="15" rx="1" />
            <rect x="51.5" y="13" width="4.5" height="15" rx="1" />
          </g>
        </svg>
      ) : scene === "hills" ? (
        <svg viewBox="0 0 720 300" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
          <defs>
            <linearGradient id="hillsSky" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor={isDark ? "#2C2538" : "#F6C89F"} />
              <stop offset="55%" stopColor={isDark ? "#4A3140" : "#F2A37C"} />
              <stop offset="100%" stopColor={isDark ? "#6D4347" : "#FCE1B6"} />
            </linearGradient>
            <radialGradient id="hillsSun" cx="68%" cy="38%" r="34%">
              <stop offset="0%" stopColor="#FFF7DF" stopOpacity="0.95" />
              <stop offset="45%" stopColor="#FFD39B" stopOpacity="0.45" />
              <stop offset="100%" stopColor="#F2A37C" stopOpacity="0" />
            </radialGradient>
            <linearGradient id="hillBack" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor={isDark ? "#3A4A44" : "#7BA08A"} />
              <stop offset="100%" stopColor={isDark ? "#23302C" : "#587A67"} />
            </linearGradient>
            <linearGradient id="hillFront" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor={isDark ? "#2B3B34" : "#4E755F"} />
              <stop offset="100%" stopColor={isDark ? "#1A2621" : "#355745"} />
            </linearGradient>
          </defs>
          <rect width="720" height="300" fill="url(#hillsSky)" />
          <rect width="720" height="300" fill="url(#hillsSun)" />
          <circle cx="490" cy="112" r="30" fill="#FFF6DC" opacity="0.92" />
          <g fill="#FFF7E8" opacity={isDark ? 0.16 : 0.45}>
            <ellipse cx="165" cy="76" rx="58" ry="13" />
            <ellipse cx="198" cy="68" rx="34" ry="11" />
            <ellipse cx="590" cy="88" rx="46" ry="10" />
          </g>
          <path d="M0 198 Q180 144 375 182 T720 166 L720 300 L0 300 Z" fill="url(#hillBack)" />
          <path d="M0 228 Q240 186 465 218 T720 202 L720 300 L0 300 Z" fill="url(#hillFront)" />
          <g opacity="0.9">
            <rect x="118" y="160" width="11" height="68" rx="4" fill={isDark ? "#1E2421" : "#4A3B31"} />
            <circle cx="123" cy="144" r="36" fill={isDark ? "#273A32" : "#446B55"} />
            <circle cx="98" cy="155" r="25" fill={isDark ? "#2E443B" : "#537E65"} />
            <circle cx="148" cy="153" r="27" fill={isDark ? "#22332C" : "#3C614C"} />
          </g>
        </svg>
      ) : (
        <svg viewBox="0 0 720 300" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
          <defs>
            <linearGradient id="coveSky" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor={isDark ? "#1E2A38" : "#C9DCE5"} />
              <stop offset="58%" stopColor={isDark ? "#323E4C" : "#F2D8C2"} />
              <stop offset="100%" stopColor={isDark ? "#4E4342" : "#F7C29E"} />
            </linearGradient>
            <linearGradient id="coveSea" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor={isDark ? "#2B4252" : "#6A94A3"} />
              <stop offset="100%" stopColor={isDark ? "#1A2A36" : "#487080"} />
            </linearGradient>
          </defs>
          <rect width="720" height="300" fill="url(#coveSky)" />
          <circle cx="360" cy="146" r="32" fill="#FFF4DE" opacity="0.9" />
          <path d="M0 168 Q120 132 250 168 L0 168 Z" fill={isDark ? "#26323D" : "#859BA3"} opacity="0.7" />
          <path d="M470 168 Q590 124 720 162 L720 168 Z" fill={isDark ? "#222D36" : "#738C96"} opacity="0.8" />
          <rect x="0" y="168" width="720" height="132" fill="url(#coveSea)" />
          <g fill="#FFE8C2" opacity="0.45">
            <rect x="315" y="178" width="90" height="3.5" rx="2" />
            <rect x="330" y="189" width="60" height="3" rx="1.5" />
            <rect x="342" y="199" width="36" height="2.5" rx="1.2" />
            <rect x="348" y="209" width="24" height="2" rx="1" />
          </g>
          <path d="M0 256 Q220 232 450 258 T720 244 L720 300 L0 300 Z" fill={isDark ? "#2C2A27" : "#DFC7A9"} />
        </svg>
      )}

      <div className="moments-overlay">
        <div className="moments-caption">
          <strong>{titleText}</strong>
          <span>{subText}</span>
        </div>

        <div className="moments-controls">
          <div className="moments-pills" role="tablist" aria-label="切换居家瞬间场景">
            {hasPhotos && (
              <button
                type="button"
                role="tab"
                aria-selected={scene === "album"}
                className={scene === "album" ? "is-active" : ""}
                onClick={() => handleSelectScene("album")}
              >
                {tr("相册", "Album")}
              </button>
            )}
            {ART_SCENES.map((s) => (
              <button
                key={s.id}
                type="button"
                role="tab"
                aria-selected={scene === s.id}
                className={scene === s.id ? "is-active" : ""}
                onClick={() => handleSelectScene(s.id)}
              >
                {tr(
                  s.label,
                  s.id === "ginkgo" ? "Ginkgo" : s.id === "hills" ? "Hills" : "Cove",
                )}
              </button>
            ))}
          </div>

          <button
            type="button"
            className="moments-album-trigger"
            onClick={() => setShowChooser((current) => !current)}
            aria-label={tr("管理家庭相册图片", "Manage album photos")}
            title={tr("导入家庭相册", "Import photos")}
          >
            {showChooser ? tr("收起", "Close") : tr("导入", "Import")}
          </button>
        </div>
      </div>

      {showChooser && (
        <div className="family-photo-chooser">
          <AlbumImportButton onFiles={(files) => void chooseAlbum(files)}>
            选择多张图片
          </AlbumImportButton>
          <AlbumImportButton folder onFiles={(files) => void chooseAlbum(files)}>
            选择本地文件夹 / 多张图片
          </AlbumImportButton>
          <p>
            {hasPhotos
              ? `${photos.length} 张照片 · 每 ${album.interval_seconds} 秒轮换`
              : "尚未导入照片，可选择本地图片"}
          </p>
          {chooserMessage && <p className="chooser-status">{chooserMessage}</p>}
          {chooserBusy && <p className="chooser-status">正在导入…</p>}
        </div>
      )}
    </div>
  );
}

// ============================================================================
// 倒计时辅助函数与卡片
// ============================================================================

function countdownParts(item: BoardItem, locale: Locale = "zh-CN"): {
  prefix: string;
  number: string;
  unit: string;
} {
  const days = item.days_delta;
  if (days === null) return { prefix: "", number: "—", unit: "" };
  if (days === 0) return { prefix: "", number: locale === "en" ? "Today" : "今天", unit: "" };
  const absolute = Math.abs(days).toLocaleString(locale === "en" ? "en-US" : "zh-CN");
  if (item.countdown_mode === "up") {
    return {
      prefix: locale === "en" ? "" : "已过",
      number: absolute,
      unit: locale === "en" ? "d ago" : "天",
    };
  }
  return {
    prefix: locale === "en" ? (days > 0 ? "In" : "") : days > 0 ? "还有" : "已过",
    number: absolute,
    unit: locale === "en" ? (days > 0 ? "d" : "d ago") : "天",
  };
}

function countdownSubLabel(item: BoardItem, locale: Locale = "zh-CN"): string {
  if (item.target_date) {
    if (locale === "en") {
      return `${item.is_lunar ? "Lunar " : ""}${formatDate(item.target_date, false, locale)}`;
    }
    return `${item.is_lunar ? "农历" : "公历"} ${formatDate(item.target_date, false, locale)}`;
  }
  return item.countdown_text || (locale === "en" ? "TBD" : "等待日期");
}

function isCountdownUrgent(item: BoardItem): boolean {
  if (item.alert_active) return true;
  return (
    item.countdown_mode === "down" &&
    item.days_delta !== null &&
    item.days_delta >= 0 &&
    item.days_delta <= 7
  );
}

function CountdownGlyph({ title, size = 16 }: { title: string; size?: number }) {
  if (/生日/.test(title)) return <CakeIcon size={size} />;
  if (/结婚|纪念|周年|相伴/.test(title)) return <HeartIcon size={size} />;
  if (/旅行|出发|返乡|行程|飞机/.test(title)) return <PlaneIcon size={size} />;
  return <SparkIcon size={size} />;
}

function CountdownTile({
  item,
  onClick,
}: {
  item: BoardItem;
  onClick: () => void;
}) {
  const { locale } = useLocale();
  const { prefix, number, unit } = countdownParts(item, locale);
  const urgent = isCountdownUrgent(item);
  return (
    <button
      type="button"
      className={`cd-tile ${urgent ? "is-urgent" : ""}`}
      onClick={onClick}
    >
      <div className="cd-tile-head">
        <span>{item.title}</span>
        {urgent && <i className="cd-urgent-dot" aria-hidden="true" />}
      </div>
      <div className="cd-tile-value">
        {prefix && <span className="cd-tile-prefix">{prefix}</span>}
        <strong>{number}</strong>
        {unit && <span className="cd-tile-unit">{unit}</span>}
      </div>
      <div className="cd-tile-sub">{countdownSubLabel(item, locale)}</div>
    </button>
  );
}

function eventMeta(
  item: BoardItem,
  todayKey: string,
  locale: Locale = "zh-CN",
): { label: string; overdue: boolean; dayKey: string | null } {
  if (!item.due_at) return { label: locale === "en" ? "TBD" : "待定", overdue: false, dayKey: null };
  const due = new Date(item.due_at);
  const key = dateKey(due);
  const time = formatTime(item.due_at);
  if (key < todayKey) {
    const prefix = locale === "en" ? "Overdue" : "已逾期";
    return {
      label: `${prefix} · ${shortWeekdayDate(item.due_at, locale)}${time ? ` · ${time}` : ""}`,
      overdue: true,
      dayKey: key,
    };
  }
  return {
    label: `${shortWeekdayDate(item.due_at, locale)}${time ? ` · ${time}` : ""}`,
    overdue: false,
    dayKey: key,
  };
}

function WeatherGlyph({
  weather,
  isDaytime,
}: {
  weather: string | null | undefined;
  isDaytime: boolean;
}) {
  const label = weather || "";
  if (/雷/.test(label)) {
    return (
      <svg className="hero-weather-svg" viewBox="0 0 32 32" fill="none" aria-hidden="true">
        <path
          d="M9 19h14a5 5 0 0 0 .8-9.94A6.5 6.5 0 0 0 11.2 7.6 4.5 4.5 0 0 0 9 19Z"
          fill="currentColor"
          opacity="0.72"
        />
        <path d="M16 18l-3 5h3l-1.5 5L20 22h-3l1.5-4H16Z" fill="#F59E0B" />
      </svg>
    );
  }
  if (/雪/.test(label)) {
    return (
      <svg className="hero-weather-svg" viewBox="0 0 32 32" fill="none" aria-hidden="true">
        <path
          d="M9 18h14a5 5 0 0 0 .8-9.94A6.5 6.5 0 0 0 11.2 6.6 4.5 4.5 0 0 0 9 18Z"
          fill="currentColor"
          opacity="0.72"
        />
        <circle cx="12" cy="23" r="1.5" fill="#93C5FD" />
        <circle cx="17" cy="25" r="1.5" fill="#93C5FD" />
        <circle cx="21" cy="22.5" r="1.5" fill="#93C5FD" />
      </svg>
    );
  }
  if (/雨/.test(label)) {
    return (
      <svg className="hero-weather-svg" viewBox="0 0 32 32" fill="none" aria-hidden="true">
        <path
          d="M9 18h14a5 5 0 0 0 .8-9.94A6.5 6.5 0 0 0 11.2 6.6 4.5 4.5 0 0 0 9 18Z"
          fill="currentColor"
          opacity="0.75"
        />
        <g stroke="#5B9BD5" strokeWidth="2.1" strokeLinecap="round">
          <line x1="12" y1="21.5" x2="10.5" y2="25.5" />
          <line x1="17" y1="21.5" x2="15.5" y2="25.5" />
          <line x1="22" y1="21.5" x2="20.5" y2="25.5" />
        </g>
      </svg>
    );
  }
  if (/云/.test(label)) {
    return (
      <svg className="hero-weather-svg" viewBox="0 0 32 32" fill="none" aria-hidden="true">
        {isDaytime ? (
          <circle cx="20.5" cy="11.5" r="5" fill="#D96B43" opacity="0.92" />
        ) : (
          <path
            d="M21.5 6.5a5 5 0 0 0-4.6 7.05 5 5 0 1 0 6.55-6.55 4.9 4.9 0 0 0-1.95-.5Z"
            fill="#F59E0B"
            opacity="0.88"
          />
        )}
        <path
          d="M8.5 23h14a4.5 4.5 0 0 0 .7-8.95A6 6 0 0 0 11.7 13a4 4 0 0 0-3.2 10Z"
          fill="currentColor"
          opacity="0.72"
        />
      </svg>
    );
  }
  if (/阴|雾|霾|沙|尘/.test(label)) {
    return (
      <svg className="hero-weather-svg" viewBox="0 0 32 32" fill="none" aria-hidden="true">
        <path
          d="M8.5 21h15a4.5 4.5 0 0 0 .7-8.95A6 6 0 0 0 12.2 10.8 4.2 4.2 0 0 0 8.5 21Z"
          fill="currentColor"
          opacity="0.62"
        />
        <line x1="8" y1="24.5" x2="22" y2="24.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" opacity="0.45" />
      </svg>
    );
  }
  if (!isDaytime) {
    return (
      <svg className="hero-weather-svg" viewBox="0 0 32 32" fill="none" aria-hidden="true">
        <path
          d="M22.5 18.8A8.5 8.5 0 0 1 13.2 6.5 8.5 8.5 0 1 0 22.5 18.8Z"
          fill="#F59E0B"
        />
      </svg>
    );
  }
  return (
    <svg className="hero-weather-svg" viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <circle cx="16" cy="16" r="7" fill="var(--hero-sun)" />
      <g stroke="var(--hero-sun)" strokeWidth="2.1" strokeLinecap="round">
        <line x1="16" y1="3" x2="16" y2="6" />
        <line x1="16" y1="26" x2="16" y2="29" />
        <line x1="3" y1="16" x2="6" y2="16" />
        <line x1="26" y1="16" x2="29" y2="16" />
        <line x1="6.8" y1="6.8" x2="9" y2="9" />
        <line x1="23" y1="23" x2="25.2" y2="25.2" />
        <line x1="25.2" y1="6.8" x2="23" y2="9" />
        <line x1="9" y1="23" x2="6.8" y2="25.2" />
      </g>
    </svg>
  );
}

// ============================================================================
// 主组件：HomeSlate 家庭客厅公告栏（微暖杏渐变 + 5:7 双栏单屏零滚动）
// ============================================================================

export function Board({
  theme,
  onToggleTheme,
}: {
  theme: Theme;
  onToggleTheme: () => void;
}) {
  const { locale, isEn, toggleLocale, tr } = useLocale();
  const [board, setBoard] = useState<BoardResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [clock, setClock] = useState(new Date());
  const [toast, setToast] = useState<UndoToast | null>(null);
  const [completingId, setCompletingId] = useState<string | null>(null);
  const [hiddenHighlights, setHiddenHighlights] = useState<Set<string>>(new Set());
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [forcePhotoMode, setForcePhotoMode] = useState(false);
  const [countdownOpen, setCountdownOpen] = useState(false);
  const [logsOpen, setLogsOpen] = useState(false);
  const [mealOpen, setMealOpen] = useState(false);
  const [choresOpen, setChoresOpen] = useState(false);
  const [quietFocus, setQuietFocus] = useState(false);
  const [album, setAlbum] = useState<AlbumSettings | null>(null);
  const [weather, setWeather] = useState<WeatherSnapshot | null>(null);
  const toastTimerRef = useRef<number | undefined>(undefined);

  const loadBoard = useCallback(async () => {
    try {
      const next = await api.getBoard();
      setBoard(next);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "读取看板失败");
    }
  }, []);

  useEffect(() => {
    void loadBoard();
  }, [loadBoard]);

  const loadAlbum = useCallback(async () => {
    try {
      setAlbum(await api.getAlbumSettings());
    } catch {
      setAlbum({ interval_seconds: 10, photos: [] });
    }
  }, []);

  const loadWeather = useCallback(async () => {
    try {
      setWeather(await api.getWeather());
    } catch {
      setWeather(null);
    }
  }, []);

  useEffect(() => {
    void loadAlbum();
    void loadWeather();
  }, [loadAlbum, loadWeather]);

  const refreshAll = useCallback(() => {
    void loadBoard();
    void loadAlbum();
    void loadWeather();
  }, [loadAlbum, loadBoard, loadWeather]);

  const connected = useLiveSync(refreshAll);

  useEffect(() => {
    const timer = window.setInterval(() => setClock(new Date()), 10_000);
    return () => window.clearInterval(timer);
  }, []);

  const currentHour = clock.getHours();
  useEffect(() => {
    void loadWeather();
  }, [currentHour, loadWeather]);

  useEffect(
    () => () => {
      if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    },
    [],
  );

  const handleComplete = useCallback(
    async (item: BoardItem, messagePrefix: string) => {
      if (completingId) return;
      setCompletingId(item.id);
      try {
        const result = await api.completeItem(item.id, "tablet");
        if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
        const toastMsg = result.item.keep_active_on_complete
          ? tr(
              `已记下「${item.title}」· 今日第 ${result.item.today_count} 次`,
              `Logged "${item.title}" · #${result.item.today_count} today`,
            )
          : tr(`${messagePrefix}「${item.title}」`, `Completed "${item.title}"`);
        setToast({
          token: result.undo_token,
          message: toastMsg,
        });
        toastTimerRef.current = window.setTimeout(() => setToast(null), 5000);
        await loadBoard();
      } catch (err) {
        setError(err instanceof Error ? err.message : "完成失败");
      } finally {
        setCompletingId(null);
      }
    },
    [completingId, loadBoard],
  );

  const handleUndo = async () => {
    if (!toast) return;
    const token = toast.token;
    setToast(null);
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    try {
      await api.undo(token);
      await loadBoard();
    } catch (err) {
      setError(err instanceof Error ? err.message : "撤销失败");
    }
  };

  const todayKey = board?.window_start ?? dateKey(clock);

  const days = useMemo(() => {
    if (!board) return [];
    const start = parseDateKey(board.window_start);
    return Array.from({ length: 7 }, (_, index) => addDays(start, index));
  }, [board]);

  const todayEvents = useMemo(() => {
    if (!board) return [];
    return board.events
      .filter(
        (item) =>
          item.due_at && dateKey(new Date(item.due_at)) === board.window_start,
      )
      .sort(
        (left, right) =>
          new Date(left.due_at || 0).getTime() -
          new Date(right.due_at || 0).getTime(),
      );
  }, [board]);

  const upcomingEvents = useMemo(() => {
    if (!board) return [];
    return board.events
      .filter(
        (item) =>
          !item.due_at ||
          dateKey(new Date(item.due_at)) !== board.window_start,
      )
      .sort((left, right) => {
        if (!left.due_at && !right.due_at) {
          return left.created_at.localeCompare(right.created_at);
        }
        if (!left.due_at) return 1;
        if (!right.due_at) return -1;
        return new Date(left.due_at).getTime() - new Date(right.due_at).getTime();
      });
  }, [board]);

  const scheduledDays = useMemo(() => {
    const set = new Set<string>();
    if (!board) return set;
    for (const item of board.events) {
      if (item.due_at) set.add(dateKey(new Date(item.due_at)));
    }
    return set;
  }, [board]);

  const visibleHighlights = useMemo(
    () =>
      board
        ? board.highlights.filter((item) => !hiddenHighlights.has(item.id))
        : [],
    [board, hiddenHighlights],
  );

  const enabledSet = useMemo(
    () => new Set(board?.enabled_plugins ?? []),
    [board],
  );
  const hasPlugin = (id: string) =>
    !board?.enabled_plugins || board.enabled_plugins.length === 0
      ? id !== "meal-plan" && id !== "kid-chores" && id !== "ics-import"
      : enabledSet.has(id);

  const visibleWeatherAlert =
    hasPlugin("weather") &&
    weather?.morning_alert &&
    !hiddenHighlights.has(weather.morning_alert.id)
      ? weather.morning_alert
      : null;

  const hideHighlight = (itemId: string) => {
    setHiddenHighlights((previous) => new Set(previous).add(itemId));
  };

  if (!board) {
    return (
      <div className="board-loading">
        <div className="board-loading-card">
          <div className="board-loading-mark">HS</div>
          <p>{error ? error : "正在读取家庭看板…"}</p>
          {error && (
            <button
              type="button"
              className="ghost-button"
              onClick={() => void loadBoard()}
            >
              重试
            </button>
          )}
        </div>
      </div>
    );
  }

  const timeLabel = `${String(clock.getHours()).padStart(2, "0")}:${String(
    clock.getMinutes(),
  ).padStart(2, "0")}`;
  const todayDateObj = parseDateKey(todayKey);
  const showCnCalendar = hasPlugin("calendar-cn") && !isEn;
  const lunarText = showCnCalendar ? lunarDateLabel(todayDateObj) : "";
  const termText =
    showCnCalendar && board.next_solar_term
      ? board.next_solar_term.days_away === 0
        ? board.next_solar_term.name
        : board.next_solar_term.days_away <= 7
          ? `${board.next_solar_term.days_away}天后${board.next_solar_term.name}`
          : ""
      : "";
  const dateLine = `${formatDate(todayKey, false, locale)} ${weekdayLabel(todayDateObj, locale)}${
    lunarText ? ` · ${lunarText}` : ""
  }${termText ? ` · ${termText}` : ""}`;
  const calendarMetaMap = new Map(
    (board.calendar_days ?? []).map((entry) => [entry.date, entry]),
  );
  const isDaytime = clock.getHours() >= 6 && clock.getHours() < 18;
  const greeting = greetingForHour(clock.getHours(), locale);

  const countdownCards = board.countdowns.slice(0, 2);
  const isChecklistEmpty = board.lists.length === 0;
  const showPhotoView = hasPlugin("home-moments") && (isChecklistEmpty || forcePhotoMode);
  const completedToday = hasPlugin("care-logs") ? (board.completed_today ?? []) : [];
  const externalEvents = hasPlugin("ics-import") ? (board.external_events ?? []) : [];
  const externalToday = externalEvents.filter(
    (e) => e.due_at && dateKey(new Date(e.due_at)) === todayKey,
  );
  const externalUpcoming = externalEvents.filter(
    (e) => !e.due_at || dateKey(new Date(e.due_at)) !== todayKey,
  );
  const mealPlanWeek = hasPlugin("meal-plan") ? (board.meal_plan ?? []) : [];
  const todayMeal = hasPlugin("meal-plan") ? board.today_meal : null;
  const kidChores = hasPlugin("kid-chores") ? board.kid_chores : null;
  const donePreviewLimit = todayEvents.length === 0 ? 3 : 2;
  const donePreview = completedToday.slice(0, donePreviewLimit);

  const isSelectedUpcomingDay =
    selectedDay !== null && selectedDay !== todayKey;
  const selectedDayHasUpcoming = isSelectedUpcomingDay
    ? upcomingEvents.some(
        (item) => item.due_at && dateKey(new Date(item.due_at)) === selectedDay,
      )
    : true;

  return (
    <div className="board-viewport">
      <div className="board-frame">
        {/* 1. 可选超薄顶部「强提醒横幅」（含早间天气突变主动关怀，关闭后主网格无缝撑满） */}
        {(visibleWeatherAlert || visibleHighlights.length > 0) && (
          <div className="highlight-stack">
            {visibleWeatherAlert && (
              <div
                className={`highlight-banner ${
                  visibleWeatherAlert.kinds.includes("cooling")
                    ? "is-weather-cooling"
                    : "is-weather-rain"
                }`}
                key={visibleWeatherAlert.id}
                role="status"
              >
                <span className="highlight-banner-icon">
                  {visibleWeatherAlert.kinds.includes("cooling") ? (
                    <ThermometerSnowflakeIcon size={14} />
                  ) : (
                    <UmbrellaIcon size={14} />
                  )}
                </span>
                <p>
                  {visibleWeatherAlert.title}
                  <small> · {tr("早间天气关怀", "Morning weather alert")}</small>
                </p>
                <button
                  type="button"
                  onClick={() => hideHighlight(visibleWeatherAlert.id)}
                  aria-label={tr("关闭天气提醒", "Dismiss weather alert")}
                >
                  <XIcon size={15} />
                </button>
              </div>
            )}
            {visibleHighlights.map((item) => (
              <div className="highlight-banner" key={item.id}>
                <span className="highlight-banner-icon">
                  <AlertIcon size={14} />
                </span>
                <p>
                  {item.title}
                  {item.due_at && (
                    <small>
                      {" "}
                      · {formatDate(item.due_at)} {formatTime(item.due_at)}
                    </small>
                  )}
                </p>
                <button
                  type="button"
                  onClick={() => hideHighlight(item.id)}
                  aria-label="关闭强提醒"
                >
                  <XIcon size={15} />
                </button>
              </div>
            ))}
          </div>
        )}

        {error && (
          <div className="board-error" role="alert">
            <span>{error}</span>
            <button
              type="button"
              onClick={() => {
                setError(null);
                void loadBoard();
              }}
            >
              刷新
            </button>
          </div>
        )}

        {/* 2. 主体 5:7 非对称双栏 Bento 网格 */}
        <main className="board-grid">
          {/* -------------------- 左栏 (5fr) -------------------- */}
          <div className="board-col board-col-left">
            {/* 左上：微暖杏渐变时钟与 7 日日历主卡 */}
            <section className="hero-clock-card">
              <div className="hero-clock-glow" aria-hidden="true" />

              {/* 顶行：实时天气（由 weather 插件控制） + 低存在感控制图标 */}
              <div className="hero-clock-top">
                {hasPlugin("weather") && weather?.available && weather.temperature !== null && weather.temperature !== undefined ? (
                  <div
                    className="hero-weather"
                    title={[
                      weather.city,
                      weather.district,
                      weather.humidity !== null && weather.humidity !== undefined
                        ? `湿度 ${weather.humidity}%`
                        : null,
                      weather.wind_direction && weather.wind_power
                        ? `${weather.wind_direction} ${weather.wind_power}级`
                        : null,
                      weather.report_time ? `实况 ${weather.report_time}` : null,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  >
                    <WeatherGlyph weather={weather.weather} isDaytime={isDaytime} />
                    <span className="hero-weather-temp">
                      {Math.round(weather.temperature)}°
                    </span>
                    {weather.weather && (
                      <span className="hero-weather-cond">{weather.weather}</span>
                    )}
                    {weather.temp_min !== null &&
                      weather.temp_min !== undefined &&
                      weather.temp_max !== null &&
                      weather.temp_max !== undefined && (
                        <span className="hero-weather-range">
                          {Math.round(weather.temp_min)}°/{Math.round(weather.temp_max)}°
                        </span>
                      )}
                    {(weather.district || weather.city) && (
                      <span className="hero-weather-loc">
                        {weather.district || weather.city}
                      </span>
                    )}
                  </div>
                ) : (
                  <div className="hero-greeting">
                    <span className="hero-greeting-icon" aria-hidden="true">
                      {isDaytime ? <SunIcon size={20} /> : <MoonIcon size={18} />}
                    </span>
                    <strong>{greeting}</strong>
                    <span>{tr("家庭看板", "Family Board")}</span>
                  </div>
                )}

                <div className="hero-controls">
                  {!connected && (
                    <span
                      className="offline-pill"
                      title={tr("SSE 实时连接已断开，正在自动重连", "Disconnected — reconnecting")}
                    >
                      <WifiOffIcon size={12} />
                      {tr("离线", "Offline")}
                    </span>
                  )}
                  <button
                    type="button"
                    className="hero-icon-btn hero-lang-btn"
                    onClick={toggleLocale}
                    title={tr("Switch to English", "切换为中文")}
                    aria-label={tr("切换语言", "Switch language")}
                  >
                    {isEn ? "中" : "EN"}
                  </button>
                  <button
                    type="button"
                    className="hero-icon-btn"
                    onClick={onToggleTheme}
                    title={
                      theme === "night"
                        ? tr("切换微暖杏浅色", "Switch to light mode")
                        : tr("切换夜间暗色", "Switch to night mode")
                    }
                    aria-label={tr("切换主题", "Toggle theme")}
                  >
                    {theme === "night" ? (
                      <SunIcon size={17} />
                    ) : (
                      <MoonIcon size={17} />
                    )}
                  </button>
                  <a
                    className="hero-icon-btn hero-admin-btn"
                    href={adminHref()}
                    aria-label={tr("打开管理后台", "Open admin console")}
                    title={tr("管理后台", "Admin console")}
                  >
                    <SlidersHorizontalIcon size={17} />
                    {Boolean(board.pending_count && board.pending_count > 0) && (
                      <span
                        className="hero-pending-dot adm-tabular"
                        title={tr(
                          `${board.pending_count} 项待确认`,
                          `${board.pending_count} awaiting review`,
                        )}
                      >
                        {board.pending_count}
                      </span>
                    )}
                  </a>
                </div>
              </div>

              {/* 中部：超大号等宽时钟 + 公农历日期 */}
              <div className="hero-clock-body">
                <div className="hero-time">{timeLabel}</div>
                <div className="hero-date">{dateLine}</div>
              </div>

              {/* 底部：紧凑 7 天迷你日历条（点击可高亮对应日程） */}
              <div className="hero-week" role="group" aria-label="未来七天日历">
                {days.map((day) => {
                  const key = dateKey(day);
                  const isToday = key === todayKey;
                  const isSelected = selectedDay === key;
                  const hasEvent = scheduledDays.has(key);
                  const dayMeta = calendarMetaMap.get(key);
                  return (
                    <button
                      type="button"
                      key={key}
                      className={`hero-day ${isToday ? "is-today" : ""} ${
                        isSelected && !isToday ? "is-selected" : ""
                      } ${hasEvent ? "has-event" : ""}`}
                      onClick={() =>
                        setSelectedDay((prev) => (prev === key ? null : key))
                      }
                      aria-pressed={isSelected}
                      aria-label={`${formatDate(key)} ${weekdayLabel(day)}${
                        dayMeta?.holiday_name ? `，${dayMeta.holiday_name}` : ""
                      }${dayMeta?.badge === "班" ? "调休上班" : dayMeta?.badge === "休" ? "放假" : ""}${
                        hasEvent ? "，有安排" : ""
                      }`}
                    >
                      {showCnCalendar && dayMeta?.badge && (
                        <span
                          className={`hero-day-badge ${
                            dayMeta.badge === "班" ? "is-work" : "is-rest"
                          }`}
                        >
                          {dayMeta.badge}
                        </span>
                      )}
                      <span className="hero-day-week">{weekdayLabel(day, locale)}</span>
                      <strong className="hero-day-num">{day.getDate()}</strong>
                      <i className="hero-day-dot" aria-hidden="true" />
                    </button>
                  );
                })}
              </div>
            </section>

            {/* 左下：纪念日与倒计时卡片 */}
            <section className="board-card countdowns-panel">
              <div className="card-heading">
                <h2>{tr("纪念日与倒计时", "Countdowns")}</h2>
                {board.countdowns.length > 0 && (
                  <button
                    type="button"
                    className="card-link-btn"
                    onClick={() => setCountdownOpen(true)}
                  >
                    {tr("查看全部", "View all")}
                    <ChevronRightIcon size={14} />
                  </button>
                )}
              </div>

              {board.countdowns.length === 0 ? (
                <a className="countdowns-empty" href={adminHref()}>
                  <SparkIcon size={20} />
                  <strong>{tr("暂无纪念日或倒计时", "No countdowns yet")}</strong>
                  <span>
                    {tr(
                      "对小爱说“看板记一下，农历八月十五爸爸生日”",
                      "Add birthdays or important milestones in Admin",
                    )}
                  </span>
                </a>
              ) : (
                <div className="countdowns-grid">
                  {countdownCards.map((item) => (
                    <CountdownTile
                      key={item.id}
                      item={item}
                      onClick={() => setCountdownOpen(true)}
                    />
                  ))}
                  {countdownCards.length === 1 && (
                    <a className="cd-tile cd-tile-add" href={adminHref()}>
                      <div className="cd-tile-head">
                        <span>{tr("添加更多", "Add more")}</span>
                        <ChevronRightIcon size={14} />
                      </div>
                      <div className="cd-add-copy">
                        {tr("生日、纪念日与重要倒计时", "Birthdays & key milestones")}
                      </div>
                    </a>
                  )}
                </div>
              )}
            </section>
          </div>

          {/* -------------------- 右栏 (7fr) -------------------- */}
          <div className="board-col board-col-right">
            {/* 右上：合并日程卡（今日安排 + 今日已完成留痕 + 即将到来） */}
            <section className="board-card schedule-panel">
              {/* 区块 1：今日安排 */}
              <div className="card-heading">
                <div className="card-heading-group">
                  <h2>{tr("今日安排", "Today")}</h2>
                  <button
                    type="button"
                    className={`board-plugin-chip ${quietFocus ? "is-focus-on" : ""}`}
                    onClick={() => setQuietFocus((v) => !v)}
                    title={tr(
                      "安静专注模式：收起超过 1 天的远期日程",
                      "Quiet focus: hide events more than 1 day away",
                    )}
                  >
                    {quietFocus
                      ? clock.getHours() < 12
                        ? tr("早间专注", "Morning focus")
                        : clock.getHours() < 18
                          ? tr("午后专注", "Afternoon focus")
                          : tr("晚间专注", "Evening focus")
                      : tr("专注视图", "Focus")}
                  </button>
                  {hasPlugin("meal-plan") && (
                    <button
                      type="button"
                      className="board-plugin-chip"
                      onClick={() => setMealOpen(true)}
                      title={tr("点击查看本周晚餐菜单", "View weekly meal plan")}
                    >
                      {todayMeal
                        ? tr(`晚餐：${todayMeal}`, `Dinner: ${todayMeal}`)
                        : tr("本周晚餐", "Meal plan")}
                    </button>
                  )}
                </div>
                <div className="card-heading-meta">
                  <span>
                    {todayEvents.length > 0
                      ? tr(`${todayEvents.length} 项待办`, `${todayEvents.length} pending`)
                      : completedToday.length > 0
                        ? tr("待办已清空", "All clear")
                        : tr("今日已全部完成", "All done")}
                  </span>
                  {completedToday.length > 0 && (
                    <button
                      type="button"
                      className="done-count-pill"
                      onClick={() => setLogsOpen(true)}
                      title={tr("查看今日全部已完成记录", "View all completed today")}
                    >
                      <CheckIcon size={11} strokeWidth={2.8} />
                      <span>
                        {tr(`${completedToday.length} 项已做`, `${completedToday.length} done`)}
                      </span>
                    </button>
                  )}
                </div>
              </div>

              <div className="today-list">
                {todayEvents.length === 0 && externalToday.length === 0 ? (
                  <div className="schedule-empty">
                    {tr("今天没有安排，享受空闲时光", "Nothing scheduled — enjoy your day")}
                  </div>
                ) : (
                  <>
                  {externalToday.map((ext) => (
                    <div className="today-row ext-event-row" key={ext.id}>
                      <div className="today-row-main">
                        <span
                          className="ext-color-dot"
                          style={{ background: ext.color }}
                          aria-hidden="true"
                        />
                        <span className="today-row-time">
                          {ext.all_day ? tr("全天", "All day") : formatTime(ext.due_at)}
                        </span>
                        <span className="today-row-title">{ext.title}</span>
                      </div>
                      <span
                        className="soft-tag ext-member-tag"
                        style={{ color: ext.color, borderColor: ext.color }}
                      >
                        {ext.member}
                      </span>
                    </div>
                  ))}
                  {todayEvents.map((item) => {
                    const lastAt = item.last_completed_at;
                    const careSub = item.keep_active_on_complete
                      ? lastAt
                        ? tr(
                            `上次 ${formatTime(lastAt)} · ${relativeAgoLabel(lastAt, clock, locale)}`,
                            `Last ${formatTime(lastAt)} · ${relativeAgoLabel(lastAt, clock, locale)}`,
                          )
                        : tr("多次计次 · 长按 0.5 秒记一次", "Multi-dose · hold 0.5s to log")
                      : null;
                    return (
                      <LongPressRow
                        key={item.id}
                        className={`today-row ${
                          selectedDay === todayKey ? "is-day-highlighted" : ""
                        }`}
                        label={
                          item.keep_active_on_complete
                            ? tr(`长按 0.5 秒记录一次：${item.title}`, `Hold 0.5s to log: ${item.title}`)
                            : tr(`长按 0.5 秒完成：${item.title}`, `Hold 0.5s to complete: ${item.title}`)
                        }
                        disabled={completingId === item.id}
                        onComplete={() => void handleComplete(item, "已完成")}
                      >
                        <div className="today-row-main">
                          <span className="today-row-time">
                            {formatTime(item.due_at) || tr("全天", "All day")}
                          </span>
                          <div className="today-row-copy">
                            <span className="today-row-title">{item.title}</span>
                            {careSub && (
                              <span className="today-row-care-sub">{careSub}</span>
                            )}
                          </div>
                        </div>
                        {item.keep_active_on_complete ? (
                          <span className="soft-tag sage">
                            {item.today_count > 0
                              ? tr(`今日 ${item.today_count} 次`, `${item.today_count}x today`)
                              : tr("计次", "Log")}
                          </span>
                        ) : (
                          item.is_recurring && (
                            <span className="soft-tag accent">
                              {recurrenceLabel(item, locale)}
                            </span>
                          )
                        )}
                      </LongPressRow>
                    );
                  })}
                  </>
                )}
              </div>

              {/* 区块 1.5：紧凑「今日已完成」留痕视图（避免漏喂 / 重复喂） */}
              {completedToday.length > 0 && (
                <div className="done-today-section">
                  <div className="done-today-head">
                    <span className="done-today-label">
                      {tr("今日已完成", "Completed today")}
                    </span>
                    <button
                      type="button"
                      className="done-today-more"
                      onClick={() => setLogsOpen(true)}
                    >
                      {tr(`查看全部 ${completedToday.length} 条`, `View all ${completedToday.length}`)}
                      <ChevronRightIcon size={13} />
                    </button>
                  </div>
                  <div className="done-today-list">
                    {donePreview.map((log) => (
                      <button
                        type="button"
                        key={log.id}
                        className="done-today-row"
                        onClick={() => setLogsOpen(true)}
                      >
                        <span className="done-today-check" aria-hidden="true">
                          <CheckIcon size={10} strokeWidth={3} />
                        </span>
                        <span className="done-today-title">{log.item_title}</span>
                        {log.note && (
                          <span className="done-today-note">{log.note}</span>
                        )}
                        <span className="done-today-source">
                          {sourceLabel(log.source, locale)}
                        </span>
                        <span className="done-today-time">
                          {formatTime(log.completed_at)}
                        </span>
                        <span className="done-today-ago">
                          {relativeAgoLabel(log.completed_at, clock, locale)}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* 柔和分割线 + 区块 2：即将到来 */}
              <div className="upcoming-section">
                <div className="upcoming-section-head">
                  <h3>{tr("即将到来", "Upcoming")}</h3>
                  {isSelectedUpcomingDay && (
                    <button
                      type="button"
                      className="filter-clear-btn"
                      onClick={() => setSelectedDay(null)}
                    >
                      {tr("取消日期筛选", "Clear filter")}
                    </button>
                  )}
                </div>

                {upcomingEvents.length === 0 && externalUpcoming.length === 0 ? (
                  <p className="upcoming-empty">
                    {tr("未来 7 天暂无其他安排", "Nothing else in the next 7 days")}
                  </p>
                ) : (
                  <div className="upcoming-list">
                    {!selectedDayHasUpcoming && externalUpcoming.length === 0 && (
                      <p className="upcoming-empty">
                        {tr("所选日期暂无安排", "No events on selected day")}
                      </p>
                    )}
                    {externalUpcoming.map((ext) => (
                      <div className="upcoming-row" key={ext.id}>
                        <div className="upcoming-row-main">
                          <span
                            className="ext-color-dot"
                            style={{ background: ext.color }}
                            aria-hidden="true"
                          />
                          <span className="upcoming-meta">
                            {shortWeekdayDate(ext.due_at, locale)}
                            {!ext.all_day && ext.due_at ? ` · ${formatTime(ext.due_at)}` : ""}
                          </span>
                          <span className="upcoming-title">{ext.title}</span>
                        </div>
                        <span
                          className="soft-tag ext-member-tag"
                          style={{ color: ext.color, borderColor: ext.color }}
                        >
                          {ext.member}
                        </span>
                      </div>
                    ))}
                    {upcomingEvents
                      .filter((item) => {
                        if (!quietFocus || isSelectedUpcomingDay) return true;
                        const dueKey = item.due_at ? item.due_at.slice(0, 10) : "";
                        if (!dueKey) return true;
                        const tomorrow = parseDateKey(todayKey);
                        tomorrow.setDate(tomorrow.getDate() + 1);
                        const tomorrowKey = dateKey(tomorrow);
                        return dueKey <= tomorrowKey;
                      })
                      .map((item) => {
                      const meta = eventMeta(item, todayKey, locale);
                      const isHighlighted =
                        isSelectedUpcomingDay && meta.dayKey === selectedDay;
                      const isDimmed =
                        isSelectedUpcomingDay &&
                        selectedDayHasUpcoming &&
                        meta.dayKey !== selectedDay;
                      return (
                        <div
                          className={`upcoming-row ${
                            isHighlighted ? "is-highlighted" : ""
                          } ${isDimmed ? "is-dimmed" : ""}`}
                          key={item.id}
                        >
                          <div className="upcoming-row-main">
                            <span
                              className={`upcoming-meta ${
                                meta.overdue ? "is-overdue" : ""
                              } ${isHighlighted ? "is-highlighted" : ""}`}
                              title={meta.label}
                            >
                              {meta.label}
                            </span>
                            <span className="upcoming-title">{item.title}</span>
                          </div>
                          {item.is_recurring && (
                            <span className="soft-tag muted">
                              {recurrenceLabel(item, locale)}
                            </span>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </section>

            {/* 右下：常驻清单 / 宽幅居家瞬间卡片 */}
            <section className="board-card moments-panel">
              <div className="card-heading">
                <div className="card-heading-group">
                  <h2>{showPhotoView ? tr("居家瞬间", "Moments") : tr("常驻清单", "Checklist")}</h2>
                  {!showPhotoView && (
                    <span className="card-count">
                      {tr(
                        `${board.lists.length} 项`,
                        `${board.lists.length} ${board.lists.length === 1 ? "item" : "items"}`,
                      )}
                    </span>
                  )}
                  {kidChores && (
                    <button
                      type="button"
                      className="board-plugin-chip"
                      onClick={() => setChoresOpen(true)}
                    >
                      ★ {kidChores.stars_total} · {tr("习惯打卡", "Chores")}
                    </button>
                  )}
                </div>

                {hasPlugin("home-moments") && !isChecklistEmpty && (
                  <button
                    type="button"
                    className="mode-pill-btn"
                    onClick={() => setForcePhotoMode((value) => !value)}
                  >
                    {showPhotoView ? (
                      <>
                        <ListTodoIcon size={14} />
                        {tr(`返回清单 (${board.lists.length})`, `List (${board.lists.length})`)}
                      </>
                    ) : (
                      <>
                        <ImageIcon size={14} />
                        {tr("居家瞬间", "Moments")}
                      </>
                    )}
                  </button>
                )}
              </div>

              {showPhotoView ? (
                <HomeMomentsGallery
                  theme={theme}
                  album={album ?? { interval_seconds: 10, photos: [] }}
                  isEmptyChecklist={isChecklistEmpty}
                  onAlbumChanged={loadAlbum}
                />
              ) : board.lists.length === 0 ? (
                <div className="schedule-empty">
                  {tr("常驻清单已清空", "Checklist is clear")}
                </div>
              ) : (
                <div className="checklist-grid">
                  {board.lists.map((item) => {
                    const metaText = item.keep_active_on_complete
                      ? item.last_completed_at
                        ? tr(
                            `上次 ${formatTime(item.last_completed_at)} · 今日 ${item.today_count} 次`,
                            `Last ${formatTime(item.last_completed_at)} · ${item.today_count}x today`,
                          )
                        : tr("多次计次", "Multi-dose")
                      : item.is_recurring
                        ? recurrenceLabel(item, locale)
                        : "";
                    return (
                      <LongPressRow
                        key={item.id}
                        className="checklist-tile"
                        label={
                          item.keep_active_on_complete
                            ? tr(`长按 0.5 秒记录一次：${item.title}`, `Hold 0.5s to log: ${item.title}`)
                            : tr(`长按 0.5 秒完成：${item.title}`, `Hold 0.5s to complete: ${item.title}`)
                        }
                        disabled={completingId === item.id}
                        onComplete={() => void handleComplete(item, "已划掉")}
                      >
                        <div className="checklist-copy">
                          <span className="checklist-title">{item.title}</span>
                          {metaText && (
                            <span className="checklist-meta">{metaText}</span>
                          )}
                        </div>
                      </LongPressRow>
                    );
                  })}
                </div>
              )}
            </section>
          </div>
        </main>
      </div>

      {/* 3. 浮层：5 秒撤销 Toast（带底部 #D96B43 倒计时进度条） */}
      {toast && (
        <div key={toast.token} className="undo-toast" role="status">
          <div className="undo-toast-body">
            <span>{toast.message}</span>
            <button type="button" onClick={() => void handleUndo()}>
              <RotateCcwIcon size={14} />
              {tr("撤销", "Undo")}
            </button>
          </div>
          <div className="undo-toast-track" aria-hidden="true">
            <div className="undo-toast-bar" />
          </div>
        </div>
      )}

      {/* 4. 弹窗：全部纪念日与倒计时 */}
      {countdownOpen && board.countdowns.length > 0 && (
        <div
          className="modal-backdrop"
          onClick={() => setCountdownOpen(false)}
          role="presentation"
        >
          <div
            className="countdown-modal"
            role="dialog"
            aria-modal="true"
            aria-label="纪念日与倒计时"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="countdown-modal-header">
              <h3>{tr("纪念日与倒计时", "Countdowns")}</h3>
              <button
                type="button"
                onClick={() => setCountdownOpen(false)}
                aria-label={tr("关闭", "Close")}
              >
                <XIcon size={20} />
              </button>
            </div>
            <div className="countdown-modal-grid">
              {board.countdowns.map((item) => {
                const { prefix, number, unit } = countdownParts(item, locale);
                const urgent = isCountdownUrgent(item);
                return (
                  <div
                    className={`countdown-modal-card ${urgent ? "is-urgent" : ""}`}
                    key={item.id}
                  >
                    <div className="countdown-modal-title">
                      <CountdownGlyph title={item.title} />
                      <span>{item.title}</span>
                    </div>
                    <div className="countdown-modal-value">
                      {prefix && <span>{prefix}</span>}
                      <strong>{number}</strong>
                      {unit && <span>{unit}</span>}
                    </div>
                    <div className="countdown-modal-sub">
                      {countdownSubLabel(item, locale)}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}
      {/* 5. 弹窗：今日全部已完成留痕 */}
      {logsOpen && (
        <div
          className="modal-backdrop"
          onClick={() => setLogsOpen(false)}
          role="presentation"
        >
          <div
            className="countdown-modal logs-modal"
            role="dialog"
            aria-modal="true"
            aria-label="今日已完成记录"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="countdown-modal-header">
              <div>
                <h3>{tr("今日已完成记录", "Completed today")}</h3>
                <p className="logs-modal-sub">
                  {formatDate(todayKey, false, locale)} ·{" "}
                  {tr(
                    `共 ${completedToday.length} 条记录（可在管理后台补录或修改时间）`,
                    `${completedToday.length} entries (edit or backfill in Admin)`,
                  )}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setLogsOpen(false)}
                aria-label={tr("关闭", "Close")}
              >
                <XIcon size={20} />
              </button>
            </div>
            {completedToday.length === 0 ? (
              <div className="logs-modal-empty">
                {tr("今天还没有已完成记录", "Nothing completed yet today")}
              </div>
            ) : (
              <div className="logs-modal-list">
                {completedToday.map((log) => (
                  <div className="logs-modal-row" key={log.id}>
                    <div className="logs-modal-time">
                      <strong>{formatTime(log.completed_at)}</strong>
                      <span>{relativeAgoLabel(log.completed_at, clock, locale)}</span>
                    </div>
                    <span className="logs-modal-dot" aria-hidden="true">
                      <CheckIcon size={12} strokeWidth={2.8} />
                    </span>
                    <div className="logs-modal-main">
                      <div className="logs-modal-title-line">
                        <strong>{log.item_title}</strong>
                        <span className="soft-tag muted">
                          {typeLabel(log.item_type, locale)}
                        </span>
                        <span className="soft-tag sage">
                          {sourceLabel(log.source, locale)}
                        </span>
                      </div>
                      {log.note && (
                        <span className="logs-modal-note">{log.note}</span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
      {/* 6. 弹窗：本周晚餐菜单（meal-plan 插件） */}
      {mealOpen && hasPlugin("meal-plan") && (
        <div
          className="modal-backdrop"
          onClick={() => setMealOpen(false)}
          role="presentation"
        >
          <div
            className="countdown-modal logs-modal"
            role="dialog"
            aria-modal="true"
            aria-label={tr("本周晚餐菜单", "Weekly meal plan")}
            onClick={(event) => event.stopPropagation()}
          >
            <div className="countdown-modal-header">
              <h3>{tr("本周晚餐菜单", "Weekly Meal Plan")}</h3>
              <button
                type="button"
                onClick={() => setMealOpen(false)}
                aria-label={tr("关闭", "Close")}
              >
                <XIcon size={20} />
              </button>
            </div>
            <div className="logs-modal-list">
              {mealPlanWeek.map((entry) => (
                <div className="logs-modal-row" key={entry.date}>
                  <div className="logs-modal-time">
                    <strong>{weekdayLabel(parseDateKey(entry.date), locale)}</strong>
                    <span>{formatDate(entry.date, false, locale)}</span>
                  </div>
                  <div className="logs-modal-main">
                    <strong className={entry.meal ? "" : "muted-text"}>
                      {entry.meal || tr("待定", "TBD")}
                    </strong>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* 7. 弹窗：儿童习惯与星星激励（kid-chores 插件） */}
      {choresOpen && kidChores && (
        <div
          className="modal-backdrop"
          onClick={() => setChoresOpen(false)}
          role="presentation"
        >
          <div
            className="countdown-modal logs-modal"
            role="dialog"
            aria-modal="true"
            aria-label={tr("习惯打卡", "Kid chores")}
            onClick={(event) => event.stopPropagation()}
          >
            <div className="countdown-modal-header">
              <div>
                <h3>{tr("习惯打卡", "Kid Chores")}</h3>
                <p className="logs-modal-sub">
                  {tr(
                    `累计星星：★ ${kidChores.stars_total}`,
                    `Total stars: ★ ${kidChores.stars_total}`,
                  )}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setChoresOpen(false)}
                aria-label={tr("关闭", "Close")}
              >
                <XIcon size={20} />
              </button>
            </div>
            {kidChores.chores.length === 0 ? (
              <div className="logs-modal-empty">
                {tr("可在管理后台 → 插件中心添加任务", "Add chores in Admin → Plugins")}
              </div>
            ) : (
              <div className="logs-modal-list">
                {kidChores.chores.map((chore) => (
                  <button
                    type="button"
                    key={chore.id}
                    className={`chore-modal-row ${chore.done_today ? "is-done" : ""}`}
                    onClick={() => {
                      void api.toggleKidChore(chore.id).then(() => loadBoard());
                    }}
                  >
                    <span className="done-today-check" aria-hidden="true">
                      {chore.done_today && <CheckIcon size={11} strokeWidth={3} />}
                    </span>
                    <span className="chore-modal-title">
                      <strong>{chore.title}</strong>
                      {chore.assignee && <small>{chore.assignee}</small>}
                    </span>
                    <span className="soft-tag accent">+{chore.stars} ★</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
