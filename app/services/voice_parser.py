from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any, Literal

from pydantic import ValidationError

from app.domain.lunar_dates import solar_to_lunar
from app.domain.recurrence import next_occurrence_date
from app.schemas import NewItemSchema, VoiceAction
from app.time_utils import local_date

TriggerHint = Literal["create", "complete", "delete", "undo", "query"]

TRIGGER_PREFIXES: tuple[tuple[TriggerHint, str], ...] = (
    ("undo", "小黑板撤销上一条"),
    ("undo", "小黑板撤销"),
    ("undo", "看板撤销上一条"),
    ("undo", "看板撤销"),
    ("query", "小黑板查一下"),
    ("query", "看板查一下"),
    ("query", "小黑板问一下"),
    ("query", "看板问一下"),
    ("query", "家里查一下"),
    ("delete", "小黑板取消"),
    ("delete", "小黑板删除"),
    ("delete", "小黑板删掉"),
    ("delete", "看板取消"),
    ("delete", "看板删除"),
    ("delete", "看板删掉"),
    ("delete", "家里取消"),
    ("delete", "家里删除"),
    ("complete", "小黑板完成了"),
    ("complete", "小黑板完成"),
    ("complete", "看板完成了"),
    ("complete", "划掉"),
    ("create", "小黑板记一下"),
    ("create", "看板记一下"),
    ("create", "家里记一下"),
)

QUERY_QUESTION_WORDS = (
    "吗",
    "没",
    "了吗",
    "了没",
    "几次",
    "多少次",
    "什么事",
    "啥事",
    "什么安排",
    "哪些事",
    "几件事",
    "带伞",
    "下雨",
    "降温",
    "冷不冷",
    "热不热",
    "天气",
    "放假",
    "调休",
    "上不上班",
    "节假日",
    "节气",
)
QUERY_WEATHER_WORDS = ("伞", "下雨", "降雨", "冷不冷", "热不热", "降温", "天气", "温度", "穿衣")
QUERY_HOLIDAY_WORDS = ("放假", "调休", "上不上班", "上班吗", "节假日", "假期", "下个节", "节气")
QUERY_AGENDA_WORDS = ("还有什么事", "有什么事", "今天安排", "今天待办", "有什么安排", "哪些事", "几件事", "啥安排", "啥事")
QUERY_PREFIXES = ("小黑板", "看板", "家里")

DELETE_WORDS = ("取消", "删除", "删掉", "不再提醒", "别再提醒", "不要了", "停掉")
COMPLETE_WORDS = ("完成了", "完成", "搞定", "做完", "划掉")
COUNTDOWN_WORDS = ("生日", "纪念日", "周年", "倒计时", "第几天", "已过去")
HIGHLIGHT_WORDS = ("强提醒", "重要", "紧急", "停水", "停电", "必看", "注意")
LIST_WORDS = ("买", "采购", "缺", "补充", "囤", "清单", "待办", "拿走", "带上")
WEEKDAY_MAP = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7, "天": 7}
CN_DIGITS = {
    "零": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}


@dataclass(frozen=True)
class TriggerMatch:
    hint: TriggerHint
    content: str
    raw: str


def clip_tts(text: str, limit: int = 30) -> str:
    return text.strip()[:limit]


def extract_trigger(text: str) -> TriggerMatch | None:
    raw = text.strip()
    prefixes = sorted(TRIGGER_PREFIXES, key=lambda item: len(item[1]), reverse=True)
    for hint, prefix in prefixes:
        index = raw.find(prefix)
        if index < 0:
            continue
        content = raw[index + len(prefix) :]
        content = content.lstrip(" \t，。,.!?！？:：-")
        return TriggerMatch(hint=hint, content=content.strip(), raw=raw)
    # 兼容自然口语提问，例如“看板降压药吃了吗”、“看板今天喂了几次奶”
    for prefix in QUERY_PREFIXES:
        index = raw.find(prefix)
        if index < 0:
            continue
        content = raw[index + len(prefix) :].lstrip(" \t，。,.!?！？:：-")
        if content and any(word in content for word in QUERY_QUESTION_WORDS):
            return TriggerMatch(hint="query", content=content.strip(), raw=raw)
    return None


def cn_number(text: str) -> int:
    text = text.strip()
    if not text:
        raise ValueError("空数字")
    if text.isdigit():
        return int(text)
    if text in ("正", "冬", "腊"):
        return {"正": 1, "冬": 11, "腊": 12}[text]
    if text.startswith("初"):
        text = text[1:]
    if text in CN_DIGITS:
        return CN_DIGITS[text]
    if text == "十":
        return 10
    if "廿" in text:
        suffix = text.split("廿", 1)[1]
        return 20 + (CN_DIGITS.get(suffix, 0) if suffix else 0)
    if "卅" in text:
        suffix = text.split("卅", 1)[1]
        return 30 + (CN_DIGITS.get(suffix, 0) if suffix else 0)
    if "十" in text:
        left, right = text.split("十", 1)
        tens = CN_DIGITS.get(left, 1) if left else 1
        ones = CN_DIGITS.get(right, 0) if right else 0
        return tens * 10 + ones
    if len(text) == 1 and text in CN_DIGITS:
        return CN_DIGITS[text]
    raise ValueError(f"无法解析数字: {text}")


def _take(work: str, pattern: str, flags: int = 0) -> tuple[re.Match[str] | None, str]:
    match = re.search(pattern, work, flags)
    if not match:
        return None, work
    updated = f"{work[:match.start()]} {work[match.end():]}"
    return match, updated


def _normalize_for_match(text: str) -> str:
    value = re.sub(r"[，。,.!?！？、：:；;\s]+", "", text)
    value = re.sub(
        r"(?:(?:今天|明天|后天|大后天|刚才|已经|这个|那个|一下|的|了|吧|啊|呢))+",
        "",
        value,
    )
    value = re.sub(r"(?:完成了|完成|搞定|做完|划掉)", "", value)
    return value


def match_target_items(
    phrase: str, active_items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    normalized = _normalize_for_match(phrase)
    if not normalized:
        return list(active_items)
    exact = [
        item
        for item in active_items
        if _normalize_for_match(str(item.get("title") or "")) == normalized
    ]
    if exact:
        return exact
    partial = [
        item
        for item in active_items
        if normalized in _normalize_for_match(str(item.get("title") or ""))
        or _normalize_for_match(str(item.get("title") or "")) in normalized
    ]
    return partial


def _target_action(
    *,
    intent: Literal["complete_once", "delete_rule"],
    phrase: str,
    active_items: list[dict[str, Any]],
    now: datetime,
) -> VoiceAction:
    matches = match_target_items(phrase, active_items)
    if len(matches) == 1:
        item = matches[0]
        title = str(item.get("title") or "")
        reply = (
            f"已完成{title}"
            if intent == "complete_once"
            else f"已删除{title}的重复规则"
        )
        return VoiceAction(
            intent=intent,
            target_item_id=item.get("id"),
            tts_reply=clip_tts(reply),
        )
    if len(matches) > 1:
        return VoiceAction(
            intent="ambiguous",
            candidates=[str(item.get("title") or "") for item in matches[:5]],
            tts_reply="找到多条，请说完整标题",
        )
    return VoiceAction(intent="not_found", tts_reply="没找到对应事项")


def _apply_period(hour: int, period: str | None) -> int:
    if period in ("下午", "傍晚", "晚上", "夜里") and hour < 12:
        return hour + 12
    if period == "中午" and 1 <= hour <= 5:
        return hour + 12
    if period == "凌晨" and hour == 12:
        return 0
    return hour


def _parse_clock(work: str) -> tuple[time | None, str, bool]:
    period_pattern = "凌晨|早上|早晨|上午|中午|下午|傍晚|晚上|夜里"
    numeric_pattern = (
        rf"(?P<period>{period_pattern})?\s*(?P<hour>\d{{1,2}})\s*[点时:：]\s*"
        r"(?P<minute>\d{1,2})?\s*分?"
    )
    match, updated = _take(work, numeric_pattern)
    if match:
        period = match.group("period")
        if period is None:
            prefix_match = re.search(
                rf"({period_pattern})\s*$",
                work[: match.start()].strip(),
            )
            period = prefix_match.group(1) if prefix_match else None
        hour = _apply_period(int(match.group("hour")), period)
        minute = int(match.group("minute") or 0)
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return time(hour, minute), updated, True
        return None, work, False

    chinese_pattern = (
        rf"(?P<period>{period_pattern})?\s*"
        r"(?P<hour>[一二两三四五六七八九十]{1,2})\s*点\s*"
        r"(?:(?P<minute>[一二三四五六七八九十]{1,2})\s*分?)?"
    )
    match, updated = _take(work, chinese_pattern)
    if match:
        try:
            hour = _apply_period(cn_number(match.group("hour")), match.group("period"))
            minute = cn_number(match.group("minute")) if match.group("minute") else 0
        except ValueError:
            return None, work, False
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return time(hour, minute), updated, True
    return None, work, False


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        if month == 2 and day == 29:
            return date(year, 2, 28)
        return None


def _infer_type(
    content: str,
    *,
    recurrence_type: str,
    has_clock: bool,
    has_explicit_date: bool,
) -> str:
    if any(word in content for word in COUNTDOWN_WORDS):
        return "countdown"
    if any(word in content for word in HIGHLIGHT_WORDS):
        return "highlight"
    if (
        any(word in content for word in LIST_WORDS)
        and recurrence_type == "none"
        and not has_explicit_date
        and not has_clock
    ):
        return "list"
    if recurrence_type in ("daily", "weekly", "interval_days") and not has_clock:
        return "list"
    return "event"


def _clean_title(work: str) -> str:
    value = re.sub(r"[，。,.!?！？、：:；;\-—]+", " ", work)
    value = re.sub(
        r"^(?:(?:我们|我|家里|看板|帮我|帮忙|请|麻烦|要|需要|记得|提醒我|提醒一下|提醒|强提醒|重要|安排一下|安排|因为|有一个|有个|一下)\s*)+",
        "",
        value,
    )
    value = re.sub(
        r"(?:\s*(?:提醒我|提醒一下|提醒|记一下|记下|这个事|这件事|事项|任务|吧|啊|呢|了|一下))+$",
        "",
        value,
    )
    value = re.sub(r"\s+", " ", value).strip(" ，。,.!?！？、")
    return value[:160].strip()


def _parse_create(content: str, now: datetime) -> VoiceAction | None:
    if not content.strip():
        return VoiceAction(intent="ambiguous", tts_reply="请说记什么")

    today = local_date(now)
    work = content
    recurrence_type = "none"
    recurrence_val: str | None = None
    yearly_requested = False
    is_lunar = bool(re.search(r"农历|阴历", work))
    lunar_month_day: tuple[int, int] | None = None
    explicit_date: date | None = None
    explicit_clock: time | None = None
    has_explicit_date = False
    has_clock = False
    remind_before_days = 0
    remind_before_explicit = False

    match, work = _take(work, r"提前\s*(\d+|[一二三四五六七八九十]+)\s*天")
    if match:
        try:
            remind_before_days = cn_number(match.group(1))
            remind_before_explicit = True
        except ValueError:
            pass

    match, work = _take(work, r"每\s*(?:隔)?\s*(\d+|[一二三四五六七八九十]+)\s*天")
    if match:
        try:
            recurrence_type = "interval_days"
            recurrence_val = str(max(cn_number(match.group(1)), 1))
        except ValueError:
            recurrence_type = "none"
    if recurrence_type == "none":
        match, work = _take(work, r"每\s*(\d+)\s*周")
        if match:
            recurrence_type = "interval_days"
            recurrence_val = str(max(int(match.group(1)) * 7, 1))

    if recurrence_type == "none" and re.search(r"每天|每日", work):
        recurrence_type = "daily"
        work = re.sub(r"每天|每日", " ", work, count=1)

    if recurrence_type == "none" and re.search(r"每周末", work):
        recurrence_type = "weekly"
        recurrence_val = "6,7"
        work = re.sub(r"每周末", " ", work, count=1)

    if recurrence_type == "none":
        match, work = _take(
            work,
            r"每周\s*([一二三四五六日天](?:[、,，和及\s]*[一二三四五六日天])*)",
        )
        if match:
            days = sorted(
                {
                    WEEKDAY_MAP[ch]
                    for ch in match.group(1)
                    if ch in WEEKDAY_MAP
                }
            )
            if days:
                recurrence_type = "weekly"
                recurrence_val = ",".join(str(day) for day in days)

    if recurrence_type == "none":
        match, work = _take(
            work,
            r"每月\s*(\d{1,2}|[一二三四五六七八九十]{1,3})\s*[号日]?",
        )
        if match:
            try:
                month_day = cn_number(match.group(1))
                if 1 <= month_day <= 31:
                    recurrence_type = "monthly"
                    recurrence_val = str(month_day)
            except ValueError:
                pass

    if re.search(r"每年", work):
        yearly_requested = True
        work = re.sub(r"每年", " ", work, count=1)

    if is_lunar:
        match, work = _take(
            work,
            r"([正冬腊一二三四五六七八九十]{1,2})\s*月\s*"
            r"([初廿卅一二三四五六七八九十]{1,3})\s*[日号]?",
        )
        if match:
            try:
                lunar_month_day = (
                    cn_number(match.group(1)),
                    cn_number(match.group(2)),
                )
                has_explicit_date = True
            except ValueError:
                lunar_month_day = None
        work = re.sub(r"农历|阴历", " ", work, count=1)

    match, work = _take(
        work,
        r"(?P<year>\d{4})\s*[-/.]\s*(?P<month>\d{1,2})\s*[-/.]\s*(?P<day>\d{1,2})"
        r"(?:[ T](?P<hour>\d{1,2}):(?P<minute>\d{2}))?",
    )
    if match and explicit_date is None:
        explicit_date = _safe_date(
            int(match.group("year")),
            int(match.group("month")),
            int(match.group("day")),
        )
        if match.group("hour") is not None:
            hour = int(match.group("hour"))
            minute = int(match.group("minute"))
            if 0 <= hour <= 23 and 0 <= minute <= 59:
                explicit_clock = time(hour, minute)
                has_clock = True
        has_explicit_date = explicit_date is not None or has_explicit_date

    if explicit_date is None and lunar_month_day is None:
        match, work = _take(
            work,
            r"(?:(?P<year>\d{4})\s*年\s*)?(?P<month>\d{1,2})\s*月\s*"
            r"(?P<day>\d{1,2})\s*[日号]?",
        )
        if match:
            year = int(match.group("year")) if match.group("year") else today.year
            month = int(match.group("month"))
            day = int(match.group("day"))
            if is_lunar and match.group("year") is None:
                lunar_month_day = (month, day)
                has_explicit_date = True
            else:
                candidate = _safe_date(year, month, day)
                if candidate is not None:
                    if match.group("year") is None and candidate < today:
                        candidate = _safe_date(today.year + 1, month, day) or candidate
                    explicit_date = candidate
                    has_explicit_date = True

    relative_match, work = _take(
        work,
        r"大后天|后天|明天|今天|今晚|明晚|明早",
    )
    relative_word = relative_match.group(0) if relative_match else ""
    if relative_match and explicit_date is None and lunar_month_day is None:
        word = relative_word
        offsets = {"今天": 0, "今晚": 0, "明天": 1, "明晚": 1, "明早": 1, "后天": 2, "大后天": 3}
        explicit_date = today + timedelta(days=offsets[word])
        has_explicit_date = True
        if word == "今晚":
            explicit_clock = time(20, 0)
            has_clock = True
        elif word == "明晚":
            explicit_clock = time(20, 0)
            has_clock = True
        elif word == "明早":
            explicit_clock = time(8, 0)
            has_clock = True

    weekday_match, work = _take(
        work,
        r"(?:(?P<prefix>下|这|本)\s*)?周\s*(?P<weekday>[一二三四五六日天])",
    )
    if weekday_match and explicit_date is None and lunar_month_day is None:
        weekday = WEEKDAY_MAP[weekday_match.group("weekday")]
        this_monday = today - timedelta(days=today.isoweekday() - 1)
        prefix = weekday_match.group("prefix")
        if prefix == "下":
            target = this_monday + timedelta(days=7 + weekday - 1)
        elif prefix in ("这", "本"):
            target = this_monday + timedelta(days=weekday - 1)
        else:
            target = this_monday + timedelta(days=weekday - 1)
            if target < today:
                target += timedelta(days=7)
        explicit_date = target
        has_explicit_date = True

    if not has_clock:
        parsed_clock, updated_work, clock_found = _parse_clock(work)
        if clock_found and parsed_clock is not None:
            explicit_clock = parsed_clock
            work = updated_work
            has_clock = True
        elif re.search(r"今晚", relative_word):
            explicit_clock = time(20, 0)
            has_clock = True

    item_type = _infer_type(
        content,
        recurrence_type=recurrence_type,
        has_clock=has_clock,
        has_explicit_date=has_explicit_date,
    )

    if item_type == "countdown":
        if not remind_before_explicit:
            remind_before_days = 3
        if is_lunar or any(word in content for word in ("生日", "纪念日", "周年")):
            if recurrence_type == "none":
                recurrence_type = "yearly"
                yearly_requested = True
        elif yearly_requested and recurrence_type == "none":
            recurrence_type = "yearly"

    if is_lunar and recurrence_type == "none" and (
        lunar_month_day is not None or explicit_date is not None
    ):
        recurrence_type = "yearly"
        yearly_requested = True

    if recurrence_type == "yearly":
        if is_lunar and lunar_month_day is not None:
            recurrence_val = f"{lunar_month_day[0]:02d}-{lunar_month_day[1]:02d}"
        elif is_lunar and explicit_date is not None:
            _, lunar_month, lunar_day = solar_to_lunar(explicit_date)
            recurrence_val = f"{lunar_month:02d}-{lunar_day:02d}"
        elif explicit_date is not None:
            recurrence_val = f"{explicit_date.month:02d}-{explicit_date.day:02d}"
        elif recurrence_val is None:
            return VoiceAction(intent="ambiguous", tts_reply="请补充日期")

    if recurrence_type == "none" and yearly_requested:
        recurrence_type = "yearly"

    if explicit_date is None and recurrence_type in (
        "weekly",
        "monthly",
        "yearly",
        "interval_days",
    ):
        temp = {
            "recurrence_type": recurrence_type,
            "recurrence_val": recurrence_val,
            "is_lunar": is_lunar,
            "due_at": None,
            "type": item_type,
        }
        try:
            next_date = next_occurrence_date(temp, today)
        except Exception:
            next_date = None
        if next_date is not None and has_clock:
            explicit_date = next_date

    if (explicit_date is not None or has_clock) and explicit_clock is None:
        explicit_clock = time(9, 0)

    due_at: str | None = None
    if explicit_date is not None:
        due_at = datetime.combine(
            explicit_date, explicit_clock or time(9, 0)
        ).isoformat(timespec="seconds")

    title = _clean_title(work)
    if not title and lunar_month_day is not None:
        title = _clean_title(re.sub(r"农历|阴历", " ", content))
    if not title:
        return VoiceAction(intent="ambiguous", tts_reply="请说记什么")

    countdown_mode = (
        "up" if re.search(r"已过去|多少天|多久|第几天|过了多久", content) else "down"
    )
    try:
        new_item = NewItemSchema(
            type=item_type,
            title=title,
            due_at=due_at,
            remind_at=None,
            recurrence_type=recurrence_type,
            recurrence_val=recurrence_val,
            is_lunar=is_lunar,
            countdown_mode=countdown_mode,
            remind_before_days=remind_before_days,
        )
    except ValidationError:
        return VoiceAction(
            intent="ambiguous",
            tts_reply="没太听清，请再说一遍",
        )
    return VoiceAction(
        intent="create",
        new_item=new_item,
        tts_reply=clip_tts(f"已记下{title}"),
    )


def _clean_query_target(text: str) -> str:
    value = re.sub(r"[，。,.!?！？、：:；;\s]+", "", text)
    value = re.sub(
        r"(?:今天|今日|刚才|已经|一共|总共|到底|请问|帮我|查一下|问一下|看看|有没有|是不是|是不是已经|了几次|了多少次|几次|多少次)",
        "",
        value,
    )
    value = re.sub(
        r"(?:吃了没|吃了吗|吃过没|吃过了吗|喂了没|喂了吗|喝了没|喝了吗|做了没|做了吗|完成没|完成了吗|搞定没|搞定了吗|浇了没|浇了吗|了吗|了没|没|吗)$",
        "",
        value,
    )
    return value.strip()


def _parse_query(content: str) -> VoiceAction:
    cleaned = content.strip()
    if any(word in cleaned for word in QUERY_WEATHER_WORDS):
        return VoiceAction(
            intent="query",
            query_kind="weather",
            tts_reply="正在查询天气",
        )
    if any(word in cleaned for word in QUERY_HOLIDAY_WORDS):
        return VoiceAction(
            intent="query",
            query_kind="next_holiday",
            tts_reply="正在查询节假日",
        )
    if any(word in cleaned for word in QUERY_AGENDA_WORDS):
        return VoiceAction(
            intent="query",
            query_kind="today_agenda",
            tts_reply="正在查询今日安排",
        )
    target = _clean_query_target(cleaned)
    return VoiceAction(
        intent="query",
        query_kind="item_status",
        query_target=target or cleaned,
        tts_reply="正在查询记录",
    )


def deterministic_parse(
    text: str,
    active_items: list[dict[str, Any]],
    now: datetime,
    *,
    allow_no_trigger: bool = False,
) -> VoiceAction | None:
    trigger = extract_trigger(text)
    if trigger is None:
        if not allow_no_trigger:
            return None
        if any(word in text for word in QUERY_QUESTION_WORDS):
            return _parse_query(text)
        ongoing = any(word in text for word in DELETE_WORDS)
        done = any(word in text for word in COMPLETE_WORDS)
        if ongoing or done:
            intent: Literal["complete_once", "delete_rule"] = (
                "delete_rule" if ongoing else "complete_once"
            )
            return _target_action(
                intent=intent,
                phrase=text,
                active_items=active_items,
                now=now,
            )
        return _parse_create(text, now)

    if trigger.hint == "undo":
        return VoiceAction(intent="undo", tts_reply="已撤销上一条")

    if trigger.hint == "query":
        return _parse_query(trigger.content)

    if trigger.hint in ("complete", "delete"):
        intent: Literal["complete_once", "delete_rule"] = (
            "delete_rule"
            if trigger.hint == "delete"
            or any(word in trigger.content for word in DELETE_WORDS)
            else "complete_once"
        )
        return _target_action(
            intent=intent,
            phrase=trigger.content,
            active_items=active_items,
            now=now,
        )

    parsed = _parse_create(trigger.content, now)
    return parsed

