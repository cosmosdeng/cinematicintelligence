"""Central configuration for FilmSens.

All thresholds, model settings and tool paths live here. Users can override any
value by editing config.json next to PRD.txt, or by pointing FILMSENS_CONFIG at
another JSON file. Environment variables with the FILMSENS_ prefix take priority
for the most deployment-specific settings.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parent.parent

DEFAULT_CONFIG: Dict[str, Any] = {
    "projects_dir": "projects",
    "ffmpeg": {
        "binary": None,
        "probe_binary": None,
        "extra_search_paths": [],
    },
    "model": {
        # "heuristic" never fabricates semantics; it records an explicit
        # "unavailable" status. Set "openai_compatible" to enable real analysis.
        "provider": "heuristic",
        "base_url": "http://127.0.0.1:11434/v1",
        "api_key": "ollama",
        "vision_model": "llava",
        "text_model": "",
        "timeout_seconds": 120,
        "sample_frames": 3,
    },
    "integration": {
        # 一键发送到 Cinematic Intelligence 的目标地址。仅本机使用；跨机器时配置 token。
        "ci_url": "http://127.0.0.1:8000",
        "ci_token": "",
        "send_timeout_seconds": 30,
        "media_uri": None,
    },
    "analysis": {
        # Whisper transcription is off by default so a fresh install never
        # silently downloads a model. config.json enables it for this setup.
        "transcription_enabled": False,
        "transcription": {
            "model": "base",
            "language": None,
            "task": "transcribe",
        },
        "shot_detection": {
            "provider": "omnishotcut",
            "frame_step": 1,
            "diff_threshold": 0.08,
            "peak_ratio": 4.0,
            "suppression_seconds": 0.4,
            "sustained_ratio": 0.55,
            "analysis_width": 160,
            "min_shot_seconds": 0.5,
        },
        "omnishotcut": {
            "uv_path": ".tools/uv/uv.exe",
            "script_path": "tools/omnishotcut_infer.py",
            "checkpoint": "models/OmniShotCut_v1.5/OmniShotCut_ckpt.pth",
            "output_dir": "results",
            "timeout_seconds": 900,
            "mode": "clean_shot",
            "overlap": 10,
            "uv_args": [
                "run", "--python", "3.10.22",
                "--no-project",
                "--index", "https://download.pytorch.org/whl/cu121",
                "--index", "https://pypi.org/simple",
                "--index-strategy", "unsafe-best-match",
                "--with", "torch==2.5.1+cu121",
                "--with", "torchvision==0.20.1+cu121",
                "--with", "omnishotcut @ git+https://github.com/UVA-Computer-Vision-Lab/OmniShotCut.git",
                "--with", "huggingface_hub",
                "--with", "ffmpeg-python"
            ],
            "verify": True,
            "verify_diff_threshold": 0.05,
            "verify_black_threshold": 5.0,
            "merge_black_lead_in": True
        },
        "keyframe_interval_seconds": 0.5,
        "max_keyframes_per_shot": 120,
    },
}


def _deep_update(target: Dict[str, Any], source: Dict[str, Any]) -> None:
    for key, value in source.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _deep_update(target[key], value)
        else:
            target[key] = value


def load_config(path: str | os.PathLike | None = None) -> Dict[str, Any]:
    cfg: Dict[str, Any] = json.loads(json.dumps(DEFAULT_CONFIG))
    config_path = Path(path or os.environ.get("FILMSENS_CONFIG", ROOT / "config.json"))
    if config_path.exists():
        user_cfg = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(user_cfg, dict):
            raise ValueError(f"config file must contain a JSON object: {config_path}")
        _deep_update(cfg, user_cfg)
    return cfg


CONFIG = load_config()

# CI 联调常用值允许环境变量覆盖；其余配置仍由 FILMSENS_CONFIG / config.json 控制。
if os.environ.get("FILMSENS_CI_URL"):
    CONFIG.setdefault("integration", {})["ci_url"] = os.environ["FILMSENS_CI_URL"]
if os.environ.get("FILMSENS_CI_TOKEN"):
    CONFIG.setdefault("integration", {})["ci_token"] = os.environ["FILMSENS_CI_TOKEN"]


def projects_root() -> Path:
    configured = Path(CONFIG.get("projects_dir", "projects"))
    return configured if configured.is_absolute() else ROOT / configured
