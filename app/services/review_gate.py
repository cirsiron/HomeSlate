from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Literal

RiskLevel = Literal["low", "medium", "high"]
ActionKind = Literal["create", "update", "delete_rule"]

_RESCHEDULE_CUES = (
    "改到",
    "改为",
    "改成",
    "改期",
    "推迟",
    "延期",
    "提前到",
    "提前至",
    "调整到",
    "调整至",
    "换到",
    "换成",
    "reschedule",
    "move to",
    "postpone",
)

_MEDICAL_DOSAGE_RE = re.compile(
    r"(药|退烧|布洛芬|美林|泰诺|对乙酰氨基酚|抗生素|头孢|阿莫西林|降压|胰岛素|滴剂|混悬液|口服液|"
    r"疫苗|剂量|每次\s*\d|一日\s*\d|每天\s*\d\s*次|\d+\s*(?:ml|毫升|mg|毫克|片|粒|袋|滴)|"
    r"\b(?:medicine|medication|ibuprofen|tylenol|dosage|dose|pill|tablet|antibiotic|mg|ml)\b)",
    re.IGNORECASE,
)

_NOISE_PREFIX_RE = re.compile(
    r"^(?:请|帮我|麻烦|记得|提醒|看板|小黑板|家里)?(?:记一下|记下|添加|新增|安排|备忘|记录)?"
)
_NOISE_WORDS_RE = re.compile(
    r"(?:改到|改为|改成|改期|推迟到?|延期到?|提前到?|调整到?|明天|后天|大后天|今天|下周[一二三四五六日天]?|"
    r"这周[一二三四五六日天]?|本周[一二三四五六日天]?|周[一二三四五六日天]|星期[一二三四五六日天]|"
    r"上午|下午|晚上|早上|中午|凌晨|点半|\d{1,2}[点:：]\d{0,2}|号|日|月|的|一下|吧|啊|呀|了|把|将|重新)"
)
_PUNCT_RE = re.compile(r"[\s，。！？、；：（）()\[\]【】,.!?;:\"'`~\-_/+]+")

_DOMAIN_KEYWORDS = (
    "体检",
    "儿保",
    "疫苗",
    "滤芯",
    "空调",
    "车险",
    "年检",
    "驱虫",
    "喂奶",
    "降压药",
    "维生素",
    "退烧药",
    "家长会",
    "生日",
    "纪念日",
    "聚餐",
    "浇水",
    "快递",
    "停水",
    "停电",
    "复查",
    "牙科",
    "dentist",
    "checkup",
    "vaccine",
    "birthday",
    "filter",
    "soccer",
    "piano",
)


def normalize_title(text: str) -> str:
    cleaned = text.strip().lower()
    cleaned = _NOISE_PREFIX_RE.sub("", cleaned)
    cleaned = _NOISE_WORDS_RE.sub("", cleaned)
    cleaned = _PUNCT_RE.sub("", cleaned)
    return cleaned


def has_reschedule_cue(text: str) -> bool:
    lowered = text.lower()
    return any(cue in lowered for cue in _RESCHEDULE_CUES)


def has_medical_dosage(text: str) -> bool:
    return bool(_MEDICAL_DOSAGE_RE.search(text))


def _bigrams(s: str) -> set[str]:
    if len(s) < 2:
        return {s} if s else set()
    return {s[i : i + 2] for i in range(len(s) - 1)}


def title_similarity(a: str, b: str) -> float:
    na = normalize_title(a)
    nb = normalize_title(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    # Shared strong domain keyword boosts recall for phrases like "周三的体检改到周五" vs "社区儿保体检"
    kw_bonus = 0.0
    for kw in _DOMAIN_KEYWORDS:
        if kw in na and kw in nb:
            kw_bonus = max(kw_bonus, 0.35)
    if na in nb or nb in na:
        shorter = min(len(na), len(nb))
        longer = max(len(na), len(nb))
        return min(1.0, 0.72 + 0.25 * (shorter / longer))
    seq = SequenceMatcher(None, na, nb).ratio()
    ba, bb = _bigrams(na), _bigrams(nb)
    jacc = len(ba & bb) / max(1, len(ba | bb))
    return min(1.0, max(seq, jacc) + kw_bonus)


@dataclass
class DiffField:
    field: str
    before: Any
    after: Any


@dataclass
class DuplicateMatch:
    item: dict[str, Any]
    score: float
    is_reschedule: bool
    diff: list[DiffField] = field(default_factory=list)


@dataclass
class GateDecision:
    needs_review: bool
    action_kind: ActionKind
    risk_level: RiskLevel
    reasons: list[str]
    duplicate: DuplicateMatch | None = None


_COMPARED_FIELDS = (
    "type",
    "title",
    "due_at",
    "remind_at",
    "recurrence_type",
    "recurrence_val",
    "is_lunar",
    "remind_before_days",
    "keep_active_on_complete",
)


def compute_diff(existing: dict[str, Any], proposed: dict[str, Any]) -> list[DiffField]:
    diffs: list[DiffField] = []
    for key in _COMPARED_FIELDS:
        old_val = existing.get(key)
        new_val = proposed.get(key)
        if key in ("is_lunar", "keep_active_on_complete"):
            old_val = bool(old_val)
            new_val = bool(new_val)
        elif key in ("due_at", "remind_at"):
            old_s = str(old_val)[:16] if old_val else None
            new_s = str(new_val)[:16] if new_val else None
            if old_s == new_s:
                continue
        if old_val != new_val:
            # Avoid noisy title overwrite on pure reschedule phrases like "体检改到周五"
            if key == "title" and new_val is not None:
                diffs.append(DiffField(field=key, before=old_val, after=new_val))
            else:
                diffs.append(DiffField(field=key, before=old_val, after=new_val))
    return diffs


def find_duplicate_candidate(
    proposed: dict[str, Any],
    active_rows: list[dict[str, Any]],
    *,
    raw_text: str = "",
) -> DuplicateMatch | None:
    reschedule = has_reschedule_cue(raw_text) or has_reschedule_cue(str(proposed.get("title") or ""))
    proposed_title = str(proposed.get("title") or "")
    proposed_type = str(proposed.get("type") or "")

    best_row: dict[str, Any] | None = None
    best_score = 0.0

    for row in active_rows:
        if row.get("status") not in (None, "active"):
            continue
        row_title = str(row.get("title") or "")
        score = max(
            title_similarity(proposed_title, row_title),
            title_similarity(raw_text, row_title) if reschedule else 0.0,
        )
        # Small boost when matching the same item type
        if row.get("type") == proposed_type:
            score = min(1.0, score + 0.05)
        if score > best_score:
            best_score = score
            best_row = row

    threshold = 0.42 if reschedule else 0.58
    if best_row is None or best_score < threshold:
        return None

    diff = compute_diff(best_row, proposed)
    return DuplicateMatch(
        item=best_row,
        score=round(best_score, 3),
        is_reschedule=reschedule,
        diff=diff,
    )


def assess_review_gate(
    proposed: dict[str, Any],
    active_rows: list[dict[str, Any]],
    *,
    raw_text: str = "",
    source_image: str | None = None,
    source_channel: str = "admin",
    force_review: bool = False,
) -> GateDecision:
    reasons: list[str] = []
    if source_image:
        reasons.append("image_extract")
    combined = f"{proposed.get('title', '')} {raw_text}"
    if has_medical_dosage(combined):
        reasons.append("medical_dosage")

    duplicate = find_duplicate_candidate(proposed, active_rows, raw_text=raw_text)
    if duplicate is not None:
        if duplicate.is_reschedule:
            reasons.append("reschedule_detected")
        reasons.append("duplicate_match")

    if force_review and "manual_review" not in reasons:
        reasons.append("manual_review")

    if not reasons:
        return GateDecision(
            needs_review=False,
            action_kind="create",
            risk_level="low",
            reasons=[],
            duplicate=None,
        )

    # Choose action_kind: update when matching an existing item on reschedule/date/field change
    action_kind: ActionKind = "create"
    if duplicate is not None and (duplicate.is_reschedule or len(duplicate.diff) > 0):
        action_kind = "update"

    if "image_extract" in reasons and "medical_dosage" in reasons:
        risk_level: RiskLevel = "high"
    elif "medical_dosage" in reasons or "reschedule_detected" in reasons:
        risk_level = "high"
    else:
        risk_level = "medium"

    return GateDecision(
        needs_review=True,
        action_kind=action_kind,
        risk_level=risk_level,
        reasons=reasons,
        duplicate=duplicate,
    )
