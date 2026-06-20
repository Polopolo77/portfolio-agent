"""Persistent memory in SQLite.

Every run, and every step within it (thought / tool_call / observation /
recovery / answer), is persisted as it happens. That gives us (a) a durable
trace the dashboard can replay and (b) resumability — a run row records enough
to inspect or continue work. Two tables, fully indexed, no ORM.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Optional

from .schemas import Run, RunStatus, Step, StepType

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id            TEXT PRIMARY KEY,
    task          TEXT NOT NULL,
    model         TEXT NOT NULL,
    status        TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    duration_ms   INTEGER NOT NULL DEFAULT 0,
    report        TEXT NOT NULL DEFAULT '',
    tokens_json   TEXT NOT NULL DEFAULT '{}',
    stats_json    TEXT NOT NULL DEFAULT '{}',
    providers_json TEXT NOT NULL DEFAULT '[]',
    economics_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS steps (
    run_id       TEXT NOT NULL,
    idx          INTEGER NOT NULL,
    type         TEXT NOT NULL,
    offset_ms    INTEGER NOT NULL DEFAULT 0,
    title        TEXT NOT NULL DEFAULT '',
    content      TEXT NOT NULL DEFAULT '',
    tool         TEXT,
    tool_input   TEXT,
    tool_output  TEXT,
    duration_ms  INTEGER,
    recovery     TEXT,
    tokens       TEXT,
    error        TEXT,
    PRIMARY KEY (run_id, idx),
    FOREIGN KEY (run_id) REFERENCES runs(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_steps_run ON steps(run_id);
CREATE INDEX IF NOT EXISTS idx_runs_created ON runs(created_at DESC);
"""


class Memory:
    def __init__(self, path: str = "agent_memory.db"):
        self.path = path
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.executescript(_SCHEMA)
        self._migrate()
        self._conn.commit()

    def _migrate(self) -> None:
        """Additive, idempotent migrations for DBs created by older versions."""
        cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(runs)")}
        if "economics_json" not in cols:
            self._conn.execute(
                "ALTER TABLE runs ADD COLUMN economics_json TEXT NOT NULL DEFAULT '{}'"
            )

    # -- writes -----------------------------------------------------------
    def upsert_run(self, run: Run) -> None:
        self._conn.execute(
            """INSERT INTO runs (id, task, model, status, created_at, duration_ms,
                                 report, tokens_json, stats_json, providers_json,
                                 economics_json)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET
                 status=excluded.status, duration_ms=excluded.duration_ms,
                 report=excluded.report, tokens_json=excluded.tokens_json,
                 stats_json=excluded.stats_json, providers_json=excluded.providers_json,
                 economics_json=excluded.economics_json""",
            (
                run.id, run.task, run.model, run.status.value, run.created_at,
                run.duration_ms, run.report, json.dumps(run.tokens),
                json.dumps(run.stats), json.dumps(run.providers_used),
                json.dumps(run.economics),
            ),
        )
        self._conn.commit()

    def add_step(self, run_id: str, step: Step) -> None:
        self._conn.execute(
            """INSERT OR REPLACE INTO steps
               (run_id, idx, type, offset_ms, title, content, tool, tool_input,
                tool_output, duration_ms, recovery, tokens, error)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                run_id, step.index, step.type.value, step.offset_ms, step.title,
                step.content, step.tool,
                json.dumps(step.tool_input) if step.tool_input is not None else None,
                step.tool_output, step.duration_ms,
                json.dumps(step.recovery) if step.recovery is not None else None,
                json.dumps(step.tokens) if step.tokens is not None else None,
                step.error,
            ),
        )
        self._conn.commit()

    # -- reads ------------------------------------------------------------
    def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT id, task, model, status, created_at, duration_ms, stats_json"
            " FROM runs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            {
                "id": r["id"], "task": r["task"], "model": r["model"],
                "status": r["status"], "createdAt": r["created_at"],
                "durationMs": r["duration_ms"], "stats": json.loads(r["stats_json"]),
            }
            for r in rows
        ]

    def get_run(self, run_id: str) -> Optional[dict[str, Any]]:
        r = self._conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if not r:
            return None
        steps = self._conn.execute(
            "SELECT * FROM steps WHERE run_id=? ORDER BY idx", (run_id,)
        ).fetchall()
        return {
            "id": r["id"], "task": r["task"], "model": r["model"],
            "status": r["status"], "createdAt": r["created_at"],
            "durationMs": r["duration_ms"], "report": r["report"],
            "tokens": json.loads(r["tokens_json"]), "stats": json.loads(r["stats_json"]),
            "providersUsed": json.loads(r["providers_json"]),
            "economics": json.loads(r["economics_json"] or "{}"),
            "steps": [self._step_row_to_dict(s) for s in steps],
        }

    @staticmethod
    def _step_row_to_dict(s: sqlite3.Row) -> dict[str, Any]:
        out: dict[str, Any] = {
            "index": s["idx"], "type": s["type"], "offset_ms": s["offset_ms"],
            "title": s["title"], "content": s["content"],
        }
        if s["tool"]:
            out["tool"] = s["tool"]
        if s["tool_input"]:
            out["tool_input"] = json.loads(s["tool_input"])
        if s["tool_output"] is not None:
            out["tool_output"] = s["tool_output"]
        if s["duration_ms"] is not None:
            out["duration_ms"] = s["duration_ms"]
        if s["recovery"]:
            out["recovery"] = json.loads(s["recovery"])
        if s["tokens"]:
            out["tokens"] = json.loads(s["tokens"])
        if s["error"]:
            out["error"] = s["error"]
        return out

    def close(self) -> None:
        self._conn.close()
