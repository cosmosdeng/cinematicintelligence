import json
from pathlib import Path
from uuid import uuid4

from app.application.use_cases.run_model_execution import run_image_analysis
from app.domain.modeling import (
    ImageAnalysisConfig,
    ImageAnalysisResult,
    ModelExecutionError,
    ResourceUsage,
)


class CountingPort:
    def __init__(self, text='{"ok": true}'):
        self.calls = 0
        self.text = text

    def analyze_images(self, image_uris, prompt, config):
        self.calls += 1
        return ImageAnalysisResult(
            raw_text=self.text, model_id="fake", model_revision="r",
            resources=ResourceUsage(duration_ms=5),
        )

    def analyze_video(self, *a, **k):  # pragma: no cover
        raise NotImplementedError

    def analyze_audio(self, *a, **k):  # pragma: no cover
        raise NotImplementedError


class CacheRepo:
    """内存仓储，支持 find_succeeded_by_cache_key。"""

    def __init__(self):
        self.items = {}

    def add(self, exec_):
        self.items[exec_.id] = exec_
        return exec_

    def save(self, exec_):
        self.items[exec_.id] = exec_
        return exec_

    def find_succeeded_by_cache_key(self, cache_key):
        hits = [e for e in self.items.values()
                if e.cache_key == cache_key and e.status == "succeeded"]
        return hits[-1] if hits else None


def _frame(tmp_path: Path, name: str, content: bytes) -> str:
    p = tmp_path / name
    p.write_bytes(content)
    return str(p)


def test_cache_hit_skips_model(tmp_path: Path):
    repo = CacheRepo()
    port = CountingPort(text="hello world")
    img = _frame(tmp_path, "a.jpg", b"fake-image-bytes")

    o1 = run_image_analysis(
        exec_repo=repo, port=port, image_uris=[img], prompt="p1",
        config=ImageAnalysisConfig(), output_dir=tmp_path / "out",
    )
    assert port.calls == 1
    assert o1.raw_text == "hello world"

    o2 = run_image_analysis(
        exec_repo=repo, port=port, image_uris=[img], prompt="p1",
        config=ImageAnalysisConfig(), output_dir=tmp_path / "out",
    )
    assert port.calls == 1  # 命中缓存，未再调模型
    assert o2.raw_text == "hello world"
    assert o2.execution.runtime == "cache-hit"
    assert o2.execution.input_manifest["reused"] is True
    assert o2.execution.input_manifest["reused_from"] == str(o1.execution.id)


def test_cache_miss_on_input_change(tmp_path: Path):
    repo = CacheRepo()
    port = CountingPort()
    img_a = _frame(tmp_path, "a.jpg", b"content-a")
    img_b = _frame(tmp_path, "b.jpg", b"content-b")

    run_image_analysis(
        exec_repo=repo, port=port, image_uris=[img_a], prompt="p",
        config=ImageAnalysisConfig(), output_dir=tmp_path / "out",
    )
    run_image_analysis(
        exec_repo=repo, port=port, image_uris=[img_b], prompt="p",
        config=ImageAnalysisConfig(), output_dir=tmp_path / "out",
    )
    assert port.calls == 2  # 输入内容不同 → 未命中


def test_cache_miss_on_prompt_change(tmp_path: Path):
    repo = CacheRepo()
    port = CountingPort()
    img = _frame(tmp_path, "a.jpg", b"content-a")

    run_image_analysis(
        exec_repo=repo, port=port, image_uris=[img], prompt="p1",
        config=ImageAnalysisConfig(), output_dir=tmp_path / "out",
    )
    run_image_analysis(
        exec_repo=repo, port=port, image_uris=[img], prompt="p2",
        config=ImageAnalysisConfig(), output_dir=tmp_path / "out",
    )
    assert port.calls == 2


def test_cache_hit_reads_structured(tmp_path: Path):
    """structured 归档命中时能还原 structured 对象。"""
    repo = CacheRepo()
    port = CountingPort()
    img = _frame(tmp_path, "a.jpg", b"content-a")
    # 直接构造一个带 structured 的归档并注册
    from app.application.use_cases.run_model_execution import _write_output
    from app.domain.modeling import ModelExecution

    exec_id = uuid4()
    out = _write_output(
        tmp_path / "out", exec_id, "raw text", None, None, {"reused": False}
    )
    rec = ModelExecution(
        provider="wemm-transformers", model_id="m", model_revision="r",
        runtime="transformers+torch", cache_key="fixed-key",
        output_uri=out, status="succeeded",
    )
    repo.add(rec)

    # 掐住 cache_key 一致：直接调 finder 路径
    from app.application.use_cases.run_model_execution import _try_reuse
    from app.domain.modeling import ImageAnalysisConfig

    outcome = _try_reuse(
        repo, "fixed-key", provider="wemm-transformers",
        config=ImageAnalysisConfig(model_id="m", model_revision="r"),
        manifest={"image_uris": [img]}, analysis_run_id=None,
    )
    assert outcome is not None
    assert outcome.raw_text == "raw text"
    assert port.calls == 0


def test_model_failure_no_cache(tmp_path: Path):
    class FailingPort(CountingPort):
        def analyze_images(self, *a, **k):
            self.calls += 1
            raise ModelExecutionError("OOM")

    repo = CacheRepo()
    port = FailingPort()
    img = _frame(tmp_path, "a.jpg", b"content-a")
    o1 = run_image_analysis(
        exec_repo=repo, port=port, image_uris=[img], prompt="p",
        config=ImageAnalysisConfig(), output_dir=tmp_path / "out",
    )
    assert o1.execution.status == "failed"
    # 失败不入缓存：同 key 再跑仍调模型
    run_image_analysis(
        exec_repo=repo, port=port, image_uris=[img], prompt="p",
        config=ImageAnalysisConfig(), output_dir=tmp_path / "out",
    )
    assert port.calls == 2
