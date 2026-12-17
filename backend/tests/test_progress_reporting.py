from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4

from app.application.task_runner import report_stage_progress, set_stage


def _run():
    return SimpleNamespace(config_json={"stages": {}})


def test_stage_progress_is_serializable_clamped_and_reset_on_new_queue():
    run = _run()
    set_stage(run, "cinematic", "running")
    report_stage_progress(run, "cinematic", phase="shot_profiles", completed=3, total=12)
    entry = run.config_json["stages"]["cinematic"]
    assert entry["progress"]["percent"] == 25.0
    assert entry["progress"]["completed"] == 3
    assert entry["progress"]["total"] == 12
    datetime.fromisoformat(entry["progress"]["updated_at"])

    report_stage_progress(run, "cinematic", phase="finalizing", completed=99, total=1)
    assert entry["progress"]["completed"] == 1
    assert entry["progress"]["percent"] == 100.0

    set_stage(run, "cinematic", "queued")
    assert "progress" not in entry
    assert "error" not in entry


def test_cinematic_pipeline_reports_phase_progress(monkeypatch, tmp_path):
    import app.application.use_cases.run_cinematic_analysis as pipeline

    def fake_video(**kwargs):
        return SimpleNamespace(
            raw_text='{"segments": []}',
            execution=SimpleNamespace(id=uuid4()),
        )

    monkeypatch.setattr(pipeline, "run_video_analysis", fake_video)
    monkeypatch.setattr(pipeline, "compute_rhythm", lambda _shots: None)
    monkeypatch.setattr(pipeline, "render_film_report", lambda **_kwargs: "# report")

    class Repo:
        def __init__(self):
            self.items = []

        def add(self, item, *args):
            self.items.append(item)
            return item

        def delete_by_run(self, _run_id):
            pass

    progress: list[tuple[str, int, int]] = []
    pipeline.run_cinematic_analysis(
        run_id=uuid4(),
        media_asset_id=uuid4(),
        media_source_uri="C:/fixture.mp4",
        shots=[],
        frames_by_shot={},
        port=object(),
        exec_repo=Repo(),
        evidence_repo=Repo(),
        observation_repo=Repo(),
        sequence_repo=Repo(),
        shot_repo=Repo(),
        output_dir=tmp_path,
        skip_transition_detection=True,
        progress_fn=lambda phase, completed, total: progress.append((phase, completed, total)),
    )

    assert ("shot_profiles", 0, 0) in progress
    assert progress == [
        ("shot_profiles", 0, 0),
        ("movement", 0, 1),
        ("movement", 1, 1),
        ("finalizing", 0, 1),
        ("finalizing", 1, 1),
    ]
