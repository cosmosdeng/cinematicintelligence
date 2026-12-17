// API 数据契约（与 backend Pydantic 模型对应）

export interface Project {
  id: string;
  name: string;
  description: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface MediaAsset {
  id: string;
  project_id: string;
  source_uri: string;
  filename: string;
  file_size: number;
  checksum: string;
  duration_us: number | null;
  width: number | null;
  height: number | null;
  video_codec: string | null;
  audio_codec: string | null;
  frame_rate_num: number | null;
  frame_rate_den: number | null;
  has_video: boolean;
  has_audio: boolean;
  probe_json: Record<string, unknown> | null;
}

export interface AnalysisRun {
  id: string;
  media_asset_id: string;
  status: string;
  pipeline_version: string;
  model_manifest: Record<string, unknown>;
  config_json: Record<string, unknown>;
  started_at: string | null;
  completed_at: string | null;
  error_json: Record<string, unknown> | null;
}

export interface Scene {
  id: string;
  analysis_run_id: string;
  index: number;
  start_us: number;
  end_us: number;
  review_status: string;
}

export interface Shot {
  id: string;
  scene_id: string;
  analysis_run_id: string;
  index: number;
  start_us: number;
  end_us: number;
  duration_us: number;
  representative_frame_id: string | null;
  shot_type: string | null;
  camera_angle: string | null;
  camera_movement: string | null;
  composition_json: Record<string, unknown> | null;
  color_analysis_json: Record<string, unknown> | null;
  source_key: string | null;
  source_detector: string | null;
  review_status: string;
}

export interface TranscriptSegment {
  id: string;
  sequence_index: number;
  shot_index: number | null;
  start_us: number;
  end_us: number;
  text: string;
  confidence: number | null;
}

export interface Transcription {
  id: string;
  analysis_run_id: string;
  status: "estimated" | "partial" | "unavailable" | "disabled";
  language: string | null;
  model: string | null;
  source: string | null;
  error: string | null;
  segments: TranscriptSegment[];
}

export interface Evidence {
  id: string;
  media_asset_id: string;
  evidence_type: string;
  start_us: number | null;
  end_us: number | null;
  frame_uri: string | null;
  source_description: string | null;
}

export interface Observation {
  id: string;
  analysis_run_id: string;
  target_type: string;
  target_id: string;
  category: string;
  content: string;
  confidence: number | null;
  evidence_ids: string[];
  model_execution_id: string | null;
  epistemic_status: "observed" | "inferred" | "uncertain" | "unknown";
  review_status: "unreviewed" | "accepted" | "corrected" | "rejected";
}

export interface Annotation {
  id: string;
  observation_id: string;
  analysis_run_id: string;
  action: "accept" | "correct" | "reject";
  corrected_content: string | null;
  note: string | null;
  author: string;
  created_at: string;
}

export interface Entity {
  id: string;
  project_id: string;
  entity_type: string;
  canonical_name: string;
  description: string | null;
}

export interface SequenceInfo {
  index: number;
  label: string;
  start_us: number;
  end_us: number;
}

export function fmtTime(us: number | null | undefined): string {
  if (us == null) return "—";
  const s = us / 1e6;
  const m = Math.floor(s / 60);
  const r = s - m * 60;
  return `${m}:${r.toFixed(2).padStart(5, "0")}`;
}
