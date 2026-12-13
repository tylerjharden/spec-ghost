from __future__ import annotations

import argparse
import json
import os
from collections.abc import Mapping
from pathlib import Path

from spec_ghost.manifest import LoadedDataset, load_manifest
from spec_ghost.packer import pack_case, pack_passages
from spec_ghost.rag_baseline import FastEmbedReranker, LexicalReranker, Reranker, retrieve
from spec_ghost.scorer import FULL_MODEL, RERANKER_MODEL, RunResult, score_summary
from spec_ghost.subq import Client, live_client
from spec_ghost.types import Arm, Case, Finding, PackedContext, findings_from_json


class LeakageError(RuntimeError):
    pass


def run_benchmark(
    dataset_dir: str | Path,
    output: str | Path,
    arms: tuple[Arm, ...] = (Arm.FULL, Arm.FAIR_RAG),
    runs: int = 3,
    reranker: Reranker | None = None,
    answers: Mapping[str, object] | None = None,
    oracle_report: str | Path | None = None,
    client: Client | None = None,
) -> dict[str, object]:
    if runs < 1:
        raise ValueError("runs must be at least 1")
    if client is not None and answers is not None:
        raise ValueError("pass a client or an answers file, not both")
    loaded = load_manifest(dataset_dir)
    blocked = _blocked_cases(oracle_report)
    cases = tuple(case for case in loaded.cases if case.case_id not in blocked)
    ranker = reranker or LexicalReranker()
    destination = Path(output)
    raw = destination / "raw"
    prompts = destination / "prompts"
    raw.mkdir(parents=True, exist_ok=True)
    prompts.mkdir(parents=True, exist_ok=True)
    runs_by_arm: dict[Arm, list[RunResult]] = {}
    for arm in arms:
        arm_runs: list[RunResult] = []
        for case in cases:
            packed, provenance = _pack_arm(case, arm, ranker)
            if packed.leakage_check != "PASS":
                raise LeakageError(
                    f"{case.case_id} {arm.value} leakage_check {packed.leakage_check}"
                )
            for index in range(runs):
                if client is not None:
                    findings = _live_findings(client, packed)
                else:
                    findings = _findings(answers, arm, case.case_id, index)
                record = _record(arm, index, case, packed, loaded, findings, provenance)
                stem = f"{arm.value}-run{index}-{case.case_id}"
                (prompts / f"{stem}.txt").write_text(packed.prompt, encoding="utf-8")
                (raw / f"{stem}.json").write_text(
                    json.dumps(record, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
                if provenance is not None and index == 0:
                    (raw / f"{stem}.retrieval.json").write_text(
                        json.dumps(provenance, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8",
                    )
                if findings is not None:
                    arm_runs.append(
                        RunResult(
                            arm=arm,
                            run_index=index,
                            case_id=case.case_id,
                            findings=findings,
                        )
                    )
        if arm_runs:
            runs_by_arm[arm] = arm_runs
    if runs_by_arm:
        summary = score_summary(cases, runs_by_arm)
    else:
        summary = score_summary(cases, {})
        summary["corpus_status"] = "pending"
        summary["arms"] = [arm.value for arm in arms]
        summary["runs_per_arm"] = runs
    expected = len(cases) * len(arms) * runs
    scored = sum(len(items) for items in runs_by_arm.values())
    if scored != expected:
        summary["corpus_status"] = "pending"
    summary["oracle_blocked"] = sorted(blocked)
    # The published summary schema has no oracle field. Keep the gate beside it.
    gate = {"blocked": sorted(blocked), "corpus_status": summary["corpus_status"]}
    (destination / "oracle-gate.json").write_text(
        json.dumps(gate, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    public = {key: value for key, value in summary.items() if key != "oracle_blocked"}
    (destination / "summary.json").write_text(
        json.dumps(public, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return public


def _pack_arm(
    case: Case,
    arm: Arm,
    reranker: Reranker,
) -> tuple[PackedContext, dict[str, object] | None]:
    if arm is Arm.FULL:
        return pack_case(case), None
    if arm is Arm.FAIR_RAG:
        sources = (case.spec, *case.corpus, *case.code)
        by_id = {source.source_id: source for source in sources}
        documents = [(source.source_id, source.text) for source in sources if source.text]
        provenance = retrieve(documents, case.question, reranker)
        passages = []
        chunks = provenance.get("chunks")
        if isinstance(chunks, list):
            for row in chunks:
                if not isinstance(row, dict):
                    continue
                source_id = row.get("source_id")
                text = row.get("text")
                if isinstance(source_id, str) and isinstance(text, str) and source_id in by_id:
                    passages.append((by_id[source_id], text))
        return pack_passages(case, tuple(passages)), provenance
    raise ValueError(f"unknown arm {arm}")


def _live_findings(client: Client, packed: PackedContext) -> tuple[Finding, ...]:
    completion = client.complete(packed.prompt, packed.prompt_tokens)
    payload = json.loads(completion.content)
    return findings_from_json(payload)


def _require_live() -> Client:
    if os.environ.get("SPECGHOST_ALLOW_LIVE") != "1":
        raise SystemExit(
            "Refusing to call Savant. Set SPECGHOST_ALLOW_LIVE=1 to run n=3 from this machine."
        )
    if os.environ.get("SUBQ_API_KEY", "").strip() == "":
        raise SystemExit("SUBQ_API_KEY is required when SPECGHOST_ALLOW_LIVE=1.")
    return live_client()


def _findings(
    answers: Mapping[str, object] | None,
    arm: Arm,
    case_id: str,
    run_index: int,
) -> tuple[Finding, ...] | None:
    if answers is None:
        return None
    arm_rows = answers.get(arm.value)
    if not isinstance(arm_rows, dict):
        return None
    row = arm_rows.get(case_id)
    if row is None:
        return None
    if isinstance(row, dict) and isinstance(row.get("runs"), list):
        runs = row["runs"]
        if run_index >= len(runs) or runs[run_index] is None:
            return None
        return findings_from_json({"findings": runs[run_index]})
    if run_index > 0:
        return None
    return findings_from_json({"findings": row})


def _record(
    arm: Arm,
    index: int,
    case: Case,
    packed: PackedContext,
    loaded: LoadedDataset,
    findings: tuple[Finding, ...] | None,
    provenance: dict[str, object] | None,
) -> dict[str, object]:
    return {
        "arm": arm.value,
        "run_index": index,
        "case_id": case.case_id,
        "leakage_check": packed.leakage_check,
        "prompt_sha256": packed.prompt_sha256,
        "prompt_tokens": packed.prompt_tokens,
        "tokenizer": packed.tokenizer,
        "pre_fix_commit_sha": case.snapshot_sha,
        "code_attached": loaded.code_attached.get(case.case_id, False),
        "status": "scored" if findings is not None else "not_called",
        "model": FULL_MODEL if arm is Arm.FULL else "",
        "reranker_model": "" if provenance is None else provenance.get("reranker_model", ""),
        "findings": [
            {
                "section_id": finding.section_id,
                "code_symbol": finding.code_symbol,
                "quotes": [
                    {
                        "source_id": quote.source_id,
                        "section_id": quote.section_id,
                        "quote": quote.text,
                    }
                    for quote in finding.quotes
                ],
            }
            for finding in (findings or ())
        ],
    }


def _blocked_cases(path: str | Path | None) -> set[str]:
    if path is None:
        return set()
    report = json.loads(Path(path).read_text(encoding="utf-8"))
    blocked: set[str] = set()
    targets = report.get("targets") if isinstance(report, dict) else None
    if not isinstance(targets, list):
        return blocked
    for row in targets:
        if isinstance(row, dict) and row.get("flip") == "FAIL" and isinstance(row.get("id"), str):
            blocked.add(row["id"])
    return blocked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pack and score the SpecGhost manifest.")
    parser.add_argument("--dataset", default="benchmark/datasets")
    parser.add_argument("--output", default="benchmark/cached")
    parser.add_argument("--arm", action="append", choices=["full", "fair_rag"])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--answers")
    parser.add_argument("--oracle-report")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args(argv)
    if args.live and args.answers:
        raise SystemExit("--live reads answers from Savant, so do not pass --answers.")
    client = _require_live() if args.live else None
    reranker = FastEmbedReranker() if args.live else None
    arms = tuple(Arm(value) for value in args.arm) if args.arm else (Arm.FULL, Arm.FAIR_RAG)
    answers = None
    if args.answers:
        answers = json.loads(Path(args.answers).read_text(encoding="utf-8"))
    summary = run_benchmark(
        args.dataset,
        args.output,
        arms=arms,
        runs=args.runs,
        reranker=reranker,
        answers=answers,
        oracle_report=args.oracle_report,
        client=client,
    )
    print(
        json.dumps(
            {
                "corpus_status": summary["corpus_status"],
                "arms": summary["arms"],
                "cases": len(summary["cases"]),
                "reranker": RERANKER_MODEL,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
