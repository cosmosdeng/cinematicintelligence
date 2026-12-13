"""WeMM-Video 2B 可重复 Smoke Test（PRD Phase 3 交付物）。

覆盖：静态图片 → 原生视频（raw 复现）→ 结构化输出（JSON Schema 校验），
并把每次执行记入 model_executions（可追踪）。

用法（D-03：用 .venv/bin/python；PRD §16.3 环境）：
    cd ~/CinematicIntelligence
    source .venv/bin/activate
    export CUDA_VISIBLE_DEVICES=0
    NPP_LIB=$(python -c 'from importlib.metadata import distribution; \
        print(distribution("nvidia-npp-cu12").locate_file("nvidia/npp/lib"))')
    export LD_LIBRARY_PATH="$NPP_LIB${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

    python scripts/test_wemm_smoke.py            # 全部
    python scripts/test_wemm_smoke.py --skip-video
    python scripts/test_wemm_smoke.py --skip-db   # 不写数据库
"""

import argparse
import sys
import traceback
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.application.use_cases.run_model_execution import (  # noqa: E402
    run_image_analysis,
    run_video_analysis,
)
from app.domain.modeling import ImageAnalysisConfig, VideoAnalysisConfig  # noqa: E402
from app.infrastructure.models.wemm_adapter import (  # noqa: E402
    DEFAULT_MODEL_ID,
    DEFAULT_REVISION,
    get_shared_adapter,
)

# PRD 附录 A 的原始提示词（原生视频测试复现）
VIDEO_PROMPT = (
    "Analyze this video chronologically. Describe every distinct scene in order, "
    "identify scene transitions, describe the visible people and objects, and "
    "explain what actions or events occur. Track whether the same person appears "
    "across different moments. Distinguish direct visual evidence from uncertain "
    "interpretations. Also describe relevant audio, speech, and sounds, and explain "
    "how they relate to the visuals. Do not invent details."
)

IMAGE_PROMPT = (
    "What is shown in this photograph? Identify the main subject and describe "
    "the visible scene and its characteristics. Do not guess details that are not visible."
)


def _print_header(title: str) -> None:
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


class _NullRepo:
    def add(self, exec_):
        return exec_

    def save(self, exec_):
        return exec_


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path,
                        default=PROJECT_ROOT / "vendor/WeMM-Video/examples/media/apollo-11-earth.jpg")
    parser.add_argument("--video", type=Path,
                        default=PROJECT_ROOT / "tests/fixtures/media/test.mov")
    parser.add_argument("--skip-image", action="store_true")
    parser.add_argument("--skip-video", action="store_true")
    parser.add_argument("--skip-db", action="store_true", help="不写 model_executions")
    args = parser.parse_args()

    print(f"模型: {DEFAULT_MODEL_ID}")
    print(f"revision(D-04 固定): {DEFAULT_REVISION}")

    repo = _NullRepo()
    if not args.skip_db:
        try:
            from app.infrastructure.database.base import get_session_factory
            from app.infrastructure.database.repositories import (
                SqlAlchemyModelExecutionRepository,
            )

            session = get_session_factory()()
            repo = SqlAlchemyModelExecutionRepository(session)
        except Exception as exc:
            print(f"[WARN] 数据库不可用，仅内存记录: {exc}")
            session = None
    else:
        session = None

    adapter = get_shared_adapter()
    failures = 0

    # ---- 1. 静态图片 ----
    if not args.skip_image:
        _print_header("[1/3] 静态图片推理（Apollo 11 地球照片）")
        if not args.image.is_file():
            print(f"[FAIL] 图片缺失: {args.image}")
            failures += 1
        else:
            try:
                outcome = run_image_analysis(
                    exec_repo=repo,
                    port=adapter,
                    image_uris=[str(args.image)],
                    prompt=IMAGE_PROMPT,
                    config=ImageAnalysisConfig(),
                    output_dir=PROJECT_ROOT / "data/model_outputs",
                )
                exec_ = outcome.execution
                print(f"[{'OK' if exec_.status == 'succeeded' else 'FAIL'}] "
                      f"耗时 {exec_.duration_ms}ms 峰值显存 "
                      f"{(exec_.resource_json or {}).get('gpu_mem_peak_mb')}MB")
                print("--- 输出 ---")
                print(outcome.raw_text[:1500])
                if exec_.status != "succeeded":
                    failures += 1
            except Exception as exc:
                failures += 1
                print(f"[FAIL] {exc}")
                traceback.print_exc()

    # ---- 2. 原生视频 raw（复现 PRD §6.5 验证）----
    if not args.skip_video:
        _print_header("[2/3] 原生视频推理（raw，复现 §6.5 时间线描述）")
        if not args.video.is_file():
            print(f"[FAIL] 视频缺失: {args.video}")
            failures += 1
        else:
            outcome = run_video_analysis(
                exec_repo=repo,
                port=adapter,
                media_uri=str(args.video),
                prompt=VIDEO_PROMPT,
                config=VideoAnalysisConfig(),
                output_dir=PROJECT_ROOT / "data/model_outputs",
                structured=False,
            )
            exec_ = outcome.execution
            print(f"[{'OK' if exec_.status == 'succeeded' else 'FAIL'}] "
                  f"status={exec_.status} duration={exec_.duration_ms}ms "
                  f"resources={exec_.resource_json}")
            print("--- 输出（前 2000 字）---")
            print(outcome.raw_text[:2000])
            if exec_.status != "succeeded":
                failures += 1

        # ---- 3. 结构化输出 ----
        _print_header("[3/3] 结构化输出（JSON Schema + 一次修复重试）")
        if args.video.is_file():
            outcome = run_video_analysis(
                exec_repo=repo,
                port=adapter,
                media_uri=str(args.video),
                prompt=VIDEO_PROMPT,
                config=VideoAnalysisConfig(),
                output_dir=PROJECT_ROOT / "data/model_outputs",
                structured=True,
            )
            exec_ = outcome.execution
            ok = exec_.status == "succeeded" and outcome.structured is not None
            print(f"[{'OK' if ok else 'FAIL'}] status={exec_.status} "
                  f"duration={exec_.duration_ms}ms")
            if outcome.structured:
                s = outcome.structured
                print(f"summary: {s.summary[:300]}")
                print(f"timeline 段数: {len(s.timeline)}  people: {len(s.people)}  "
                      f"audio_notes: {len(s.audio_notes)}  "
                      f"uncertainties: {len(s.uncertainties)}")
            if exec_.error_json:
                print(f"error_json: {exec_.error_json}")
            if exec_.output_uri:
                print(f"输出归档: {exec_.output_uri}")
            if not ok:
                failures += 1

    if session is not None:
        session.commit()
        session.close()

    _print_header(f"结果: {'全部通过' if failures == 0 else f'{failures} 项失败'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
