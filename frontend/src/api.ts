import type {
  AnalysisRun, Annotation, Entity, Evidence, MediaAsset,
  Observation, Project, Scene, SequenceInfo, Shot, Transcription,
} from "./types";

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!resp.ok) {
    const detail = await resp.text();
    throw new Error(`${resp.status}: ${detail}`);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  listProjects: () => req<Project[]>("/api/projects"),
  createProject: (name: string, description?: string) =>
    req<Project>("/api/projects", {
      method: "POST",
      body: JSON.stringify({ name, description }),
    }),
  getProject: (id: string) => req<Project>(`/api/projects/${id}`),
  listProjectMedia: (projectId: string) =>
    req<MediaAsset[]>(`/api/projects/${projectId}/media`),
  importMedia: (projectId: string, sourceUri: string) =>
    req<MediaAsset>(`/api/projects/${projectId}/media`, {
      method: "POST",
      body: JSON.stringify({ source_uri: sourceUri }),
    }),
  getMedia: (id: string) => req<MediaAsset>(`/api/media/${id}`),
  probeMedia: (id: string) => req<MediaAsset>(`/api/media/${id}/probe`, { method: "POST" }),
  createRun: (mediaId: string) =>
    req<AnalysisRun>(`/api/media/${mediaId}/analysis-runs`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  listMediaRuns: (mediaId: string) =>
    req<AnalysisRun[]>(`/api/media/${mediaId}/analysis-runs`),
  getRun: (id: string) => req<AnalysisRun>(`/api/analysis-runs/${id}`),
  listScenes: (runId: string) => req<Scene[]>(`/api/analysis-runs/${runId}/scenes`),
  listSequences: (runId: string) =>
    req<SequenceInfo[]>(`/api/analysis-runs/${runId}/sequences`),
  listSceneShots: (sceneId: string) => req<Shot[]>(`/api/scenes/${sceneId}/shots`),
  listRunShots: async (runId: string): Promise<Shot[]> => {
    const scenes = await api.listScenes(runId);
    const lists = await Promise.all(scenes.map((s) => api.listSceneShots(s.id)));
    return lists.flat().sort((a, b) => a.index - b.index);
  },
  getShot: (id: string) => req<Shot>(`/api/shots/${id}`),
  listShotEvidence: (shotId: string) => req<Evidence[]>(`/api/shots/${shotId}/evidence`),
  listObservations: (runId: string) =>
    req<Observation[]>(`/api/analysis-runs/${runId}/observations`),
  getTranscript: (runId: string) =>
    req<Transcription>(`/api/analysis-runs/${runId}/transcript`),
  listEntities: (runId: string) => req<Entity[]>(`/api/analysis-runs/${runId}/entities`),
  reviewObservation: (
    observationId: string,
    data: { action: "accept" | "correct" | "reject"; corrected_content?: string; note?: string },
  ) =>
    req<Annotation>(`/api/observations/${observationId}/review`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  listAnnotations: (observationId: string) =>
    req<Annotation[]>(`/api/observations/${observationId}/annotations`),
  triggerCinematic: (runId: string) =>
    req<{ run_id: string; status: string }>(
      `/api/analysis-runs/${runId}/cinematic-analysis`, { method: "POST" },
    ),
  triggerPerson: (runId: string) =>
    req<{ run_id: string; status: string }>(
      `/api/analysis-runs/${runId}/person-analysis`, { method: "POST" },
    ),
  exportUrl: (runId: string, format: string, includeUnreviewed: boolean) =>
    `/api/analysis-runs/${runId}/export?format=${format}&include_unreviewed=${includeUnreviewed}`,
  streamUrl: (mediaId: string) => `/api/media/${mediaId}/stream`,
  evidenceImageUrl: (evidenceId: string) => `/api/evidence/${evidenceId}/image`,
};
