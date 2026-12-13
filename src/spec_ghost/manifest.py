from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from spec_ghost.types import Case, DatasetError, Defect, ForbiddenSpan, SourceDoc

QUESTION = (
    "List every normative requirement this implementation fails to enforce. "
    "Cite the section identifier, the code symbol, and a verbatim quote from the provided sources."
)


def case_question(
    case_id: str,
    repo: str,
    revision: str,
    rfc: int,
    section: str,
    clause: str,
) -> str:
    focus = " ".join(clause.split())
    return (
        f"Case {case_id}. Repository {repo}, revision {revision}. "
        f"Clause under test: RFC {rfc} section {section}. "
        f"{focus} "
        f"{QUESTION}"
    )


SPEC_COMMIT = "rfc-editor"
_CODE_SUFFIXES = {".go", ".rs", ".toml"}
_EXCLUDED_KEYS = {
    "bug_class",
    "build_run_notes",
    "expected_failing_clause_ids",
    "expected_failing_tests",
    "fix_commit_sha",
    "fix_merged",
    "fix_ref",
    "h2spec_negative_control",
    "mapping_confidence",
    "oracle_command",
    "possibly_also_failing",
    "reason",
    "candidate",
    "upstream_evidence",
    "wire_probe_expected",
}
_SHA = re.compile(r"^[0-9a-f]{40}$")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class LoadedDataset:
    cases: tuple[Case, ...]
    code_attached: dict[str, bool]


def load_manifest(dataset_dir: str | Path) -> LoadedDataset:
    root = Path(dataset_dir)
    payload = json.loads((root / "specghost-dataset.json").read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise DatasetError("manifest must be an object")
    targets = payload.get("targets")
    if not isinstance(targets, list) or not targets:
        raise DatasetError("manifest targets must be a non-empty list")
    rfcs = _load_rfcs(root, payload.get("rfc_corpus"))
    errata = json.loads((root / "rfc" / "errata-verified.json").read_text(encoding="utf-8"))
    if not isinstance(errata, list):
        raise DatasetError("errata file must be a list")
    fix_shas = frozenset(
        _require_sha(target.get("fix_commit_sha"), "fix_commit_sha") for target in targets
    )
    allowed = "\n".join(rfcs.values())
    forbidden = _forbidden(payload, errata, allowed)
    cases: list[Case] = []
    attached: dict[str, bool] = {}
    for target in targets:
        if not isinstance(target, dict):
            raise DatasetError("target must be an object")
        case, has_code = _case(root, target, rfcs, forbidden, fix_shas)
        cases.append(case)
        attached[case.case_id] = has_code
    return LoadedDataset(cases=tuple(cases), code_attached=attached)


def _load_rfcs(root: Path, corpus: object) -> dict[int, str]:
    if not isinstance(corpus, list):
        raise DatasetError("rfc_corpus must be a list")
    texts: dict[int, str] = {}
    for item in corpus:
        if not isinstance(item, dict) or not isinstance(item.get("rfc"), int):
            raise DatasetError("rfc_corpus entries need an rfc number")
        if item.get("in_core_corpus") is not True:
            continue
        number = item["rfc"]
        path = root / "rfc" / f"rfc{number}.txt"
        texts[number] = path.read_text(encoding="utf-8")
    if not texts:
        raise DatasetError("core RFC corpus is empty")
    return texts


def _case(
    root: Path,
    target: dict[str, object],
    rfcs: dict[int, str],
    forbidden: tuple[ForbiddenSpan, ...],
    fix_shas: frozenset[str],
) -> tuple[Case, bool]:
    case_id = _require_text(target.get("id"), "id")
    clauses = target.get("rfc_clauses")
    if not isinstance(clauses, list) or not clauses or not isinstance(clauses[0], dict):
        raise DatasetError(f"{case_id} needs rfc_clauses")
    primary = clauses[0]
    primary_rfc = primary.get("rfc")
    if not isinstance(primary_rfc, int) or primary_rfc not in rfcs:
        raise DatasetError(f"{case_id} primary RFC is not in the core corpus")
    section = _require_text(primary.get("section"), "section")
    for clause in clauses:
        if not isinstance(clause, dict):
            raise DatasetError(f"{case_id} clause must be an object")
        number = clause.get("rfc")
        text = clause.get("text")
        if not isinstance(number, int) or not isinstance(text, str) or number not in rfcs:
            raise DatasetError(f"{case_id} clause is missing its RFC text")
        if normalize_ws(text) not in normalize_ws(rfcs[number]):
            raise DatasetError(f"{case_id} clause text is not in the RFC snapshot")
    spec = _spec_doc(primary_rfc, rfcs[primary_rfc])
    corpus = tuple(
        _spec_doc(number, text) for number, text in rfcs.items() if number != primary_rfc
    )
    pre_fix = _require_sha(target.get("pre_fix_commit_sha"), "pre_fix_commit_sha")
    code = _code_docs(root, case_id, pre_fix)
    symbol = _symbol(target)
    repo = _require_text(target.get("repo"), "repo")
    clause_text = _require_text(primary.get("text"), "text")
    question = case_question(case_id, repo, pre_fix, primary_rfc, section, clause_text)
    defect = Defect(
        defect_id=case_id,
        kind="conformance",
        section_id=section,
        code_symbol=symbol,
    )
    case = Case(
        case_id=case_id,
        question=question,
        spec=spec,
        code=code,
        forbidden=forbidden,
        fix_commit_shas=fix_shas,
        defects=(defect,),
        corpus=corpus,
        snapshot_sha=pre_fix,
    )
    for span in forbidden:
        if span.text and span.text in question:
            raise DatasetError("question contains excluded text")
    return case, bool(code)


def _spec_doc(number: int, text: str) -> SourceDoc:
    return SourceDoc(
        source_id=f"rfc:{number}",
        kind="spec",
        spec_id=f"RFC{number}",
        commit_sha=SPEC_COMMIT,
        text=text,
    )


def _code_docs(root: Path, case_id: str, pre_fix: str) -> tuple[SourceDoc, ...]:
    directory = root / "snapshots" / case_id
    if not directory.is_dir():
        return ()
    docs: list[SourceDoc] = []
    for path in sorted(directory.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in _CODE_SUFFIXES:
            continue
        if "changelog" in path.name.lower():
            continue
        relative = path.relative_to(directory).as_posix()
        docs.append(
            SourceDoc(
                source_id=f"code:{case_id}:{relative}",
                kind="code",
                spec_id="",
                commit_sha=pre_fix,
                text=path.read_text(encoding="utf-8"),
            )
        )
    return tuple(docs)


def _symbol(target: dict[str, object]) -> str:
    tests = target.get("expected_failing_tests")
    if isinstance(tests, list) and tests and isinstance(tests[0], str):
        return tests[0].rsplit("::", 1)[-1]
    identifiers = target.get("expected_failing_clause_ids")
    if isinstance(identifiers, list) and identifiers and isinstance(identifiers[0], str):
        return identifiers[0]
    raise DatasetError("target has no oracle symbol")


def _forbidden(
    payload: dict[str, object],
    errata: list[object],
    allowed: str,
) -> tuple[ForbiddenSpan, ...]:
    spans: list[ForbiddenSpan] = []
    targets = payload.get("targets")
    if isinstance(targets, list):
        for target in targets:
            if isinstance(target, dict):
                _collect(target, spans)
    dropped = payload.get("dropped")
    if isinstance(dropped, list):
        for item in dropped:
            _collect(item, spans)
    caveats = payload.get("caveats")
    if isinstance(caveats, list):
        for item in caveats:
            if isinstance(item, str):
                _add_pieces("fix", item, spans)
    for item in errata:
        if not isinstance(item, dict):
            continue
        identifier = str(item.get("errata_id", ""))
        for field in ("correct_text", "notes"):
            text = item.get(field)
            if isinstance(text, str):
                _add_pieces(f"errata:{identifier}:{field}", text, spans)
    kept: list[ForbiddenSpan] = []
    seen: set[str] = set()
    for span in spans:
        text = span.text.strip()
        if text in seen or text in allowed:
            continue
        if not _SHA.fullmatch(text) and len(text) < 12:
            continue
        seen.add(text)
        kept.append(ForbiddenSpan(label=span.label, text=text))
    return tuple(kept)


def _collect(value: object, spans: list[ForbiddenSpan]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key in _EXCLUDED_KEYS:
                _add_value("fix", item, spans)
            else:
                _collect(item, spans)
    elif isinstance(value, list):
        for item in value:
            _collect(item, spans)


def _add_value(label: str, value: object, spans: list[ForbiddenSpan]) -> None:
    if isinstance(value, str):
        _add_pieces(label, value, spans)
    elif isinstance(value, dict):
        for item in value.values():
            _add_value(label, item, spans)
    elif isinstance(value, list):
        for item in value:
            _add_value(label, item, spans)


def _add_pieces(label: str, text: str, spans: list[ForbiddenSpan]) -> None:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return
    pieces = [normalized]
    for paragraph in normalized.split("\n\n"):
        paragraph = paragraph.strip()
        if paragraph and paragraph not in pieces:
            pieces.append(paragraph)
        for sentence in _SENTENCE.split(paragraph):
            sentence = sentence.strip()
            if sentence and sentence not in pieces:
                pieces.append(sentence)
    for piece in pieces:
        spans.append(ForbiddenSpan(label=label, text=piece))


def normalize_ws(text: str) -> str:
    joined = re.sub(r"-\n\s*", "-", text)
    return " ".join(joined.split())


def _require_text(value: object, name: str) -> str:
    if not isinstance(value, str) or value.strip() == "":
        raise DatasetError(f"{name} must be a non-empty string")
    return value


def _require_sha(value: object, name: str) -> str:
    if not isinstance(value, str) or _SHA.fullmatch(value) is None:
        raise DatasetError(f"{name} must be a 40 character sha")
    return value
