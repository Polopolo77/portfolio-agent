"""Eval harness entrypoint.

Runs every golden task through its offline scenario (real AgentRunner + scripted
provider), scores trajectory + destination, and emits:

    * a console scorecard (per-scorer pass/fail, per-task aggregate)
    * a machine-readable JSON results file (evals/results/latest.json)
    * a Markdown scorecard for PR comments (with --markdown <path>)
    * a compact summary copied into the dashboard (dashboard/public/evals.json)

Offline by default (deterministic, free). Pass --judge to additionally grade
reports with the LLM judge when ANTHROPIC_API_KEY is set (nightly/manual).

Usage:
    python -m evals.run_evals                 # offline scorecard
    python -m evals.run_evals --markdown pr.md
    python -m evals.run_evals --judge         # + LLM judge (needs API key)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

# make `agent` and `evals` importable when run as a script or module
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evals.scenarios import SCENARIOS
from evals.scorers import GoldenTask, score_run

HERE = os.path.dirname(os.path.abspath(__file__))
GOLDEN = os.path.join(HERE, "golden.jsonl")
RESULTS_DIR = os.path.join(HERE, "results")
DASHBOARD_SUMMARY = os.path.join(HERE, "..", "..", "dashboard", "public", "evals.json")


def load_golden() -> list[GoldenTask]:
    tasks = []
    with open(GOLDEN, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                tasks.append(GoldenTask.from_dict(json.loads(line)))
    return tasks


def _observations(run: dict) -> list[str]:
    return [s.get("tool_output", "") for s in run["steps"]
            if s.get("type") == "observation" and s.get("tool") in ("web_search", "read_file")]


def run(use_judge: bool = False) -> dict:
    golden = load_golden()
    results = []
    for gold in golden:
        factory = SCENARIOS.get(gold.id)
        if factory is None:
            print(f"  ! no scenario for golden task '{gold.id}' — skipping")
            continue
        runner = factory()
        run_obj = runner.run(gold.task)
        run_dict = run_obj.to_dict()
        scored = score_run(run_dict, gold)

        if use_judge:
            from evals.judge import judge_report
            jr = judge_report(gold.task, run_dict.get("report", ""), _observations(run_dict))
            scored["judge"] = jr.to_dict()

        results.append(scored)

    passed = sum(1 for r in results if r["passed"])
    agg = round(sum(r["aggregate"] for r in results) / max(1, len(results)), 3)
    total_cost = round(sum(r.get("economics", {}).get("costUsd", 0) for r in results), 6)
    completed = [r for r in results if r["status"] == "completed"]
    cost_per_success = round(total_cost / max(1, len(completed)), 6)
    summary = {
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "tasks": len(results),
        "passed": passed,
        "passRate": round(passed / max(1, len(results)), 3),
        "meanAggregate": agg,
        "totalCostUsd": total_cost,
        "costPerSuccessfulTaskUsd": cost_per_success,
        "judgeUsed": use_judge,
        "results": results,
    }
    return summary


# --------------------------------------------------------------------------- #
# rendering
# --------------------------------------------------------------------------- #
def print_scorecard(summary: dict) -> None:
    print("\n" + "=" * 74)
    print("  EVAL SCORECARD — Research Assistant agent (offline, deterministic)")
    print("=" * 74)
    for r in summary["results"]:
        mark = "PASS" if r["passed"] else "FAIL"
        print(f"\n  [{mark}] {r['task_id']:18s} aggregate={r['aggregate']:.2f}  status={r['status']}")
        for s in r["scores"]:
            tick = "ok " if s["passed"] else "XX "
            print(f"        {tick} {s['name']:20s} {s['value']:.2f}  {s['detail']}")
        if "judge" in r and r["judge"].get("available"):
            j = r["judge"]
            print(f"        ~~ llm_judge           {j['aggregate']:.2f}  "
                  f"(ground={j['groundedness']}, complete={j['completeness']}, cite={j['citations']})")
    print("\n" + "-" * 74)
    print(f"  {summary['passed']}/{summary['tasks']} tasks passed  ·  "
          f"mean aggregate {summary['meanAggregate']:.2f}  ·  "
          f"total cost ${summary['totalCostUsd']:.4f}  ·  "
          f"cost/successful task ${summary['costPerSuccessfulTaskUsd']:.4f}")
    print("=" * 74 + "\n")


def render_markdown(summary: dict) -> str:
    lines = [
        "## Agent eval scorecard",
        "",
        f"**{summary['passed']}/{summary['tasks']} tasks passed** · mean aggregate "
        f"`{summary['meanAggregate']:.2f}` · total cost `${summary['totalCostUsd']:.4f}` · "
        f"cost/successful task `${summary['costPerSuccessfulTaskUsd']:.4f}`",
        "",
        "| Task | Result | Aggregate | Status | Failing scorers |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in summary["results"]:
        mark = "✅ pass" if r["passed"] else "🔴 fail"
        failing = ", ".join(s["name"] for s in r["scores"] if not s["passed"]) or "—"
        lines.append(f"| `{r['task_id']}` | {mark} | {r['aggregate']:.2f} | {r['status']} | {failing} |")
    lines += ["", "_Offline harness — deterministic, no API cost. "
              "Run `python -m evals.run_evals` to reproduce._"]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Run the agent eval harness.")
    ap.add_argument("--judge", action="store_true", help="also grade reports with the LLM judge")
    ap.add_argument("--markdown", metavar="PATH", help="write a Markdown scorecard (for PR comments)")
    ap.add_argument("--fail-under", type=float, default=0.0,
                    help="exit non-zero if mean aggregate is below this threshold")
    ap.add_argument("--no-dashboard", action="store_true", help="don't update dashboard/public/evals.json")
    args = ap.parse_args()

    summary = run(use_judge=args.judge)
    print_scorecard(summary)

    os.makedirs(RESULTS_DIR, exist_ok=True)
    with open(os.path.join(RESULTS_DIR, "latest.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)

    if not args.no_dashboard:
        # compact summary for the dashboard badge/table (no per-scorer detail blow-up)
        compact = {k: v for k, v in summary.items() if k != "results"}
        compact["results"] = [
            {"task_id": r["task_id"], "task": r["task"], "passed": r["passed"],
             "aggregate": r["aggregate"], "status": r["status"]}
            for r in summary["results"]
        ]
        os.makedirs(os.path.dirname(DASHBOARD_SUMMARY), exist_ok=True)
        with open(DASHBOARD_SUMMARY, "w", encoding="utf-8") as fh:
            json.dump(compact, fh, indent=2, ensure_ascii=False)

    if args.markdown:
        with open(args.markdown, "w", encoding="utf-8") as fh:
            fh.write(render_markdown(summary))

    if args.fail_under and summary["meanAggregate"] < args.fail_under:
        print(f"FAIL: mean aggregate {summary['meanAggregate']:.2f} < threshold {args.fail_under}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
