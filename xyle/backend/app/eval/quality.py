"""
Response-quality eval harness.

Compares the OLD one-shot model behavior (baseline) against the NEW response-quality
pipeline (experiment) on a fixed prompt suite, using:
- deterministic scoring (length, keywords, sections, finish_reason, structure) -> 0-100
- LLM-as-judge scoring (completeness, specificity, usefulness, ...) -> 0-10

Outputs are stored under <workspace>/eval-runs/{timestamp}/ as JSON for the
/debug/evals page and CI regression checks.

Principle: do not fake improvement. We penalize fluff, missing practical detail,
unsupported claims, and failing to answer the actual request — not just reward length.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import settings
from app.generation.config import build_generation_config
from app.generation.modes import build_mode_system_extensions
from app.llm.response_pipeline import deliberate, settings_for_mode
from app.prompts.system_prompt import XYLE_SYSTEM_PROMPT
from app.providers.base import ModelProvider, get_provider
from app.research.llm import extract_json

# --- Paths -------------------------------------------------------------------

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # .../xyle/backend
_WORKSPACE_ROOT = _BACKEND_DIR.parents[1]            # .../Exile AI
EVALS_DIR = _WORKSPACE_ROOT / "evals"
EVAL_RUNS_DIR = _WORKSPACE_ROOT / "eval-runs"
PROMPTS_PATH = EVALS_DIR / "quality-prompts.json"


# --- Prompt loading ----------------------------------------------------------

def load_prompts() -> list[dict[str, Any]]:
    if not PROMPTS_PATH.exists():
        return []
    data = json.loads(PROMPTS_PATH.read_text(encoding="utf-8"))
    return data.get("prompts", [])


# --- Deterministic scoring (0-100) ------------------------------------------

_HEADING = re.compile(r"(^|\n)\s{0,3}(#{1,6}\s|\*\*[^\n*]+\*\*)", re.M)
_BULLET = re.compile(r"(^|\n)\s*([-*]|\d+\.)\s+\S", re.M)
_FILLER = re.compile(r"\bas an ai language model\b|\bi hope this helps\b", re.I)


def deterministic_score(spec: dict[str, Any], text: str, finish_reason: str | None) -> dict[str, Any]:
    """Return {score 0-100, passed, failure_reasons, components}."""
    text = text or ""
    failures: list[str] = []
    char_count = len(text)
    lowered = text.lower()

    # length_score (0-30)
    min_chars = int(spec.get("expected_min_chars", 1200))
    ratio = char_count / min_chars if min_chars else 1.0
    length_score = max(0.0, min(1.0, ratio)) * 30
    if char_count < min_chars:
        failures.append(f"too_short ({char_count} < {min_chars})")

    # keyword_score (0-30)
    keywords = spec.get("required_keywords", []) or []
    if keywords:
        present = [k for k in keywords if k.lower() in lowered]
        keyword_score = len(present) / len(keywords) * 30
        missing = [k for k in keywords if k.lower() not in lowered]
        if missing:
            failures.append("missing_keywords: " + ", ".join(missing))
    else:
        keyword_score = 30.0

    # section_score (0-20)
    sections = spec.get("required_sections", []) or []
    if sections:
        present_sec = [s for s in sections if s.lower() in lowered]
        section_score = len(present_sec) / len(sections) * 20
        missing_sec = [s for s in sections if s.lower() not in lowered]
        if missing_sec:
            failures.append("missing_sections: " + ", ".join(missing_sec))
    else:
        section_score = 20.0

    # finish_reason_score (0-10)
    if finish_reason == "length":
        finish_reason_score = 3.0
        failures.append("truncated (finish_reason=length)")
    elif finish_reason in {"error", "cancelled"}:
        finish_reason_score = 0.0
        failures.append(f"bad_finish_reason ({finish_reason})")
    else:
        finish_reason_score = 10.0

    # structure_score (0-10)
    has_structure = bool(_HEADING.search(text) or _BULLET.search(text))
    expected_depth = spec.get("expected_depth", "detailed")
    if expected_depth in {"detailed", "deep_dive"} and not has_structure:
        structure_score = 3.0
        failures.append("no_structure (no headings/bullets)")
    else:
        structure_score = 10.0
    if _FILLER.search(text):
        structure_score = max(0.0, structure_score - 4.0)
        failures.append("contains_filler")

    score = length_score + keyword_score + section_score + finish_reason_score + structure_score
    passed = char_count >= min_chars and not [f for f in failures if f.startswith("missing_keywords")]

    return {
        "score": round(score, 1),
        "passed": passed,
        "failure_reasons": failures,
        "components": {
            "length_score": round(length_score, 1),
            "keyword_score": round(keyword_score, 1),
            "section_score": round(section_score, 1),
            "finish_reason_score": round(finish_reason_score, 1),
            "structure_score": round(structure_score, 1),
        },
    }


# --- LLM-as-judge ------------------------------------------------------------

JUDGE_PROMPT = (
    "You are evaluating an AI assistant answer.\n\n"
    "User prompt:\n{prompt}\n\n"
    "Assistant answer:\n{answer}\n\n"
    "Grade from 1-10 on each axis: completeness, specificity, practical usefulness, "
    "structure, correctness, depth appropriate to request. Note missing important "
    "details and unnecessary fluff.\n\n"
    "Return JSON only:\n"
    "{{\n"
    '  "completeness": 0-10,\n'
    '  "specificity": 0-10,\n'
    '  "usefulness": 0-10,\n'
    '  "structure": 0-10,\n'
    '  "correctness": 0-10,\n'
    '  "depth": 0-10,\n'
    '  "overall": 0-10,\n'
    '  "missing_details": [],\n'
    '  "strengths": [],\n'
    '  "weaknesses": [],\n'
    '  "verdict": "better|same|worse|unknown"\n'
    "}}"
)


async def judge_answer(
    provider: ModelProvider, *, prompt: str, answer: str, judge_model: str | None = None
) -> dict[str, Any]:
    gen = build_generation_config(response_depth="balanced", temperature=0.1, stream=False)
    gen.max_output_tokens = 700
    messages = [
        {"role": "system", "content": "You are a strict, fair evaluator. Return JSON only."},
        {"role": "user", "content": JUDGE_PROMPT.format(prompt=prompt, answer=answer[:8000])},
    ]
    try:
        text, _ = await provider.complete(messages, model=judge_model, gen_config=gen)
        data = extract_json(text)
        if not isinstance(data, dict):
            raise ValueError("not an object")
    except Exception as exc:  # noqa: BLE001
        return {"overall": 0, "verdict": "unknown", "error": str(exc)}
    # Normalize numeric fields.
    for key in ("completeness", "specificity", "usefulness", "structure", "correctness", "depth", "overall"):
        try:
            data[key] = float(data.get(key, 0))
        except (TypeError, ValueError):
            data[key] = 0.0
    if not data.get("overall"):
        axes = [
            data["completeness"], data["specificity"], data["usefulness"],
            data["structure"], data["correctness"], data["depth"],
        ]
        data["overall"] = round(sum(axes) / len(axes), 1)
    return data


# --- Single-answer generation (baseline vs experiment) ----------------------

def _build_messages(spec: dict[str, Any], *, depth: str, mode: str, with_extensions: bool) -> list[dict[str, str]]:
    system = XYLE_SYSTEM_PROMPT
    if with_extensions:
        extensions = build_mode_system_extensions(response_depth=depth, response_mode=mode, modifier=None)
        if extensions:
            system = system + "\n\n" + "\n\n".join(extensions)
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": spec["prompt"]},
    ]


async def run_one(
    provider: ModelProvider,
    spec: dict[str, Any],
    *,
    config: str,
    model: str | None = None,
    judge_model: str | None = None,
) -> dict[str, Any]:
    """Run a single prompt under 'baseline' or 'experiment' config."""
    depth = spec.get("expected_depth", "detailed")
    mode = spec.get("expected_mode", "general")
    started = time.perf_counter()

    if config == "baseline":
        # One-shot, no pipeline, no mode extensions, no quality gate.
        messages = _build_messages(spec, depth="detailed", mode="general", with_extensions=False)
        gen = build_generation_config(response_depth="detailed", stream=False)
        answer, gen_meta = await provider.complete(messages, model=model, gen_config=gen)
        answer = answer if isinstance(answer, str) else ""
        finish_reason = gen_meta.finish_reason
        pipeline_meta: dict[str, Any] = {"pipeline_mode": "baseline", "stages": ["draft"]}
    else:
        # Experiment: full pipeline at the prompt's expected depth/mode.
        pipeline_mode = "deep_reasoning" if depth == "deep_dive" else (mode if mode in {"recipe", "coding", "troubleshooting", "tutor", "research"} else "detailed")
        messages = _build_messages(spec, depth=depth, mode=mode, with_extensions=True)
        pres = await deliberate(
            provider,
            base_messages=messages,
            user_message=spec["prompt"],
            response_depth=depth,
            response_mode=mode,
            pipeline_mode=pipeline_mode,
            model=model,
            settings=settings_for_mode(pipeline_mode),
            required_keywords=spec.get("required_keywords"),
        )
        answer = pres.final_answer
        finish_reason = (pres.generation or {}).get("finish_reason")
        pipeline_meta = pres.to_dict()

    latency_ms = (time.perf_counter() - started) * 1000
    det = deterministic_score(spec, answer, finish_reason)
    judge = await judge_answer(provider, prompt=spec["prompt"], answer=answer, judge_model=judge_model)

    return {
        "eval_prompt_id": spec["id"],
        "category": spec.get("category"),
        "config": config,
        "output_text": answer,
        "char_count": len(answer),
        "word_count": len(answer.split()),
        "latency_ms": round(latency_ms, 1),
        "finish_reason": finish_reason,
        "deterministic_score": det["score"],
        "deterministic_passed": det["passed"],
        "failure_reasons": det["failure_reasons"],
        "deterministic_components": det["components"],
        "judge_score": judge.get("overall", 0),
        "judge_json": judge,
        "passed": det["passed"] and judge.get("overall", 0) >= 6,
        "pipeline": pipeline_meta,
    }


# --- Suite runner + summary --------------------------------------------------

def _avg(values: list[float]) -> float:
    return round(sum(values) / len(values), 2) if values else 0.0


def _summarize(baseline: list[dict], experiment: list[dict]) -> dict[str, Any]:
    b_judge = _avg([r["judge_score"] for r in baseline])
    e_judge = _avg([r["judge_score"] for r in experiment])
    b_pass = _avg([1.0 if r["passed"] else 0.0 for r in baseline])
    e_pass = _avg([1.0 if r["passed"] else 0.0 for r in experiment])
    b_lat = _avg([r["latency_ms"] for r in baseline])
    e_lat = _avg([r["latency_ms"] for r in experiment])

    # Per-prompt deltas for improvements/regressions.
    by_id_b = {r["eval_prompt_id"]: r for r in baseline}
    deltas = []
    for r in experiment:
        b = by_id_b.get(r["eval_prompt_id"])
        if not b:
            continue
        deltas.append({
            "id": r["eval_prompt_id"],
            "judge_delta": round(r["judge_score"] - b["judge_score"], 1),
            "char_delta": r["char_count"] - b["char_count"],
            "baseline_judge": b["judge_score"],
            "experiment_judge": r["judge_score"],
        })
    deltas.sort(key=lambda d: d["judge_delta"], reverse=True)
    improvements = [d for d in deltas if d["judge_delta"] > 0][:3]
    regressions = [d for d in deltas if d["judge_delta"] < -1.0]

    return {
        "baseline_avg_judge_score": b_judge,
        "experiment_avg_judge_score": e_judge,
        "improvement": round(e_judge - b_judge, 2),
        "baseline_pass_rate": round(b_pass, 2),
        "experiment_pass_rate": round(e_pass, 2),
        "baseline_avg_latency_ms": b_lat,
        "experiment_avg_latency_ms": e_lat,
        "latency_increase_ms": round(e_lat - b_lat, 1),
        "biggest_improvements": improvements,
        "regressions": regressions,
        "deltas": deltas,
    }


def _regression_check(summary: dict[str, Any]) -> dict[str, Any]:
    reasons: list[str] = []
    if summary["improvement"] < settings.eval_min_avg_improvement:
        reasons.append(f"avg judge improvement {summary['improvement']} < {settings.eval_min_avg_improvement}")
    if summary["experiment_pass_rate"] < settings.eval_min_pass_rate:
        reasons.append(f"experiment pass rate {summary['experiment_pass_rate']} < {settings.eval_min_pass_rate}")
    if summary["regressions"]:
        reasons.append(f"{len(summary['regressions'])} prompt(s) regressed by > 1.0")
    if summary["experiment_avg_latency_ms"] > settings.eval_max_latency_ms:
        reasons.append(f"latency {summary['experiment_avg_latency_ms']}ms > max {settings.eval_max_latency_ms}ms")
    return {"passed": not reasons, "reasons": reasons}


async def run_quality_suite(
    *,
    prompt_ids: list[str] | None = None,
    run_baseline: bool = True,
    run_experiment: bool = True,
    judge_model: str | None = None,
    notes: str = "",
) -> dict[str, Any]:
    prompts = load_prompts()
    if prompt_ids:
        prompts = [p for p in prompts if p["id"] in prompt_ids]
    provider = get_provider()

    baseline: list[dict] = []
    experiment: list[dict] = []
    for spec in prompts:
        if run_baseline:
            baseline.append(await run_one(provider, spec, config="baseline", judge_model=judge_model))
        if run_experiment:
            experiment.append(await run_one(provider, spec, config="experiment", judge_model=judge_model))

    summary = _summarize(baseline, experiment) if (baseline and experiment) else {}
    regression = _regression_check(summary) if summary else {"passed": True, "reasons": []}

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_id = timestamp
    run_dir = EVAL_RUNS_DIR / timestamp
    run_dir.mkdir(parents=True, exist_ok=True)

    run_record = {
        "id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model": settings.model,
        "provider": settings.provider,
        "judge_model": judge_model or settings.model,
        "pipeline_config": {"response_pipeline_enabled": settings.response_pipeline_enabled},
        "notes": notes,
        "total_prompts": len(prompts),
        "summary": summary,
        "regression": regression,
    }
    (run_dir / "run.json").write_text(json.dumps(run_record, indent=2), encoding="utf-8")
    (run_dir / "baseline.json").write_text(json.dumps(baseline, indent=2), encoding="utf-8")
    (run_dir / "experiment.json").write_text(json.dumps(experiment, indent=2), encoding="utf-8")
    # Human ratings template.
    human_template = {
        spec["id"]: {"baseline_rating": None, "experiment_rating": None, "winner": "", "notes": ""}
        for spec in prompts
    }
    human_path = run_dir / "human_ratings.json"
    if not human_path.exists():
        human_path.write_text(json.dumps(human_template, indent=2), encoding="utf-8")

    return {**run_record, "baseline": baseline, "experiment": experiment}


# --- Reading past runs (for /debug/evals) ------------------------------------

def list_runs(limit: int = 25) -> list[dict[str, Any]]:
    if not EVAL_RUNS_DIR.exists():
        return []
    runs = []
    for d in sorted(EVAL_RUNS_DIR.iterdir(), reverse=True):
        run_file = d / "run.json"
        if run_file.exists():
            try:
                runs.append(json.loads(run_file.read_text(encoding="utf-8")))
            except Exception:  # noqa: BLE001
                continue
        if len(runs) >= limit:
            break
    return runs


def get_run(run_id: str) -> dict[str, Any] | None:
    run_dir = EVAL_RUNS_DIR / run_id
    run_file = run_dir / "run.json"
    if not run_file.exists():
        return None
    record = json.loads(run_file.read_text(encoding="utf-8"))
    for key in ("baseline", "experiment"):
        path = run_dir / f"{key}.json"
        if path.exists():
            record[key] = json.loads(path.read_text(encoding="utf-8"))
    human = run_dir / "human_ratings.json"
    if human.exists():
        record["human_ratings"] = json.loads(human.read_text(encoding="utf-8"))
    return record
