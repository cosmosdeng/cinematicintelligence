import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import RunProgress, { isStageActive } from "../components/RunProgress";
import type { AnalysisRun, Entity, Evidence, Observation, SequenceInfo, Shot, Transcription } from "../types";
import { fmtTime } from "../types";

interface Props {
  mediaId: string;
  runId: string;
  onExport: () => void;
  onBack: () => void;
}

export default function Workspace({ mediaId, runId, onExport, onBack }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [shots, setShots] = useState<Shot[]>([]);
  const [sequences, setSequences] = useState<SequenceInfo[]>([]);
  const [observations, setObservations] = useState<Observation[]>([]);
  const [entities, setEntities] = useState<Entity[]>([]);
  const [transcript, setTranscript] = useState<Transcription | null>(null);
  const [evidence, setEvidence] = useState<Evidence[]>([]);
  const [selectedShot, setSelectedShot] = useState<Shot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [editFor, setEditFor] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const [run, setRun] = useState<AnalysisRun | null>(null);
  const wasActiveRef = useRef(false);

  const reloadAll = async () => {
    try {
      const [sh, seq, obs, ent, tx] = await Promise.all([
        api.listRunShots(runId),
        api.listSequences(runId),
        api.listObservations(runId),
        api.listEntities(runId),
        api.getTranscript(runId).catch(() => null),
      ]);
      setShots(sh);
      setSequences(seq);
      setObservations(obs);
      setEntities(ent);
      setTranscript(tx);
      setError(null);
    } catch (e) {
      setError(String(e));
    }
  };

  useEffect(() => {
    reloadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId]);

  useEffect(() => {
    let alive = true;
    let timer: number | undefined;
    wasActiveRef.current = false;
    const poll = async () => {
      try {
        const latest = await api.getRun(runId);
        if (!alive) return;
        setRun(latest);
        const active =
          isStageActive(latest, "cinematic") || isStageActive(latest, "person");
        if (wasActiveRef.current && !active) {
          // 阶段刚结束：自动加载新生成的镜头字段、观察或人物档案。
          await reloadAll();
        }
        wasActiveRef.current = active;
      } catch {
        // 保留最后一次已知进度；下一次轮询继续尝试。
      }
      if (alive) timer = window.setTimeout(poll, 1500);
    };
    poll();
    return () => {
      alive = false;
      if (timer !== undefined) window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId]);

  const selectShot = async (shot: Shot) => {
    setSelectedShot(shot);
    try {
      setEvidence(await api.listShotEvidence(shot.id));
    } catch {
      setEvidence([]);
    }
    const video = videoRef.current;
    if (video) {
      video.currentTime = shot.start_us / 1e6 + 0.05;
      video.pause();
    }
  };

  const shotObservations = useMemo(
    () =>
      selectedShot
        ? observations.filter(
            (o) => o.target_type === "shot" && o.target_id === selectedShot.id,
          )
        : [],
    [observations, selectedShot],
  );

  const review = async (
    obsId: string,
    action: "accept" | "correct" | "reject",
    corrected?: string,
  ) => {
    setBusy(true);
    try {
      await api.reviewObservation(obsId, {
        action,
        corrected_content: corrected,
      });
      await reloadAll();
      setEditFor(null);
      setError(null);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const trigger = async (kind: "cinematic" | "person") => {
    setBusy(true);
    try {
      if (kind === "cinematic") await api.triggerCinematic(runId);
      else await api.triggerPerson(runId);
      setError(null);
      setRun(await api.getRun(runId));
    } catch (e) {
      setError(String(e));
      try {
        setRun(await api.getRun(runId));
      } catch {
        // 保留错误信息；进度轮询会继续更新。
      }
    } finally {
      setBusy(false);
    }
  };

  const cinematicActive = isStageActive(run, "cinematic");
  const personActive = isStageActive(run, "person");
  const anyStageActive = cinematicActive || personActive;

  return (
    <div className="workspace">
      <div className="row">
        <button className="secondary" onClick={onBack}>← 返回</button>
        <h2 style={{ margin: 0 }}>分析工作区</h2>
        <button className="secondary" onClick={reloadAll}>刷新</button>
        <button
          className="secondary"
          disabled={busy || anyStageActive}
          onClick={() => trigger("cinematic")}
          title={anyStageActive ? "请等待当前 FilmMind 任务完成" : undefined}
        >
          {cinematicActive ? "影视分析进行中…" : "运行影视分析"}
        </button>
        <button
          className="secondary"
          disabled={busy || anyStageActive}
          onClick={() => trigger("person")}
          title={anyStageActive ? "请等待当前 FilmMind 任务完成" : undefined}
        >
          {personActive ? "人物关联进行中…" : "运行人物关联"}
        </button>
        <button onClick={onExport}>导出</button>
      </div>
      <RunProgress run={run} />
      {error && <div className="muted">⚠ {error}</div>}

      <div className="workspace-top">
        <div className="video-box">
          <video ref={videoRef} src={api.streamUrl(mediaId)} controls preload="metadata" />
          {selectedShot && (
            <div className="muted" style={{ marginTop: 6 }}>
              选中 Shot {selectedShot.index}（{fmtTime(selectedShot.start_us)} – {fmtTime(selectedShot.end_us)}）
              ｜ 景别 {selectedShot.shot_type ?? "—"} ｜ 视角 {selectedShot.camera_angle ?? "—"}
              ｜ 运镜 {selectedShot.camera_movement ?? "—"}
            </div>
          )}
        </div>

        <div className="inspector">
          <div className="panel">
            <h3>FilmMind · Analysis Inspector</h3>
            {!selectedShot && <div className="muted">点击时间轴选择 Shot</div>}
            {selectedShot && (
              <>
                <div className="row">
                  <b>Shot {selectedShot.index}</b>
                  <span className={`badge ${selectedShot.review_status}`}>
                    {selectedShot.review_status}
                  </span>
                </div>
                {selectedShot.composition_json && (
                  <div className="muted">
                    构图：{String((selectedShot.composition_json as Record<string, unknown>).subject_position ?? "")}
                    ；{String((selectedShot.composition_json as Record<string, unknown>).visual_organization ?? "")}
                  </div>
                )}
                {selectedShot.color_analysis_json && (
                  <div className="muted">
                    色彩：亮度 {String((selectedShot.color_analysis_json as Record<string, unknown>).luminance ?? "—")}
                    ，冷暖 {String((selectedShot.color_analysis_json as Record<string, unknown>).warmth ?? "—")}
                  </div>
                )}

                <h3 style={{ marginTop: 14 }}>Observations / Inferences</h3>
                {shotObservations.length === 0 && (
                  <div className="muted">暂无（可先"运行影视分析"）</div>
                )}
                {shotObservations.map((o) => (
                  <div key={o.id} className={`obs-card ${o.epistemic_status}`}>
                    <div>
                      <span className={`badge ${o.epistemic_status}`}>
                        {o.epistemic_status === "observed"
                          ? "观察"
                          : o.epistemic_status === "inferred"
                            ? "推断"
                            : o.epistemic_status}
                      </span>
                      <span className={`badge ${o.review_status}`}>{o.review_status}</span>
                      <span className="muted">{o.category}</span>
                    </div>
                    <div style={{ margin: "6px 0" }}>{o.content}</div>
                    {o.confidence != null && (
                      <div className="muted">置信度 {o.confidence.toFixed(2)}</div>
                    )}
                    <div className="actions">
                      <button disabled={busy} onClick={() => review(o.id, "accept")}>
                        接受
                      </button>
                      {editFor === o.id ? (
                        <>
                          <input
                            style={{ flex: 1 }}
                            value={editText}
                            onChange={(e) => setEditText(e.target.value)}
                            placeholder="修正内容"
                          />
                          <button
                            disabled={busy}
                            onClick={() => review(o.id, "correct", editText)}
                          >
                            保存修正
                          </button>
                          <button className="secondary" onClick={() => setEditFor(null)}>
                            取消
                          </button>
                        </>
                      ) : (
                        <button
                          className="secondary"
                          onClick={() => {
                            setEditFor(o.id);
                            setEditText(o.content);
                          }}
                        >
                          修正
                        </button>
                      )}
                      <button
                        className="danger"
                        disabled={busy}
                        onClick={() => review(o.id, "reject")}
                      >
                        拒绝
                      </button>
                    </div>
                  </div>
                ))}

                <h3 style={{ marginTop: 14 }}>证据帧</h3>
                <div className="evidence-strip">
                  {evidence.map((ev) =>
                    ev.frame_uri ? (
                      <img
                        key={ev.id}
                        src={api.evidenceImageUrl(ev.id)}
                        alt={ev.source_description ?? ev.id}
                        title={ev.source_description ?? ""}
                      />
                    ) : null,
                  )}
                  {evidence.length === 0 && <div className="muted">无</div>}
                </div>

                {transcript && transcript.segments.some((s) => s.shot_index === selectedShot.index) && (
                  <>
                    <h3 style={{ marginTop: 14 }}>对白转写（上游证据）</h3>
                    <div className="muted">
                      {transcript.source ?? transcript.model ?? "—"} ｜ {transcript.status}
                      {transcript.language ? ` ｜ ${transcript.language}` : ""}
                    </div>
                    {transcript.segments
                      .filter((s) => s.shot_index === selectedShot.index)
                      .map((s) => (
                        <div key={s.id} style={{ margin: "6px 0" }}>
                          <span className="muted">{fmtTime(s.start_us)}–{fmtTime(s.end_us)} </span>
                          {s.text}
                        </div>
                      ))}
                  </>
                )}

                {entities.length > 0 && (
                  <>
                    <h3 style={{ marginTop: 14 }}>Entities</h3>
                    {entities.map((e) => (
                      <div key={e.id} className="muted">
                        {e.canonical_name}：{e.description ?? ""}
                      </div>
                    ))}
                  </>
                )}
              </>
            )}
          </div>
        </div>
      </div>

      <div className="timeline-bar">
        <div className="tl-track">
          {shots.map((s) => {
            const seq = sequences.find((q) => s.start_us >= q.start_us && s.start_us < q.end_us);
            return (
              <div
                key={s.id}
                className={`tl-seg ${selectedShot?.id === s.id ? "selected" : ""} ${
                  seq ? `seq-${seq.label}` : ""
                }`}
                style={{ flex: s.duration_us }}
                title={`Shot ${s.index} ${fmtTime(s.start_us)}`}
                onClick={() => selectShot(s)}
              >
                {s.index}
              </div>
            );
          })}
        </div>
        <div className="tl-labels">
          {sequences.map((q) => (
            <span key={q.index}>
              {q.label}（{fmtTime(q.start_us)}）
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
