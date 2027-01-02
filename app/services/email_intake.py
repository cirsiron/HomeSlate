from __future__ import annotations

import email
import imaplib
import json
import logging
from email.header import decode_header
from typing import Any

from app.database import Database
from app.services.events import EventBroker
from app.time_utils import iso_datetime, now_local

logger = logging.getLogger(__name__)

EMAIL_INTAKE_KEY = "email_intake_config"

DEFAULT_EMAIL_CONFIG: dict[str, Any] = {
    "imap_host": "",
    "imap_port": 993,
    "username": "",
    "password": "",
    "folder": "INBOX",
    "sender_filter": "",
    "last_sync_at": None,
    "last_count": 0,
    "last_error": None,
}


def _decode_mime(raw: str | None) -> str:
    if not raw:
        return ""
    parts = decode_header(raw)
    out: list[str] = []
    for content, charset in parts:
        if isinstance(content, bytes):
            try:
                out.append(content.decode(charset or "utf-8", errors="replace"))
            except Exception:
                out.append(content.decode("utf-8", errors="replace"))
        else:
            out.append(str(content))
    return "".join(out).strip()


def _extract_body(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    return payload.decode(charset, errors="replace").strip()
        return ""
    payload = msg.get_payload(decode=True)
    if not payload:
        return ""
    charset = msg.get_content_charset() or "utf-8"
    return payload.decode(charset, errors="replace").strip()


class EmailIntakeService:
    """Strictly read-only IMAP email intake forwarding notices into Pending Inbox."""

    def __init__(self, database: Database, broker: EventBroker) -> None:
        self.database = database
        self.broker = broker

    def _raw_config(self) -> dict[str, Any]:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?",
                (EMAIL_INTAKE_KEY,),
            ).fetchone()
        if row is None:
            return dict(DEFAULT_EMAIL_CONFIG)
        try:
            stored = json.loads(row["value"])
            if isinstance(stored, dict):
                return {**DEFAULT_EMAIL_CONFIG, **stored}
        except Exception:
            pass
        return dict(DEFAULT_EMAIL_CONFIG)

    def _write_config(self, cfg: dict[str, Any]) -> None:
        with self.database.connection() as conn:
            conn.execute(
                """
                INSERT INTO app_settings(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (EMAIL_INTAKE_KEY, json.dumps(cfg, ensure_ascii=False)),
            )

    def public_config(self) -> dict[str, Any]:
        cfg = self._raw_config()
        return {
            "imap_host": cfg.get("imap_host") or "",
            "imap_port": int(cfg.get("imap_port") or 993),
            "username": cfg.get("username") or "",
            "has_password": bool(cfg.get("password")),
            "folder": cfg.get("folder") or "INBOX",
            "sender_filter": cfg.get("sender_filter") or "",
            "last_sync_at": cfg.get("last_sync_at"),
            "last_count": int(cfg.get("last_count") or 0),
            "last_error": cfg.get("last_error"),
        }

    def save_config(self, updates: dict[str, Any]) -> dict[str, Any]:
        cfg = self._raw_config()
        for key in ("imap_host", "username", "folder", "sender_filter"):
            if key in updates and updates[key] is not None:
                cfg[key] = str(updates[key]).strip()
        if "imap_port" in updates and updates["imap_port"] is not None:
            port = int(updates["imap_port"])
            if not 1 <= port <= 65535:
                raise ValueError("IMAP 端口必须在 1-65535 之间")
            cfg["imap_port"] = port
        if "password" in updates and updates["password"]:
            cfg["password"] = str(updates["password"])
        self._write_config(cfg)
        self.broker.publish("plugins_changed", plugin_id="email-intake")
        return self.public_config()

    def fetch_recent_messages(self, *, limit: int = 5) -> list[dict[str, str]]:
        cfg = self._raw_config()
        host = str(cfg.get("imap_host") or "").strip()
        username = str(cfg.get("username") or "").strip()
        password = str(cfg.get("password") or "")
        if not host or not username or not password:
            raise ValueError("请先填写 IMAP 服务器、邮箱账号与授权码/密码")
        port = int(cfg.get("imap_port") or 993)
        folder = str(cfg.get("folder") or "INBOX")
        sender_filter = str(cfg.get("sender_filter") or "").strip().lower()

        messages: list[dict[str, str]] = []
        with imaplib.IMAP4_SSL(host, port) as client:
            client.login(username, password)
            # Strictly read-only: never modifies seen flags or deletes emails
            client.select(folder, readonly=True)
            status, data = client.search(None, "UNSEEN")
            if status != "OK" or not data or not data[0]:
                return []
            ids = data[0].split()[-limit:]
            for msg_id in reversed(ids):
                f_status, f_data = client.fetch(msg_id, "(RFC822)")
                if f_status != "OK" or not f_data or not isinstance(f_data[0], tuple):
                    continue
                parsed = email.message_from_bytes(f_data[0][1])
                sender = _decode_mime(parsed.get("From"))
                if sender_filter and sender_filter not in sender.lower():
                    continue
                subject = _decode_mime(parsed.get("Subject")) or "(无主题)"
                body = _extract_body(parsed)[:1500]
                messages.append(
                    {
                        "subject": subject,
                        "sender": sender,
                        "body": body,
                    }
                )
        return messages

    def record_sync_result(self, *, count: int, error: str | None = None) -> dict[str, Any]:
        cfg = self._raw_config()
        cfg["last_sync_at"] = iso_datetime(now_local())
        cfg["last_count"] = count
        cfg["last_error"] = error
        self._write_config(cfg)
        return self.public_config()
