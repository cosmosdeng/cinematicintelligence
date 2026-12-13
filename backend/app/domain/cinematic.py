"""影视分析能力的输出 Schema（PRD Phase 6）。

每项能力的输入契约 / 证据规则 / 置信度规则见
`docs/CINEMATIC_ANALYSIS.md`（能力清单）。时间单位：秒（相对媒体起点）
或整数微秒（入库字段），区间左闭右开。
"""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class ShotSize(StrEnum):
    extreme_wide = "extreme_wide"
    wide = "wide"
    medium = "medium"
    close_up = "close_up"
    extreme_close_up = "extreme_close_up"
    unknown = "unknown"


class CameraAngle(StrEnum):
    eye_level = "eye_level"
    high = "high"
    low = "low"
    dutch = "dutch"
    overhead = "overhead"
    unknown = "unknown"


class CameraMovement(StrEnum):
    static = "static"
    pan = "pan"
    tilt = "tilt"
    dolly = "dolly"
    handheld = "handheld"
    zoom = "zoom"
    aerial_drift = "aerial_drift"
    unknown = "unknown"


class CompositionAnalysis(BaseModel):
    """构图分析（FR-021）。"""

    subject_position: str = Field(description="主体在画面中的位置（如 center-left）")
    visual_organization: str = Field(description="画面组织方式（层次/引导线/对称等）")
    notes: str = ""


class ShotProfile(BaseModel):
    """单镜头静态档案：构图 / 景别 / 视角 / 可观察动作与情绪 / 色彩印象。

    证据规则：全部字段必须来自当前帧可见内容；
    情绪分两层——emotion_observable（可见表现，observed）与
    emotion_inferred（心理推断，inferred/uncertain，可空）。
    """

    shot_size: ShotSize = ShotSize.unknown
    camera_angle: CameraAngle = CameraAngle.unknown
    composition: CompositionAnalysis | None = None
    visible_action: str = ""
    observable_cues: list[str] = Field(default_factory=list)
    emotion_observable: str | None = None
    emotion_inferred: str | None = Field(
        default=None, description="心理推断，必须标记 uncertain 语义"
    )
    color_impression: str = ""
    setting: str = Field(default="", description="场景/环境标签（用于 Sequence 聚合）")
    confidence: float | None = None


class MovementSegment(BaseModel):
    """时序运动段（FR-022 摄影机运动 / FR-023 主体运动）。"""

    start_s: float
    end_s: float
    camera_movement: CameraMovement = CameraMovement.unknown
    camera_movement_note: str = ""
    subject_movement: str = ""
    confidence: float | None = None


class ColorStats(BaseModel):
    """确定性色彩统计（FR-027 数值部分；由像素计算，非模型输出）。"""

    mean_r: float
    mean_g: float
    mean_b: float
    luminance: float = Field(description="平均亮度 0-255")
    warmth: float = Field(description="(R-B)/255，正=暖 负=冷")
    saturation: float = Field(description="平均饱和度 0-255")


class RhythmStats(BaseModel):
    """剪辑节奏统计（FR-042/FR-043，确定性计算）。"""

    shot_count: int
    total_duration_us: int
    duration_min_us: int
    duration_max_us: int
    duration_mean_us: float
    duration_median_us: float
    duration_std_us: float
    pacing_trend: str = Field(description="accelerating | steady | decelerating | mixed")
    note: str = ""


class TransitionRecord(BaseModel):
    """转场分类（FR-044；基于场景检测 score 的确定性规则）。"""

    timestamp_us: int
    score: float | None = None
    transition_type: str = Field(description="hard_cut | soft_candidate | unknown")


class AudioEvent(BaseModel):
    """声音事件（FR-033/034 的最小契约）。"""

    start_s: float
    end_s: float
    category: str = Field(description="speech | music | ambient | noise | silence")
    description: str = ""


class AudiovisualRelation(BaseModel):
    """声画关系（FR-035）。source_visible 允许 unknown。"""

    audio_index: int
    shot_indexes: list[int]
    relation: str = Field(description="speech_over_shot | music_over_shot | ambient | unknown")
    source_visible: str = Field(description="yes | no | unknown")
    note: str = ""


class EmotionTimelineEntry(BaseModel):
    """人物行动与情绪时间线（FR-051/FR-052）。"""

    shot_index: int
    start_s: float
    end_s: float
    action: str = ""
    emotion_observable: str | None = None
    emotion_inferred: str | None = None
    confidence: float | None = None


class SequenceGroup(BaseModel):
    """Sequence 组织（FR-045）：连续 Scene/Shot 的高层段落。"""

    index: int
    label: str
    shot_indexes: list[int]
    start_us: int
    end_us: int


class CinematicAnalysisBundle(BaseModel):
    """一次影视分析的完整结构化结果（整片报告的数据源）。"""

    media_asset_id: str | None = None
    analysis_run_id: str | None = None
    shot_profiles: dict[int, ShotProfile] = Field(default_factory=dict)
    color_stats: dict[int, ColorStats] = Field(default_factory=dict)
    movement_segments: list[MovementSegment] = Field(default_factory=list)
    rhythm: RhythmStats | None = None
    transitions: list[TransitionRecord] = Field(default_factory=list)
    audio_events: list[AudioEvent] = Field(default_factory=list)
    audiovisual_relations: list[AudiovisualRelation] = Field(default_factory=list)
    emotion_timeline: list[EmotionTimelineEntry] = Field(default_factory=list)
    sequences: list[SequenceGroup] = Field(default_factory=list)
    extras: dict[str, Any] = Field(default_factory=dict)
