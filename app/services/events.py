from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any


class EventBroker:
    def __init__(self) -> None:
        self.revision = 0
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    def publish(self, event_type: str = "items_changed", **payload: Any) -> int:
        self.revision += 1
        event = {
            "type": event_type,
            "revision": self.revision,
            **payload,
        }
        for queue in tuple(self._subscribers):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                try:
                    queue.put_nowait(event)
                except asyncio.QueueFull:
                    pass
        return self.revision

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=16)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(queue)

    async def listen(self) -> AsyncIterator[dict[str, Any]]:
        queue = self.subscribe()
        try:
            yield {"type": "ready", "revision": self.revision}
            while True:
                yield await queue.get()
        finally:
            self.unsubscribe(queue)

