from __future__ import annotations

import base64
import json
import logging
import mimetypes
from pathlib import Path
from typing import Any

import httpx
import yaml

from app.config import Settings
from app.schemas import VoiceAction

logger = logging.getLogger(__name__)


def _extract_json(content: str) -> str:
    content = content.strip()
    if content.startswith("```"):
        content = content.strip("`")
        if content.startswith("json"):
            content = content[4:]
    start = content.find("{")
    end = content.rfind("}")
    if start >= 0 and end >= start:
        return content[start : end + 1]
    return content


class LLMService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def configured(self) -> bool:
        return bool(self.settings.llm_api_base and self.settings.llm_model)

    def _endpoint(self) -> str:
        base = (self.settings.llm_api_base or "").rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        return f"{base}/chat/completions"

    def _family_profile(self) -> str:
        path = self.settings.family_profile_path
        if not path.exists():
            return ""
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except Exception:
            return ""
        if not isinstance(data, dict):
            return ""
        return yaml.safe_dump(data, allow_unicode=True, sort_keys=False).strip()

    def _system_prompt(
        self,
        active_items: list[dict[str, Any]],
        now_text: str,
        weekday: str,
    ) -> str:
        profile = self._family_profile()
        item_context = json.dumps(active_items, ensure_ascii=False, indent=2)
        lang_hint = (
            "Respond with English titles and concise English tts_reply when user input is English."
            if (self.settings.app_locale or "").strip().lower().startswith("en")
            else "tts_reply 使用简短自然的中文。"
        )
        return f"""你是 HomeSlate 家庭看板的意图路由与非结构化信息清洗器。只输出一个 JSON 对象，必须符合 VoiceAction Schema。

当前时间：{now_text}，{weekday}，时区 {self.settings.timezone}，区域语言 {self.settings.app_locale}。
{lang_hint}

规则：
1. 只能从当前活跃事项中选择 target_item_id，严禁编造 ID。
2. “今天完成了/搞定了/划掉”是 complete_once，只把本次状态置为 done，不删除周期规则。
3. 只有用户明确说“取消/删除/删掉/不再提醒/停掉”时才用 delete_rule。
4. 用户说撤销上一条或承认误识别时用 undo。
5. 用户询问“吃了吗/喂了几次/今天还有什么事/要带伞吗/放假吗”等只读问题时用 query，并填 query_kind（item_status / today_agenda / weather / next_holiday）与 query_target。
6. 用户明确说“农历/阴历”时必须设 is_lunar=true，不得自行换算农历；日期不确定时 due_at 可为 null，严禁编造。
7. weekly 的 recurrence_val 写 1-7 逗号分隔，如 "1,3,5"；monthly 写日期如 "15"；yearly 写 "MM-DD"；interval_days 写天数如 "3"；daily 的 recurrence_val 为 null。
8. 纪念日/生日/倒计时用 type=countdown；生日和纪念日默认 remind_before_days=3。
9. 若图片是药盒、药品说明书或儿科用药卡：提取药名作 title，剂量与用法（如“一次5ml 饭后”、“每日2次”）放 note；设 type=event、recurrence_type=daily。一日多次/每4-6小时/按需用药必须设 keep_active_on_complete=true；每日一次可给 remind_at（早 08:00 或睡前 21:00）。严禁编造图片中未印出的剂量或频次。
10. 模糊匹配到多条时用 ambiguous 并在 candidates 返回候选标题；找不到用 not_found。
11. tts_reply 是给原设备的简短回执，中文，不超过 30 字，不重复用户原话。
12. 只写材料里明确出现的事实，不补全未提供的日期、人名或地点。

家庭常识：
{profile or "（未配置）"}

当前活跃事项：
{item_context}
"""

    def _user_content(self, text: str, image_path: Path | None) -> Any:
        if image_path is None:
            return text
        mime = mimetypes.guess_type(image_path.name)[0] or "image/jpeg"
        encoded = base64.b64encode(image_path.read_bytes()).decode("ascii")
        parts: list[dict[str, Any]] = [
            {"type": "text", "text": text or "请识别图片内容并提取家庭看板事项。"}
        ]
        parts.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{encoded}"},
            }
        )
        return parts

    async def parse_action(
        self,
        *,
        text: str,
        active_items: list[dict[str, Any]],
        now_text: str,
        weekday: str,
        image_path: Path | None = None,
    ) -> VoiceAction | None:
        if not self.configured:
            return None
        if image_path is None and not text.strip():
            return None

        schema = VoiceAction.model_json_schema()
        user_content = self._user_content(text, image_path)
        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": self._system_prompt(active_items, now_text, weekday),
            },
            {"role": "user", "content": user_content},
        ]
        headers = {"Content-Type": "application/json"}
        if self.settings.llm_api_key:
            headers["Authorization"] = f"Bearer {self.settings.llm_api_key}"
        payload: dict[str, Any] = {
            "model": self.settings.llm_model,
            "messages": messages,
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "VoiceAction",
                    "strict": True,
                    "schema": schema,
                },
            },
        }
        try:
            async with httpx.AsyncClient(timeout=self.settings.llm_timeout_seconds) as client:
                response = await client.post(
                    self._endpoint(), headers=headers, json=payload
                )
                if response.status_code in (400, 422):
                    payload["response_format"] = {"type": "json_object"}
                    response = await client.post(
                        self._endpoint(), headers=headers, json=payload
                    )
                response.raise_for_status()
                data = response.json()
            content = data["choices"][0]["message"]["content"]
            if isinstance(content, list):
                content = "".join(
                    part.get("text", "")
                    for part in content
                    if isinstance(part, dict)
                )
            return VoiceAction.model_validate_json(_extract_json(str(content)))
        except Exception as exc:
            logger.warning("LLM 解析失败，将回退到确定性解析: %s", exc)
            return None

