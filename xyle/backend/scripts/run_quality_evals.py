"""
Run the Xyle response-quality eval suite from the command line.

Usage (from xyle/backend):
    python scripts/run_quality_evals.py
    python scripts/run_quality_evals.py --prompts recipe-chipotle-bowl debug-short-answers
    python scripts/run_quality_evals.py --experiment-only
    python scripts/run_quality_evals.py --judge-model qwen2.5:7b-instruct

Runs each prompt under the baseline (one-shot) and experiment (response pipeline)
configs, scores them deterministically + with an LLM judge, prints a summary, and
saves outputs to <workspace>/eval-runs/{timestamp}/.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

# Allow running as a standalone script (xyle/backend on sys.path).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.eval.quality import run_quality_suite  # noqa: E402


def _fmt_pct(value: float) -> str:
    return f"{round(value * 100)}%"


def _print_summary(result: dict) -> None:
    summary = result.get("summary") or {}
    regression = result.get("regression") or {}
    print("\n" + "=" * 60)
    print("XYLE RESPONSE-QUALITY EVAL")
    print("=" * 60)
    print(f"Model:           {result.get('model')} ({result.get('provider')})")
    print(f"Total prompts:   {result.get('total_prompts')}")
    if not summary:
        print("(Need both baseline and experiment runs for a comparison.)")
        return
    print(f"Baseline pass rate:    {_fmt_pct(summary['baseline_pass_rate'])}")
    print(f"Experiment pass rate:  {_fmt_pct(summary['experiment_pass_rate'])}")
    print(f"Avg baseline judge:    {summary['baseline_avg_judge_score']}")
    print(f"Avg experiment judge:  {summary['experiment_avg_judge_score']}")
    print(f"Improvement:           {summary['improvement']:+}")
    print(f"Avg latency increase:  {summary['latency_increase_ms']:+} ms")

    if summary.get("biggest_improvements"):
        print("\nBiggest improvements:")
        for d in summary["biggest_improvements"]:
            print(f"  + {d['id']}: {d['baseline_judge']} -> {d['experiment_judge']} ({d['judge_delta']:+})")
    if summary.get("regressions"):
        print("\nRegressions:")
        for d in summary["regressions"]:
            print(f"  - {d['id']}: {d['baseline_judge']} -> {d['experiment_judge']} ({d['judge_delta']:+})")
    else:
        print("\nNo regressions detected.")

    print("\nRegression gate:", "PASS" if regression.get("passed") else "FAIL")
    for reason in regression.get("reasons", []):
        print(f"  ! {reason}")
    print(f"\nSaved to: eval-runs/{result.get('id')}/")


async def _main() -> int:
    parser = argparse.ArgumentParser(description="Run Xyle response-quality evals")
    parser.add_argument("--prompts", nargs="*", help="Specific prompt ids to run")
    parser.add_argument("--baseline-only", action="store_true")
    parser.add_argument("--experiment-only", action="store_true")
    parser.add_argument("--judge-model", default=None)
    parser.add_argument("--notes", default="")
    args = parser.parse_args()

    result = await run_quality_suite(
        prompt_ids=args.prompts,
        run_baseline=not args.experiment_only,
        run_experiment=not args.baseline_only,
        judge_model=args.judge_model,
        notes=args.notes,
    )
    _print_summary(result)
    regression = result.get("regression") or {"passed": True}
    return 0 if regression.get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
