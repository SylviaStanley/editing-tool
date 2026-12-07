import { useEffect, useState } from "react";
import { ProjectsHome } from "./features/projects/ProjectsHome";
import { Workspace } from "./features/workspace/Workspace";

function currentRoute(): string | null {
  const m = window.location.hash.match(/^#\/project\/([\w-]+)/);
  return m ? m[1] : null;
}

export function App() {
  const [projectId, setProjectId] = useState<string | null>(currentRoute);

  useEffect(() => {
    const onHash = () => setProjectId(currentRoute());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const open = (id: string | null) => {
    window.location.hash = id ? `#/project/${id}` : "#/";
  };

  return projectId ? (
    <Workspace key={projectId} projectId={projectId} onOpenProject={open} />
  ) : (
    <ProjectsHome onOpen={(id) => open(id)} />
  );
}
