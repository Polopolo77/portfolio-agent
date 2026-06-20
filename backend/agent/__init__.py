"""
Research Assistant Agent — a hand-coded ReAct agent (no LangChain, no LangGraph).

Public surface:
    AgentRunner   — orchestrates the ReAct loop, recovery and memory
    Run, Step     — trace data model (serialised to the dashboard)
    build_tools   — the four typed tools the agent can call
    Memory        — SQLite persistence
"""

from .schemas import Run, Step, StepType, RunStatus
from .loop import AgentRunner
from .tools import build_tools, Tool
from .memory import Memory

__all__ = [
    "Run",
    "Step",
    "StepType",
    "RunStatus",
    "AgentRunner",
    "build_tools",
    "Tool",
    "Memory",
]

__version__ = "1.0.0"
__author__ = "Paul-Émile Chenal"
