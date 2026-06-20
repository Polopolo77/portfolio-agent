"""Reproducible eval harness for the Research Assistant agent.

Scores full agent trajectories (the typed Step trace the loop already emits) plus
the destination report, against a golden dataset — offline and deterministic via
the MockProvider, with an optional LLM-as-judge for live runs.
"""
