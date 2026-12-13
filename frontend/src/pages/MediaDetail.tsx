import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import type { AnalysisRun, MediaAsset } from "../types";

interface Props {
  projectId: string;
  mediaId: string;
  onOpenWorkspace: (runId: string) => void;
  onBack: () => void;
}

export default function MediaDetail({ projectId, mediaId, onOpenWorkspace, onBack }: Props) {
  const [media, setMedia] = useState<MediaAsset | null>(null);
  const [runs, setRuns] = useState<AnalysisRun[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadRuns = useCallback(async () => {
    try {
      setRuns(await api.listMediaRuns(mediaId));
    } catch (e) {
      setError(String(e));
    }
  }, [mediaId]);

  useEffect(() => {
    api.getMedia(mediaId).then(setMedia).catch((e) => setError(String(e)));
    loadRuns();
  }, [mediaId, loadRuns]);

  const probe = async () => {
    try {
      setMedia(await api.probeMedia(mediaId));
      setError(null);
    } catch (e) {
      setError(String(e));
    }
  };

  const startRun = async () => {
    try {
      await api.createRun(mediaId);
      await loadRuns();
      setError(null);
    } catch (e) {
      setError(String(e));
    }
  };

  return (
    <div>
      <div className="row">
        <button className="secondary" onClick={onBack}>← 返回</button>
        <h2 style={{ margin: 0 }}>媒体详情</h2>
      </div>
      {error && <div className="muted">⚠ {error}</div>}
      {media && (
        <div className="panel">
          <h3>元数据</h3>
          <table className="grid">
            <tbody>
              <tr><td>文件名</td><td>{media.filename}</td></tr>
              <tr><td>源路径</td><td className="muted">{media.source_uri}</td></tr>
              <tr><td>大小</td><td>{(media.file_size / 1e6).toFixed(1)} MB</td></tr>
              <tr><td>校验</td><td className="muted">{media.checksum.slice(0, 16)}…</td></tr>
              <tr><td>时长</td><td>{media.duration_us ? (media.duration_us / 1e6).toFixed(2) + " s" : "未探测"}</td></tr>
              <tr><td>分辨率</td><td>{media.width ?? "—"} × {media.height ?? "—"}</td></tr>
              <tr><td>编码</td><td>{media.video_codec ?? "—"}/{media.audio_codec ?? "—"}</td></tr>
              <tr>
                <td>帧率</td>
                <td>{media.frame_rate_num ?? "—"}/{media.frame_rate_den ?? "—"}</td>
              </tr>
            </tbody>
          </table>
          <div className="row" style={{ marginTop: 10 }}>
            <button className="secondary" onClick={probe}>重新探测元数据</button>
            <button onClick={startRun}>开始分析（Shot 结构）</button>
          </div>
        </div>
      )}
      <div className="panel">
        <h3>分析任务</h3>
        <table className="grid">
          <thead>
            <tr><th>Run</th><th>状态</th><th>Pipeline</th><th>开始</th><th>操作</th></tr>
          </thead>
          <tbody>
            {runs.map((r) => (
              <tr key={r.id}>
                <td className="muted">{r.id.slice(0, 8)}…</td>
                <td><span className={`badge ${r.status === "succeeded" ? "accepted" : "unreviewed"}`}>{r.status}</span></td>
                <td>{r.pipeline_version}</td>
                <td className="muted">{r.started_at ? new Date(r.started_at).toLocaleTimeString() : "—"}</td>
                <td>
                  <button onClick={() => onOpenWorkspace(r.id)}>打开工作区</button>
                </td>
              </tr>
            ))}
            {runs.length === 0 && (
              <tr><td colSpan={5} className="muted">尚无分析任务（点"开始分析"）</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
