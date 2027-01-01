from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any


@dataclass
class UndoEntry:
    token: str
    scope: str
    kind: str
    item_id: str
    snapshot: dict[str, Any] | None
    expires_at: float
    log_id: str | None = None


class UndoService:
    def __init__(self, *, ttl_seconds: int = 600, max_entries: int = 200) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._entries: dict[str, UndoEntry] = {}
        self._scope_stacks: dict[str, list[str]] = {}
        self._lock = threading.Lock()

    def push(
        self,
        *,
        scope: str,
        kind: str,
        item_id: str,
        snapshot: dict[str, Any] | None = None,
        log_id: str | None = None,
    ) -> str:
        token = secrets.token_urlsafe(9)
        entry = UndoEntry(
            token=token,
            scope=scope,
            kind=kind,
            item_id=item_id,
            snapshot=snapshot,
            expires_at=time.monotonic() + self.ttl_seconds,
            log_id=log_id,
        )
        with self._lock:
            self._purge_expired_locked()
            self._entries[token] = entry
            self._scope_stacks.setdefault(scope, []).append(token)
            self._trim_locked()
        return token

    def pop_scope(self, scope: str) -> UndoEntry | None:
        with self._lock:
            self._purge_expired_locked()
            stack = self._scope_stacks.get(scope, [])
            while stack:
                token = stack.pop()
                entry = self._entries.pop(token, None)
                if entry is not None:
                    return entry
            return None

    def consume(self, token: str) -> UndoEntry | None:
        with self._lock:
            self._purge_expired_locked()
            entry = self._entries.pop(token, None)
            if entry is None:
                return None
            stack = self._scope_stacks.get(entry.scope)
            if stack and token in stack:
                stack.remove(token)
            return entry

    def _purge_expired_locked(self) -> None:
        now = time.monotonic()
        expired = [token for token, entry in self._entries.items() if entry.expires_at <= now]
        for token in expired:
            entry = self._entries.pop(token)
            stack = self._scope_stacks.get(entry.scope)
            if stack and token in stack:
                stack.remove(token)

    def _trim_locked(self) -> None:
        while len(self._entries) > self.max_entries:
            oldest_token = next(iter(self._entries))
            entry = self._entries.pop(oldest_token)
            stack = self._scope_stacks.get(entry.scope)
            if stack and oldest_token in stack:
                stack.remove(oldest_token)

