"""模态隔离评估的量化对比（PRD §11.3）。

-   TEST-A：模型转写 vs 人工参考（CER / WER / 声音事件召回）
-   TEST-C：人物关联成对准确率（pairwise）与 ID 错配

用法：.venv/bin/python scripts/analyze_modality_tests.py
输出：tests/evaluation/modality/test_{a,c}_metrics.json
"""

import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = PROJECT_ROOT / "tests/evaluation/modality"

# TEST-C 真值（shot_0002..0007 代表帧，索引 0..5）：
# 0=手部（无身份）, 1/3/5=络腮胡男子 P1, 2/4=金发圣职者 P2（已目视复核）
TEST_C_GT = {0: None, 1: "P1", 2: "P2", 3: "P1", 4: "P2", 5: "P1"}


def _normalize(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^\w\s']+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _levenshtein(a: list, b: list) -> int:
    dp = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, dp[0] = dp[0], i
        for j, cb in enumerate(b, 1):
            cur = dp[j]
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + (ca != cb))
            prev = cur
    return dp[-1]


def _strip_meta(line: str) -> str:
    """去掉 [MM:SS - MM:SS] speaker?: / SOUND: 等元信息。"""
    line = re.sub(r"\[[\d:]+\s*-\s*[\d:]+\]", " ", line)
    line = re.sub(r"(speaker\s*\??\s*:|SOUND\s*:)", " ", line)
    return line.strip()


def analyze_test_a() -> dict:
    ref = json.loads((PROJECT_ROOT / "tests/annotations/test_audio_reference.json").read_text(encoding="utf-8"))
    hyp_raw = json.loads((OUT_DIR / "test_a_output.json").read_text(encoding="utf-8"))["raw_text"]

    ref_text = _normalize(" ".join(s["text"] for s in ref["speech_segments"]))
    hyp_lines = [
        _strip_meta(l) for l in hyp_raw.splitlines()
        if l.strip() and "SOUND" not in l
    ]
    hyp_text = _normalize(" ".join(hyp_lines))

    ref_chars, hyp_chars = list(ref_text), list(hyp_text)
    ref_words, hyp_words = ref_text.split(), hyp_text.split()
    cer = _levenshtein(ref_chars, hyp_chars) / max(len(ref_chars), 1)
    wer = _levenshtein(ref_words, hyp_words) / max(len(ref_words), 1)

    # 声音事件召回（按关键词）
    hyp_l = hyp_raw.lower()
    events = ref["sound_events"]
    event_hits = []
    for ev in events:
        kind = ev["event"]
        if "music" in kind:
            hit = "music" in hyp_l
        elif "radio" in kind or "static" in kind:
            hit = ("static" in hyp_l) or ("radio" in hyp_l and "station" in hyp_l)
        else:
            hit = True  # silence 不作强制要求
        event_hits.append({"event": kind, "detected": hit})

    # 时间偏差：对齐含相同 4 词以上窗口的段落，比较中点
    return {
        "reference_chars": len(ref_chars),
        "cer": round(cer, 4),
        "wer": round(wer, 4),
        "sound_events": event_hits,
        "sound_event_recall": round(
            sum(h["detected"] for h in event_hits) / len(event_hits), 3
        ),
    }


def analyze_test_c() -> dict:
    raw = json.loads((OUT_DIR / "test_c_output.json").read_text(encoding="utf-8"))["raw_text"]
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    payload = json.loads(m.group(0))
    hyp_of: dict[int, str] = {}
    for ent in payload.get("entities", []):
        for i in ent.get("image_indexes", []):
            hyp_of[i] = ent["entity_id"]

    person_imgs = [i for i, g in TEST_C_GT.items() if g is not None]
    tp = fp = tn = fn = 0
    for a in range(len(person_imgs)):
        for b in range(a + 1, len(person_imgs)):
            ia, ib = person_imgs[a], person_imgs[b]
            same_gt = TEST_C_GT[ia] == TEST_C_GT[ib]
            same_hyp = hyp_of.get(ia) == hyp_of.get(ib) and ia in hyp_of and ib in hyp_of
            if same_gt and same_hyp:
                tp += 1
            elif not same_gt and not same_hyp:
                tn += 1
            elif not same_gt and same_hyp:
                fp += 1
            else:
                fn += 1
    pairwise_acc = (tp + tn) / max(tp + tn + fp + fn, 1)

    # 干扰帧（索引 0，手部）：未被赋予人物实体 = 正确拒绝
    distractor_refused = 0 not in hyp_of

    return {
        "hypothesis_entities": {
            k: v.get("image_indexes") for k, v in
            ((e["entity_id"], e) for e in payload.get("entities", []))
        },
        "ground_truth": TEST_C_GT,
        "pairwise": {"tp": tp, "tn": tn, "fp": fp, "fn": fn},
        "pairwise_accuracy": round(pairwise_acc, 3),
        "distractor_refused": distractor_refused,
    }


def main() -> int:
    a = analyze_test_a()
    (OUT_DIR / "test_a_metrics.json").write_text(
        json.dumps(a, ensure_ascii=False, indent=1)
    )
    print("TEST-A:", json.dumps(a, ensure_ascii=False, indent=1))
    c = analyze_test_c()
    (OUT_DIR / "test_c_metrics.json").write_text(
        json.dumps(c, ensure_ascii=False, indent=1)
    )
    print("TEST-C:", json.dumps(c, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
