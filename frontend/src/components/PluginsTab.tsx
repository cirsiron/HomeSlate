import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api } from "../api";
import { useLocale } from "../i18n";
import type {
  EmailIntakeConfig,
  IcsFeed,
  KidChoresState,
  MealDayEntry,
  PluginManifest,
  PluginsState,
} from "../types";
import { formatDate, parseDateKey, weekdayLabel } from "../utils";
import { CheckIcon, PlusIcon, RefreshIcon, TrashIcon } from "./Icons";

const FEED_COLORS = ["#3b82f6", "#d96b43", "#3d8b6e", "#8b5cf6", "#eab308"];

export function PluginsTab({
  state,
  onChanged,
  notify,
}: {
  state: PluginsState | null;
  onChanged: () => Promise<void>;
  notify: (msg: string, sub?: string) => void;
}) {
  const { locale, isEn, tr } = useLocale();
  const [busyId, setBusyId] = useState<string | null>(null);
  const [openConfig, setOpenConfig] = useState<string | null>(null);

  // meal-plan config state
  const [meals, setMeals] = useState<MealDayEntry[]>([]);
  const [mealBusy, setMealBusy] = useState(false);

  // kid-chores config state
  const [chores, setChores] = useState<KidChoresState | null>(null);
  const [choreTitle, setChoreTitle] = useState("");
  const [choreAssignee, setChoreAssignee] = useState("");
  const [choreStars, setChoreStars] = useState(1);

  // ics-import config state
  const [feeds, setFeeds] = useState<IcsFeed[]>([]);
  const [feedName, setFeedName] = useState("");
  const [feedUrl, setFeedUrl] = useState("");
  const [feedColor, setFeedColor] = useState(FEED_COLORS[0]);
  const [icsBusy, setIcsBusy] = useState(false);

  // email-intake config state
  const [emailCfg, setEmailCfg] = useState<EmailIntakeConfig | null>(null);
  const [emailPass, setEmailPass] = useState("");
  const [emailBusy, setEmailBusy] = useState(false);

  const loadConfigData = useCallback(async (pluginId: string) => {
    try {
      if (pluginId === "meal-plan") {
        const res = await api.getMealPlan();
        setMeals(res.week);
      } else if (pluginId === "kid-chores") {
        setChores(await api.getKidChores());
      } else if (pluginId === "ics-import") {
        const res = await api.getIcsImport();
        setFeeds(res.feeds);
      } else if (pluginId === "email-intake") {
        setEmailCfg(await api.getEmailIntake());
        setEmailPass("");
      }
    } catch {
      notify(tr("读取插件配置失败", "Failed to load plugin config"));
    }
  }, [notify, tr]);

  useEffect(() => {
    if (openConfig) void loadConfigData(openConfig);
  }, [openConfig, loadConfigData]);

  const handleToggle = async (plugin: PluginManifest) => {
    setBusyId(plugin.id);
    try {
      await api.togglePlugin(plugin.id, !plugin.enabled);
      await onChanged();
      notify(
        !plugin.enabled
          ? tr(`已启用「${plugin.name_zh}」`, `Enabled ${plugin.name_en}`)
          : tr(`已关闭「${plugin.name_zh}」`, `Disabled ${plugin.name_en}`),
      );
      if (!plugin.enabled && plugin.configurable) {
        setOpenConfig(plugin.id);
      } else if (plugin.enabled && openConfig === plugin.id) {
        setOpenConfig(null);
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : tr("操作失败", "Failed"));
    } finally {
      setBusyId(null);
    }
  };

  const handlePreset = async (presetId: string, label: string) => {
    setBusyId(`preset:${presetId}`);
    try {
      await api.applyPluginPreset(presetId);
      await onChanged();
      notify(tr(`已切换预设：${label}`, `Applied preset: ${label}`));
    } catch (err) {
      notify(err instanceof Error ? err.message : tr("切换失败", "Failed"));
    } finally {
      setBusyId(null);
    }
  };

  const handleSaveMeals = async (event: FormEvent) => {
    event.preventDefault();
    setMealBusy(true);
    try {
      const res = await api.updateMealPlan(meals);
      setMeals(res.week);
      await onChanged();
      notify(tr("已保存本周晚餐菜单", "Weekly meal plan saved"));
    } finally {
      setMealBusy(false);
    }
  };

  const handleAddChore = async (event: FormEvent) => {
    event.preventDefault();
    if (!choreTitle.trim()) return;
    try {
      setChores(
        await api.addKidChore({
          title: choreTitle.trim(),
          assignee: choreAssignee.trim(),
          stars: choreStars,
        }),
      );
      setChoreTitle("");
      setChoreAssignee("");
      setChoreStars(1);
      await onChanged();
    } catch (err) {
      notify(err instanceof Error ? err.message : tr("添加失败", "Failed"));
    }
  };

  const handleAddFeed = async (event: FormEvent) => {
    event.preventDefault();
    if (!feedUrl.trim()) return;
    setIcsBusy(true);
    try {
      const next = [
        ...feeds,
        {
          id: `f-${Date.now().toString(36)}`,
          name: feedName.trim() || "Calendar",
          color: feedColor,
          url: feedUrl.trim(),
        },
      ];
      const saved = await api.saveIcsFeeds(next);
      setFeeds(saved.feeds);
      setFeedName("");
      setFeedUrl("");
      const syncRes = await api.syncIcsFeeds();
      await onChanged();
      notify(
        tr(`已添加并同步 ${syncRes.count} 条外部日程`, `Synced ${syncRes.count} external events`),
        syncRes.errors.length ? syncRes.errors[0] : undefined,
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : tr("保存失败", "Failed"));
    } finally {
      setIcsBusy(false);
    }
  };

  const handleDeleteFeed = async (id: string) => {
    setIcsBusy(true);
    try {
      const saved = await api.saveIcsFeeds(feeds.filter((f) => f.id !== id));
      setFeeds(saved.feeds);
      await api.syncIcsFeeds();
      await onChanged();
    } finally {
      setIcsBusy(false);
    }
  };

  const handleSyncFeeds = async () => {
    setIcsBusy(true);
    try {
      const res = await api.syncIcsFeeds();
      await onChanged();
      notify(
        tr(`同步完成：${res.count} 条日程`, `Synced ${res.count} events`),
        res.errors.length ? res.errors[0] : undefined,
      );
    } finally {
      setIcsBusy(false);
    }
  };

  if (!state) {
    return (
      <section className="adm-card">
        <div className="adm-empty-box">{tr("正在读取插件中心…", "Loading plugins…")}</div>
      </section>
    );
  }

  return (
    <div className="adm-plugins-tab">
      {/* 一键家庭场景预设 */}
      <section className="adm-card">
        <div className="adm-card-head">
          <div className="adm-card-title">
            <h2>{tr("家庭场景预设", "Household Presets")}</h2>
          </div>
          <span className="adm-card-sub">
            {tr("按家庭习惯一键组合插件，随时可微调", "Switch plugin bundles in one click")}
          </span>
        </div>

        <div className="adm-preset-grid">
          {state.presets.map((preset) => {
            const label = isEn ? preset.name_en : preset.name_zh;
            const desc = isEn ? preset.desc_en : preset.desc_zh;
            const isExact =
              preset.enabled_ids.length === state.enabled_plugins.length &&
              preset.enabled_ids.every((id) => state.enabled_plugins.includes(id));
            return (
              <button
                key={preset.id}
                type="button"
                className={`adm-preset-card ${isExact ? "is-active" : ""}`}
                disabled={busyId === `preset:${preset.id}`}
                onClick={() => void handlePreset(preset.id, label)}
              >
                <div className="adm-preset-head">
                  <strong>{label}</strong>
                  {isExact && (
                    <span className="adm-mini-badge is-sage">
                      <CheckIcon size={11} strokeWidth={2.8} />
                      {tr("当前", "Active")}
                    </span>
                  )}
                </div>
                <p>{desc}</p>
              </button>
            );
          })}
        </div>
      </section>

      {/* 插件开关与内联配置 */}
      <div className="adm-plugins-grid">
        {state.plugins.map((plugin) => {
          const name = isEn ? plugin.name_en : plugin.name_zh;
          const desc = isEn ? plugin.desc_en : plugin.desc_zh;
          const regionLabel = plugin.regions.includes("*")
            ? tr("通用", "All")
            : plugin.regions.includes("zh-CN")
              ? "zh-CN"
              : "Global";
          const isOpen = openConfig === plugin.id;

          return (
            <section
              key={plugin.id}
              className={`adm-card adm-plugin-card ${plugin.enabled ? "is-enabled" : ""}`}
            >
              <div className="adm-plugin-top">
                <div className="adm-plugin-meta">
                  <div className="adm-plugin-title-row">
                    <h3>{name}</h3>
                    <span className="adm-mini-badge">{regionLabel}</span>
                  </div>
                  <p>{desc}</p>
                </div>

                <div className="adm-plugin-actions">
                  {plugin.configurable && plugin.enabled && (
                    <button
                      type="button"
                      className="adm-tpl-toggle is-subtle"
                      onClick={() => setOpenConfig(isOpen ? null : plugin.id)}
                    >
                      {isOpen ? tr("收起", "Close") : tr("配置", "Configure")}
                    </button>
                  )}
                  <button
                    type="button"
                    role="switch"
                    aria-checked={plugin.enabled}
                    aria-label={name}
                    className={`adm-switch ${plugin.enabled ? "is-on" : ""}`}
                    disabled={busyId === plugin.id}
                    onClick={() => void handleToggle(plugin)}
                  >
                    <span />
                  </button>
                </div>
              </div>

              {/* 内联配置：本周晚餐菜单 */}
              {isOpen && plugin.id === "meal-plan" && (
                <form className="adm-plugin-config" onSubmit={(e) => void handleSaveMeals(e)}>
                  <div className="adm-meal-grid">
                    {meals.map((entry, idx) => (
                      <label className="adm-meal-row" key={entry.date}>
                        <span>
                          {weekdayLabel(parseDateKey(entry.date), locale)}{" "}
                          {formatDate(entry.date, false, locale)}
                        </span>
                        <input
                          type="text"
                          className="adm-input adm-input-sm"
                          value={entry.meal}
                          onChange={(e) =>
                            setMeals((prev) =>
                              prev.map((row, i) =>
                                i === idx ? { ...row, meal: e.target.value } : row,
                              ),
                            )
                          }
                          placeholder={tr("例如：红烧排骨 + 炒青菜", "e.g. Tacos / Pasta")}
                        />
                      </label>
                    ))}
                  </div>
                  <div className="adm-plugin-config-foot">
                    <button type="submit" className="adm-btn-sage adm-btn-sm" disabled={mealBusy}>
                      {tr("保存菜单", "Save meals")}
                    </button>
                  </div>
                </form>
              )}

              {/* 内联配置：儿童习惯与星星激励 */}
              {isOpen && plugin.id === "kid-chores" && chores && (
                <div className="adm-plugin-config">
                  <div className="adm-chore-stars-bar">
                    <strong>
                      {tr(`累计星星：${chores.stars_total}`, `Total stars: ${chores.stars_total}`)}
                    </strong>
                    <button
                      type="button"
                      className="adm-tpl-toggle is-subtle"
                      onClick={() =>
                        void api.resetKidStars().then((next) => {
                          setChores(next);
                          void onChanged();
                        })
                      }
                    >
                      {tr("清零重计", "Reset stars")}
                    </button>
                  </div>

                  <form className="adm-chore-add" onSubmit={(e) => void handleAddChore(e)}>
                    <input
                      type="text"
                      className="adm-input adm-input-sm"
                      value={choreTitle}
                      onChange={(e) => setChoreTitle(e.target.value)}
                      placeholder={tr("例如：刷牙、收拾玩具", "e.g. Brush teeth, tidy room")}
                    />
                    <input
                      type="text"
                      className="adm-input adm-input-sm"
                      value={choreAssignee}
                      onChange={(e) => setChoreAssignee(e.target.value)}
                      placeholder={tr("成员（可选）", "Kid name")}
                    />
                    <input
                      type="number"
                      min={1}
                      max={10}
                      className="adm-input adm-input-sm adm-tabular"
                      value={choreStars}
                      onChange={(e) => setChoreStars(Number(e.target.value) || 1)}
                    />
                    <button type="submit" className="adm-btn-sage adm-btn-sm">
                      <PlusIcon size={13} />
                      {tr("添加", "Add")}
                    </button>
                  </form>

                  <div className="adm-chore-list">
                    {chores.chores.length === 0 ? (
                      <span className="adm-tpl-count">
                        {tr("暂无习惯任务，在上方添加", "No chores yet — add one above")}
                      </span>
                    ) : (
                      chores.chores.map((chore) => (
                        <div className="adm-chore-row" key={chore.id}>
                          <span>
                            <strong>{chore.title}</strong>
                            {chore.assignee ? ` · ${chore.assignee}` : ""} · +{chore.stars} ★
                          </span>
                          <button
                            type="button"
                            className="adm-modal-close"
                            onClick={() =>
                              void api.deleteKidChore(chore.id).then((next) => {
                                setChores(next);
                                void onChanged();
                              })
                            }
                            aria-label={tr("删除任务", "Delete chore")}
                          >
                            <TrashIcon size={14} />
                          </button>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}

              {/* 内联配置：外部 .ics 分色日历导入 */}
              {isOpen && plugin.id === "ics-import" && (
                <div className="adm-plugin-config">
                  <form className="adm-ics-add-form" onSubmit={(e) => void handleAddFeed(e)}>
                    <input
                      type="text"
                      className="adm-input adm-input-sm"
                      value={feedName}
                      onChange={(e) => setFeedName(e.target.value)}
                      placeholder={tr("成员/日历名，如 Alice", "Label, e.g. Alice")}
                    />
                    <input
                      type="url"
                      className="adm-input adm-input-sm"
                      value={feedUrl}
                      onChange={(e) => setFeedUrl(e.target.value)}
                      placeholder="https://calendar.google.com/.../basic.ics"
                      required
                    />
                    <div className="adm-color-dots">
                      {FEED_COLORS.map((c) => (
                        <button
                          key={c}
                          type="button"
                          className={`adm-color-dot ${feedColor === c ? "is-selected" : ""}`}
                          style={{ background: c }}
                          onClick={() => setFeedColor(c)}
                          aria-label={c}
                        />
                      ))}
                    </div>
                    <button type="submit" className="adm-btn-sage adm-btn-sm" disabled={icsBusy}>
                      {tr("添加并同步", "Add & sync")}
                    </button>
                  </form>

                  <div className="adm-chore-list">
                    {feeds.map((feed) => (
                      <div className="adm-chore-row" key={feed.id}>
                        <span className="adm-feed-label">
                          <i style={{ background: feed.color }} />
                          <strong>{feed.name}</strong>
                          <code>{feed.url}</code>
                        </span>
                        <button
                          type="button"
                          className="adm-modal-close"
                          onClick={() => void handleDeleteFeed(feed.id)}
                          disabled={icsBusy}
                          aria-label={tr("移除订阅", "Remove feed")}
                        >
                          <TrashIcon size={14} />
                        </button>
                      </div>
                    ))}
                  </div>

                  {feeds.length > 0 && (
                    <div className="adm-plugin-config-foot">
                      <button
                        type="button"
                        className="adm-btn-soft adm-btn-sm"
                        disabled={icsBusy}
                        onClick={() => void handleSyncFeeds()}
                      >
                        <RefreshIcon size={13} className={icsBusy ? "adm-spin" : ""} />
                        {tr("立即同步全部", "Sync all now")}
                      </button>
                    </div>
                  )}
                </div>
              )}

              {openConfig === "email-intake" && plugin.id === "email-intake" && emailCfg && (
                <form
                  className="adm-plugin-config"
                  onSubmit={async (e) => {
                    e.preventDefault();
                    setEmailBusy(true);
                    try {
                      const saved = await api.saveEmailIntake({
                        imap_host: emailCfg.imap_host,
                        imap_port: emailCfg.imap_port,
                        username: emailCfg.username,
                        password: emailPass || undefined,
                        folder: emailCfg.folder,
                        sender_filter: emailCfg.sender_filter,
                      });
                      setEmailCfg(saved);
                      setEmailPass("");
                      notify(tr("已保存只读邮箱配置", "Saved read-only IMAP settings"));
                    } catch (err) {
                      notify(err instanceof Error ? err.message : tr("保存失败", "Failed"));
                    } finally {
                      setEmailBusy(false);
                    }
                  }}
                >
                  <p className="adm-plugin-note">
                    {tr(
                      "严格只读（IMAP readonly=True）：不会修改已读状态、不会发信，解析结果一律先入「待确认」收件箱。",
                      "Strictly read-only (IMAP readonly=True): never sends mail or alters flags; extracts route to Review Inbox.",
                    )}
                  </p>
                  <div className="adm-email-grid">
                    <input
                      className="adm-input adm-input-sm"
                      placeholder="imap.example.com"
                      value={emailCfg.imap_host}
                      onChange={(e) => setEmailCfg({ ...emailCfg, imap_host: e.target.value })}
                    />
                    <input
                      type="number"
                      className="adm-input adm-input-sm adm-tabular"
                      placeholder="993"
                      value={emailCfg.imap_port}
                      onChange={(e) =>
                        setEmailCfg({ ...emailCfg, imap_port: Number(e.target.value) || 993 })
                      }
                    />
                    <input
                      className="adm-input adm-input-sm"
                      placeholder={tr("邮箱账号", "Username")}
                      value={emailCfg.username}
                      onChange={(e) => setEmailCfg({ ...emailCfg, username: e.target.value })}
                    />
                    <input
                      type="password"
                      className="adm-input adm-input-sm"
                      placeholder={
                        emailCfg.has_password
                          ? tr("已保存授权码（留空不改）", "Saved (leave blank to keep)")
                          : tr("授权码 / App Password", "App Password")
                      }
                      value={emailPass}
                      onChange={(e) => setEmailPass(e.target.value)}
                    />
                    <input
                      className="adm-input adm-input-sm"
                      placeholder={tr("文件夹（默认 INBOX）", "Folder (INBOX)")}
                      value={emailCfg.folder}
                      onChange={(e) => setEmailCfg({ ...emailCfg, folder: e.target.value })}
                    />
                    <input
                      className="adm-input adm-input-sm"
                      placeholder={tr("发件人过滤（如 school.edu）", "Sender filter (optional)")}
                      value={emailCfg.sender_filter}
                      onChange={(e) => setEmailCfg({ ...emailCfg, sender_filter: e.target.value })}
                    />
                  </div>
                  <div className="adm-plugin-config-foot">
                    <button
                      type="button"
                      className="adm-btn-soft adm-btn-sm"
                      disabled={emailBusy}
                      onClick={async () => {
                        setEmailBusy(true);
                        try {
                          const res = await api.syncEmailIntake();
                          setEmailCfg(res);
                          await onChanged();
                          notify(
                            tr(
                              `已拉取 ${res.fetched} 封，送审 ${res.queued} 条`,
                              `Fetched ${res.fetched}, queued ${res.queued} for review`,
                            ),
                          );
                        } catch (err) {
                          notify(err instanceof Error ? err.message : tr("同步失败", "Sync failed"));
                        } finally {
                          setEmailBusy(false);
                        }
                      }}
                    >
                      <RefreshIcon size={13} className={emailBusy ? "adm-spin" : ""} />
                      {tr("立即拉取未读", "Sync unseen")}
                    </button>
                    <button type="submit" className="adm-btn-sage adm-btn-sm" disabled={emailBusy}>
                      {tr("保存邮箱配置", "Save IMAP")}
                    </button>
                  </div>
                </form>
              )}
            </section>
          );
        })}
      </div>
    </div>
  );
}
