from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Literal

from app.database import Database
from app.services.events import EventBroker

PluginCategory = Literal["locale", "widget", "productivity", "automation", "channel", "family", "calendar"]

ENABLED_PLUGINS_KEY = "enabled_plugins"
PLUGIN_CONFIG_PREFIX = "plugin_config:"


@dataclass(frozen=True)
class PluginManifest:
    id: str
    name_zh: str
    name_en: str
    desc_zh: str
    desc_en: str
    category: PluginCategory
    regions: tuple[str, ...] = ("*",)
    default_enabled: bool = True
    configurable: bool = False
    default_config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self, *, enabled: bool, config: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": self.id,
            "name_zh": self.name_zh,
            "name_en": self.name_en,
            "desc_zh": self.desc_zh,
            "desc_en": self.desc_en,
            "category": self.category,
            "regions": list(self.regions),
            "default_enabled": self.default_enabled,
            "configurable": self.configurable,
            "enabled": enabled,
            "config": config,
        }


@dataclass(frozen=True)
class PluginPreset:
    id: str
    name_zh: str
    name_en: str
    desc_zh: str
    desc_en: str
    enabled_ids: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name_zh": self.name_zh,
            "name_en": self.name_en,
            "desc_zh": self.desc_zh,
            "desc_en": self.desc_en,
            "enabled_ids": list(self.enabled_ids),
        }


class PluginHost:
    """Lightweight microkernel registry storing opt-in plugin state in app_settings."""

    def __init__(
        self,
        database: Database,
        broker: EventBroker,
        manifests: list[PluginManifest],
        presets: list[PluginPreset],
    ) -> None:
        self.database = database
        self.broker = broker
        self._manifests: dict[str, PluginManifest] = {m.id: m for m in manifests}
        self._order: list[str] = [m.id for m in manifests]
        self._presets: dict[str, PluginPreset] = {p.id: p for p in presets}

    def _read_enabled_set(self) -> set[str]:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?",
                (ENABLED_PLUGINS_KEY,),
            ).fetchone()
        if row is None:
            return {pid for pid, m in self._manifests.items() if m.default_enabled}
        try:
            raw = json.loads(row["value"])
            if isinstance(raw, list):
                return {str(pid) for pid in raw if str(pid) in self._manifests}
        except Exception:
            pass
        return {pid for pid, m in self._manifests.items() if m.default_enabled}

    def _write_enabled_set(self, enabled: set[str]) -> list[str]:
        ordered = [pid for pid in self._order if pid in enabled]
        encoded = json.dumps(ordered, ensure_ascii=False)
        with self.database.connection() as conn:
            conn.execute(
                """
                INSERT INTO app_settings(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (ENABLED_PLUGINS_KEY, encoded),
            )
        self.broker.publish("plugins_changed", enabled_plugins=ordered)
        return ordered

    def enabled_ids(self) -> list[str]:
        enabled = self._read_enabled_set()
        return [pid for pid in self._order if pid in enabled]

    def is_enabled(self, plugin_id: str) -> bool:
        if plugin_id not in self._manifests:
            return False
        return plugin_id in self._read_enabled_set()

    def get_config(self, plugin_id: str) -> dict[str, Any]:
        manifest = self._manifests.get(plugin_id)
        base = dict(manifest.default_config) if manifest else {}
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?",
                (f"{PLUGIN_CONFIG_PREFIX}{plugin_id}",),
            ).fetchone()
        if row is None:
            return base
        try:
            raw = json.loads(row["value"])
            if isinstance(raw, dict):
                return {**base, **raw}
        except Exception:
            pass
        return base

    def set_config(self, plugin_id: str, config: dict[str, Any]) -> dict[str, Any]:
        if plugin_id not in self._manifests:
            raise KeyError(plugin_id)
        encoded = json.dumps(config, ensure_ascii=False)
        with self.database.connection() as conn:
            conn.execute(
                """
                INSERT INTO app_settings(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (f"{PLUGIN_CONFIG_PREFIX}{plugin_id}", encoded),
            )
        self.broker.publish("plugins_changed", plugin_id=plugin_id)
        return self.get_config(plugin_id)

    def set_enabled(self, plugin_id: str, enabled: bool) -> dict[str, Any]:
        if plugin_id not in self._manifests:
            raise KeyError(plugin_id)
        current = self._read_enabled_set()
        if enabled:
            current.add(plugin_id)
        else:
            current.discard(plugin_id)
        self._write_enabled_set(current)
        return self._manifests[plugin_id].to_dict(
            enabled=enabled,
            config=self.get_config(plugin_id),
        )

    def apply_preset(self, preset_id: str) -> dict[str, Any]:
        preset = self._presets.get(preset_id)
        if preset is None:
            raise KeyError(preset_id)
        target = {pid for pid in preset.enabled_ids if pid in self._manifests}
        self._write_enabled_set(target)
        return self.list_state()

    def list_state(self) -> dict[str, Any]:
        enabled = self._read_enabled_set()
        return {
            "plugins": [
                self._manifests[pid].to_dict(
                    enabled=pid in enabled,
                    config=self.get_config(pid),
                )
                for pid in self._order
            ],
            "presets": [p.to_dict() for p in self._presets.values()],
            "enabled_plugins": [pid for pid in self._order if pid in enabled],
        }
