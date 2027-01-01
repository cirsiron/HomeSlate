from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import Settings
from app.services.voice import LLMUnavailableError, VoiceService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FeishuIncoming:
    message_id: str
    message_type: str
    chat_id: str
    text: str
    image_key: str | None


def _collect_text(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            parts.extend(_collect_text(item))
        return parts
    if isinstance(value, dict):
        parts: list[str] = []
        if isinstance(value.get("text"), str):
            parts.append(value["text"])
        if "content" in value:
            parts.extend(_collect_text(value["content"]))
        return parts
    return []


def parse_feishu_event(payload: dict[str, Any]) -> FeishuIncoming | None:
    event = payload.get("event") if isinstance(payload.get("event"), dict) else payload
    if not isinstance(event, dict):
        return None
    sender = event.get("sender") if isinstance(event.get("sender"), dict) else {}
    if sender.get("sender_type") == "app":
        return None
    message = event.get("message")
    if not isinstance(message, dict):
        return None
    message_id = str(message.get("message_id") or "").strip()
    if not message_id:
        return None
    message_type = str(message.get("message_type") or "")
    chat_id = str(message.get("chat_id") or "")
    content_raw = message.get("content")
    content: Any = content_raw
    if isinstance(content_raw, str):
        try:
            content = json.loads(content_raw)
        except json.JSONDecodeError:
            content = {"text": content_raw}
    if not isinstance(content, dict):
        content = {}
    image_key = content.get("image_key") if message_type == "image" else None
    text_parts = _collect_text(content)
    text = " ".join(part.strip() for part in text_parts if part.strip())
    text = re.sub(r"@_user_\d+\s*", "", text).strip()
    if not text and not image_key:
        return None
    return FeishuIncoming(
        message_id=message_id,
        message_type=message_type,
        chat_id=chat_id,
        text=text.strip(),
        image_key=str(image_key) if image_key else None,
    )


class FeishuBotService:
    def __init__(self, settings: Settings, voice: VoiceService) -> None:
        self.settings = settings
        self.voice = voice
        self.running = False
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._client: Any = None
        self._seen: dict[str, float] = {}
        self._seen_lock = threading.Lock()

    def start(self) -> bool:
        if not self.settings.feishu_enabled:
            return False
        if not self.settings.feishu_app_id or not self.settings.feishu_app_secret:
            logger.warning("飞书机器人已启用，但缺少 FEISHU_APP_ID 或 FEISHU_APP_SECRET")
            return False
        if self.running:
            return True
        try:
            import lark_oapi as lark
        except ImportError:
            logger.warning("未安装 lark-oapi，请执行 uv sync --extra feishu")
            return False
        self._loop = asyncio.get_running_loop()
        self._client = (
            lark.Client.builder()
            .app_id(self.settings.feishu_app_id)
            .app_secret(self.settings.feishu_app_secret)
            .domain(self.settings.feishu_domain)
            .log_level(lark.LogLevel.WARNING)
            .build()
        )

        def on_message(data: Any) -> None:
            try:
                payload = json.loads(lark.JSON.marshal(data))
                self.handle_event_payload(payload)
            except Exception as exc:
                logger.warning("飞书消息事件处理失败: %s", exc)

        event_handler = (
            lark.EventDispatcherHandler.builder("", "")
            .register_p2_im_message_receive_v1(on_message)
            .build()
        )
        ws_client = lark.ws.Client(
            self.settings.feishu_app_id,
            self.settings.feishu_app_secret,
            event_handler=event_handler,
            log_level=lark.LogLevel.WARNING,
            domain=self.settings.feishu_domain,
        )

        def run_ws() -> None:
            try:
                ws_client.start()
            except Exception as exc:
                logger.warning("飞书长连接退出: %s", exc)
                self.running = False

        self._thread = threading.Thread(target=run_ws, name="homeslate-feishu", daemon=True)
        self._thread.start()
        self.running = True
        logger.info("飞书长连接已启动")
        return True

    def _claim_message(self, message_id: str) -> bool:
        now = time.monotonic()
        with self._seen_lock:
            expired = [
                key for key, seen_at in self._seen.items() if now - seen_at > 900
            ]
            for key in expired:
                self._seen.pop(key, None)
            if message_id in self._seen:
                return False
            self._seen[message_id] = now
            return True

    def handle_event_payload(self, payload: dict[str, Any]) -> bool:
        incoming = parse_feishu_event(payload)
        if incoming is None or not self._claim_message(incoming.message_id):
            return False
        if self._loop is None or not self._loop.is_running():
            logger.warning("飞书事件到达时主事件循环未运行")
            return False
        asyncio.run_coroutine_threadsafe(self.process_incoming(incoming), self._loop)
        return True

    async def process_incoming(self, incoming: FeishuIncoming) -> None:
        image_path: Path | None = None
        try:
            if incoming.image_key:
                image_path = await asyncio.to_thread(
                    self._download_image, incoming.message_id, incoming.image_key
                )
            result = await self.voice.ingest_text(
                incoming.text, image_path=image_path, source="feishu"
            )
            await asyncio.to_thread(
                self._reply, incoming.message_id, result.message
            )
        except LLMUnavailableError:
            if image_path is not None:
                image_path.unlink(missing_ok=True)
            await asyncio.to_thread(
                self._reply,
                incoming.message_id,
                "图片识别需要先配置多模态模型。",
            )
        except Exception as exc:
            if image_path is not None:
                image_path.unlink(missing_ok=True)
            logger.warning("飞书消息处理失败: %s", exc)
            await asyncio.to_thread(
                self._reply,
                incoming.message_id,
                "处理失败，请稍后再试。",
            )

    def _download_image(self, message_id: str, image_key: str) -> Path:
        from lark_oapi.api.im.v1 import GetMessageResourceRequest

        request = (
            GetMessageResourceRequest.builder()
            .message_id(message_id)
            .file_key(image_key)
            .type("image")
            .build()
        )
        response = self._client.im.v1.message_resource.get(request)
        if not getattr(response, "success", lambda: False)():
            raise RuntimeError(getattr(response, "msg", "下载图片失败"))
        suffix = Path(getattr(response, "file_name", "") or "").suffix.lower()
        if suffix not in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic"}:
            suffix = ".jpg"
        path = self.settings.uploads_dir / f"{uuid.uuid4().hex}{suffix}"
        path.parent.mkdir(parents=True, exist_ok=True)
        data = response.file.read() if response.file else b""
        if not data:
            raise RuntimeError("飞书图片为空")
        path.write_bytes(data)
        return path

    def _reply(self, message_id: str, text: str) -> None:
        from lark_oapi.api.im.v1 import ReplyMessageRequest, ReplyMessageRequestBody

        body = (
            ReplyMessageRequestBody.builder()
            .msg_type("text")
            .content(json.dumps({"text": text}, ensure_ascii=False))
            .build()
        )
        request = (
            ReplyMessageRequest.builder()
            .message_id(message_id)
            .request_body(body)
            .build()
        )
        response = self._client.im.v1.message.reply(request)
        if not response.success():
            logger.warning(
                "飞书回复失败 code=%s msg=%s", response.code, response.msg
            )

