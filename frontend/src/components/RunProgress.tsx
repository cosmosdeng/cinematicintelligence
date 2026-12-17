import type { AnalysisRun } from "../types";

export type FilmMindStage = "cinematic" | "person";

interface StageProgress {
  phase?: string;
  completed?: number;
  total?: number;
  percent?: number;
  updated_at?: string;
}

export interface StageState {
  status?: string;
  progress?: StageProgress;
  error?: string;
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" ? (value as Record<string, unknown>) : null;
}

function asNumber(value: unknown): number | undefined {
  return typeof value === "number" && Number.isFinite(value) ? value : undefined;
}

export function getStageState(run: AnalysisRun | null, name: FilmMindStage): StageState {
  const stages = asRecord(asRecord(run?.config_json)?.stages);
  const raw = asRecord(stages?.[name]);
  if (!raw) return {};
  const rawProgress = asRecord(raw.progress);
  const progress: StageProgress | undefined = rawProgress
    ? {
        phase: typeof rawProgress.phase === "string" ? rawProgress.phase : undefined,
        completed: asNumber(rawProgress.completed),
        total: asNumber(rawProgress.total),
        percent: asNumber(rawProgress.percent),
        updated_at: typeof rawProgress.updated_at === "string" ? rawProgress.updated_at : undefined,
      }
    : undefined;
  return {
    status: typeof raw.status === "string" ? raw.status : undefined,
    progress,
    error: typeof raw.error === "string" ? raw.error : undefined,
  };
}

export function isStageActive(run: AnalysisRun | null, name: FilmMindStage): boolean {
  const status = getStageState(run, name).status;
  return status === "queued" || status === "running";
}

const PHASE_LABELS: Record<string, string> = {
  preparing: "准备素材与音轨",
  shot_profiles: "逐镜头影视分析",
  movement: "镜头运动分析",
  audio_events: "声音事件分析",
  finalizing: "汇总并生成整片报告",
  person_detection: "逐镜头人物检测",
  person_clustering: "人物身份比较与聚合",
  person_persisting: "写入人物档案",
};

const PHASE_UNITS: Record<string, string> = {
  shot_profiles: "镜头",
  person_detection: "镜头",
  person_clustering: "人物提及",
  person_persisting: "人物组",
};

const STAGES: Array<{ name: FilmMindStage; title: string }> = [
  { name: "cinematic", title: "影视分析" },
  { name: "person", title: "人物关联" },
];

interface Props {
  run: AnalysisRun | null;
}

export default function RunProgress({ run }: Props) {
  const active = STAGES.flatMap((item) => {
    const state = getStageState(run, item.name);
    return state.status === "queued" || state.status === "running"
      ? [{ ...item, state }]
      : [];
  });
  if (active.length === 0) return null;

  return (
    <div className="progress-stack" aria-live="polite">
      {active.map(({ name, title, state }) => {
        const progress = state.progress;
        const total = progress?.total ?? 0;
        const completed = progress?.completed ?? 0;
        const measured = total > 0;
        const percent = measured
          ? Math.max(0, Math.min(100, progress?.percent ?? (completed * 100) / total))
          : 0;
        const phaseLabel = progress?.phase
          ? PHASE_LABELS[progress.phase] ?? progress.phase
          : state.status === "queued"
            ? "排队等待执行"
            : "准备模型与素材";
        const unit = progress?.phase ? PHASE_UNITS[progress.phase] : undefined;
        const countText = measured
          ? unit
            ? `已完成 ${completed} / ${total} ${unit}`
            : `阶段 ${completed} / ${total}`
          : "等待进度回报…";
        const updated = progress?.updated_at
          ? ` · 更新 ${new Date(progress.updated_at).toLocaleTimeString("zh-CN", { hour12: false })}`
          : "";
        const stateLabel = state.status === "queued" ? "排队中" : "进行中";

        return (
          <div className="task-progress" role="status" key={name}>
            <div className="task-progress-head">
              <div>
                <span className="task-progress-dot" aria-hidden="true" />
                <strong>{title}{stateLabel}</strong>
                <span className="muted"> · {phaseLabel}</span>
              </div>
              <span className="task-progress-percent">
                {measured ? `${percent.toFixed(0)}%` : state.status === "queued" ? "排队中" : "准备中"}
              </span>
            </div>
            <div
              className="progress-track"
              role="progressbar"
              aria-label={`${title}进度`}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={measured ? Math.round(percent) : undefined}
            >
              <div
                className={`progress-fill ${measured ? "" : "indeterminate"}`}
                style={{ width: `${measured ? percent : 35}%` }}
              />
            </div>
            <div className="task-progress-meta muted">
              {countText}{updated}
            </div>
          </div>
        );
      })}
    </div>
  );
}
