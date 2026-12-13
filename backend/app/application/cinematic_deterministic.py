"""确定性影视分析能力（PRD Phase 6）。

不依赖模型、可复算：色彩统计（像素）、剪辑节奏（镜头时长）、
转场分类（场景检测 score 规则）、Sequence 聚合（setting 连续性）、
声画关系（时间重叠）、整片报告渲染（模板化，非模型长文本）。
"""

import statistics
from collections import Counter

from app.domain.cinematic import (
    AudioEvent,
    AudiovisualRelation,
    ColorStats,
    EmotionTimelineEntry,
    RhythmStats,
    SequenceGroup,
    ShotProfile,
    TransitionRecord,
)
from app.domain.timeline import Shot, ShotBoundary


# ---- FR-027 色彩统计（数值部分） ----

def compute_color_stats(image_uri: str) -> ColorStats:
    from PIL import Image

    with Image.open(image_uri) as img:
        img = img.convert("RGB").resize((64, 36))
        pixels = list(img.getdata())
    n = len(pixels)
    r = sum(p[0] for p in pixels) / n
    g = sum(p[1] for p in pixels) / n
    b = sum(p[2] for p in pixels) / n
    luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
    saturation = 0.0
    for p in pixels:
        mx, mn = max(p), min(p)
        saturation += (mx - mn)
    return ColorStats(
        mean_r=round(r, 1), mean_g=round(g, 1), mean_b=round(b, 1),
        luminance=round(luminance, 1),
        warmth=round((r - b) / 255, 3),
        saturation=round(saturation / n, 1),
    )


# ---- FR-042 / FR-043 剪辑节奏 ----

def compute_rhythm(shots: list[Shot]) -> RhythmStats:
    ordered = [s.duration_us for s in sorted(shots, key=lambda s: s.index)]
    durations = sorted(ordered)
    n = len(durations)
    mean = statistics.fmean(durations)
    median = statistics.median(durations)
    std = statistics.pstdev(durations) if n > 1 else 0.0

    # 趋势：按时间顺序比较前后半平均时长（>15% 差异才算变化）
    trend = "steady"
    if n >= 4:
        half = n // 2
        first = statistics.fmean(ordered[:half])
        second = statistics.fmean(ordered[half:])
        if first > 0:
            ratio = second / first
            if ratio < 0.85:
                trend = "accelerating"  # 镜头变短，剪辑变快
            elif ratio > 1.15:
                trend = "decelerating"
            else:
                trend = "steady"
    note = (
        f"{n} shots; duration mean {mean/1e6:.2f}s median {median/1e6:.2f}s "
        f"std {std/1e6:.2f}s; trend={trend}"
    )
    return RhythmStats(
        shot_count=n,
        total_duration_us=sum(durations),
        duration_min_us=durations[0],
        duration_max_us=durations[-1],
        duration_mean_us=round(mean, 1),
        duration_median_us=round(median, 1),
        duration_std_us=round(std, 1),
        pacing_trend=trend,
        note=note,
    )


# ---- FR-044 转场分类 ----

# score 规则：≥0.5 → hard_cut；0.15–0.5 → soft_candidate（可能是叠化/弱切）；
# <0.15（未达检测阈值的残差）不登记。阈值依据 CI-EVAL-001 观察（真切点
# score 0.19–0.69，镜头内运动 ≤0.071）。
_HARD_CUT = 0.5
_SOFT = 0.15


def classify_transitions(boundaries: list[ShotBoundary]) -> list[TransitionRecord]:
    records = []
    for b in boundaries:
        score = b.score
        if score is None:
            t = "unknown"
        elif score >= _HARD_CUT:
            t = "hard_cut"
        elif score >= _SOFT:
            t = "soft_candidate"
        else:
            continue
        records.append(TransitionRecord(
            timestamp_us=b.timestamp_us, score=score, transition_type=t
        ))
    return records


# ---- FR-045 Sequence 聚合（setting 连续性） ----

_SETTING_KEYWORDS = [
    (("vehicle", "car", "van", "bus", "truck"), "vehicle_interior"),
    (("aerial", "coastal", "cliff", "overlooking", "bird", "drone"), "exterior_aerial"),
    (("road", "highway", "street"), "exterior_road"),
    (("room", "building", "office", "indoor"), "building_interior"),
]


def normalize_setting(text: str) -> str:
    """把自由文本 setting 归一为粗粒度标签（确定性规则）。"""
    low = (text or "").lower()
    if "interior" in low or "inside" in low:
        for keywords, label in _SETTING_KEYWORDS:
            if any(k in low for k in keywords):
                return label
        return "interior_unspecified"
    for keywords, label in _SETTING_KEYWORDS:
        if any(k in low for k in keywords):
            return label
    return "unknown"


def group_sequences(
    shots: list[Shot], profiles: dict[int, ShotProfile]
) -> list[SequenceGroup]:
    """把连续且归一化 setting 相同的 Shot 归为一个 Sequence。"""
    groups: list[SequenceGroup] = []
    for shot in sorted(shots, key=lambda s: s.index):
        profile = profiles.get(shot.index)
        setting = normalize_setting(profile.setting if profile else "")
        if groups and groups[-1].label == setting:
            groups[-1].shot_indexes.append(shot.index)
            groups[-1].end_us = shot.end_us
        else:
            groups.append(SequenceGroup(
                index=len(groups),
                label=setting or "unknown",
                shot_indexes=[shot.index],
                start_us=shot.start_us,
                end_us=shot.end_us,
            ))
    return groups


# ---- FR-035 声画关系（时间重叠对齐；source_visible 允许 unknown） ----

def align_audiovisual(
    audio_events: list[AudioEvent],
    shots: list[Shot],
) -> list[AudiovisualRelation]:
    relations: list[AudiovisualRelation] = []
    for i, ev in enumerate(audio_events):
        ev_start, ev_end = ev.start_s, ev.end_s
        overlaps = [
            s.index for s in shots
            if (s.start_us / 1e6) < ev_end and (s.end_us / 1e6) > ev_start
        ]
        if not overlaps:
            continue
        if ev.category == "speech":
            rel = "speech_over_shot"
        elif ev.category == "music":
            rel = "music_over_shot"
        elif ev.category in ("ambient", "noise"):
            rel = "ambient"
        else:
            rel = "unknown"
        relations.append(AudiovisualRelation(
            audio_index=i,
            shot_indexes=overlaps,
            relation=rel,
            source_visible="unknown",  # 语义来源判断需人工/模型复核，先标 unknown
            note=ev.description[:120],
        ))
    return relations


# ---- FR-051/052 行动与情绪时间线 ----

def build_emotion_timeline(
    shots: list[Shot], profiles: dict[int, ShotProfile]
) -> list[EmotionTimelineEntry]:
    entries = []
    for shot in sorted(shots, key=lambda s: s.index):
        p = profiles.get(shot.index)
        if p is None:
            continue
        entries.append(EmotionTimelineEntry(
            shot_index=shot.index,
            start_s=shot.start_us / 1e6,
            end_s=shot.end_us / 1e6,
            action=p.visible_action,
            emotion_observable=p.emotion_observable,
            emotion_inferred=p.emotion_inferred,
            confidence=p.confidence,
        ))
    return entries


# ---- 整片报告（FR-066 式模板渲染，数据不依赖模型长文本） ----

def render_film_report(
    *,
    media_filename: str,
    shots: list[Shot],
    profiles: dict[int, ShotProfile],
    color_stats: dict[int, ColorStats],
    rhythm: RhythmStats,
    transitions: list[TransitionRecord],
    movement_note: str,
    audio_events: list[AudioEvent],
    relations: list[AudiovisualRelation],
    sequences: list[SequenceGroup],
    emotion_timeline: list[EmotionTimelineEntry],
) -> str:
    lines = [
        f"# 影片分析报告：{media_filename}",
        "",
        f"- 镜头数：{len(shots)}；总时长：{rhythm.total_duration_us/1e6:.2f}s",
        f"- 剪辑节奏：{rhythm.pacing_trend}（{rhythm.note}）",
        f"- 转场：{sum(1 for t in transitions if t.transition_type=='hard_cut')} 硬切 / "
        f"{sum(1 for t in transitions if t.transition_type=='soft_candidate')} 疑似软切",
        "",
        "## Sequence 结构",
        "",
    ]
    for seq in sequences:
        lines.append(
            f"{seq.index + 1}. **{seq.label}** — shots {seq.shot_indexes} "
            f"（{seq.start_us/1e6:.2f}s–{seq.end_us/1e6:.2f}s）"
        )
    lines += ["", "## 摄影机运动", "", movement_note, "", "## 声画关系", ""]
    if not relations:
        lines.append("（无）")
    for rel in relations:
        ev = audio_events[rel.audio_index]
        lines.append(
            f"- [{ev.start_s:.2f}s–{ev.end_s:.2f}s] {rel.relation} → shots "
            f"{rel.shot_indexes}（source_visible={rel.source_visible}）"
            f"{('：' + rel.note) if rel.note else ''}"
        )
    lines += ["", "## 逐镜分析", ""]
    for shot in sorted(shots, key=lambda s: s.index):
        p = profiles.get(shot.index)
        c = color_stats.get(shot.index)
        if p is None:
            continue
        lines.append(
            f"### Shot {shot.index}（{shot.start_us/1e6:.2f}s–{shot.end_us/1e6:.2f}s）"
        )
        lines.append(f"- 景别/视角：{p.shot_size.value} / {p.camera_angle.value}")
        if p.composition:
            lines.append(
                f"- 构图：{p.composition.subject_position}；{p.composition.visual_organization}"
            )
        lines.append(f"- 动作：{p.visible_action or '—'}")
        lines.append(f"- 可观察情绪：{p.emotion_observable or '—'}")
        if p.emotion_inferred:
            lines.append(f"- 情绪推断（不确定）：{p.emotion_inferred}")
        if c:
            lines.append(
                f"- 色彩：亮度 {c.luminance}，冷暖 {c.warmth:+.2f}，"
                f"RGB ({c.mean_r:.0f},{c.mean_g:.0f},{c.mean_b:.0f})"
            )
        e = next((x for x in emotion_timeline if x.shot_index == shot.index), None)
        if e and e.emotion_observable:
            lines.append(f"- 时间线索：{e.action[:100]}")
    lines += [
        "",
        "---",
        "*本报告由结构化分析结果模板渲染生成；模型字段均带置信度与证据帧，"
        "情绪推断已标记不确定。*",
    ]
    return "\n".join(lines)
