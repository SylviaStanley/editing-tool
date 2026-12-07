import { useEffect, useRef, useState } from "react";
import { urls } from "../api/client";
import type { Job } from "../api/types";

/** Live job progress via Server-Sent Events. Calls onFinished when a job ends. */
export function useJobs(projectId: string | null, onFinished: (job: Job) => void) {
  const [jobs, setJobs] = useState<Record<string, Job>>({});
  const cb = useRef(onFinished);
  cb.current = onFinished;

  useEffect(() => {
    if (!projectId) return;
    setJobs({});
    const es = new EventSource(urls.events(projectId));
    es.addEventListener("job", (ev) => {
      const job = JSON.parse((ev as MessageEvent).data) as Job;
      setJobs((prev) => {
        const next = { ...prev };
        if (job.status === "queued" || job.status === "running") next[job.id] = job;
        else delete next[job.id];
        return next;
      });
      if (job.status !== "queued" && job.status !== "running") cb.current(job);
    });
    return () => es.close();
  }, [projectId]);

  return Object.values(jobs);
}
