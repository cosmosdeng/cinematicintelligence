import json
from pathlib import Path
from uuid import uuid4

import pytest

from app.application.structured_output import (
    extract_json_object,
    parse_structured_analysis,
)
from app.application.use_cases.run_model_execution import run_video_analysis
from app.domain.modeling import (
    ModelExecutionError,
    ResourceUsage,
    VideoAnalysisConfig,
    VideoAnalysisResult,
)

GOOD_JSON = json.dumps(
    {
        "summary": "公路航拍与车内对话",
        "timeline": [
            {"index": 0, "start_s": 0.0, "end_s": 14.8, "content_type": "visual",
             "description": "航拍海岸公路", "epistemic_status": "observed"},
            {"index": 1, "start_s": 14.8, "end_s": 23.5, "content_type": "visual",
             "description": "车内设备与念珠", "epistemic_status": "observed"},
        ],
        "people": [
            {"description": "络腮胡司机", "segment_indexes": [1], "epistemic_status": "inferred"}
        ],
        "audio_notes": [
            {"segment_index": 0, "description": "新闻播报", "epistemic_status": "observed"}
        ],
        "uncertainties": ["人物身份未经证实"],
    }
)


def test_extract_json_plain():
    assert extract_json_object('{"a": 1}') == {"a": 1}


def test_extract_json_fenced():
    text = "前置说明\n```json\n{\"a\": 1}\n```\n后续"
    assert extract_json_object(text) == {"a": 1}


def test_extract_json_embedded():
    assert extract_json_object('noise {"a": {"b": 2}} tail') == {"a": {"b": 2}}


def test_extract_json_missing():
    with pytest.raises(ValueError):
        extract_json_object("no json here")


def test_parse_structured_ok():
    result = parse_structured_analysis(GOOD_JSON)
    assert result.summary
    assert len(result.timeline) == 2
    assert result.timeline[0].epistemic_status == "observed"
    assert result.people[0].epistemic_status == "inferred"


def test_parse_structured_rejects_bad_enum():
    bad = GOOD_JSON.replace('"observed"', '"seeing"')
    with pytest.raises(ModelExecutionError):
        parse_structured_analysis(bad)


class FakePort:
    """返回固定文本的假 Port，按调用次数出结果。"""

    def __init__(self, texts: list[str], fail: bool = False):
        self.texts = list(texts)
        self.fail = fail
        self.calls: list[str] = []

    def analyze_video(self, media_uri, prompt, config):
        self.calls.append(prompt)
        if self.fail:
            raise ModelExecutionError("推理炸了")
        text = self.texts.pop(0) if self.texts else GOOD_JSON
        return VideoAnalysisResult(
            raw_text=text,
            model_id=config.model_id,
            model_revision=config.model_revision,
            resources=ResourceUsage(duration_ms=1234, gpu_name="FAKE"),
        )

    def analyze_images(self, image_uris, prompt, config):  # pragma: no cover
        raise NotImplementedError


class FakeRepo:
    def __init__(self):
        self.items = {}

    def add(self, exec_):
        self.items[exec_.id] = exec_
        return exec_

    def get(self, exec_id):
        return self.items.get(exec_id)

    def save(self, exec_):
        self.items[exec_.id] = exec_
        return exec_


def test_run_video_analysis_structured(tmp_path: Path):
    repo = FakeRepo()
    port = FakePort([GOOD_JSON])
    outcome = run_video_analysis(
        exec_repo=repo,
        port=port,
        media_uri="/fake/test.mov",
        prompt="分析视频",
        config=VideoAnalysisConfig(),
        output_dir=tmp_path,
        structured=True,
    )
    assert outcome.structured is not None
    assert outcome.execution.status == "succeeded"
    assert outcome.execution.duration_ms == 1234
    assert outcome.execution.resource_json["gpu_name"] == "FAKE"
    saved = json.loads(Path(outcome.execution.output_uri).read_text(encoding="utf-8"))
    assert saved["raw_text"] == GOOD_JSON
    assert saved["structured"]["summary"]
    assert saved["parse_error"] is None


def test_run_video_analysis_repair_retry(tmp_path: Path):
    repo = FakeRepo()
    port = FakePort(["不是 JSON", GOOD_JSON])
    outcome = run_video_analysis(
        exec_repo=repo,
        port=port,
        media_uri="/fake/test.mov",
        prompt="分析视频",
        config=VideoAnalysisConfig(),
        output_dir=tmp_path,
        structured=True,
    )
    assert len(port.calls) == 2  # 初次 + 修复重试
    assert outcome.structured is not None
    assert outcome.execution.status == "succeeded"
    assert "---repair---" in outcome.raw_text


def test_run_video_analysis_parse_fail_saves_error(tmp_path: Path):
    repo = FakeRepo()
    port = FakePort(["坏的", "还是坏的"])
    outcome = run_video_analysis(
        exec_repo=repo,
        port=port,
        media_uri="/fake/test.mov",
        prompt="分析视频",
        config=VideoAnalysisConfig(),
        output_dir=tmp_path,
        structured=True,
    )
    assert outcome.structured is None
    assert outcome.execution.status == "failed"
    assert outcome.execution.error_json["stage"] == "parse"
    saved = json.loads(Path(outcome.execution.output_uri).read_text(encoding="utf-8"))
    assert saved["parse_error"]


def test_run_video_analysis_inference_failure(tmp_path: Path):
    repo = FakeRepo()
    port = FakePort([], fail=True)
    outcome = run_video_analysis(
        exec_repo=repo,
        port=port,
        media_uri="/fake/test.mov",
        prompt="分析视频",
        config=VideoAnalysisConfig(),
        output_dir=tmp_path,
        structured=True,
    )
    assert outcome.execution.status == "failed"
    assert outcome.execution.error_json["stage"] == "inference"
    assert outcome.execution.duration_ms is not None
