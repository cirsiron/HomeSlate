from __future__ import annotations

from app.plugins.base import PluginHost, PluginManifest, PluginPreset
from app.plugins.builtins import BUILTIN_PLUGINS, PLUGIN_PRESETS

__all__ = [
    "BUILTIN_PLUGINS",
    "PLUGIN_PRESETS",
    "PluginHost",
    "PluginManifest",
    "PluginPreset",
]
