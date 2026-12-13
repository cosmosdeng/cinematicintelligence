import { useEffect, useState } from "react";
import { api } from "../api";
import type { MediaAsset, Project } from "../types";

interface Props {
  onOpenMedia: (projectId: string, mediaId: string) => void;
}

export default function ProjectList({ onOpenMedia }: Props) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [mediaMap, setMediaMap] = useState<Record<string, MediaAsset[]>>({});
  const [name, setName] = useState("");
  const [importFor, setImportFor] = useState<string | null>(null);
  const [sourceUri, setSourceUri] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const reload = async () => {
    setLoading(true);
    try {
      const list = await api.listProjects();
      setProjects(list);
      const map: Record<string, MediaAsset[]> = {};
      await Promise.all(
        list.map(async (p) => {
          try {
            map[p.id] = await api.listProjectMedia(p.id);
          } catch {
            map[p.id] = [];
          }
        }),
      );
      setMediaMap(map);
      setError(null);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    reload();
  }, []);

  const create = async () => {
    if (!name.trim()) return;
    try {
      await api.createProject(name.trim());
      setName("");
      await reload();
    } catch (e) {
      setError(String(e));
    }
  };

  const importMedia = async () => {
    if (!importFor || !sourceUri.trim()) return;
    try {
      const media = await api.importMedia(importFor, sourceUri.trim());
      setMediaMap((m) => ({ ...m, [importFor]: [...(m[importFor] ?? []), media] }));
      setImportFor(null);
      setSourceUri("");
      onOpenMedia(importFor, media.id);
    } catch (e) {
      setError(String(e));
    }
  };

  return (
    <div>
      <h2>项目列表</h2>
      <div className="panel">
        <h3>创建项目</h3>
        <div className="row">
          <input
            placeholder="项目名称"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <button onClick={create}>创建</button>
          <button className="secondary" onClick={reload}>刷新</button>
        </div>
        {error && <div className="muted">⚠ {error}</div>}
      </div>
      <div className="panel">
        <h3>项目（{projects.length}）</h3>
        {loading ? (
          <div className="muted">加载中…</div>
        ) : (
          <table className="grid">
            <thead>
              <tr>
                <th>名称</th><th>状态</th><th>媒体</th><th>创建时间</th><th>操作</th>
              </tr>
            </thead>
            <tbody>
              {projects.map((p) => (
                <tr key={p.id}>
                  <td>{p.name}</td>
                  <td><span className="badge unreviewed">{p.status}</span></td>
                  <td>
                    {(mediaMap[p.id] ?? []).map((m) => (
                      <button
                        key={m.id}
                        className="secondary"
                        style={{ marginRight: 6 }}
                        onClick={() => onOpenMedia(p.id, m.id)}
                      >
                        {m.filename}
                      </button>
                    ))}
                    {(mediaMap[p.id] ?? []).length === 0 && (
                      <span className="muted">无</span>
                    )}
                  </td>
                  <td className="muted">{new Date(p.created_at).toLocaleString()}</td>
                  <td>
                    <button
                      className="secondary"
                      onClick={() => {
                        setImportFor(importFor === p.id ? null : p.id);
                        setSourceUri("");
                      }}
                    >
                      导入媒体
                    </button>
                    {importFor === p.id && (
                      <div className="row" style={{ marginTop: 6 }}>
                        <input
                          placeholder="媒体文件绝对路径"
                          value={sourceUri}
                          onChange={(e) => setSourceUri(e.target.value)}
                          style={{ width: 280 }}
                        />
                        <button onClick={importMedia}>登记导入</button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
