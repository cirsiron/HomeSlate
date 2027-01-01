from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.config import Settings
from app.domain.lunar_dates import day_calendar_meta, next_holiday_info, upcoming_solar_term
from app.schemas import CompletionSource, IngestResponse, ItemCreate, VoiceAction
from app.services.items import ItemService
from app.services.llm import LLMService
from app.services.parcel_parser import parse_parcel_code
from app.services.review_gate import assess_review_gate
from app.services.songloft import SongloftClient
from app.services.weather import WeatherService
from app.services.voice_parser import (
    DELETE_WORDS,
    clip_tts,
    deterministic_parse,
    extract_trigger,
    match_target_items,
)
from app.time_utils import iso_datetime, local_date, now_local, parse_datetime

logger = logging.getLogger(__name__)

WEEKDAYS = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")


class LLMUnavailableError(RuntimeError):
    pass


@dataclass(frozen=True)
class VoiceMessage:
    device_id: str
    account_id: str
    question: str
    timestamp_ms: int


@dataclass
class ExecutionResult:
    response: IngestResponse
    reply: str


class MessageDeduplicator:
    def __init__(self, ttl_seconds: int = 900, max_entries: int = 10000) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._seen: dict[tuple[str, int], float] = {}
        self._lock = threading.Lock()

    def claim(self, key: tuple[str, int]) -> bool:
        now = time.monotonic()
        with self._lock:
            expired = [
                entry_key
                for entry_key, seen_at in self._seen.items()
                if now - seen_at > self.ttl_seconds
            ]
            for entry_key in expired:
                self._seen.pop(entry_key, None)
            if key in self._seen:
                return False
            self._seen[key] = now
            while len(self._seen) > self.max_entries:
                oldest = next(iter(self._seen))
                self._seen.pop(oldest, None)
            return True


class VoiceService:
    def __init__(
        self,
        items: ItemService,
        llm: LLMService,
        songloft: SongloftClient,
        settings: Settings,
        weather: WeatherService | None = None,
        plugins: Any | None = None,
    ) -> None:
        self.items = items
        self.llm = llm
        self.songloft = songloft
        self.settings = settings
        self.weather = weather
        self.plugins = plugins
        self.deduplicator = MessageDeduplicator()

    def extract_messages(self, payload: dict[str, Any]) -> list[VoiceMessage]:
        root_device = str(payload.get("device_id") or payload.get("deviceId") or "")
        root_account = str(payload.get("account_id") or payload.get("accountId") or "")
        result: list[VoiceMessage] = []
        messages = payload.get("messages") or []
        if not isinstance(messages, list):
            return result
        for envelope in messages:
            if not isinstance(envelope, dict):
                continue
            internal = envelope.get("message")
            if not isinstance(internal, dict):
                internal = envelope
            device_id = str(
                envelope.get("device_id")
                or internal.get("device_id")
                or root_device
            )
            account_id = str(
                envelope.get("account_id")
                or internal.get("account_id")
                or root_account
            )
            timestamp_ms = internal.get("timestamp_ms") or envelope.get("timestamp_ms")
            if timestamp_ms is None:
                timestamp_ms = int(now_local().timestamp() * 1000)
            try:
                timestamp_ms = int(timestamp_ms)
            except (TypeError, ValueError):
                timestamp_ms = int(now_local().timestamp() * 1000)
            response = internal.get("response") or envelope.get("response") or {}
            answers = response.get("answer") if isinstance(response, dict) else []
            if not isinstance(answers, list) or not answers:
                question = internal.get("question") or envelope.get("question")
                if question:
                    result.append(
                        VoiceMessage(
                            device_id=device_id,
                            account_id=account_id,
                            question=str(question).strip(),
                            timestamp_ms=timestamp_ms,
                        )
                    )
                continue
            for answer in answers:
                if not isinstance(answer, dict):
                    continue
                question = answer.get("question") or internal.get("question")
                if not question:
                    continue
                result.append(
                    VoiceMessage(
                        device_id=device_id,
                        account_id=account_id,
                        question=str(question).strip(),
                        timestamp_ms=timestamp_ms,
                    )
                )
        return result

    def accept_payload(
        self, payload: dict[str, Any]
    ) -> tuple[list[VoiceMessage], int, int]:
        messages = self.extract_messages(payload)
        accepted: list[VoiceMessage] = []
        ignored = 0
        duplicates = 0
        for message in messages:
            if extract_trigger(message.question) is None:
                ignored += 1
                continue
            if not self.deduplicator.claim((message.device_id, message.timestamp_ms)):
                duplicates += 1
                continue
            accepted.append(message)
        return accepted, ignored, duplicates

    def _active_context(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        rows = self.items.repository.list_items(status="active")
        context = [
            {
                "id": row["id"],
                "title": row["title"],
                "type": row["type"],
                "recurrence_type": row["recurrence_type"],
                "recurrence_val": row["recurrence_val"],
                "is_lunar": bool(row["is_lunar"]),
                "due_at": row["due_at"],
            }
            for row in rows
        ]
        return rows, context

    async def _resolve_action(
        self,
        text: str,
        active_rows: list[dict[str, Any]],
        active_context: list[dict[str, Any]],
        *,
        now: datetime,
        allow_no_trigger: bool = False,
        image_path: Path | None = None,
    ) -> VoiceAction | None:
        action: VoiceAction | None = None
        if self.llm.configured:
            action = await self.llm.parse_action(
                text=text,
                active_items=active_context,
                now_text=iso_datetime(now) or "",
                weekday=WEEKDAYS[local_date(now).weekday()],
                image_path=image_path,
            )
        if action is None:
            if image_path is not None:
                raise LLMUnavailableError("图片识别需要先配置多模态模型")
            action = deterministic_parse(
                text,
                active_rows,
                now,
                allow_no_trigger=allow_no_trigger,
            )
        elif allow_no_trigger is False:
            action = self._guard_trigger(text, action, active_rows, now)
        return action

    def _guard_trigger(
        self,
        text: str,
        action: VoiceAction,
        active_rows: list[dict[str, Any]],
        now: datetime,
    ) -> VoiceAction:
        trigger = extract_trigger(text)
        if trigger is None:
            return action
        if trigger.hint == "undo":
            return VoiceAction(intent="undo", tts_reply="已撤销上一条")
        if trigger.hint == "query":
            fallback = deterministic_parse(text, active_rows, now)
            return fallback or action
        if trigger.hint == "create" and action.intent != "create":
            fallback = deterministic_parse(text, active_rows, now)
            return fallback or VoiceAction(intent="ambiguous", tts_reply="请说记什么")
        if trigger.hint in ("complete", "delete"):
            if action.intent not in (
                "complete_once",
                "delete_rule",
                "ambiguous",
                "not_found",
            ):
                fallback = deterministic_parse(text, active_rows, now)
                return fallback or VoiceAction(intent="not_found", tts_reply="没找到对应事项")
            if action.intent == "delete_rule" and not any(
                word in text for word in DELETE_WORDS
            ):
                action = action.model_copy(update={"intent": "complete_once"})
        return action

    async def process_message(self, message: VoiceMessage) -> ExecutionResult | None:
        from app.services.voice_parser import deterministic_parse as fallback_parse

        now = now_local()
        active_rows, active_context = self._active_context()
        action: VoiceAction | None
        try:
            action = await self._resolve_action(
                message.question,
                active_rows,
                active_context,
                now=now,
            )
        except Exception as exc:
            if not isinstance(exc, LLMUnavailableError):
                logger.warning("语音解析异常，回退确定性解析: %s", exc)
            action = fallback_parse(message.question, active_rows, now)
        if action is None:
            action = VoiceAction(intent="ambiguous", tts_reply="没听懂，请再说一遍")
        result = self.execute_action(
            action,
            raw_text=message.question,
            undo_scope=message.device_id or "voice",
            active_rows=active_rows,
            source="voice",
            apply_review_gate=True,
        )
        reply = clip_tts(result.reply or action.tts_reply or "已处理")
        await self.songloft.send_tts(
            reply,
            account_id=message.account_id or None,
            device_id=message.device_id or None,
        )
        return ExecutionResult(response=result.response, reply=reply)

    async def ingest_text(
        self,
        text: str,
        *,
        image_path: Path | None = None,
        source: CompletionSource = "admin",
        force_review: bool = False,
        bypass_review: bool = False,
    ) -> IngestResponse:
        now = now_local()
        active_rows, active_context = self._active_context()
        raw = text.strip()
        image_name = image_path.name if image_path is not None else None
        if image_path is None and raw:
            parcel_enabled = self.plugins is None or self.plugins.is_enabled("parcel-codes")
            if parcel_enabled:
                parcel = parse_parcel_code(raw)
                if parcel is not None:
                    existing_same = [
                        r for r in active_rows if parcel.code in str(r.get("title") or "")
                    ]
                    if existing_same:
                        return IngestResponse(
                            intent="noop",
                            message=f"取件码 {parcel.code} 已在看板清单中，无需重复添加",
                            item=self.items.to_schema(existing_same[0]),
                        )
                    created = self.items.create_item(
                        ItemCreate(
                            type="list",
                            title=parcel.title,
                            source_raw=raw,
                        ),
                        undo_scope="h5",
                        source_raw=raw,
                        source_channel=source,
                    )
                    return IngestResponse(
                        intent="parcel_created",
                        message=f"已识别并上屏：{parcel.title}",
                        item=self.items.to_schema(created),
                    )
        action = await self._resolve_action(
            text,
            active_rows,
            active_context,
            now=now,
            allow_no_trigger=True,
            image_path=image_path,
        )
        if action is None:
            return IngestResponse(
                intent="ambiguous",
                message="没听懂，请补充事项内容和时间。",
            )
        needs_fallback = action.intent != "create" or action.new_item is None
        if needs_fallback and not action.candidates:
            fallback = deterministic_parse(text, active_rows, now, allow_no_trigger=True)
            if fallback is not None:
                action = fallback
        raw = text.strip()
        image_name = image_path.name if image_path is not None else None
        if image_path is not None and not raw:
            raw = f"[图片] {image_name}"
        result = self.execute_action(
            action,
            raw_text=raw,
            undo_scope="h5",
            active_rows=active_rows,
            source=source,
            source_image=image_name,
            apply_review_gate=not bypass_review,
            force_review=force_review,
        )
        return result.response

    def _fallback_target(
        self,
        action: VoiceAction,
        raw_text: str,
        active_rows: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        if action.target_item_id:
            by_id = [row for row in active_rows if row.get("id") == action.target_item_id]
            if by_id:
                return by_id
            return []
        trigger = extract_trigger(raw_text)
        phrase = trigger.content if trigger else raw_text
        matches = match_target_items(phrase, active_rows)
        if not matches and action.candidates:
            candidate_titles = set(action.candidates)
            matches = [
                row for row in active_rows if row.get("title") in candidate_titles
            ]
        return matches

    def execute_action(
        self,
        action: VoiceAction,
        *,
        raw_text: str,
        undo_scope: str,
        active_rows: list[dict[str, Any]],
        source: CompletionSource = "voice",
        source_image: str | None = None,
        apply_review_gate: bool = False,
        force_review: bool = False,
    ) -> ExecutionResult:
        if action.intent == "undo":
            entry = self.items.undo.pop_scope(undo_scope)
            if entry is None:
                response = IngestResponse(intent="not_found", message="没有可撤销的记录")
                return ExecutionResult(response=response, reply="没有可撤销的记录")
            restored = self.items.apply_undo_entry(entry)
            response = IngestResponse(
                intent="undo",
                message="已撤销上一条",
                item=self.items.to_schema(restored) if restored else None,
            )
            return ExecutionResult(response=response, reply="已撤销上一条")

        if action.intent == "query":
            answer = self._answer_query(action, raw_text, active_rows)
            reply = clip_tts(answer, limit=50)
            return ExecutionResult(
                response=IngestResponse(intent="query", message=reply),
                reply=reply,
            )

        if action.intent == "create":
            if action.new_item is None:
                message = action.tts_reply or "没听清要记什么"
                return ExecutionResult(
                    response=IngestResponse(intent="ambiguous", message=message),
                    reply=message,
                )
            try:
                raw_new = action.new_item.model_dump()
                note = (raw_new.pop("note", None) or "").strip()
                if note and note not in raw_new["title"]:
                    combined = f"{raw_new['title']}（{note}）"
                    raw_new["title"] = combined[:180]
                payload = ItemCreate(
                    **raw_new,
                    source_raw=raw_text,
                )
                if apply_review_gate:
                    decision = assess_review_gate(
                        payload.model_dump(),
                        active_rows,
                        raw_text=raw_text,
                        source_image=source_image,
                        source_channel=source,
                        force_review=force_review,
                    )
                    if decision.needs_review:
                        # On pure reschedule phrases, preserve the existing item's clean title if user didn't give a better one
                        proposed_dict = payload.model_dump()
                        if decision.action_kind == "update" and decision.duplicate is not None:
                            target_row = decision.duplicate.item
                            if decision.duplicate.is_reschedule and target_row.get("title"):
                                proposed_dict["title"] = str(target_row["title"])
                        pending = self.items.create_pending_action(
                            action_kind=decision.action_kind,
                            payload=proposed_dict,
                            reasons=decision.reasons,
                            risk_level=decision.risk_level,
                            target_item_id=(
                                str(decision.duplicate.item["id"])
                                if decision.duplicate is not None
                                else None
                            ),
                            source_raw=raw_text,
                            source_image=source_image,
                            source_channel=source,
                        )
                        if decision.action_kind == "update" and decision.duplicate is not None:
                            target_title = str(decision.duplicate.item.get("title") or payload.title)
                            msg = f"检测到与「{target_title}」相似或改期，已放入待确认收件箱"
                            tts = f"已放入待确认，是否更新{target_title}"
                        elif "image_extract" in decision.reasons:
                            msg = f"图片识别结果「{payload.title}」已放入待确认收件箱，请核对日期/剂量后上屏"
                            tts = f"图片已识别，请核对后上屏"
                        elif "medical_dosage" in decision.reasons:
                            msg = f"涉及用药剂量「{payload.title}」，已放入待确认收件箱，请核对后上屏"
                            tts = f"涉及用药，已放待确认"
                        else:
                            msg = f"「{payload.title}」已放入待确认收件箱，请核对后上屏"
                            tts = f"已放入待确认，请核对"
                        return ExecutionResult(
                            response=IngestResponse(
                                intent="pending_review",
                                message=msg,
                                needs_review=True,
                                pending_action=pending,
                            ),
                            reply=clip_tts(tts, limit=40),
                        )
                record = self.items.create_item(
                    payload,
                    undo_scope=undo_scope,
                    source_raw=raw_text,
                    source_image=source_image,
                    source_channel=source,
                )
            except (ValidationError, ValueError) as exc:
                logger.warning("创建事项校验失败: %s", exc)
                return ExecutionResult(
                    response=IngestResponse(
                        intent="ambiguous",
                        message="事项信息不完整，请补充日期或标题。",
                    ),
                    reply="事项信息不完整，请补一句",
                )
            suffix = "，已开启多次计次" if record.get("keep_active_on_complete") else ""
            reply = clip_tts(
                action.tts_reply or f"已记下{record['title']}{suffix}", limit=40
            )
            return ExecutionResult(
                response=IngestResponse(
                    intent="create",
                    message=reply,
                    item=self.items.to_schema(record),
                ),
                reply=reply,
            )

        if action.intent in ("complete_once", "delete_rule"):
            target = action
            if action.intent == "delete_rule" and not any(
                word in raw_text for word in DELETE_WORDS
            ):
                target = action.model_copy(update={"intent": "complete_once"})
            matches = self._fallback_target(target, raw_text, active_rows)
            if len(matches) > 1:
                titles = [str(row.get("title") or "") for row in matches[:5]]
                return ExecutionResult(
                    response=IngestResponse(
                        intent="ambiguous",
                        message="找到多条，请说完整标题",
                        candidates=titles,
                    ),
                    reply="找到多条，请说完整标题",
                )
            if not matches:
                return ExecutionResult(
                    response=IngestResponse(
                        intent="not_found",
                        message="没找到对应事项",
                        candidates=action.candidates,
                    ),
                    reply="没找到对应事项",
                )
            item = matches[0]
            title = str(item.get("title") or "")
            if target.intent == "delete_rule":
                updated = self.items.archive_item(
                    str(item["id"]), undo_scope=undo_scope
                )
                if updated is None:
                    message, intent = "没找到对应事项", "not_found"
                else:
                    message, intent = f"已删除{title}的重复规则", "delete_rule"
            else:
                completed = self.items.complete_item(
                    str(item["id"]), undo_scope=undo_scope, source=source
                )
                if completed.item.keep_active_on_complete:
                    ts = completed.log.completed_at if completed.log else ""
                    hhmm = ts[11:16] if len(ts) >= 16 else ""
                    count = completed.item.today_count
                    message = f"已记下{hhmm}{title}，今天第{count}次"
                else:
                    message = f"已完成{title}"
                intent = "complete_once"
                updated = completed.item.model_dump()
            reply = clip_tts(
                message
                if (
                    target.intent == "complete_once"
                    and updated
                    and updated.get("keep_active_on_complete")
                )
                else (action.tts_reply or message)
            )
            return ExecutionResult(
                response=IngestResponse(
                    intent=intent,
                    message=message,
                    item=self.items.to_schema(updated) if updated else None,
                ),
                reply=reply,
            )

        if action.intent == "ambiguous":
            message = action.tts_reply or "找到多条，请说完整标题"
            candidates = action.candidates
            if not candidates:
                matches = match_target_items(raw_text, active_rows)
                candidates = [str(row.get("title") or "") for row in matches[:5]]
            return ExecutionResult(
                response=IngestResponse(
                    intent="ambiguous",
                    message=message,
                    candidates=candidates,
                ),
                reply=message,
            )

        message = action.tts_reply or "没找到对应事项"
        return ExecutionResult(
            response=IngestResponse(
                intent="not_found",
                message=message,
                candidates=action.candidates,
            ),
            reply=message,
        )

    def _answer_query(
        self,
        action: VoiceAction,
        raw_text: str,
        active_rows: list[dict[str, Any]],
    ) -> str:
        now = now_local()
        today = local_date(now)
        kind = action.query_kind or "item_status"

        if kind == "weather":
            if self.weather is None:
                return "还没开启天气服务"
            snap = self.weather.get_snapshot(now)
            if not snap.get("available"):
                return "暂时还没有天气缓存"
            alert = snap.get("morning_alert")
            if alert and alert.get("title"):
                return str(alert["title"])
            cond = str(snap.get("weather") or "天气未知")
            t_min = snap.get("temp_min")
            t_max = snap.get("temp_max")
            if t_min is not None and t_max is not None:
                base = f"今天{cond}，{int(round(t_min))}到{int(round(t_max))}度"
            else:
                temp = snap.get("temperature")
                base = f"当前{cond}，{int(round(temp))}度" if temp is not None else f"当前{cond}"
            if any(w in cond for w in ("雨", "雪")):
                return f"{base}，记得带伞"
            return base

        if kind == "next_holiday":
            meta = day_calendar_meta(today)
            parts: list[str] = []
            if meta.get("badge") == "班":
                parts.append(f"今天是{meta.get('holiday_name') or '法定'}调休上班")
            elif meta.get("badge") == "休":
                parts.append(f"今天是{meta.get('holiday_name') or '法定节假日'}休息")
            term = upcoming_solar_term(today)
            if term and term.get("days_away") == 0:
                parts.append(f"今天{term['name']}")
            elif term and int(term["days_away"]) <= 7:
                parts.append(f"{term['days_away']}天后{term['name']}")
            next_h = next_holiday_info(today) if meta.get("badge") != "休" else None
            if next_h and int(next_h["days_away"]) > 0:
                parts.append(f"距{next_h['name']}还有{next_h['days_away']}天")
            return "，".join(parts) if parts else "近期没有法定节假日"

        if kind == "today_agenda":
            board = self.items.board()
            today_events = [
                e for e in board.events if e.due_at and e.due_at[:10] == today.isoformat()
            ]
            if not today_events:
                if board.completed_today:
                    return f"今天待办已全部完成，共记录了{len(board.completed_today)}项"
                return "今天没有待办安排"
            first = today_events[0]
            hhmm = first.due_at[11:16] if first.due_at and len(first.due_at) >= 16 else ""
            time_part = f"{hhmm.replace(':', '点')}" if hhmm else ""
            return f"今天还有{len(today_events)}件事，下一件{time_part}{first.title}"

        # item_status: 同时查今日留痕与活跃事项，避免单次完成后的项查不到
        phrase = action.query_target or raw_text
        today_logs = self.items.list_logs(target_date=today)
        all_items = self.items.repository.list_items(include_done=True, include_archived=False)
        matched_items = match_target_items(phrase, all_items)
        matched_logs = [
            log for log in today_logs if phrase and (phrase in log.item_title or log.item_title in phrase)
        ]

        if not matched_items and not matched_logs:
            # 模糊兜底：去掉空格标点后再查
            norm_phrase = re.sub(r"\s+", "", phrase)
            matched_logs = [
                log
                for log in today_logs
                if norm_phrase
                and (norm_phrase in log.item_title or log.item_title in norm_phrase)
            ]

        if matched_items:
            target = matched_items[0]
            item_id = str(target["id"])
            title = str(target["title"])
            item_logs = [log for log in today_logs if log.item_id == item_id]
            if bool(target.get("keep_active_on_complete")):
                if item_logs:
                    latest = item_logs[0]
                    hhmm = latest.completed_at[11:16] if len(latest.completed_at) >= 16 else ""
                    return f"{title}今天已记{len(item_logs)}次，上次{hhmm}"
                return f"{title}今天还没记录"
            if item_logs:
                latest = item_logs[0]
                hhmm = latest.completed_at[11:16] if len(latest.completed_at) >= 16 else ""
                return f"{title}今天{hhmm}已完成"
            return f"{title}今天还没完成"

        if matched_logs:
            latest = matched_logs[0]
            hhmm = latest.completed_at[11:16] if len(latest.completed_at) >= 16 else ""
            if len(matched_logs) > 1:
                return f"{latest.item_title}今天已记{len(matched_logs)}次，上次{hhmm}"
            return f"{latest.item_title}今天{hhmm}已完成"

        return f"没找到{phrase}的记录"

