from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import jsonschema

from spec_ghost.harness import run_benchmark
from spec_ghost.subq import Completion
from spec_ghost.types import DatasetError

DATASET = Path("benchmark/datasets")
SCHEMA = json.loads(Path("schema/benchmark-v1.json").read_text(encoding="utf-8"))


def test_pack_only_keeps_fix_commits_out_of_prompts(tmp_path: Path):
    report = tmp_path / "oracle.json"
    report.write_text(
        json.dumps({"targets": [{"id": "SG-04", "flip": "FAIL"}]}),
        encoding="utf-8",
    )
    summary = run_benchmark(
        DATASET,
        tmp_path / "out",
        runs=1,
        oracle_report=report,
    )
    jsonschema.validate(summary, SCHEMA)
    assert summary["corpus_status"] == "pending"
    assert summary["runs_per_arm"] == 1
    assert [case["case_id"] for case in summary["cases"]] == ["SG-01", "SG-02", "SG-03"]
    manifest = json.loads((DATASET / "specghost-dataset.json").read_text(encoding="utf-8"))
    fix_shas = [target["fix_commit_sha"] for target in manifest["targets"]]
    prompts = list((tmp_path / "out" / "prompts").glob("*.txt"))
    assert prompts
    for path in prompts:
        text = path.read_text(encoding="utf-8")
        for sha in fix_shas:
            assert sha not in text
        raw = tmp_path / "out" / "raw" / f"{path.stem}.json"
        record = json.loads(raw.read_text(encoding="utf-8"))
        assert record["leakage_check"] == "PASS"
        assert record["status"] == "not_called"
        assert record["code_attached"] is True
    assert "d4a37fcac2c382746b6ff3509d8bd5871235ab37" not in Path(
        tmp_path / "out" / "summary.json"
    ).read_text(encoding="utf-8")


def _offline_env() -> dict[str, str]:
    env = os.environ.copy()
    env.pop("SPECGHOST_ALLOW_LIVE", None)
    env.pop("SUBQ_API_KEY", None)
    return env


def test_cli_refuses_live_calls():
    completed = subprocess.run(
        [sys.executable, "-m", "spec_ghost.harness", "--live"],
        check=False,
        capture_output=True,
        text=True,
        env=_offline_env(),
    )
    assert completed.returncode != 0
    assert "Savant" in completed.stderr


def test_cli_refuses_live_calls_without_an_api_key():
    env = _offline_env()
    env["SPECGHOST_ALLOW_LIVE"] = "1"
    completed = subprocess.run(
        [sys.executable, "-m", "spec_ghost.harness", "--live"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert completed.returncode != 0
    assert "SUBQ_API_KEY" in completed.stderr


class _RecordingClient:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def complete(self, prompt: str, input_tokens: int) -> Completion:
        assert input_tokens > 0
        self.prompts.append(prompt)
        return Completion(content='{"findings":[]}', reasoning="")


def test_live_client_scores_every_requested_run(tmp_path: Path):
    client = _RecordingClient()
    summary = run_benchmark(DATASET, tmp_path / "out", runs=1, client=client)
    jsonschema.validate(summary, SCHEMA)
    assert summary["corpus_status"] == "ready"
    assert len(client.prompts) == 8
    assert len(set(client.prompts)) == 8


def _complete_answers(runs: int = 1) -> dict[str, object]:
    row = {"runs": [[] for _ in range(runs)]}
    return {
        arm: {case_id: row for case_id in ("SG-01", "SG-02", "SG-03", "SG-04")}
        for arm in ("full", "fair_rag")
    }


def test_empty_answer_map_stays_pending(tmp_path: Path):
    summary = run_benchmark(
        DATASET,
        tmp_path / "out",
        runs=3,
        answers={"full": {}, "fair_rag": {}},
    )
    jsonschema.validate(summary, SCHEMA)
    assert summary["corpus_status"] == "pending"
    record = json.loads((tmp_path / "out" / "raw" / "full-run0-SG-01.json").read_text(encoding="utf-8"))
    assert record["status"] == "not_called"
    gate = json.loads((tmp_path / "out" / "oracle-gate.json").read_text(encoding="utf-8"))
    assert gate["corpus_status"] == "pending"


def test_partial_answers_stay_pending(tmp_path: Path):
    answers = _complete_answers()
    full = answers["full"]
    assert isinstance(full, dict)
    del full["SG-04"]
    summary = run_benchmark(DATASET, tmp_path / "out", runs=1, answers=answers)
    jsonschema.validate(summary, SCHEMA)
    assert summary["corpus_status"] == "pending"
    scored = json.loads((tmp_path / "out" / "raw" / "full-run0-SG-01.json").read_text(encoding="utf-8"))
    missing = json.loads((tmp_path / "out" / "raw" / "full-run0-SG-04.json").read_text(encoding="utf-8"))
    assert scored["status"] == "scored"
    assert missing["status"] == "not_called"


def test_a_short_run_list_stays_pending(tmp_path: Path):
    summary = run_benchmark(DATASET, tmp_path / "out", runs=2, answers=_complete_answers(runs=1))
    jsonschema.validate(summary, SCHEMA)
    assert summary["corpus_status"] == "pending"
    second = json.loads((tmp_path / "out" / "raw" / "full-run1-SG-01.json").read_text(encoding="utf-8"))
    assert second["status"] == "not_called"


def test_malformed_answers_fail_closed(tmp_path: Path):
    with pytest.raises(DatasetError, match="findings must be a list"):
        run_benchmark(
            DATASET,
            tmp_path / "out",
            runs=1,
            answers={"full": {"SG-01": {"runs": ["nope"]}}, "fair_rag": {}},
        )


def test_complete_answers_mark_the_corpus_ready(tmp_path: Path):
    summary = run_benchmark(DATASET, tmp_path / "out", runs=1, answers=_complete_answers())
    jsonschema.validate(summary, SCHEMA)
    assert summary["corpus_status"] == "ready"
    record = json.loads((tmp_path / "out" / "raw" / "fair_rag-run0-SG-03.json").read_text(encoding="utf-8"))
    assert record["status"] == "scored"
    assert record["findings"] == []


def test_cli_writes_a_pending_summary(tmp_path: Path):
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "spec_ghost.harness",
            "--dataset",
            str(DATASET),
            "--output",
            str(tmp_path / "cached"),
            "--arm",
            "full",
            "--runs",
            "1",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    summary = json.loads((tmp_path / "cached" / "summary.json").read_text(encoding="utf-8"))
    jsonschema.validate(summary, SCHEMA)
    assert summary["corpus_status"] == "pending"
    assert len(summary["cases"]) == 4
