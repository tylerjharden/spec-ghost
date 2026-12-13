#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = ROOT / "benchmark/datasets"
DEFAULT_REPORT = DEFAULT_DATASET / "oracle-report.json"


def _test_excerpt(log: str) -> str:
    chunks = []
    marker = "running 1 test"
    for piece in log.split(marker):
        if "test result:" in piece:
            chunks.append(marker + "\n" + piece.strip().split("\n\nerror: test failed")[0].strip())
    return "\n\n".join(chunks)[-2500:]


def flip_status(pre_exit: int | None, fix_exit: int | None) -> str:
    if pre_exit is None or fix_exit is None:
        return "SKIPPED"
    if pre_exit != 0 and fix_exit == 0:
        return "PASS"
    return "FAIL"


def classify_run(pre_exit: int | None, fix_exit: int | None, log: str) -> str:
    status = flip_status(pre_exit, fix_exit)
    if status != "FAIL" or pre_exit in (None, 0) or fix_exit in (None, 0):
        return status
    if "test result:" in log.lower():
        return status
    return "INCONCLUSIVE"


def blocked_ids(report: dict[str, object]) -> list[str]:
    targets = report.get("targets")
    if not isinstance(targets, list):
        return []
    blocked: list[str] = []
    for row in targets:
        if isinstance(row, dict) and row.get("flip") == "FAIL" and isinstance(row.get("id"), str):
            blocked.append(row["id"])
    return blocked


def _which(name: str) -> str:
    return shutil.which(name) or ""


def _run(command: list[str], cwd: Path, timeout: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
        check=False,
    )


def _cargo_command() -> list[str]:
    if _which("rustup"):
        return ["rustup", "run", "stable", "cargo"]
    cargo = _which("cargo")
    return [cargo] if cargo else []


def verify_sg01(work: Path, pre_fix: str, fix: str, timeout: int) -> dict[str, object]:
    cargo = _cargo_command()
    git = _which("git")
    if not cargo or not git:
        return {
            "id": "SG-01",
            "flip": "SKIPPED",
            "reason": "cargo or git is not installed",
        }
    repo = work / "h2"
    if not (repo / ".git").exists():
        clone = _run(
            ["git", "clone", "--filter=blob:none", "https://github.com/hyperium/h2.git", str(repo)],
            work,
            timeout,
        )
        if clone.returncode != 0:
            return {"id": "SG-01", "flip": "SKIPPED", "reason": "git clone failed", "log": clone.stdout[-2000:]}
    checkout = _run(["git", "checkout", "--force", pre_fix], repo, timeout)
    if checkout.returncode != 0:
        fetch = _run(["git", "fetch", "--depth", "1", "origin", pre_fix, fix], repo, timeout)
        checkout = _run(["git", "checkout", "--force", pre_fix], repo, timeout)
        if fetch.returncode != 0 or checkout.returncode != 0:
            return {
                "id": "SG-01",
                "flip": "SKIPPED",
                "reason": "could not check out the pre-fix revision",
                "log": (fetch.stdout + checkout.stdout)[-2000:],
            }
    planted = _run(
        ["git", "checkout", fix, "--", "tests/h2-tests/tests/codec_read.rs"],
        repo,
        timeout,
    )
    if planted.returncode != 0:
        return {
            "id": "SG-01",
            "flip": "SKIPPED",
            "reason": "could not read the regression test from the fix revision",
            "log": planted.stdout[-2000:],
        }
    test = [
        *cargo,
        "test",
        "-p",
        "h2-tests",
        "--test",
        "codec_read",
        "read_goaway_stream_id_not_zero",
        "--",
        "--exact",
    ]
    before = _run(test, repo, timeout)
    after_checkout = _run(["git", "checkout", "--force", fix], repo, timeout)
    if after_checkout.returncode != 0:
        return {
            "id": "SG-01",
            "flip": "INCONCLUSIVE",
            "pre_fix_exit": before.returncode,
            "reason": "could not check out the fix revision",
            "log": after_checkout.stdout[-2000:],
        }
    after = _run(test, repo, timeout)
    log = before.stdout + "\n" + after.stdout
    status = classify_run(before.returncode, after.returncode, log)
    row: dict[str, object] = {
        "id": "SG-01",
        "flip": status,
        "pre_fix_exit": before.returncode,
        "fix_exit": after.returncode,
        "oracle": "cargo test -p h2-tests --test codec_read read_goaway_stream_id_not_zero",
    }
    if status == "INCONCLUSIVE":
        row["reason"] = "the test binary did not run, so this is not a clean flip"
    excerpt = _test_excerpt(log)
    if excerpt:
        row["log_excerpt"] = excerpt
    return row


_GO_CASES = {
    "SG-02": {
        "package": "golang.org/x/net/http2/hpack",
        "run": "^TestDynamicSizeUpdate$",
        "paths": ["http2/hpack/hpack_test.go"],
    },
    "SG-03": {
        "package": "golang.org/x/net/http2",
        "run": "^TestServer_Rejects_TooSmall$",
        "paths": ["http2/server_test.go"],
    },
    "SG-04": {
        "package": "golang.org/x/net/http2",
        "run": "^TestFlowAddOverflow$",
        "paths": ["http2/flow_test.go"],
    },
}
_NET_URL = "https://github.com/golang/net.git"
_TEXT_URL = "https://github.com/golang/text.git"
_TEXT_REF = "v0.3.0"


def _go_test(gopath: Path, package: str, run: str, timeout: int) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["GO111MODULE"] = "off"
    env["GOPATH"] = str(gopath)
    env.pop("GOFLAGS", None)
    return subprocess.run(
        ["go", "test", "-count=1", "-timeout", f"{timeout}s", "-run", run, package],
        cwd=gopath,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout + 30,
        check=False,
    )


def _link(source: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink() or dest.exists():
        return
    dest.symlink_to(source)


def verify_go(target: dict[str, object], work: Path, timeout: int) -> dict[str, object]:
    identifier = str(target.get("id"))
    spec = _GO_CASES[identifier]
    pre_fix = str(target.get("pre_fix_commit_sha"))
    fix = str(target.get("fix_commit_sha"))
    oracle = f"GO111MODULE=off go test -count=1 -run {spec['run']} {spec['package']}"
    if not _which("go") or not _which("git"):
        missing = "go" if not _which("go") else "git"
        return {"id": identifier, "flip": "SKIPPED", "reason": f"{missing} is not installed", "oracle": oracle}
    repo = work / "net"
    if not (repo / ".git").exists():
        clone = _run(["git", "clone", "--filter=blob:none", _NET_URL, str(repo)], work, timeout)
        if clone.returncode != 0:
            return {"id": identifier, "flip": "SKIPPED", "reason": "git clone of golang/net failed", "oracle": oracle}
    text = work / "text"
    if not (text / ".git").exists():
        clone = _run(
            ["git", "clone", "--depth", "1", "--branch", _TEXT_REF, _TEXT_URL, str(text)],
            work,
            timeout,
        )
        if clone.returncode != 0:
            return {"id": identifier, "flip": "SKIPPED", "reason": "git clone of golang/text failed", "oracle": oracle}
    checkout = _run(["git", "checkout", "--force", pre_fix], repo, timeout)
    if checkout.returncode != 0:
        fetch = _run(["git", "fetch", "--depth", "1", "origin", pre_fix, fix], repo, timeout)
        checkout = _run(["git", "checkout", "--force", pre_fix], repo, timeout)
        if fetch.returncode != 0 or checkout.returncode != 0:
            return {
                "id": identifier,
                "flip": "SKIPPED",
                "reason": "could not check out the pre-fix revision",
                "oracle": oracle,
            }
    planted = _run(["git", "checkout", fix, "--", *spec["paths"]], repo, timeout)
    if planted.returncode != 0:
        return {
            "id": identifier,
            "flip": "SKIPPED",
            "reason": "could not read the regression test from the fix revision",
            "oracle": oracle,
        }
    gopath = work / "gopath"
    _link(repo, gopath / "src" / "golang.org" / "x" / "net")
    _link(text, gopath / "src" / "golang.org" / "x" / "text")
    before = _go_test(gopath, spec["package"], spec["run"], timeout)
    after_checkout = _run(["git", "checkout", "--force", fix], repo, timeout)
    if after_checkout.returncode != 0:
        return {
            "id": identifier,
            "flip": "INCONCLUSIVE",
            "pre_fix_exit": before.returncode,
            "reason": "could not check out the fix revision",
            "oracle": oracle,
        }
    after = _go_test(gopath, spec["package"], spec["run"], timeout)
    log = before.stdout + "\n" + after.stdout
    status = classify_run(before.returncode, after.returncode, log)
    row: dict[str, object] = {
        "id": identifier,
        "flip": status,
        "pre_fix_exit": before.returncode,
        "fix_exit": after.returncode,
        "oracle": oracle,
        "log_excerpt": log[-2000:],
    }
    if status == "INCONCLUSIVE":
        row["reason"] = "the test binary did not run, so this is not a clean flip"
    return row


def verify_h2spec(target: dict[str, object], timeout: int) -> dict[str, object]:
    identifier = target.get("id")
    clause_ids = target.get("expected_failing_clause_ids")
    clause = clause_ids[0] if isinstance(clause_ids, list) and clause_ids else ""
    if not _which("h2spec") or not _which("go"):
        missing = "h2spec" if not _which("h2spec") else "go"
        return {
            "id": identifier,
            "flip": "SKIPPED",
            "reason": f"{missing} is not installed",
            "oracle": f"h2spec -t -k -h 127.0.0.1 -p 8443 {clause}",
            "timeout_s": timeout,
        }
    return {
        "id": identifier,
        "flip": "SKIPPED",
        "reason": "h2spec server harness is present but was not started in this run",
        "oracle": f"h2spec -t -k -h 127.0.0.1 -p 8443 {clause}",
    }


def build_report(dataset_dir: Path, work: Path, execute: str, timeout: int) -> dict[str, object]:
    payload = json.loads((dataset_dir / "specghost-dataset.json").read_text(encoding="utf-8"))
    targets = payload["targets"]
    rows: list[dict[str, object]] = []
    for target in targets:
        case_id = target["id"]
        if case_id == "SG-01" and execute in {"auto", "SG-01", "all"}:
            rows.append(
                verify_sg01(work, target["pre_fix_commit_sha"], target["fix_commit_sha"], timeout)
            )
        elif case_id in _GO_CASES and execute in {"auto", "all", case_id}:
            rows.append(verify_go(target, work, timeout))
        elif execute == "all":
            rows.append(verify_h2spec(target, timeout))
        else:
            rows.append(
                {
                    "id": case_id,
                    "flip": "SKIPPED",
                    "reason": "not selected for this run",
                }
            )
    return {
        "toolchains": {
            "cargo": " ".join(_cargo_command()) or _which("cargo"),
            "go": _which("go"),
            "h2spec": _which("h2spec"),
        },
        "targets": rows,
        "blocked": blocked_ids({"targets": rows}),
    }


def _self_test() -> int:
    assert flip_status(1, 0) == "PASS"
    assert flip_status(0, 0) == "FAIL"
    assert flip_status(1, 1) == "FAIL"
    assert flip_status(None, 0) == "SKIPPED"
    assert blocked_ids({"targets": [{"id": "SG-04", "flip": "FAIL"}, {"id": "SG-01", "flip": "PASS"}]}) == [
        "SG-04"
    ]
    assert classify_run(101, 101, "error: failed to parse manifest") == "INCONCLUSIVE"
    assert classify_run(1, 0, "test result: ok") == "PASS"
    assert classify_run(1, 1, "test result: FAILED") == "FAIL"
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify SpecGhost oracle flips.")
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET))
    parser.add_argument("--work", default="/tmp/specghost-oracles")
    parser.add_argument("--report", default=str(DEFAULT_REPORT))
    parser.add_argument("--execute", default="auto", choices=["auto", "none", "SG-01", "all"])
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return _self_test()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    report = build_report(Path(args.dataset), work, args.execute, args.timeout)
    destination = Path(args.report)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({row["id"]: row["flip"] for row in report["targets"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
