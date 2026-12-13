import { useState } from "react";
import ProjectList from "./pages/ProjectList";
import MediaDetail from "./pages/MediaDetail";
import Workspace from "./pages/Workspace";
import ExportPage from "./pages/ExportPage";

type Route =
  | { page: "projects" }
  | { page: "media"; projectId: string; mediaId: string }
  | { page: "workspace"; projectId: string; mediaId: string; runId: string }
  | { page: "export"; runId: string };

const NAV_LABELS: Array<{ page: Route["page"]; label: string }> = [
  { page: "projects", label: "项目列表" },
];

export default function App() {
  const [route, setRoute] = useState<Route>({ page: "projects" });

  return (
    <div className="layout">
      <nav className="sidebar">
        <h1>Cinematic Intelligence</h1>
        {NAV_LABELS.map((n) => (
          <button
            key={n.page}
            className={route.page === n.page ? "active" : ""}
            onClick={() => setRoute({ page: "projects" })}
          >
            {n.label}
          </button>
        ))}
        <div className="muted" style={{ marginTop: 20 }}>
          时间轴为主要导航；观察/推断分色标记；原始模型结果不被覆盖。
        </div>
      </nav>
      <main className="main">
        {route.page === "projects" && (
          <ProjectList
            onOpenMedia={(projectId, mediaId) =>
              setRoute({ page: "media", projectId, mediaId })
            }
          />
        )}
        {route.page === "media" && (
          <MediaDetail
            projectId={route.projectId}
            mediaId={route.mediaId}
            onOpenWorkspace={(runId) =>
              setRoute({
                page: "workspace",
                projectId: route.projectId,
                mediaId: route.mediaId,
                runId,
              })
            }
            onBack={() => setRoute({ page: "projects" })}
          />
        )}
        {route.page === "workspace" && (
          <Workspace
            mediaId={route.mediaId}
            runId={route.runId}
            onExport={() => setRoute({ page: "export", runId: route.runId })}
            onBack={() =>
              setRoute({ page: "media", projectId: route.projectId, mediaId: route.mediaId })
            }
          />
        )}
        {route.page === "export" && (
          <ExportPage runId={route.runId} onBack={() => setRoute({ page: "projects" })} />
        )}
      </main>
    </div>
  );
}
