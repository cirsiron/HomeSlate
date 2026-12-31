from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)


class SongloftClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def configured(self) -> bool:
        return bool(self.settings.songloft_base_url and self.settings.songloft_token)

    def _url(self, path: str) -> str:
        return f"{self.settings.songloft_base_url.rstrip('/')}/{path.lstrip('/')}"

    def _headers(self) -> dict[str, str]:
        token = self.settings.songloft_token or ""
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    async def _get_devices(self) -> list[dict[str, Any]]:
        if not self.configured:
            return []
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(
                self._url(self.settings.songloft_health_path),
                headers=self._headers(),
            )
            response.raise_for_status()
            payload = response.json()
        if not payload.get("success", False):
            raise RuntimeError(payload.get("error") or "Songloft 返回失败")
        data = payload.get("data") or []
        return data if isinstance(data, list) else []

    async def _resolve_default_target(self) -> tuple[str | None, str | None]:
        account_id = self.settings.songloft_account_id
        device_id = self.settings.songloft_device_id
        if account_id and device_id:
            return account_id, device_id
        try:
            accounts = await self._get_devices()
        except Exception as exc:
            logger.warning("Songloft 设备列表获取失败: %s", exc)
            return account_id, device_id
        for account in accounts:
            candidate_account = account.get("account_id") or account.get("id")
            devices = account.get("devices") or []
            if not candidate_account or not devices:
                continue
            last_selected = account.get("last_selected_device_id")
            chosen = next(
                (
                    device
                    for device in devices
                    if isinstance(device, dict)
                    and str(device.get("device_id") or device.get("did"))
                    == str(last_selected)
                ),
                devices[0] if isinstance(devices[0], dict) else None,
            )
            if chosen is None:
                continue
            candidate_device = chosen.get("device_id") or chosen.get("did")
            if candidate_device:
                return account_id or str(candidate_account), device_id or str(candidate_device)
        return account_id, device_id

    async def send_tts(
        self,
        text: str,
        *,
        account_id: str | None = None,
        device_id: str | None = None,
    ) -> bool:
        if not self.configured:
            logger.info("Songloft 未配置 Token，跳过 TTS")
            return False
        text = text.strip()
        if not text:
            return False
        target_account = account_id or self.settings.songloft_account_id
        target_device = device_id or self.settings.songloft_device_id
        if not target_account or not target_device:
            resolved_account, resolved_device = await self._resolve_default_target()
            target_account = target_account or resolved_account
            target_device = target_device or resolved_device
        if not target_account or not target_device:
            logger.warning("Songloft TTS 缺少 account_id 或 device_id")
            return False
        payload = {
            "account_id": target_account,
            "device_id": target_device,
            "text": text,
        }
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                response = await client.post(
                    self._url(self.settings.songloft_tts_path),
                    headers=self._headers(),
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
            return bool(data.get("success", True))
        except Exception as exc:
            logger.warning("Songloft TTS 调用失败: %s", exc)
            return False

    async def health_check(self) -> tuple[bool, str]:
        if not self.configured:
            return False, "未配置 SONGLOFT_TOKEN"
        try:
            accounts = await self._get_devices()
        except Exception as exc:
            return False, f"Songloft 接口异常: {exc}"
        device_count = sum(
            len(account.get("devices") or [])
            for account in accounts
            if isinstance(account, dict)
        )
        if device_count == 0:
            return False, "未发现可用小爱设备，请检查小米登录态"
        return True, f"Songloft 正常，在线设备 {device_count} 台"

    async def list_webhooks(self) -> list[dict[str, Any]]:
        if not self.configured:
            return []
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(
                self._url(self.settings.songloft_webhook_path),
                headers=self._headers(),
            )
            response.raise_for_status()
            payload = response.json()
        if isinstance(payload, dict) and payload.get("success") is False:
            raise RuntimeError(payload.get("error") or "Songloft Webhook 查询失败")
        data = payload.get("data") if isinstance(payload, dict) else payload
        if isinstance(data, list):
            return [entry for entry in data if isinstance(entry, dict)]
        if isinstance(data, dict) and isinstance(data.get("webhooks"), list):
            return [entry for entry in data["webhooks"] if isinstance(entry, dict)]
        return []

    async def register_webhook(
        self, url: str, name: str = "HomeSlate"
    ) -> tuple[bool, dict[str, Any] | None]:
        """Register webhook idempotently. Returns (already_exists, webhook)."""
        if not self.configured:
            raise RuntimeError("未配置 SONGLOFT_TOKEN")
        existing = await self.list_webhooks()
        target = url.strip().rstrip("/")
        for entry in existing:
            entry_url = str(entry.get("url") or "").strip().rstrip("/")
            if entry_url == target:
                return True, entry
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.post(
                self._url(self.settings.songloft_webhook_path),
                headers=self._headers(),
                json={"url": url.strip(), "name": name.strip() or "HomeSlate"},
            )
            response.raise_for_status()
            payload = response.json()
        if isinstance(payload, dict) and payload.get("success") is False:
            raise RuntimeError(payload.get("error") or "Songloft Webhook 注册失败")
        data = payload.get("data") if isinstance(payload, dict) else payload
        return False, data if isinstance(data, dict) else {"url": url.strip(), "name": name.strip()}

