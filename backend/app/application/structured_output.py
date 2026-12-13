"""结构化模型输出（PRD §9.5）：JSON 输出 + Pydantic 校验 + 一次修复重试。

失败后保存错误而不是静默丢弃；原始文本与解析结果一并保存。
"""

import json
import re
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.domain.entities import EpistemicStatus
from app.domain.modeling import ModelExecutionError


class TimelineSegment(BaseModel):
    index: int = Field(ge=0)
    start_s: float | None = Field(default=None, ge=0)
    end_s: float | None = Field(default=None, ge=0)
    content_type: str | None = Field(
        default=None, description="visual / speech / music / ambient 等"
    )
    description: str = Field(min_length=1)
    epistemic_status: EpistemicStatus = EpistemicStatus.observed


class PersonMention(BaseModel):
    description: str = Field(min_length=1)
    segment_indexes: list[int] = Field(default_factory=list)
    epistemic_status: EpistemicStatus = EpistemicStatus.observed


class AudioNote(BaseModel):
    segment_index: int | None = None
    description: str = Field(min_length=1)
    epistemic_status: EpistemicStatus = EpistemicStatus.observed


class StructuredVideoAnalysis(BaseModel):
    """视频理解的结构化结果。时间单位为秒（相对媒体起点）。"""

    summary: str = Field(min_length=1)
    timeline: list[TimelineSegment] = Field(default_factory=list)
    people: list[PersonMention] = Field(default_factory=list)
    audio_notes: list[AudioNote] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)


STRUCTURED_PROMPT_TEMPLATE = """{base_prompt}

Respond with a single JSON object only (no prose outside JSON), matching exactly this schema:
{{
  "summary": "one-paragraph overview",
  "timeline": [
    {{"index": 0, "start_s": 0.0, "end_s": 12.5, "content_type": "visual",
      "description": "...", "epistemic_status": "observed"}}
  ],
  "people": [
    {{"description": "...", "segment_indexes": [0, 2], "epistemic_status": "observed"}}
  ],
  "audio_notes": [
    {{"segment_index": 1, "description": "...", "epistemic_status": "observed"}}
  ],
  "uncertainties": ["..."]
}}
Rules:
- epistemic_status must be one of: observed, inferred, uncertain, unknown.
- Only describe what the evidence supports; mark guesses as inferred or uncertain.
- Use null for unknown times. Do not invent details.
"""

_REPAIR_PROMPT_TEMPLATE = """Your previous response was not valid for the required schema.
Error: {error}
Previous response:
{previous}

Respond again with a single corrected JSON object only, matching the schema exactly."""


def extract_json_object(text: str) -> dict[str, Any]:
    """从模型输出中提取 JSON 对象（容忍 ```json 围栏与前后杂文）。"""
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("输出中找不到 JSON 对象")
        candidate = text[start : end + 1]
    return json.loads(candidate)


def parse_structured_analysis(text: str) -> StructuredVideoAnalysis:
    """解析并校验；失败抛出 ModelExecutionError（携带解析错误）。"""
    try:
        payload = extract_json_object(text)
        return StructuredVideoAnalysis.model_validate(payload)
    except (ValueError, ValidationError, json.JSONDecodeError) as exc:
        raise ModelExecutionError(f"结构化输出解析/校验失败: {exc}") from exc


def build_structured_prompts(base_prompt: str) -> tuple[str, str]:
    """返回 (初次提示, 修复提示模板调用方)。修复提示需填入上次输出。"""
    return STRUCTURED_PROMPT_TEMPLATE.format(base_prompt=base_prompt), _REPAIR_PROMPT_TEMPLATE
