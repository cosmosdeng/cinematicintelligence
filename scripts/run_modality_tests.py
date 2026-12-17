"""模态隔离评估驱动（PRD §11.2 TEST-A/B/C）。

-   TEST-A：纯音频 → 逐段转录 + 时间戳 + 声音事件（对比人工听写）
-   TEST-B：无音频视频 → 场景/人物/动作/镜头变化（对照镜头标注）
-   TEST-C：跨场景人物关联 → 实体 ID / 出现时间 / 关联依据 / 置信度

每次推理写入 model_executions，输出归档 tests/evaluation/modality/。
用法：.venv/bin/python scripts/run_modality_tests.py [--test a|b|c]
"""

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.domain.modeling import (  # noqa: E402
    AudioAnalysisConfig,
    ImageAnalysisConfig,
    ModelExecution,
    VideoAnalysisConfig,
)
from app.infrastructure.models.wemm_adapter import get_shared_adapter  # noqa: E402

OUT_DIR = PROJECT_ROOT / "tests/evaluation/modality"
AUDIO_REF = PROJECT_ROOT / "tests/annotations/test_audio_reference.json"
SHOT_REF = PROJECT_ROOT / "tests/annotations/test_mov_shots.json"

TEST_A_PROMPT = (
    "This is an audio-only input (no video frames). Transcribe ALL spoken content "
    "verbatim in chronological order with approximate timestamps in seconds. "
    "Also list non-speech sound events (music, noise, silence) with time ranges. "
    "If you cannot identify words, mark them as [inaudible]. "
    "Do NOT guess from context. Output plain text with lines like: "
    "[MM:SS - MM:SS] speaker? : transcription  and  [MM:SS - MM:SS] SOUND: description."
)

TEST_B_PROMPT = (
    "This video has NO audio track. Describe only what is visually verifiable: "
    "scene changes with approximate timestamps, visible people (appearance, actions), "
    "objects, on-screen text if any, and camera/shot changes. "
    "For each claim state whether it is directly visible or uncertain. "
    "Do not invent sounds, speech content, or anything not visible."
)

TEST_C_PROMPT = """The images are frames extracted from one video, in chronological order (index 0..N-1).
Task: person re-identification across scenes.
For each image decide which person is visible (appearance description).
Group images that show the SAME person identity using entity IDs (P1, P2, ...).
Use entity ID "NONE" when no identifiable person is visible (e.g. hands only).
Do NOT merge identities just because gender/age/clothing look similar; only merge
when facial/visual evidence supports it. If uncertain between two images, give
separate IDs and note the uncertainty.
Respond with a single JSON object only:
{"entities": [{"entity_id": "P1", "description": "...",
               "image_indexes": [0, 2], "association_basis": "...",
               "confidence": 0.0}],
 "pairwise_notes": "..."}

Image timestamps (seconds from video start): {timestamps}"""


class _NullRepo:
    def add(self, exec_):
        return exec_

    def save(self, exec_):
        return exec_


def _record(port_call, *, provider, config, manifest, output_path: Path):
    """执行一次推理并记录（无需数据库时仅归档文件）。"""
    repo = _NullRepo()
    try:
        from app.infrastructure.database.base import get_session_factory
        from app.infrastructure.database.repositories import (
            SqlAlchemyModelExecutionRepository,
        )

        session = get_session_factory()()
        repo = SqlAlchemyModelExecutionRepository(session)
    except Exception:
        session = None

    record = ModelExecution(
        provider=provider,
        model_id=config.model_id,
        model_revision=config.model_revision,
        runtime="transformers+torch",
        parameters_json=config.model_dump(mode="json"),
        input_manifest=manifest,
        status="running",
        started_at=datetime.now(timezone.utc),
    )
    repo.add(record)
    t0 = time.perf_counter()
    try:
        result = port_call()
    except Exception as exc:
        record.status = "failed"
        record.error_json = {"error": str(exc)}
        record.completed_at = datetime.now(timezone.utc)
        record.duration_ms = int((time.perf_counter() - t0) * 1000)
        repo.save(record)
        if session:
            session.commit()
            session.close()
        raise
    resources = result.resources.model_dump(mode="json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(
            {"raw_text": result.raw_text, "resources": resources},
            ensure_ascii=False,
            indent=1,
        )
    )
    record.output_uri = str(output_path)
    record.duration_ms = result.resources.duration_ms
    record.resource_json = resources
    record.status = "succeeded"
    record.completed_at = datetime.now(timezone.utc)
    repo.save(record)
    if session:
        session.commit()
        session.close()
    return result


def run_test_a(adapter) -> None:
    print("\n===== TEST-A 纯音频 =====")
    result = _record(
        lambda: adapter.analyze_audio(
            str(PROJECT_ROOT / "tests/fixtures/modality/test_audio_only.wav"),
            TEST_A_PROMPT,
            AudioAnalysisConfig(),
        ),
        provider="wemm-transformers",
        config=AudioAnalysisConfig(),
        manifest={"test": "TEST-A", "input": "tests/fixtures/modality/test_audio_only.wav"},
        output_path=OUT_DIR / "test_a_output.json",
    )
    print(f"[OK] {result.resources.duration_ms}ms 显存峰值 {result.resources.gpu_mem_peak_mb}MB")
    print(result.raw_text[:2500])


def run_test_b(adapter) -> None:
    print("\n===== TEST-B 无音频视频 =====")
    result = _record(
        lambda: adapter.analyze_video(
            str(PROJECT_ROOT / "tests/fixtures/modality/test_video_only.mov"),
            TEST_B_PROMPT,
            VideoAnalysisConfig(include_audio=False),
        ),
        provider="wemm-transformers",
        config=VideoAnalysisConfig(include_audio=False),
        manifest={"test": "TEST-B", "input": "tests/fixtures/modality/test_video_only.mov"},
        output_path=OUT_DIR / "test_b_output.json",
    )
    print(f"[OK] {result.resources.duration_ms}ms 显存峰值 {result.resources.gpu_mem_peak_mb}MB")
    print(result.raw_text[:2500])


def run_test_c(adapter) -> None:
    print("\n===== TEST-C 跨场景人物关联 =====")
    # 只取最近一次 Shot 分析产出的代表帧目录
    media_dirs = sorted(
        (PROJECT_ROOT / "data/frames").glob("*/"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    picks: list[Path] = []
    for media_dir in media_dirs:
        cand = sorted(media_dir.glob("shot_*.jpg"))
        sel = [p for p in cand if 2 <= int(p.stem.split("_")[1]) <= 7]
        if len(sel) >= 6:
            picks = sel
            break
    if len(picks) < 6:
        raise RuntimeError("代表帧不足（需要 shot_0002..0007）")
    # 与测试.mov 时间轴对齐的中点时间（来自 tests/annotations/test_mov_shots.json）
    shots = json.loads(SHOT_REF.read_text(encoding="utf-8"))["shots"]
    timestamps = [
        round((shots[int(p.stem.split("_")[1])]["start_us"] + shots[int(p.stem.split("_")[1])]["end_us"]) / 2 / 1e6, 2)
        for p in picks
    ]
    prompt = TEST_C_PROMPT.replace("{timestamps}", str(timestamps))
    result = _record(
        lambda: adapter.analyze_images(
            [str(p) for p in picks], prompt, ImageAnalysisConfig(max_new_tokens=1024)
        ),
        provider="wemm-transformers",
        config=ImageAnalysisConfig(max_new_tokens=1024),
        manifest={
            "test": "TEST-C",
            "frames": [str(p.relative_to(PROJECT_ROOT)) for p in picks],
            "timestamps_s": timestamps,
        },
        output_path=OUT_DIR / "test_c_output.json",
    )
    print(f"[OK] {result.resources.duration_ms}ms 显存峰值 {result.resources.gpu_mem_peak_mb}MB")
    print(f"帧序列: {[(p.stem, t) for p, t in zip(picks, timestamps)]}")
    print(result.raw_text[:2500])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", choices=["a", "b", "c"], action="append")
    args = parser.parse_args()
    tests = args.test or ["a", "b", "c"]
    adapter = get_shared_adapter()
    if "a" in tests:
        run_test_a(adapter)
    if "b" in tests:
        run_test_b(adapter)
    if "c" in tests:
        run_test_c(adapter)
    print(f"\n输出归档: {OUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
