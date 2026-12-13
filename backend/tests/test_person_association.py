from uuid import uuid4

import pytest

from app.application.person_association import (
    Cluster,
    PersonMention,
    cluster_mentions,
    parse_comparison,
    parse_detections,
    should_merge,
)
from app.domain.modeling import ModelExecutionError


def _mention(idx: int, identifiable: bool = True) -> PersonMention:
    return PersonMention(
        shot_id=uuid4(),
        shot_index=idx,
        timestamp_us=idx * 1_000_000,
        description=f"person in shot {idx}",
        identifiable=identifiable,
        confidence=0.9,
        frame_uri=f"/frames/{idx}.jpg",
    )


def test_parse_detections():
    persons = parse_detections(
        '{"persons": [{"description": "bald man", "identifiable": true, "confidence": 0.9}]}'
    )
    assert len(persons) == 1 and persons[0]["description"] == "bald man"


def test_parse_detections_rejects_bad_shape():
    with pytest.raises(ModelExecutionError):
        parse_detections('{"persons": 5}')


def test_parse_comparison():
    c = parse_comparison('{"decision": "same", "confidence": 0.85, "basis": "face"}')
    assert c["decision"] == "same" and c["confidence"] == 0.85


def test_parse_comparison_rejects_bad_decision():
    with pytest.raises(ModelExecutionError):
        parse_comparison('{"decision": "maybe", "confidence": 0.5, "basis": ""}')


def test_should_merge_rules():
    assert should_merge({"decision": "same", "confidence": 0.9, "basis": ""})
    assert not should_merge({"decision": "same", "confidence": 0.5, "basis": ""})
    assert not should_merge({"decision": "different", "confidence": 0.9, "basis": ""})
    assert not should_merge({"decision": "unknown", "confidence": 0.9, "basis": ""})


def test_cluster_two_identities_alternating():
    """真值模式：奇数 shot = 人 A，偶数 shot = 人 B。"""
    mentions = [_mention(i) for i in range(1, 7)]  # 1..6

    def compare(m1, m2):
        same = (m1.shot_index % 2) == (m2.shot_index % 2)
        return {
            "decision": "same" if same else "different",
            "confidence": 0.95 if same else 0.95,
            "basis": "facial match" if same else "different faces",
        }

    clusters, comparisons = cluster_mentions(mentions, compare)
    assert len(clusters) == 2
    sizes = sorted(len(c.members) for c in clusters)
    assert sizes == [3, 3]
    # 每个后续 mention 与既有簇 exemplar 至多比较一次即归位
    assert len(comparisons) >= 4


def test_cluster_unknown_never_merges():
    mentions = [_mention(i) for i in range(1, 5)]

    def compare(m1, m2):
        return {"decision": "unknown", "confidence": 0.5, "basis": "face obscured"}

    clusters, comparisons = cluster_mentions(mentions, compare)
    assert len(clusters) == 4  # 全部拒绝合并
    assert all(c["decision"] == "unknown" for c in comparisons)


def test_cluster_low_confidence_same_refused():
    mentions = [_mention(1), _mention(2)]

    def compare(m1, m2):
        return {"decision": "same", "confidence": 0.6, "basis": "similar clothing only"}

    clusters, _ = cluster_mentions(mentions, compare)
    assert len(clusters) == 2  # 低置信 same 不合并


def test_non_identifiable_not_clustered():
    mentions = [_mention(1), _mention(2, identifiable=False), _mention(3)]
    clusters, _ = cluster_mentions(
        mentions,
        lambda a, b: {"decision": "same", "confidence": 0.95, "basis": "face"},
    )
    assert len(clusters) == 1
    assert len(clusters[0].members) == 2  # 手部 mention 不参与
