"""Versioned Shot Schema with per-field provenance.

Flat fields remain the "current effective value" for downstream modules, while
``annotations`` records source/confidence/status/evidence for every key field
and preserves the original model value when a human edits a field.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class FieldStatus(str, Enum):
    VERIFIED = "verified"
    ESTIMATED = "estimated"
    UNCERTAIN = "uncertain"
    UNKNOWN = "unknown"
    UNAVAILABLE = "unavailable"
    HUMAN_EDITED = "human_edited"
    DELEGATED = "delegated_to_filmind"


class Timecode(BaseModel):
    start: float
    end: float
    duration: float
    start_frame: Optional[int] = None
    end_frame: Optional[int] = None
    start_tc: Optional[str] = None
    end_tc: Optional[str] = None
    fps: Optional[float] = None


class Evidence(BaseModel):
    type: str
    timestamp: float
    description: Optional[str] = None
    path: Optional[str] = None


class FieldAnnotation(BaseModel):
    value: Any = None
    source: str
    status: FieldStatus = FieldStatus.UNKNOWN
    confidence: Optional[float] = None
    evidence: List[Evidence] = Field(default_factory=list)
    original_value: Any = None
    updated_at: Optional[str] = None

    @classmethod
    def make(
        cls,
        value: Any,
        source: str,
        status: FieldStatus,
        confidence: Optional[float] = None,
        evidence: Optional[List[Evidence]] = None,
    ) -> "FieldAnnotation":
        return cls(
            value=value,
            source=source,
            status=status,
            confidence=confidence,
            evidence=evidence or [],
        )


class VisualComposition(BaseModel):
    subject_position: Optional[str] = None
    visual_balance: Optional[str] = None
    guiding_line: Optional[str] = None


class Lighting(BaseModel):
    quality: Optional[str] = None
    direction: Optional[str] = None
    contrast: Optional[str] = None
    brightness_distribution: Optional[str] = None
    highlight: Optional[str] = None
    shadow: Optional[str] = None
    midtones: Optional[str] = None
    dynamic_change: Optional[str] = None


class Color(BaseModel):
    dominant_tone: Optional[str] = None
    warm_cool_relation: Optional[str] = None
    visual_color_temperature: Optional[str] = None
    visual_color_temperature_basis: Optional[str] = None
    actual_luminaire_temperature: Optional[str] = "unavailable"


class Motion(BaseModel):
    subject_motion: Optional[str] = None
    camera_motion_intensity: Optional[str] = None
    background_motion: Optional[str] = None
    motion_trend: Optional[str] = None


class SceneObjects(BaseModel):
    props: List[str] = Field(default_factory=list)
    visual_elements: List[str] = Field(default_factory=list)
    spatial_relations: List[str] = Field(default_factory=list)


class Visual(BaseModel):
    description: Optional[str] = None
    shot_size: Optional[str] = None
    camera_angle: Optional[str] = None
    camera_motion: Optional[str] = None
    depth_of_field: Optional[str] = None
    focus: Optional[str] = None
    focus_shift: Optional[str] = None
    composition: Optional[VisualComposition] = None
    lighting: Optional[Lighting] = None
    color: Optional[Color] = None
    motion: Optional[Motion] = None
    objects: Optional[SceneObjects] = None


class Audio(BaseModel):
    dialogue: List[Dict[str, Any]] = Field(default_factory=list)
    music: List[Dict[str, Any]] = Field(default_factory=list)
    sound_effects: List[Dict[str, Any]] = Field(default_factory=list)
    ambience: List[Dict[str, Any]] = Field(default_factory=list)


class EmotionalState(BaseModel):
    category: List[str] = Field(default_factory=list)
    tension: Optional[int] = None


class CharacterDetail(BaseModel):
    description: Optional[str] = None
    position: Optional[str] = None
    expression: Optional[str] = None
    state: Optional[str] = None


class Narrative(BaseModel):
    characters: List[str] = Field(default_factory=list)
    character_ids: List[str] = Field(default_factory=list)
    character_details: List[CharacterDetail] = Field(default_factory=list)
    actions: List[str] = Field(default_factory=list)
    events: List[str] = Field(default_factory=list)
    emotional_state: Optional[EmotionalState] = None


class Shot(BaseModel):
    schema_version: str = "0.2"
    project_id: str
    shot_id: str
    scene_id: Optional[str] = None
    timecode: Timecode
    visual: Visual
    audio: Audio = Field(default_factory=Audio)
    narrative: Narrative = Field(default_factory=Narrative)
    evidence: List[Evidence] = Field(default_factory=list)
    annotations: Dict[str, FieldAnnotation] = Field(default_factory=dict)
    keyframes: List[str] = Field(default_factory=list)
    transcription: Dict[str, Any] = Field(default_factory=dict)
    detector_source: str = "frame_diff"
    detection_verification: Dict[str, Any] = Field(default_factory=dict)
    # FilmSens parsing status (structure/keyframes/transcript) is independent
    # from semantic understanding, which is owned by FilmMind.
    parse_status: str = "pending"
    semantic_status: str = "delegated_to_filmind"
    analysis_status: str = "pending"
    analysis_errors: List[str] = Field(default_factory=list)
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


def annotate_all(shot: Shot, source: str, status: FieldStatus, confidence: Optional[float] = None) -> None:
    """Fill missing annotations so no key field is silently untracked."""
    fields = {
        "description": shot.visual.description,
        "shot_size": shot.visual.shot_size,
        "camera_angle": shot.visual.camera_angle,
        "camera_motion": shot.visual.camera_motion,
        "depth_of_field": shot.visual.depth_of_field,
        "focus_shift": shot.visual.focus_shift,
        "guiding_line": shot.visual.composition.guiding_line if shot.visual.composition else None,
        "visual_color_temperature": shot.visual.color.visual_color_temperature if shot.visual.color else None,
        "objects": shot.visual.objects,
        "dialogue": shot.audio.dialogue,
        "music": shot.audio.music,
        "sound_effects": shot.audio.sound_effects,
        "ambience": shot.audio.ambience,
    }
    for name, value in fields.items():
        if name not in shot.annotations:
            current_status = status if value not in (None, [], "unknown") else FieldStatus.UNKNOWN
            shot.annotations[name] = FieldAnnotation.make(value, source, current_status, confidence)
