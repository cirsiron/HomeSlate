from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Any

from app.config import Settings
from app.domain.countdown import annotate_countdown
from app.domain.lunar_dates import day_calendar_meta, solar_to_lunar, upcoming_solar_term
from app.domain.recurrence import next_due_datetime
from app.repository import ItemRepository
from app.schemas import (
    BoardResponse,
    CompleteResponse,
    CompletionLogCreate,
    CompletionLogOut,
    CompletionLogUpdate,
    CompletionSource,
    DayCalendarInfo,
    ItemCreate,
    ItemOut,
    ItemUpdate,
    PendingActionOut,
    PendingApproveResponse,
    PendingDiffFieldOut,
    SolarTermInfo,
)
from app.services.events import EventBroker
from app.services.review_gate import compute_diff
from app.services.undo import UndoEntry, UndoService
from app.time_utils import iso_datetime, local_date, now_local, parse_datetime


class ItemNotFoundError(LookupError):
    pass


class LogNotFoundError(LookupError):
    pass


class InvalidItemStateError(ValueError):
    pass


class ItemService:
    def __init__(
        self,
        repository: ItemRepository,
        broker: EventBroker,
        undo: UndoService,
        settings: Settings,
        *,
        plugins: Any | None = None,
        meal_plan: Any | None = None,
        kid_chores: Any | None = None,
        ics_import: Any | None = None,
    ) -> None:
        self.repository = repository
        self.broker = broker
        self.undo = undo
        self.settings = settings
        self.plugins = plugins
        self.meal_plan = meal_plan
        self.kid_chores = kid_chores
        self.ics_import = ics_import

    def create_item(
        self,
        payload: ItemCreate,
        *,
        undo_scope: str | None = None,
        source_raw: str | None = None,
        source_image: str | None = None,
        source_channel: str | None = None,
    ) -> dict[str, Any]:
        data = self._normalize_for_storage(payload)
        now = now_local()
        created_at = iso_datetime(now)
        record: dict[str, Any] = {
            "id": uuid.uuid4().hex,
            "type": data["type"],
            "title": data["title"],
            "due_at": data["due_at"],
            "remind_at": data["remind_at"],
            "recurrence_type": data["recurrence_type"],
            "recurrence_val": data["recurrence_val"],
            "is_lunar": int(data["is_lunar"]),
            "countdown_mode": data["countdown_mode"],
            "remind_before_days": data["remind_before_days"],
            "keep_active_on_complete": int(bool(data["keep_active_on_complete"])),
            "status": "active",
            "source_raw": source_raw if source_raw is not None else data["source_raw"],
            "source_image": source_image,
            "source_channel": source_channel,
            "created_at": created_at,
            "updated_at": created_at,
            "completed_at": None,
            "archived_at": None,
            "remind_notified_at": None,
        }
        self.repository.insert(record)
        if undo_scope:
            self.undo.push(scope=undo_scope, kind="created", item_id=record["id"])
        self.broker.publish()
        return record

    def get_item(self, item_id: str) -> dict[str, Any]:
        item = self.repository.get(item_id)
        if item is None:
            raise ItemNotFoundError(item_id)
        return item

    def update_item(self, item_id: str, payload: ItemUpdate) -> dict[str, Any]:
        existing = self.get_item(item_id)
        patch = payload.model_dump(exclude_unset=True)
        status = patch.pop("status", None)
        merged = {**existing, **patch}
        merged["is_lunar"] = bool(merged.get("is_lunar"))
        merged["keep_active_on_complete"] = bool(merged.get("keep_active_on_complete"))
        if patch.get("recurrence_type") == "none":
            merged["recurrence_val"] = None
        normalized = self._normalize_for_storage(ItemCreate(**merged))
        now_text = iso_datetime(now_local()) or ""
        changes = {
            **normalized,
            "is_lunar": int(normalized["is_lunar"]),
            "keep_active_on_complete": int(bool(normalized["keep_active_on_complete"])),
            "updated_at": now_text,
        }
        prev_status = existing.get("status")
        if status is not None:
            changes["status"] = status
            if status == "done":
                changes["completed_at"] = now_text
            elif status == "active":
                changes["completed_at"] = None
            else:
                changes["completed_at"] = existing.get("completed_at")
            changes["archived_at"] = now_text if status == "archived" else None
        updated = self.repository.update(item_id, changes)
        if updated is None:
            raise ItemNotFoundError(item_id)
        if status == "done" and prev_status != "done":
            self.repository.insert_log(
                {
                    "id": uuid.uuid4().hex,
                    "item_id": item_id,
                    "item_title": updated["title"],
                    "item_type": updated["type"],
                    "completed_at": now_text,
                    "source": "admin",
                    "reverted_at": None,
                    "note": None,
                }
            )
        elif status == "active" and prev_status == "done":
            today = local_date(now_local())
            for log in self.repository.list_logs(item_id=item_id):
                log_dt = parse_datetime(log.get("completed_at"))
                if log_dt is not None and local_date(log_dt) == today:
                    self.repository.revert_log(log["id"], now_text)
                    break
        self.broker.publish()
        return updated

    def delete_item(self, item_id: str, *, hard: bool = False) -> bool:
        existing = self.get_item(item_id)
        if hard:
            deleted = self.repository.delete(item_id)
        else:
            deleted = (
                self.repository.update(
                    item_id,
                    {
                        "status": "archived",
                        "archived_at": iso_datetime(now_local()),
                        "updated_at": iso_datetime(now_local()),
                    },
                )
                is not None
            )
        if deleted:
            self.broker.publish()
        return deleted and existing is not None

    def archive_item(
        self, item_id: str, *, undo_scope: str | None = None
    ) -> dict[str, Any] | None:
        existing = self.repository.get(item_id)
        if existing is None or existing["status"] == "archived":
            return None
        before = dict(existing)
        updated = self.repository.update(
            item_id,
            {
                "status": "archived",
                "archived_at": iso_datetime(now_local()),
                "updated_at": iso_datetime(now_local()),
            },
        )
        if undo_scope:
            self.undo.push(
                scope=undo_scope,
                kind="updated",
                item_id=item_id,
                snapshot=before,
            )
        self.broker.publish()
        return updated

    def complete_item(
        self,
        item_id: str,
        *,
        undo_scope: str = "tablet",
        source: CompletionSource = "tablet",
        note: str | None = None,
    ) -> CompleteResponse:
        existing = self.get_item(item_id)
        if existing["status"] != "active":
            raise InvalidItemStateError("只有 active 状态的事项可以完成")
        before = dict(existing)
        now = now_local()
        now_text = iso_datetime(now) or ""
        keep_active = bool(existing.get("keep_active_on_complete"))
        changes: dict[str, Any] = {
            "completed_at": now_text,
            "updated_at": now_text,
        }
        if not keep_active:
            changes["status"] = "done"
        updated = self.repository.update(item_id, changes)
        if updated is None:
            raise ItemNotFoundError(item_id)
        cleaned_note = note.strip() if note and note.strip() else None
        log_record: dict[str, Any] = {
            "id": uuid.uuid4().hex,
            "item_id": item_id,
            "item_title": existing["title"],
            "item_type": existing["type"],
            "completed_at": now_text,
            "source": source,
            "reverted_at": None,
            "note": cleaned_note,
        }
        self.repository.insert_log(log_record)
        token = self.undo.push(
            scope=undo_scope,
            kind="updated",
            item_id=item_id,
            snapshot=before,
            log_id=log_record["id"],
        )
        self.broker.publish()
        today_counts, latest_by_item, _ = self._log_stats(local_date(now))
        return CompleteResponse(
            item=self.to_schema(
                updated,
                now=now,
                today_count=today_counts.get(item_id, 0),
                last_completed_at=latest_by_item.get(item_id) or updated.get("completed_at"),
            ),
            undo_token=token,
            log=CompletionLogOut(**log_record),
        )

    def apply_undo_entry(self, entry: UndoEntry) -> dict[str, Any] | None:
        if entry.log_id:
            self.repository.revert_log(entry.log_id, iso_datetime(now_local()) or "")
        if entry.kind == "created":
            self.repository.delete(entry.item_id)
            restored = None
        elif entry.snapshot is not None:
            restored = self.repository.restore_snapshot(entry.snapshot)
        else:
            restored = None
        self.broker.publish()
        return restored

    def undo_token(self, token: str) -> dict[str, Any] | None:
        entry = self.undo.consume(token)
        if entry is None:
            return None
        return self.apply_undo_entry(entry)

    def undo_scope(self, scope: str) -> dict[str, Any] | None:
        entry = self.undo.pop_scope(scope)
        if entry is None:
            return None
        return self.apply_undo_entry(entry)

    def _log_stats(
        self, today: date
    ) -> tuple[dict[str, int], dict[str, str], list[CompletionLogOut]]:
        rows = self.repository.list_logs(include_reverted=False)
        today_counts: dict[str, int] = {}
        latest_by_item: dict[str, str] = {}
        completed_today: list[CompletionLogOut] = []
        for row in rows:
            item_id = str(row["item_id"])
            completed_at = str(row["completed_at"])
            if item_id not in latest_by_item:
                latest_by_item[item_id] = completed_at
            dt = parse_datetime(completed_at)
            if dt is not None and local_date(dt) == today:
                today_counts[item_id] = today_counts.get(item_id, 0) + 1
                completed_today.append(CompletionLogOut(**row))
        return today_counts, latest_by_item, completed_today

    def _sync_item_completed_at(self, item_id: str) -> None:
        item = self.repository.get(item_id)
        if item is None:
            return
        latest = self.repository.latest_active_log_for_item(item_id)
        latest_at = latest["completed_at"] if latest else None
        if bool(item.get("keep_active_on_complete")):
            self.repository.update(
                item_id,
                {
                    "completed_at": latest_at,
                    "updated_at": iso_datetime(now_local()),
                },
            )
        elif latest_at is not None:
            current_dt = parse_datetime(item.get("completed_at"))
            latest_dt = parse_datetime(latest_at)
            if current_dt is None or (latest_dt is not None and latest_dt > current_dt):
                self.repository.update(
                    item_id,
                    {
                        "completed_at": latest_at,
                        "updated_at": iso_datetime(now_local()),
                    },
                )

    def list_logs(
        self,
        *,
        target_date: date | None = None,
        days: int | None = None,
        item_id: str | None = None,
        include_reverted: bool = False,
    ) -> list[CompletionLogOut]:
        rows = self.repository.list_logs(
            item_id=item_id, include_reverted=include_reverted
        )
        now = now_local()
        today = local_date(now)
        filtered: list[CompletionLogOut] = []
        min_date: date | None = None
        if days is not None and days > 0:
            min_date = today - timedelta(days=days - 1)
        for row in rows:
            dt = parse_datetime(row.get("completed_at"))
            if target_date is not None:
                if dt is None or local_date(dt) != target_date:
                    continue
            elif min_date is not None:
                if dt is None or local_date(dt) < min_date:
                    continue
            filtered.append(CompletionLogOut(**row))
        return filtered

    def create_log(self, payload: CompletionLogCreate) -> CompletionLogOut:
        item = self.get_item(payload.item_id)
        now_text = iso_datetime(now_local()) or ""
        completed_at = payload.completed_at or now_text
        record: dict[str, Any] = {
            "id": uuid.uuid4().hex,
            "item_id": item["id"],
            "item_title": item["title"],
            "item_type": item["type"],
            "completed_at": completed_at,
            "source": payload.source,
            "reverted_at": None,
            "note": payload.note,
        }
        self.repository.insert_log(record)
        self._sync_item_completed_at(item["id"])
        self.broker.publish()
        return CompletionLogOut(**record)

    def update_log(self, log_id: str, payload: CompletionLogUpdate) -> CompletionLogOut:
        existing = self.repository.get_log(log_id)
        if existing is None:
            raise LogNotFoundError(log_id)
        patch = payload.model_dump(exclude_unset=True)
        if "completed_at" in patch and patch["completed_at"] is None:
            patch.pop("completed_at")
        updated = self.repository.update_log(log_id, patch)
        if updated is None:
            raise LogNotFoundError(log_id)
        self._sync_item_completed_at(str(existing["item_id"]))
        self.broker.publish()
        return CompletionLogOut(**updated)

    def delete_log(self, log_id: str, *, hard: bool = False) -> bool:
        existing = self.repository.get_log(log_id)
        if existing is None:
            raise LogNotFoundError(log_id)
        if hard:
            deleted = self.repository.delete_log(log_id)
        else:
            deleted = (
                self.repository.revert_log(log_id, iso_datetime(now_local()) or "")
                is not None
            )
            if not deleted and existing.get("reverted_at") is not None:
                deleted = True
        if deleted:
            self._sync_item_completed_at(str(existing["item_id"]))
            self.broker.publish()
        return deleted

    def list_items(
        self,
        *,
        status: str | None = None,
        include_done: bool = False,
        include_archived: bool = False,
        item_type: str | None = None,
    ) -> list[ItemOut]:
        rows = self.repository.list_items(
            status=status,
            include_done=include_done,
            include_archived=include_archived,
            item_type=item_type,
        )
        now = now_local()
        today_counts, latest_by_item, _ = self._log_stats(local_date(now))
        return [
            self.to_schema(
                row,
                now=now,
                today_count=today_counts.get(row["id"], 0),
                last_completed_at=latest_by_item.get(row["id"]) or row.get("completed_at"),
            )
            for row in rows
        ]

    def board(self) -> BoardResponse:
        now = now_local()
        today = local_date(now)
        today_counts, latest_by_item, completed_today = self._log_stats(today)
        rows = self.repository.list_items(status="active")
        items = [
            self.to_schema(
                row,
                now=now,
                today_count=today_counts.get(row["id"], 0),
                last_completed_at=latest_by_item.get(row["id"]) or row.get("completed_at"),
            )
            for row in rows
        ]
        window_start = today
        window_end = today + timedelta(days=6)

        highlights = sorted(
            [item for item in items if item.type == "highlight"],
            key=lambda item: (item.due_at or "", item.created_at),
        )
        countdowns = sorted(
            [item for item in items if item.type == "countdown"],
            key=lambda item: (
                item.days_delta is None,
                item.days_delta if item.days_delta is not None else 999999,
                item.title,
            ),
        )

        events: list[ItemOut] = []
        for item in items:
            if item.type != "event":
                continue
            if item.due_at is None:
                events.append(item)
                continue
            due_dt = parse_datetime(item.due_at)
            if due_dt is None:
                continue
            due_date = local_date(due_dt)
            if due_date < window_start or due_date <= window_end:
                events.append(item)
        events.sort(key=lambda item: (item.due_at is None, item.due_at or "", item.created_at))

        lists = sorted(
            [item for item in items if item.type == "list"],
            key=lambda item: item.created_at,
        )
        enabled_list: list[str] = (
            self.plugins.enabled_ids() if self.plugins is not None else []
        )
        has_plugin = (
            (lambda pid: self.plugins.is_enabled(pid))
            if self.plugins is not None
            else (lambda pid: pid in ("calendar-cn", "care-logs", "weather", "home-moments", "templates"))
        )
        calendar_days = (
            [
                DayCalendarInfo(**day_calendar_meta(window_start + timedelta(days=offset)))
                for offset in range(7)
            ]
            if has_plugin("calendar-cn")
            else []
        )
        term_raw = upcoming_solar_term(today) if has_plugin("calendar-cn") else None
        next_solar_term = SolarTermInfo(**term_raw) if term_raw else None
        today_meal = (
            self.meal_plan.today_meal(today)
            if (self.meal_plan is not None and has_plugin("meal-plan"))
            else None
        )
        meal_plan_week = (
            self.meal_plan.get_week(today)
            if (self.meal_plan is not None and has_plugin("meal-plan"))
            else []
        )
        chores_state = (
            self.kid_chores.get_state()
            if (self.kid_chores is not None and has_plugin("kid-chores"))
            else None
        )
        ext_events = (
            self.ics_import.cached_events()
            if (self.ics_import is not None and has_plugin("ics-import"))
            else []
        )
        return BoardResponse(
            now=iso_datetime(now) or "",
            window_start=window_start.isoformat(),
            window_end=window_end.isoformat(),
            revision=self.broker.revision,
            highlights=highlights,
            countdowns=countdowns,
            events=events,
            lists=lists,
            completed_today=completed_today if has_plugin("care-logs") else [],
            calendar_days=calendar_days,
            next_solar_term=next_solar_term,
            enabled_plugins=enabled_list,
            today_meal=today_meal,
            meal_plan=meal_plan_week,
            kid_chores=chores_state,
            external_events=ext_events,
            pending_count=self.repository.count_pending(),
        )

    def to_schema(
        self,
        row: dict[str, Any],
        *,
        now: datetime | None = None,
        today_count: int | None = None,
        last_completed_at: str | None = None,
    ) -> ItemOut:
        base = dict(row)
        base["is_lunar"] = bool(base.get("is_lunar"))
        base["keep_active_on_complete"] = bool(base.get("keep_active_on_complete"))
        base["is_recurring"] = (base.get("recurrence_type") or "none") != "none"
        if today_count is not None:
            base["today_count"] = today_count
        if last_completed_at is not None:
            base["last_completed_at"] = last_completed_at
        elif base.get("completed_at"):
            base["last_completed_at"] = base["completed_at"]
        annotated = annotate_countdown(base, now or now_local())
        return ItemOut(**annotated)

    def _normalize_for_storage(self, payload: ItemCreate) -> dict[str, Any]:
        data = payload.model_dump()
        due = parse_datetime(data["due_at"])
        remind = parse_datetime(data["remind_at"])
        recurrence_type = data["recurrence_type"]
        recurrence_val = data["recurrence_val"]
        is_lunar = bool(data["is_lunar"])

        if is_lunar and recurrence_type == "yearly" and recurrence_val is None and due is not None:
            _, month, day = solar_to_lunar(due.date())
            recurrence_val = f"{month:02d}-{day:02d}"

        if data["type"] == "countdown" and is_lunar:
            recurrence_type = "yearly"
            if recurrence_val is None and due is not None:
                _, month, day = solar_to_lunar(due.date())
                recurrence_val = f"{month:02d}-{day:02d}"
            if recurrence_val is None:
                raise ValueError("农历纪念日需要公历日期或农历月日")

        temp = {
            **data,
            "recurrence_type": recurrence_type,
            "recurrence_val": recurrence_val,
            "due_at": iso_datetime(due),
            "remind_at": iso_datetime(remind),
        }

        if data["type"] != "countdown" and recurrence_type != "none":
            now = now_local()
            if due is None:
                computed = next_due_datetime(temp, now)
                if computed is None:
                    raise ValueError("重复规则无法计算下一次时间")
                due = computed
            elif due.date() < local_date(now):
                computed = next_due_datetime(temp, now)
                if computed is not None:
                    due = computed

        data.update(
            {
                "due_at": iso_datetime(due),
                "remind_at": iso_datetime(remind),
                "recurrence_type": recurrence_type,
                "recurrence_val": recurrence_val,
                "is_lunar": is_lunar,
            }
        )
        return data

    # --- Pending review inbox & smart dedup resolution ---
    def create_pending_action(
        self,
        *,
        action_kind: str,
        payload: dict[str, Any],
        reasons: list[str],
        risk_level: str,
        target_item_id: str | None = None,
        source_raw: str | None = None,
        source_image: str | None = None,
        source_channel: str = "admin",
    ) -> PendingActionOut:
        import json

        now_text = iso_datetime(now_local()) or ""
        record = {
            "id": uuid.uuid4().hex,
            "action_kind": action_kind,
            "target_item_id": target_item_id,
            "payload_json": json.dumps(payload, ensure_ascii=False),
            "reasons_json": json.dumps(reasons, ensure_ascii=False),
            "risk_level": risk_level,
            "source_raw": source_raw,
            "source_image": source_image,
            "source_channel": source_channel,
            "status": "pending",
            "created_at": now_text,
            "resolved_at": None,
        }
        self.repository.insert_pending(record)
        self.broker.publish("pending_changed")
        return self.to_pending_schema(record)

    def to_pending_schema(self, row: dict[str, Any]) -> PendingActionOut:
        import json

        try:
            payload = json.loads(row.get("payload_json") or "{}")
            if not isinstance(payload, dict):
                payload = {}
        except Exception:
            payload = {}
        try:
            reasons = json.loads(row.get("reasons_json") or "[]")
            if not isinstance(reasons, list):
                reasons = []
        except Exception:
            reasons = []

        target_item: ItemOut | None = None
        diff_items: list[PendingDiffFieldOut] = []
        target_id = row.get("target_item_id")
        if target_id:
            target_row = self.repository.get(str(target_id))
            if target_row is not None:
                target_item = self.to_schema(target_row)
                raw_diffs = compute_diff(target_row, payload)
                diff_items = [
                    PendingDiffFieldOut(field=d.field, before=d.before, after=d.after)
                    for d in raw_diffs
                ]

        return PendingActionOut(
            id=str(row["id"]),
            action_kind=row["action_kind"],
            target_item_id=target_id,
            target_item=target_item,
            payload=payload,
            reasons=[str(r) for r in reasons],
            risk_level=row.get("risk_level") or "medium",
            diff=diff_items,
            source_raw=row.get("source_raw"),
            source_image=row.get("source_image"),
            source_channel=row.get("source_channel") or "admin",
            status=row.get("status") or "pending",
            created_at=str(row["created_at"]),
            resolved_at=row.get("resolved_at"),
        )

    def list_pending_actions(self, *, status: str | None = "pending") -> list[PendingActionOut]:
        rows = self.repository.list_pending(status=status)
        return [self.to_pending_schema(row) for row in rows]

    def approve_pending_action(
        self,
        pending_id: str,
        *,
        mode: str = "apply",
        override_payload: dict[str, Any] | None = None,
    ) -> PendingApproveResponse:
        import json

        row = self.repository.get_pending(pending_id)
        if row is None:
            raise ItemNotFoundError(pending_id)
        if row.get("status") != "pending":
            raise InvalidItemStateError("该待确认事项已处理")

        stored_payload = json.loads(row.get("payload_json") or "{}")
        merged_payload = {**stored_payload, **(override_payload or {})}
        source_raw = row.get("source_raw")
        source_image = row.get("source_image")
        source_channel = row.get("source_channel") or "admin"
        now_text = iso_datetime(now_local()) or ""

        committed_item: ItemOut | None = None
        target_id = row.get("target_item_id")
        final_status = "approved"

        if mode == "apply" and row.get("action_kind") == "update" and target_id:
            existing = self.repository.get(str(target_id))
            if existing is not None:
                patch_fields = {
                    k: v
                    for k, v in merged_payload.items()
                    if k
                    in (
                        "type",
                        "title",
                        "due_at",
                        "remind_at",
                        "recurrence_type",
                        "recurrence_val",
                        "is_lunar",
                        "countdown_mode",
                        "remind_before_days",
                        "keep_active_on_complete",
                    )
                }
                if source_raw is not None:
                    patch_fields["source_raw"] = source_raw
                if source_image is not None:
                    patch_fields["source_image"] = source_image
                patch_fields["source_channel"] = source_channel
                updated = self.update_item(str(target_id), ItemUpdate(**patch_fields))
                committed_item = self.to_schema(updated)
            else:
                mode = "keep_both"

        if committed_item is None:
            if row.get("action_kind") == "delete_rule" and target_id and mode == "apply":
                archived = self.archive_item(str(target_id), undo_scope="admin")
                committed_item = self.to_schema(archived) if archived else None
            else:
                create_fields = {
                    k: v
                    for k, v in merged_payload.items()
                    if k
                    in (
                        "type",
                        "title",
                        "due_at",
                        "remind_at",
                        "recurrence_type",
                        "recurrence_val",
                        "is_lunar",
                        "countdown_mode",
                        "remind_before_days",
                        "keep_active_on_complete",
                    )
                }
                created = self.create_item(
                    ItemCreate(**create_fields),
                    undo_scope="admin",
                    source_raw=source_raw,
                    source_image=source_image,
                    source_channel=source_channel,
                )
                committed_item = self.to_schema(created)
                if mode == "keep_both":
                    final_status = "kept_both"

        updated_pending = self.repository.update_pending(
            pending_id,
            {"status": final_status, "resolved_at": now_text},
        )
        self.broker.publish("pending_changed")
        return PendingApproveResponse(
            ok=True,
            mode=mode,
            item=committed_item,
            pending=self.to_pending_schema(updated_pending or row),
        )

    def dismiss_pending_action(self, pending_id: str) -> PendingActionOut:
        row = self.repository.get_pending(pending_id)
        if row is None:
            raise ItemNotFoundError(pending_id)
        if row.get("status") != "pending":
            raise InvalidItemStateError("该待确认事项已处理")
        now_text = iso_datetime(now_local()) or ""
        updated = self.repository.update_pending(
            pending_id,
            {"status": "dismissed", "resolved_at": now_text},
        )
        self.broker.publish("pending_changed")
        return self.to_pending_schema(updated or row)
