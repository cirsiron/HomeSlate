from __future__ import annotations

import re
from dataclasses import dataclass

_STATION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("菜鸟驿站", re.compile(r"菜鸟(?:驿站|裹裹)?")),
    ("丰巢快递柜", re.compile(r"丰巢(?:快递柜|柜)?")),
    ("兔喜生活", re.compile(r"兔喜(?:生活|快递|驿站)?")),
    ("妈妈驿站", re.compile(r"妈妈驿站")),
    ("近邻宝", re.compile(r"近邻宝")),
    ("京东快递", re.compile(r"京东(?:快递|驿站)?")),
    ("顺丰快递", re.compile(r"顺丰(?:速运|快递)?")),
    ("邮政驿站", re.compile(r"邮政|邮局|中邮")),
    ("快递柜", re.compile(r"快递柜|智能柜|驿站|代收点")),
)

_PARCEL_CUE_RE = re.compile(r"(取件码|提货码|取货码|取件|凭码|开箱码|快递已到|包裹已到|菜鸟驿站|丰巢|兔喜|妈妈驿站|近邻宝)")

# Supports common formats like "12-3-4567", "A-02-18", "3-204", "683912"
_CODE_AFTER_CUE_RE = re.compile(
    r"(?:取件码|提货码|取货码|取件|凭码|开箱码|取货|密码)[^\w]{0,6}([A-Za-z0-9](?:[A-Za-z0-9-]{2,14}[A-Za-z0-9]))"
)
_DASHED_CODE_RE = re.compile(r"\b([A-Za-z0-9]{1,4}-[A-Za-z0-9]{1,4}(?:-[A-Za-z0-9]{1,6})?)\b")


@dataclass(frozen=True)
class ParcelInfo:
    code: str
    station: str
    title: str


def parse_parcel_code(text: str) -> ParcelInfo | None:
    cleaned = text.strip()
    if not cleaned or not _PARCEL_CUE_RE.search(cleaned):
        return None

    code: str | None = None
    cue_match = _CODE_AFTER_CUE_RE.search(cleaned)
    if cue_match:
        candidate = cue_match.group(1).strip("-")
        if any(ch.isdigit() for ch in candidate):
            code = candidate.upper() if any(ch.isalpha() for ch in candidate) else candidate

    if code is None:
        dash_match = _DASHED_CODE_RE.search(cleaned)
        if dash_match and any(ch.isdigit() for ch in dash_match.group(1)):
            raw_code = dash_match.group(1)
            code = raw_code.upper() if any(ch.isalpha() for ch in raw_code) else raw_code

    if not code or len(code) < 4:
        return None

    station = "驿站"
    for label, pattern in _STATION_PATTERNS:
        if pattern.search(cleaned):
            station = label
            break

    title = f"取件码 {code} · {station}"
    return ParcelInfo(code=code, station=station, title=title)
