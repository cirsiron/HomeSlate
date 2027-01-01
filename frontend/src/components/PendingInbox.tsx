import { useState } from "react";
import { api } from "../api";
import { useLocale } from "../i18n";
import type { PendingAction } from "../types";
import { CheckIcon, EditIcon, XIcon } from "./Icons";

interface PendingInboxProps {
  pending: PendingAction[];
  busyId: string | null;
  onApprove: (
    id: string,
    mode: "apply" | "keep_both",
    override?: Record<string, unknown>,
  ) => Promise<void>;
  onDismiss: (id: string) => Promise<void>;
  onOpenImage: (url: string, label: string) => void;
}

function isoToInput(value: unknown): string {
  if (!value || typeof value !== "string") return "";
  return value.length >= 16 ? value.slice(0, 16) : value;
}

function fmtValue(field: string, value: unknown, tr: (z: string, e: string) => string): string {
  if (value === null || value === undefined || value === "") {
    return tr("空", "None");
  }
  if (field === "due_at" || field === "remind_at") {
    const s = String(value);
    return s.length >= 16 ? `${s.slice(5, 10)} ${s.slice(11, 16)}` : s;
  }
  if (field === "keep_active_on_complete" || field === "is_lunar") {
    return value ? tr("开启", "On") : tr("关闭", "Off");
  }
  return String(value);
}

export function PendingInbox({
  pending,
  busyId,
  onApprove,
  onDismiss,
  onOpenImage,
}: PendingInboxProps) {
  const { tr } = useLocale();
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftTitle, setDraftTitle] = useState("");
  const [draftDue, setDraftDue] = useState("");
  const [draftMulti, setDraftMulti] = useState(false);

  const reasonLabel = (code: string) => {
    switch (code) {
      case "image_extract":
        return tr("图片/药盒识别", "Image / pill-box OCR");
      case "medical_dosage":
        return tr("涉及用药剂量", "Medication dosage");
      case "reschedule_detected":
        return tr("检测到改期", "Reschedule detected");
      case "duplicate_match":
        return tr("疑似重复事项", "Possible duplicate");
      case "manual_review":
        return tr("人工送审", "Manual review");
      default:
        return code;
    }
  };

  const fieldLabel = (field: string) => {
    switch (field) {
      case "title":
        return tr("标题", "Title");
      case "due_at":
        return tr("日期时间", "When");
      case "remind_at":
        return tr("播报时间", "Reminder");
      case "recurrence_type":
        return tr("重复类型", "Recurrence");
      case "recurrence_val":
        return tr("重复规则", "Rule");
      case "keep_active_on_complete":
        return tr("多次计次", "Multi-dose");
      case "remind_before_days":
        return tr("提前天数", "Lead days");
      case "is_lunar":
        return tr("农历", "Lunar");
      case "type":
        return tr("类型", "Type");
      default:
        return field;
    }
  };

  const channelLabel = (ch: string) => {
    switch (ch) {
      case "voice":
        return tr("小爱语音", "Xiaoai");
      case "feishu":
        return tr("飞书", "Feishu");
      default:
        return tr("控制台", "Admin");
    }
  };

  const startEdit = (item: PendingAction) => {
    setEditingId(item.id);
    setDraftTitle(String(item.payload.title || ""));
    setDraftDue(isoToInput(item.payload.due_at));
    setDraftMulti(Boolean(item.payload.keep_active_on_complete));
  };

  if (pending.length === 0) {
    return (
      <div className="adm-empty-box">
        <strong>{tr("待确认收件箱已清空", "Review inbox is clear")}</strong>
        <p>
          {tr(
            "低风险清单会直接上屏；涉及图片/药盒识别、用药剂量、疑似重复或改期的内容会先停在这里等你一键核对。",
            "Low-risk lists go straight to the board; image extracts, medication dosages, duplicates, and reschedules wait here for quick verification.",
          )}
        </p>
      </div>
    );
  }

  return (
    <div className="adm-pending-list">
      {pending.map((entry) => {
        const isUpdate = entry.action_kind === "update" && Boolean(entry.target_item);
        const isEditing = editingId === entry.id;
        const isBusy = busyId === entry.id;
        const title = String(entry.payload.title || "");
        const dueText = entry.payload.due_at ? fmtValue("due_at", entry.payload.due_at, tr) : null;
        const imgUrl = entry.source_image ? api.uploadImageUrl(entry.source_image) : null;

        return (
          <div
            key={entry.id}
            className={`adm-pending-card is-risk-${entry.risk_level}`}
          >
            <div className="adm-pending-head">
              <div className="adm-pending-badges">
                <span className={`adm-risk-pill is-${entry.risk_level}`}>
                  {entry.risk_level === "high"
                    ? tr("高风险核对", "High risk")
                    : tr("需核对", "Needs review")}
                </span>
                <span className="adm-pending-kind">
                  {isUpdate
                    ? tr("改期 / 合并更新", "Merge update")
                    : tr("新建待上屏", "New draft")}
                </span>
                <span className="adm-pending-channel">{channelLabel(entry.source_channel)}</span>
              </div>
              <time className="adm-pending-time adm-tabular">
                {entry.created_at.length >= 16 ? entry.created_at.slice(11, 16) : ""}
              </time>
            </div>

            <div className="adm-pending-reasons">
              {entry.reasons.map((code) => (
                <span key={code} className="adm-reason-chip">
                  {reasonLabel(code)}
                </span>
              ))}
            </div>

            {isEditing ? (
              <div className="adm-pending-edit">
                <input
                  type="text"
                  className="adm-input adm-input-sm"
                  value={draftTitle}
                  onChange={(e) => setDraftTitle(e.target.value)}
                  placeholder={tr("事项标题", "Title")}
                />
                <input
                  type="datetime-local"
                  className="adm-input adm-input-sm adm-tabular"
                  value={draftDue}
                  onChange={(e) => setDraftDue(e.target.value)}
                />
                <label className="adm-check-inline">
                  <input
                    type="checkbox"
                    checked={draftMulti}
                    onChange={(e) => setDraftMulti(e.target.checked)}
                  />
                  <span>{tr("一天多次计次（喂奶 / 用药）", "Multi-dose (keep on board)")}</span>
                </label>
              </div>
            ) : (
              <div className="adm-pending-summary">
                <strong>{title}</strong>
                {dueText && <span className="adm-tabular">{dueText}</span>}
                {Boolean(entry.payload.keep_active_on_complete) && (
                  <span className="adm-badge-multi">{tr("多次计次", "Multi-dose")}</span>
                )}
              </div>
            )}

            {isUpdate && entry.target_item && entry.diff.length > 0 && (
              <div className="adm-diff-box">
                <div className="adm-diff-head">
                  {tr("匹配已有事项：", "Matches existing item: ")}
                  <strong>{entry.target_item.title}</strong>
                </div>
                {entry.diff.map((d) => (
                  <div key={d.field} className="adm-diff-row">
                    <span className="adm-diff-field">{fieldLabel(d.field)}</span>
                    <span className="adm-diff-before adm-tabular">
                      {fmtValue(d.field, d.before, tr)}
                    </span>
                    <span className="adm-diff-arrow">→</span>
                    <span className="adm-diff-after adm-tabular">
                      {fmtValue(d.field, d.after, tr)}
                    </span>
                  </div>
                ))}
              </div>
            )}

            {(entry.source_raw || imgUrl) && (
              <div className="adm-pending-source">
                <span className="adm-source-label">{tr("原始依据：", "Source: ")}</span>
                {entry.source_raw && <span className="adm-source-raw">{entry.source_raw}</span>}
                {imgUrl && (
                  <button
                    type="button"
                    className="adm-source-img-btn"
                    onClick={() => onOpenImage(imgUrl, title)}
                  >
                    {tr("查看原图", "View image")}
                  </button>
                )}
              </div>
            )}

            <div className="adm-pending-actions">
              <button
                type="button"
                className="adm-btn-sage adm-btn-sm"
                disabled={isBusy}
                onClick={async () => {
                  const override = isEditing
                    ? {
                        title: draftTitle.trim() || title,
                        due_at: draftDue || null,
                        keep_active_on_complete: draftMulti,
                      }
                    : undefined;
                  await onApprove(entry.id, "apply", override);
                  if (isEditing) setEditingId(null);
                }}
              >
                <CheckIcon size={14} />
                <span>
                  {isUpdate
                    ? tr("合并更新", "Merge update")
                    : tr("确认上屏", "Approve")}
                </span>
              </button>

              {entry.target_item && (
                <button
                  type="button"
                  className="adm-btn-soft adm-btn-sm"
                  disabled={isBusy}
                  onClick={async () => {
                    const override = isEditing
                      ? {
                          title: draftTitle.trim() || title,
                          due_at: draftDue || null,
                          keep_active_on_complete: draftMulti,
                        }
                      : undefined;
                    await onApprove(entry.id, "keep_both", override);
                    if (isEditing) setEditingId(null);
                  }}
                >
                  {tr("保留两条", "Keep both")}
                </button>
              )}

              {!isEditing ? (
                <button
                  type="button"
                  className="adm-btn-soft adm-btn-sm"
                  disabled={isBusy}
                  onClick={() => startEdit(entry)}
                >
                  <EditIcon size={13} />
                  <span>{tr("核对修改", "Edit")}</span>
                </button>
              ) : (
                <button
                  type="button"
                  className="adm-btn-soft adm-btn-sm"
                  onClick={() => setEditingId(null)}
                >
                  {tr("取消编辑", "Cancel")}
                </button>
              )}

              <button
                type="button"
                className="adm-btn-ghost-danger adm-btn-sm"
                disabled={isBusy}
                onClick={() => void onDismiss(entry.id)}
              >
                <XIcon size={13} />
                <span>{tr("忽略", "Dismiss")}</span>
              </button>
            </div>
          </div>
        );
      })}
    </div>
  );
}
