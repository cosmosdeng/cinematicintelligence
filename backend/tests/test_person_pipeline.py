from pathlib import Path
from uuid import uuid4

from app.application.person_association import PersonMention
from app.application.use_cases.run_person_pipeline import run_person_pipeline
from app.domain.modeling import (
    ImageAnalysisConfig,
    ImageAnalysisResult,
    ResourceUsage,
)
from app.domain.timeline import Frame, Shot


class FakePort:
    """检测按序返回预置文本；比较按帧索引的真值身份判定（奇偶分 A/B）。"""

    def __init__(self, detect_texts: list[str], forced_compare: str | None = None):
        self.detect_texts = list(detect_texts)
        self.forced_compare = forced_compare
        self.compare_calls = 0

    @staticmethod
    def _frame_idx(uri: str) -> int:
        return int(Path(uri).stem.split("_")[1])

    def analyze_images(self, image_uris, prompt, config):
        if "List every person visible" in prompt:
            text = self.detect_texts.pop(0)
        else:
            self.compare_calls += 1
            if self.forced_compare == "unknown":
                text = UNKNOWN
            else:
                i, j = self._frame_idx(image_uris[0]), self._frame_idx(image_uris[1])
                text = SAME if i % 2 == j % 2 else DIFF
        return ImageAnalysisResult(
            raw_text=text, model_id="fake", model_revision="r", resources=ResourceUsage(duration_ms=1)
        )

    def analyze_video(self, *a, **k):  # pragma: no cover
        raise NotImplementedError

    def analyze_audio(self, *a, **k):  # pragma: no cover
        raise NotImplementedError


class FakeRepo:
    def __init__(self):
        self.items = []

    def add(self, item):
        self.items.append(item)
        return item

    def save(self, item):
        return item


DETECT_A = '{"persons": [{"description": "bald bearded man", "identifiable": true, "confidence": 0.9}]}'
DETECT_B = '{"persons": [{"description": "blonde man in collar", "identifiable": true, "confidence": 0.9}]}'
DETECT_HAND = '{"persons": [{"description": "hand holding beads", "identifiable": false, "confidence": 0.8}]}'
DETECT_NONE = '{"persons": []}'
SAME = '{"decision": "same", "confidence": 0.95, "basis": "identical facial features"}'
DIFF = '{"decision": "different", "confidence": 0.95, "basis": "different faces"}'
UNKNOWN = '{"decision": "unknown", "confidence": 0.5, "basis": "face obscured"}'


def _build_shots(n: int):
    shots, frames = [], {}
    for i in range(n):
        shot = Shot(
            scene_id=uuid4(),
            analysis_run_id=uuid4(),
            index=i,
            start_us=i * 1_000_000,
            end_us=(i + 1) * 1_000_000,
            duration_us=1_000_000,
        )
        frames[shot.id] = Frame(
            shot_id=shot.id,
            timestamp_us=i * 1_000_000 + 500_000,
            image_uri=f"/frames/shot_{i}.jpg",
        )
        shots.append(shot)
    return shots, frames


def test_pipeline_end_to_end(tmp_path: Path):
    """4 shots：A/B/A/B 交替 + 按真值成对比较 → 2 实体 4 出现。"""
    shots, frames = _build_shots(4)
    port = FakePort(detect_texts=[DETECT_A, DETECT_B, DETECT_A, DETECT_B])
    exec_repo, evidence_repo, obs_repo = FakeRepo(), FakeRepo(), FakeRepo()
    entity_repo, occ_repo = FakeRepo(), FakeRepo()

    result = run_person_pipeline(
        run_id=uuid4(),
        project_id=uuid4(),
        media_asset_id=uuid4(),
        shots=shots,
        frames_by_shot=frames,
        port=port,
        exec_repo=exec_repo,
        evidence_repo=evidence_repo,
        observation_repo=obs_repo,
        entity_repo=entity_repo,
        occurrence_repo=occ_repo,
        output_dir=tmp_path,
    )

    assert result.detect_calls == 4
    assert len(result.mentions) == 4
    assert len(result.entities) == 2
    assert len(result.occurrences) == 4
    # 每个 mention 一条 observed 观察 + 合并产生的 inferred 链接
    observed = [o for o in result.observations if o.epistemic_status == "observed"]
    inferred = [o for o in result.observations if o.epistemic_status == "inferred"]
    assert len(observed) == 4
    assert len(inferred) == 2  # 两个非 exemplar 成员各一条合并依据
    # 证据帧齐全
    assert len(evidence_repo.items) == 4
    assert all(o.evidence_ids for o in observed)


def test_pipeline_unknown_keeps_separate(tmp_path: Path):
    shots, frames = _build_shots(2)
    port = FakePort(detect_texts=[DETECT_A, DETECT_A], forced_compare="unknown")
    result = run_person_pipeline(
        run_id=uuid4(),
        project_id=uuid4(),
        media_asset_id=uuid4(),
        shots=shots,
        frames_by_shot=frames,
        port=port,
        exec_repo=FakeRepo(),
        evidence_repo=FakeRepo(),
        observation_repo=FakeRepo(),
        entity_repo=FakeRepo(),
        occurrence_repo=FakeRepo(),
        output_dir=tmp_path,
    )
    assert len(result.entities) == 2  # 不合并
    unknown_obs = [o for o in result.observations if o.epistemic_status == "unknown"]
    assert len(unknown_obs) == 1
    assert "unknown" in unknown_obs[0].content


def test_pipeline_hand_only_no_entity(tmp_path: Path):
    shots, frames = _build_shots(1)
    port = FakePort(detect_texts=[DETECT_HAND])
    result = run_person_pipeline(
        run_id=uuid4(),
        project_id=uuid4(),
        media_asset_id=uuid4(),
        shots=shots,
        frames_by_shot=frames,
        port=port,
        exec_repo=FakeRepo(),
        evidence_repo=FakeRepo(),
        observation_repo=FakeRepo(),
        entity_repo=FakeRepo(),
        occurrence_repo=FakeRepo(),
        output_dir=tmp_path,
    )
    assert result.entities == []
    assert result.occurrences == []
    assert len(result.observations) == 1  # 保留观察但不建实体
    assert result.observations[0].epistemic_status == "observed"


def test_pipeline_reports_detection_clustering_and_persisting_progress(tmp_path: Path):
    shots, frames = _build_shots(4)
    port = FakePort(detect_texts=[DETECT_A, DETECT_B, DETECT_A, DETECT_B])
    progress: list[tuple[str, int, int]] = []

    result = run_person_pipeline(
        run_id=uuid4(),
        project_id=uuid4(),
        media_asset_id=uuid4(),
        shots=shots,
        frames_by_shot=frames,
        port=port,
        exec_repo=FakeRepo(),
        evidence_repo=FakeRepo(),
        observation_repo=FakeRepo(),
        entity_repo=FakeRepo(),
        occurrence_repo=FakeRepo(),
        output_dir=tmp_path,
        progress_fn=lambda phase, completed, total: progress.append((phase, completed, total)),
    )

    detection = [item for item in progress if item[0] == "person_detection"]
    assert detection == [
        ("person_detection", 0, 4),
        ("person_detection", 1, 4),
        ("person_detection", 2, 4),
        ("person_detection", 3, 4),
        ("person_detection", 4, 4),
    ]
    clustering = [item for item in progress if item[0] == "person_clustering"]
    assert clustering[0] == ("person_clustering", 0, 4)
    assert clustering[-1] == ("person_clustering", 4, 4)
    persisting = [item for item in progress if item[0] == "person_persisting"]
    assert persisting == [
        ("person_persisting", 0, len(result.entities)),
        ("person_persisting", 1, len(result.entities)),
        ("person_persisting", 2, len(result.entities)),
    ]
