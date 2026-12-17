import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from evaluate_shot_boundaries import evaluate, match_boundaries  # noqa: E402

TOL = 500_000  # 0.5s


def test_match_exact():
    tp, pairs, fp, fn = match_boundaries([1_000_000, 2_000_000], [1_000_000, 2_000_000], TOL)
    assert tp == 2 and not fp and not fn


def test_match_within_tolerance():
    tp, pairs, fp, fn = match_boundaries([1_400_000], [1_000_000], TOL)
    assert tp == 1 and not fp and not fn


def test_match_out_of_tolerance():
    tp, pairs, fp, fn = match_boundaries([1_600_000], [1_000_000], TOL)
    assert tp == 0 and len(fp) == 1 and len(fn) == 1


def test_match_is_one_to_one():
    # 两个检测点挤在同一标注点附近，只应配对一次
    tp, pairs, fp, fn = match_boundaries([1_000_000, 1_100_000], [1_050_000], TOL)
    assert tp == 1 and len(fp) == 1 and not fn


def test_evaluate_metrics():
    r = evaluate([1_000_000, 2_000_000, 9_000_000], [1_000_000, 2_200_000, 5_000_000], TOL)
    assert r["tp"] == 2
    assert r["fp"] == 1
    assert r["fn"] == 1
    assert abs(r["precision"] - 2 / 3) < 1e-9
    assert abs(r["recall"] - 2 / 3) < 1e-9
    assert abs(r["f1"] - 2 / 3) < 1e-9


def test_annotation_file_sane():
    data = json.loads(
        (PROJECT_ROOT / "tests" / "annotations" / "test_mov_shots.json").read_text(encoding="utf-8")
    )
    shots = data["shots"]
    boundaries = data["boundaries_us"]
    assert len(shots) == len(boundaries) + 1
    # 区间左闭右开、首尾衔接、不重叠
    assert shots[0]["start_us"] == 0
    assert shots[-1]["end_us"] == data["duration_us"]
    for a, b in zip(shots, shots[1:]):
        assert a["end_us"] == b["start_us"]
    for s, e in zip(shots, [x["end_us"] for x in shots]):
        assert s["start_us"] < s["end_us"]
    assert boundaries == [s["start_us"] for s in shots[1:]]
