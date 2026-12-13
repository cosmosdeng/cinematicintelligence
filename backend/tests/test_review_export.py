import json

from fastapi.testclient import TestClient


def _setup_observation(client: TestClient, test_mov) -> tuple[str, str]:
    """建 run + 造一条 observation（通过 person-analysis 代价高，直接入库）。"""
    project_id = client.post("/api/projects", json={"name": "审阅测试"}).json()["id"]
    media = client.post(
        f"/api/projects/{project_id}/media", json={"source_uri": str(test_mov)}
    ).json()
    client.post(f"/api/media/{media['id']}/probe")
    run = client.post(f"/api/media/{media['id']}/analysis-runs", json={}).json()
    from app.infrastructure.database.base import get_session_factory
    from app.infrastructure.database.repositories import SqlAlchemyObservationRepository
    from app.domain.entities import EpistemicStatus, Observation

    session = get_session_factory()()
    try:
        obs = SqlAlchemyObservationRepository(session).add(Observation(
            analysis_run_id=run["id"] and __import__("uuid").UUID(run["id"]),
            target_type="shot", target_id=__import__("uuid").uuid4(),
            category="cinematic_shot_profile", content="模型原始描述",
            epistemic_status=EpistemicStatus.observed,
        ))
        session.commit()
        return run["id"], str(obs.id)
    finally:
        session.close()


def test_review_accept_flow(client: TestClient, test_mov):
    run_id, obs_id = _setup_observation(client, test_mov)

    resp = client.post(
        f"/api/observations/{obs_id}/review",
        json={"action": "accept", "note": "核对无误"},
    )
    assert resp.status_code == 201, resp.text
    ann = resp.json()
    assert ann["action"] == "accept"

    resp = client.get(f"/api/observations/{obs_id}")
    assert resp.json()["review_status"] == "accepted"

    hist = client.get(f"/api/observations/{obs_id}/annotations").json()
    assert len(hist) == 1 and hist[0]["note"] == "核对无误"


def test_review_correct_keeps_original(client: TestClient, test_mov):
    run_id, obs_id = _setup_observation(client, test_mov)
    resp = client.post(
        f"/api/observations/{obs_id}/review",
        json={"action": "correct", "corrected_content": "人工修正后的描述"},
    )
    assert resp.status_code == 201
    obs = client.get(f"/api/observations/{obs_id}").json()
    assert obs["content"] == "模型原始描述"  # 原始不被覆盖
    assert obs["review_status"] == "corrected"

    exported = client.get(f"/api/analysis-runs/{run_id}/export?format=json").json()
    entry = exported["observations"][0]
    assert entry["content_model"] == "模型原始描述"
    assert entry["content_human"] == "人工修正后的描述"
    assert entry["annotations"][0]["action"] == "correct"


def test_review_correct_requires_content(client: TestClient, test_mov):
    _, obs_id = _setup_observation(client, test_mov)
    resp = client.post(f"/api/observations/{obs_id}/review", json={"action": "correct"})
    assert resp.status_code == 422


def test_export_filters_unreviewed(client: TestClient, test_mov):
    run_id, obs_id = _setup_observation(client, test_mov)
    client.post(f"/api/observations/{obs_id}/review", json={"action": "accept"})

    # 再造一条未审阅的
    from app.infrastructure.database.base import get_session_factory
    from app.infrastructure.database.repositories import SqlAlchemyObservationRepository
    from app.domain.entities import EpistemicStatus, Observation
    from uuid import UUID, uuid4

    session = get_session_factory()()
    try:
        SqlAlchemyObservationRepository(session).add(Observation(
            analysis_run_id=UUID(run_id), target_type="shot", target_id=uuid4(),
            category="emotion_inferred", content="未审阅推断",
            epistemic_status=EpistemicStatus.inferred,
        ))
        session.commit()
    finally:
        session.close()

    all_data = client.get(f"/api/analysis-runs/{run_id}/export?format=json").json()
    assert len(all_data["observations"]) == 2
    filtered = client.get(
        f"/api/analysis-runs/{run_id}/export?format=json&include_unreviewed=false"
    ).json()
    assert len(filtered["observations"]) == 1
    assert filtered["observations"][0]["review_status"] == "accepted"


def test_export_markdown_and_csv(client: TestClient, test_mov):
    run_id, obs_id = _setup_observation(client, test_mov)
    client.post(f"/api/observations/{obs_id}/review", json={"action": "reject", "note": "幻觉"})

    md = client.get(f"/api/analysis-runs/{run_id}/export?format=markdown")
    assert md.status_code == 200
    assert "观察与推断" in md.text and "审阅：rejected" in md.text

    csv_resp = client.get(f"/api/analysis-runs/{run_id}/export?format=csv")
    assert csv_resp.status_code == 200
    assert "shot_index" in csv_resp.text


def test_export_contains_manifest(client: TestClient, test_mov):
    run_id, _ = _setup_observation(client, test_mov)
    data = client.get(f"/api/analysis-runs/{run_id}/export?format=json").json()
    assert data["analysis_run"]["model_manifest"] is not None
    assert data["analysis_run"]["config_json"] is not None
    assert data["media"]["filename"] == "test.mov"


def test_patch_annotation(client: TestClient, test_mov):
    _, obs_id = _setup_observation(client, test_mov)
    ann = client.post(
        f"/api/observations/{obs_id}/review",
        json={"action": "correct", "corrected_content": "v1"},
    ).json()
    resp = client.patch(
        f"/api/annotations/{ann['id']}", json={"corrected_content": "v2", "note": "补充"}
    )
    assert resp.status_code == 200
    assert resp.json()["corrected_content"] == "v2"
