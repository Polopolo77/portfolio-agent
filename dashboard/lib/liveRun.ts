// Minimal SSE-over-fetch client for live runs against the FastAPI backend.
// Only used when NEXT_PUBLIC_BACKEND_URL is set; the default deploy never calls this.

import type { Step, Trace } from "./types";

export async function streamRun(
  backend: string,
  task: string,
  handlers: {
    onStep: (step: Step) => void;
    onDone: (trace: Partial<Trace>) => void;
  },
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${backend.replace(/\/$/, "")}/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ task }),
    signal,
  });
  if (!res.ok || !res.body) {
    throw new Error(`backend responded ${res.status}`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      let event = "message";
      let data = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (!data) continue;
      try {
        const payload = JSON.parse(data);
        if (event === "step") handlers.onStep(payload as Step);
        else if (event === "done") handlers.onDone(payload as Partial<Trace>);
      } catch {
        /* skip malformed frame */
      }
    }
  }
}
