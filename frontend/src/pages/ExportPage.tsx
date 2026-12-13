import { useState } from "react";
import { api } from "../api";

interface Props {
  runId: string;
  onBack: () => void;
}

export default function ExportPage({ runId, onBack }: Props) {
  const [includeUnreviewed, setIncludeUnreviewed] = useState(true);

  const open = (format: string) => {
    window.open(api.exportUrl(runId, format, includeUnreviewed), "_blank");
  };

  return (
    <div>
      <div className="row">
        <button className="secondary" onClick={onBack}>← 返回</button>
        <h2 style={{ margin: 0 }}>导出</h2>
      </div>
      <div className="panel">
        <h3>导出选项</h3>
        <div className="row">
          <label>
            <input
              type="checkbox"
              checked={includeUnreviewed}
              onChange={(e) => setIncludeUnreviewed(e.target.checked)}
            />{" "}
            包含未经审阅的推断
          </label>
        </div>
        <div className="muted">
          导出内容与界面审阅状态一致；corrected 条目同时保留原始模型内容。
        </div>
        <div className="row" style={{ marginTop: 12 }}>
          <button onClick={() => open("json")}>导出 JSON（完整结构）</button>
          <button onClick={() => open("markdown")}>导出 Markdown 报告</button>
          <button onClick={() => open("csv")}>导出 CSV（Shot 表）</button>
        </div>
      </div>
    </div>
  );
}
