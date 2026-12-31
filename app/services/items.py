from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from app.config import Settings
from app.domain.countdown import annotate_countdown
from app.domain.lunar_dates import solar_to_lunar
from app.domain.recurrence import next_due_datetime
from app.repository import ItemRepository
from app.schemas import BoardResponse, CompleteResponse, ItemCreate, ItemOut, ItemUpdate
from app.services.events import EventBroker
from app.services.undo import UndoEntry, UndoService
from app.time_utils import iso_datetime, local_date, now_local, parse_datetime


class ItemNotFoundError(LookupError):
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
    ) -> None:
        self.repository = repository
        self.broker = broker
        self.undo = undo
        self.settings = settings

    def create_item(
        self,
        payload: ItemCreate,
        *,
        undo_scope: str | None = None,
        source_raw: str | None = None,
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
            "status": "active",
            "source_raw": source_raw if source_raw is not None else data["source_raw"],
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
        if patch.get("recurrence_type") == "none":
            merged["recurrence_val"] = None
        normalized = self._normalize_for_storage(ItemCreate(**merged))
        changes = {
            **normalized,
            "is_lunar": int(normalized["is_lunar"]),
            "updated_at": iso_datetime(now_local()),
        }
        if status is not None:
            changes["status"] = status
            if status == "done":
                changes["completed_at"] = iso_datetime(now_local())
            elif status == "active":
                changes["completed_at"] = None
            else:
                changes["completed_at"] = existing.get("completed_at")
            changes["archived_at"] = (
                iso_datetime(now_local()) if status == "archived" else None
            )
        updated = self.repository.update(item_id, changes)
        if updated is None:
            raise ItemNotFoundError(item_id)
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
        self, item_id: str, *, undo_scope: str = "tablet"
    ) -> CompleteResponse:
        existing = self.get_item(item_id)
        if existing["status"] != "active":
            raise InvalidItemStateError("只有 active 状态的事项可以完成")
        before = dict(existing)
        now_text = iso_datetime(now_local())
        updated = self.repository.update(
            item_id,
            {
                "status": "done",
                "completed_at": now_text,
                "updated_at": now_text,
            },
        )
        if updated is None:
            raise ItemNotFoundError(item_id)
        token = self.undo.push(
            scope=undo_scope,
            kind="updated",
            item_id=item_id,
            snapshot=before,
        )
        self.broker.publish()
        return CompleteResponse(item=self.to_schema(updated), undo_token=token)

    def apply_undo_entry(self, entry: UndoEntry) -> dict[str, Any] | None:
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
        return [self.to_schema(row, now=now) for row in rows]

    def board(self) -> BoardResponse:
        now = now_local()
        rows = self.repository.list_items(status="active")
        items = [self.to_schema(row, now=now) for row in rows]
        today = local_date(now)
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
        return BoardResponse(
            now=iso_datetime(now) or "",
            window_start=window_start.isoformat(),
            window_end=window_end.isoformat(),
            revision=self.broker.revision,
            highlights=highlights,
            countdowns=countdowns,
            events=events,
            lists=lists,
        )

    def to_schema(self, row: dict[str, Any], *, now: datetime | None = None) -> ItemOut:
        base = dict(row)
        base["is_lunar"] = bool(base.get("is_lunar"))
        base["is_recurring"] = (base.get("recurrence_type") or "none") != "none"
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
