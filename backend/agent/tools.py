"""The agent's tools — each a typed Python function plus a JSON schema the model
sees. Tools are intentionally small, pure-ish, and defensive: they degrade
gracefully (e.g. web_search falls back to an offline stub) so a run never dies
on a single tool failing."""

from __future__ import annotations

import ast
import io
import os
import contextlib
import textwrap
import threading
from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class Tool:
    """A callable tool the model can invoke via tool-use.

    ``input_schema`` is a JSON Schema (draft-7) that is (a) sent to the model and
    (b) used by Layer-4 validation before the tool ever runs.
    """

    name: str
    description: str
    input_schema: dict[str, Any]
    func: Callable[..., str]

    def run(self, **kwargs: Any) -> str:
        return self.func(**kwargs)

    def spec(self) -> dict[str, Any]:
        """Anthropic tool-use spec."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


# --------------------------------------------------------------------------- #
# web_search — DuckDuckGo (free, no API key) with an offline fallback
# --------------------------------------------------------------------------- #
def web_search(query: str, max_results: int = 5) -> str:
    max_results = max(1, min(int(max_results), 10))
    try:
        from ddgs import DDGS  # imported lazily so the package stays optional

        rows = []
        with DDGS() as ddgs:
            for i, r in enumerate(ddgs.text(query, max_results=max_results), 1):
                title = r.get("title", "").strip()
                body = r.get("body", "").strip()
                href = r.get("href", r.get("url", "")).strip()
                rows.append(f"{i}. {title}\n   {href}\n   {body}")
        if rows:
            return f"Top {len(rows)} results for '{query}':\n\n" + "\n\n".join(rows)
        return f"No web results found for '{query}'."
    except Exception as exc:  # network blocked / rate-limited / offline
        return (
            f"[web_search degraded: {type(exc).__name__}] "
            f"Could not reach DuckDuckGo for '{query}'. "
            "Proceed using prior knowledge and note the gap in the report."
        )


# --------------------------------------------------------------------------- #
# read_file — sandboxed to a workspace root, size-capped
# --------------------------------------------------------------------------- #
def make_read_file(root: str, max_bytes: int = 20_000) -> Callable[..., str]:
    root_abs = os.path.abspath(root)

    def read_file(path: str) -> str:
        target = os.path.abspath(os.path.join(root_abs, path))
        # path-traversal guard: must stay within the workspace root
        if not (target == root_abs or target.startswith(root_abs + os.sep)):
            raise PermissionError(f"path '{path}' escapes the workspace sandbox")
        if not os.path.exists(target):
            raise FileNotFoundError(f"no such file: {path}")
        if os.path.isdir(target):
            entries = sorted(os.listdir(target))
            return f"Directory '{path}' contains:\n" + "\n".join(entries)
        with open(target, "r", encoding="utf-8", errors="replace") as fh:
            data = fh.read(max_bytes + 1)
        truncated = len(data) > max_bytes
        return data[:max_bytes] + ("\n…[truncated]" if truncated else "")

    return read_file


# --------------------------------------------------------------------------- #
# run_python — restricted exec with stdout capture + hard timeout
# --------------------------------------------------------------------------- #
_SAFE_BUILTINS = {
    k: __builtins__[k] if isinstance(__builtins__, dict) else getattr(__builtins__, k)
    for k in (
        "abs", "all", "any", "bool", "dict", "divmod", "enumerate", "filter",
        "float", "int", "len", "list", "map", "max", "min", "pow", "print",
        "range", "repr", "reversed", "round", "set", "slice", "sorted", "str",
        "sum", "tuple", "zip", "True", "False", "None",
    )
    if (k in __builtins__ if isinstance(__builtins__, dict) else hasattr(__builtins__, k))
}
_ALLOWED_IMPORTS = {"math", "statistics", "json", "re", "random", "datetime", "itertools", "collections"}


def _guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
    root = name.split(".")[0]
    if root not in _ALLOWED_IMPORTS:
        raise ImportError(f"import of '{name}' is not allowed in the sandbox")
    return __import__(name, globals, locals, fromlist, level)


# --------------------------------------------------------------------------- #
# AST gate — the part that actually contains the sandbox.
#
# Stripping builtins is necessary but NOT sufficient: the canonical CPython
# escape `().__class__.__bases__[0].__subclasses__()` reaches `object`'s
# subclass table (and from there a module's `__globals__`/`os`) using only
# attribute access — no blocked builtin required. The only reliable in-process
# defence is to forbid dunder (`__…__`) attribute access and the names that
# pivot to it at *parse time*, before any code runs. We reject the snippet
# rather than try to neutralise it, so the failure mode is a clear error the
# model sees, never a partial escape.
# --------------------------------------------------------------------------- #
_FORBIDDEN_NAMES = {
    "eval", "exec", "compile", "globals", "locals", "vars", "getattr",
    "setattr", "delattr", "open", "input", "breakpoint", "memoryview",
}


class _SandboxViolation(Exception):
    """Raised when the AST gate rejects a snippet before execution."""


class _SandboxGate(ast.NodeVisitor):
    def visit_Attribute(self, node: ast.Attribute) -> None:  # noqa: N802
        # `obj.__class__`, `x.__globals__`, `().__subclasses__`, etc. are the
        # building blocks of every introspection escape — block all dunders.
        if node.attr.startswith("__") and node.attr.endswith("__"):
            raise _SandboxViolation(
                f"access to dunder attribute '{node.attr}' is not allowed in the sandbox"
            )
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:  # noqa: N802
        if node.id in _FORBIDDEN_NAMES:
            raise _SandboxViolation(f"use of '{node.id}' is not allowed in the sandbox")
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:  # noqa: N802
        # block string-subscripting like obj['__class__'] dict access on frames
        if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
            s = node.slice.value
            if s.startswith("__") and s.endswith("__"):
                raise _SandboxViolation(
                    f"subscript access to '{s}' is not allowed in the sandbox"
                )
        self.generic_visit(node)


def _gate_ast(tree: ast.AST) -> None:
    """Walk the AST and reject any dunder access / introspection primitive."""
    _SandboxGate().visit(tree)


def run_python(code: str, timeout: float = 5.0) -> str:
    """Execute a snippet in a restricted namespace, capturing stdout.

    Defence in depth: an AST gate rejects dunder/introspection access (closing
    the ``().__class__.__bases__[0].__subclasses__()`` escape) *before* the
    snippet runs, on top of a curated builtin set and a stdlib import allow-list.
    Execution runs in a worker thread so a hung snippet times out.
    """
    code = textwrap.dedent(code)
    try:
        tree = ast.parse(code, "<agent-sandbox>", "exec")
        _gate_ast(tree)
    except _SandboxViolation as exc:
        return f"[error] SandboxViolation: {exc}"
    except SyntaxError as exc:
        return f"[error] SyntaxError: {exc}"
    safe_builtins = dict(_SAFE_BUILTINS)
    safe_builtins["__import__"] = _guarded_import
    sandbox_globals: dict[str, Any] = {"__builtins__": safe_builtins}
    stdout = io.StringIO()
    result: dict[str, Any] = {}

    def _worker() -> None:
        try:
            with contextlib.redirect_stdout(stdout):
                exec(compile(tree, "<agent-sandbox>", "exec"), sandbox_globals, sandbox_globals)
            result["ok"] = True
        except Exception as exc:  # surface the error to the model, don't crash
            result["ok"] = False
            result["error"] = f"{type(exc).__name__}: {exc}"

    worker = threading.Thread(target=_worker, daemon=True)
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        return f"[run_python timed out after {timeout}s]"
    out = stdout.getvalue().strip()
    if result.get("ok"):
        return out if out else "(no output — code ran successfully)"
    return f"{out}\n[error] {result.get('error')}".strip()


# --------------------------------------------------------------------------- #
# write_report — persists the final markdown report
# --------------------------------------------------------------------------- #
def make_write_report(sink: dict[str, str]) -> Callable[..., str]:
    def write_report(title: str, markdown: str) -> str:
        sink["title"] = title
        sink["markdown"] = markdown
        words = len(markdown.split())
        return f"Report '{title}' saved ({words} words, {len(markdown)} chars)."

    return write_report


# --------------------------------------------------------------------------- #
# factory
# --------------------------------------------------------------------------- #
def build_tools(workspace: str = ".", report_sink: dict[str, str] | None = None) -> list[Tool]:
    report_sink = report_sink if report_sink is not None else {}
    return [
        Tool(
            name="web_search",
            description=(
                "Search the public web via DuckDuckGo for up-to-date facts, "
                "sources and quotes. Use specific queries; call multiple times "
                "to triangulate."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "The search query."},
                    "max_results": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 10,
                        "default": 5,
                        "description": "How many results to return.",
                    },
                },
                "required": ["query"],
                "additionalProperties": False,
            },
            func=web_search,
        ),
        Tool(
            name="read_file",
            description=(
                "Read a UTF-8 text file (or list a directory) inside the agent "
                "workspace. Paths are sandboxed to the workspace root."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path relative to the workspace root."}
                },
                "required": ["path"],
                "additionalProperties": False,
            },
            func=make_read_file(workspace),
        ),
        Tool(
            name="run_python",
            description=(
                "Execute a short Python snippet in a sandbox (restricted builtins, "
                "5s timeout) and return its stdout. Good for calculations, parsing "
                "and quick data work. Use print() to emit results."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "Python source to execute."}
                },
                "required": ["code"],
                "additionalProperties": False,
            },
            func=run_python,
        ),
        Tool(
            name="write_report",
            description=(
                "Persist the final research report as Markdown. Call this exactly "
                "once when the research is complete, then stop."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Report title."},
                    "markdown": {
                        "type": "string",
                        "description": "The full report body in Markdown.",
                    },
                },
                "required": ["title", "markdown"],
                "additionalProperties": False,
            },
            func=make_write_report(report_sink),
        ),
    ]
