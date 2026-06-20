"""FastAPI service exposing the Research Assistant agent.

Endpoints
    GET  /healthz          liveness probe
    POST /run              start a research task, stream steps as SSE
    GET  /runs             list recent runs (from SQLite memory)
    GET  /runs/{id}        full trace of one run (replayable by the dashboard)

The dashboard can run entirely without this server (replaying committed JSON
traces); this API is for live runs when NEXT_PUBLIC_BACKEND_URL is set.
"""

from __future__ import annotations

import json
import os
import queue
import threading

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from agent.loop import AgentRunner
from agent.memory import Memory
from agent.providers import AnthropicProvider, OpenRouterProvider, ProviderChain
from agent.reflection import HeuristicReflector, LLMReflector
from agent.schemas import Step

try:
    from dotenv import load_dotenv

    load_dotenv(".env.local")
    load_dotenv(".env")
except Exception:
    pass

app = FastAPI(title="Research Assistant Agent", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

MEMORY = Memory(os.environ.get("AGENT_DB", "agent_memory.db"))


def build_chain() -> ProviderChain:
    """Sonnet → Haiku → OpenRouter, per CLAUDE.md."""
    providers = [
        AnthropicProvider(os.environ.get("AGENT_MODEL", "claude-sonnet-4-6")),
        AnthropicProvider("claude-haiku-4-5"),
    ]
    if os.environ.get("OPENROUTER_API_KEY"):
        providers.append(OpenRouterProvider(
            os.environ.get("OPENROUTER_MODEL", "anthropic/claude-3.5-sonnet")))
    return ProviderChain(providers)


def build_reflector():
    """LLM-graded reflection for live runs (cheap judge), heuristic fallback."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return LLMReflector(AnthropicProvider("claude-haiku-4-5"),
                            fallback=HeuristicReflector())
    return HeuristicReflector()


class RunRequest(BaseModel):
    task: str


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "research-assistant-agent"}


@app.get("/runs")
def list_runs(limit: int = 50):
    return {"runs": MEMORY.list_runs(limit)}


@app.get("/runs/{run_id}")
def get_run(run_id: str):
    run = MEMORY.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    return run


@app.get("/evals")
def get_evals():
    """Return the latest offline eval scorecard, if the harness has been run."""
    path = os.path.join(os.path.dirname(__file__), "evals", "results", "latest.json")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="no eval results yet; run `python -m evals.run_evals`")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


@app.post("/run")
async def run_task(req: RunRequest):
    """Run the agent, streaming each step as an SSE `step` event, then a `done`
    event carrying the final trace."""
    runner = AgentRunner(build_chain(), memory=MEMORY, reflector=build_reflector())
    q: "queue.Queue[Step | None]" = queue.Queue()
    result: dict = {}

    def on_step(step: Step) -> None:
        q.put(step)

    def worker() -> None:
        try:
            run = runner.run(req.task, on_step=on_step)
            result["run"] = run.to_dict()
        finally:
            q.put(None)  # sentinel

    threading.Thread(target=worker, daemon=True).start()

    async def event_stream():
        import asyncio

        loop = asyncio.get_event_loop()
        while True:
            step = await loop.run_in_executor(None, q.get)
            if step is None:
                break
            yield {"event": "step", "data": json.dumps(step.to_dict())}
        yield {"event": "done", "data": json.dumps(result.get("run", {}))}

    return EventSourceResponse(event_stream())


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
