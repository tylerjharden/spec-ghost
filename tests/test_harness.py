from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import jsonschema

from spec_ghost.harness import run_benchmark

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
        assert record["code_attached"] is False
    assert "d4a37fcac2c382746b6ff3509d8bd5871235ab37" not in Path(
        tmp_path / "out" / "summary.json"
    ).read_text(encoding="utf-8")


def test_cli_refuses_live_calls():
    completed = subprocess.run(
        [sys.executable, "-m", "spec_ghost.harness", "--live"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode != 0
    assert "Savant" in completed.stderr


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
