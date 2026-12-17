"""Model provider abstraction.

A provider is selected by config.json. The heuristic provider deliberately
refuses to invent semantic descriptions; without a configured model the system
records an explicit "unavailable" status instead of fake analysis.
"""

from __future__ import annotations

import base64
import json
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, List

from app.config import CONFIG
from app.errors import ModelError


class ModelProvider(ABC):
    name = "base"

    @abstractmethod
    def analyze_image(self, image: bytes, prompt: str) -> Dict[str, Any]:
        """Return a JSON object extracted from the model response."""

    @abstractmethod
    def analyze_text(self, text: str, prompt: str) -> str:
        """Return free text, e.g. an agent answer."""

    def analyze_video(self, frames: List[bytes], prompt: str) -> Dict[str, Any]:
        if not frames:
            raise ModelError("no frames supplied to analyze_video")
        return self.analyze_image(frames[len(frames) // 2], prompt)

    def analyze_audio(self, audio: bytes, prompt: str) -> Dict[str, Any]:
        """Audio-capable providers may override. Default: explicit unavailability."""
        raise ModelError(
            f"{self.name} does not support analyze_audio; "
            "use transcription/audio_analysis modules instead"
        )


class OpenAICompatibleProvider(ModelProvider):
    """Works with Ollama's OpenAI-compatible endpoint and similar local APIs."""

    name = "openai_compatible"

    def __init__(self, config: Dict[str, Any]):
        self.base_url = str(config.get("base_url", "http://127.0.0.1:11434/v1")).rstrip("/")
        self.api_key = str(config.get("api_key", "ollama"))
        self.vision_model = config.get("vision_model")
        self.text_model = config.get("text_model") or self.vision_model
        self.timeout = float(config.get("timeout_seconds", 120))
        if not self.vision_model:
            raise ModelError("model.vision_model must be set for openai_compatible provider")

    def _chat(self, messages: list, model: str) -> str:
        try:
            import httpx
        except ImportError as exc:
            raise ModelError("httpx is required for the openai_compatible provider") from exc
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    f"{self.base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json={"model": model, "messages": messages, "temperature": 0},
                )
                response.raise_for_status()
                data = response.json()
                return data["choices"][0]["message"]["content"] or ""
        except Exception as exc:
            raise ModelError(f"model request to {self.base_url} failed: {exc}") from exc

    @staticmethod
    def _parse_json(text: str) -> Dict[str, Any]:
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE)
        start = cleaned.find("{")
        if start < 0:
            raise ModelError(f"model response contained no JSON object: {text[:300]}")

        # Extract the first balanced object so trailing commentary does not break parsing.
        depth = 0
        in_string = False
        escaped = False
        end = -1
        for index in range(start, len(cleaned)):
            char = cleaned[index]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    end = index + 1
                    break

        candidates = [cleaned[start:end]] if end > 0 else []
        candidates.append(cleaned[start:])
        last_error = None
        for candidate in candidates:
            try:
                parsed = json.loads(candidate)
            except json.JSONDecodeError as exc:
                last_error = exc
                continue
            if not isinstance(parsed, dict):
                raise ModelError("model JSON response must be an object")
            return parsed
        raise ModelError(f"model returned invalid JSON: {last_error}")

    def analyze_image(self, image: bytes, prompt: str) -> Dict[str, Any]:
        encoded = base64.b64encode(image).decode("ascii")
        user_content = [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}},
        ]
        messages = [{"role": "user", "content": user_content}]
        last_error = None
        for attempt in range(2):
            content = self._chat(messages, self.vision_model)
            try:
                return self._parse_json(content)
            except ModelError as exc:
                last_error = exc
                if attempt == 0:
                    messages = [
                        {"role": "user", "content": user_content},
                        {"role": "assistant", "content": content},
                        {
                            "role": "user",
                            "content": "上次输出不是合法 JSON（"
                            + str(exc)
                            + "）。请只输出一个完整合法的 JSON 对象，不要解释，不要 Markdown 代码块。",
                        },
                    ]
        raise ModelError(f"model did not return valid JSON after retry: {last_error}")

    def analyze_text(self, text: str, prompt: str) -> str:
        return self._chat(
            [
                {"role": "system", "content": prompt},
                {"role": "user", "content": text},
            ],
            self.text_model,
        )


class UnavailableProvider(ModelProvider):
    """Selected when no model is configured. It never fabricates results."""

    name = "unavailable"

    def analyze_image(self, image: bytes, prompt: str) -> Dict[str, Any]:
        raise ModelError(
            "no vision model configured. Set model.provider='openai_compatible' "
            "and configure base_url/vision_model in config.json."
        )

    def analyze_text(self, text: str, prompt: str) -> str:
        raise ModelError(
            "no text model configured. Set model.provider='openai_compatible' "
            "in config.json to enable agent answers."
        )


def get_provider(config: Dict[str, Any] | None = None) -> ModelProvider:
    settings = (config or CONFIG).get("model", {})
    provider = settings.get("provider", "heuristic")
    if provider == "openai_compatible":
        return OpenAICompatibleProvider(settings)
    if provider in ("heuristic", "unavailable", ""):
        return UnavailableProvider()
    raise ModelError(f"unknown model.provider: {provider!r}")
