from pathlib import Path

import pytest

from app.domain.modeling import ImageAnalysisConfig, ModelExecutionError, VideoAnalysisConfig
from app.infrastructure.models.wemm_adapter import WeMMTransformersAdapter


def test_analyze_video_missing_file(tmp_path: Path):
    adapter = WeMMTransformersAdapter()
    with pytest.raises(ModelExecutionError, match="不存在"):
        adapter.analyze_video(str(tmp_path / "nope.mp4"), "p", VideoAnalysisConfig())


def test_analyze_images_empty_list():
    adapter = WeMMTransformersAdapter()
    with pytest.raises(ModelExecutionError, match="不能为空"):
        adapter.analyze_images([], "p", ImageAnalysisConfig())


def test_analyze_images_missing_file(tmp_path: Path):
    adapter = WeMMTransformersAdapter()
    with pytest.raises(ModelExecutionError, match="不存在"):
        adapter.analyze_images([str(tmp_path / "nope.jpg")], "p", ImageAnalysisConfig())


def test_analyze_audio_missing_file(tmp_path: Path):
    adapter = WeMMTransformersAdapter()
    from app.domain.modeling import AudioAnalysisConfig

    with pytest.raises(ModelExecutionError, match="不存在"):
        adapter.analyze_audio(str(tmp_path / "nope.wav"), "p", AudioAnalysisConfig())
