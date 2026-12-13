from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class Arm(StrEnum):
    FULL = "full"
    FAIR_RAG = "fair_rag"


class DatasetError(ValueError):
    pass


@dataclass(frozen=True)
class SourceDoc:
    source_id: str
    kind: str
    spec_id: str
    commit_sha: str
    text: str


@dataclass(frozen=True)
class ForbiddenSpan:
    label: str
    text: str


@dataclass(frozen=True)
class Defect:
    defect_id: str
    kind: str
    section_id: str
    code_symbol: str

    @property
    def key(self) -> tuple[str, str]:
        return (self.section_id, self.code_symbol)


@dataclass(frozen=True)
class Quote:
    source_id: str
    section_id: str
    text: str


@dataclass(frozen=True)
class Finding:
    section_id: str
    code_symbol: str
    quotes: tuple[Quote, ...]

    @property
    def key(self) -> tuple[str, str]:
        return (self.section_id, self.code_symbol)


@dataclass(frozen=True)
class Case:
    case_id: str
    question: str
    spec: SourceDoc
    code: tuple[SourceDoc, ...]
    forbidden: tuple[ForbiddenSpan, ...]
    fix_commit_shas: frozenset[str]
    defects: tuple[Defect, ...]
    corpus: tuple[SourceDoc, ...] = ()
    snapshot_sha: str = ""


@dataclass(frozen=True)
class SourceRecord:
    source_id: str
    kind: str
    spec_id: str
    commit_sha: str
    sha256: str
    token_count: int


@dataclass(frozen=True)
class PackedContext:
    case_id: str
    leakage_check: str
    text_hits: tuple[str, ...]
    commit_hits: tuple[str, ...]
    prompt: str
    prompt_sha256: str
    prompt_tokens: int
    tokenizer: str
    records: tuple[SourceRecord, ...]


def _require_str(payload: dict[str, Any], field: str, where: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or value == "":
        raise DatasetError(f"{where}.{field} must be a non-empty string")
    return value


def _optional_str(payload: dict[str, Any], field: str) -> str:
    value = payload.get(field, "")
    if not isinstance(value, str):
        raise DatasetError(f"{field} must be a string")
    return value


def _source_from_json(payload: object, kind: str) -> SourceDoc:
    if not isinstance(payload, dict):
        raise DatasetError(f"{kind} source must be an object")
    return SourceDoc(
        source_id=_require_str(payload, "source_id", kind),
        kind=kind,
        spec_id=_optional_str(payload, "spec_id"),
        commit_sha=_require_str(payload, "commit_sha", kind),
        text=_require_str(payload, "text", kind),
    )


def case_from_json(payload: object) -> Case:
    if not isinstance(payload, dict):
        raise DatasetError("case must be an object")
    case_id = _require_str(payload, "case_id", "case")
    spec = _source_from_json(payload.get("spec"), "spec")
    if spec.spec_id == "":
        raise DatasetError("spec.spec_id must be a non-empty string")
    code_payload = payload.get("code", [])
    if not isinstance(code_payload, list):
        raise DatasetError("code must be a list")
    code = tuple(_source_from_json(item, "code") for item in code_payload)
    source_ids = [spec.source_id, *(item.source_id for item in code)]
    if len(source_ids) != len(set(source_ids)):
        raise DatasetError("source_id values must be unique")
    forbidden_payload = payload.get("forbidden", [])
    if not isinstance(forbidden_payload, list):
        raise DatasetError("forbidden must be a list")
    forbidden: list[ForbiddenSpan] = []
    for item in forbidden_payload:
        if not isinstance(item, dict):
            raise DatasetError("forbidden span must be an object")
        label = _require_str(item, "label", "forbidden")
        if label not in {"errata", "fix"}:
            raise DatasetError("forbidden.label must be errata or fix")
        text = _require_str(item, "text", "forbidden")
        forbidden.append(ForbiddenSpan(label=label, text=text))
    fix_payload = payload.get("fix_commit_shas", [])
    if not isinstance(fix_payload, list) or not all(isinstance(item, str) and item for item in fix_payload):
        raise DatasetError("fix_commit_shas must be a list of non-empty strings")
    defect_payload = payload.get("defects", [])
    if not isinstance(defect_payload, list):
        raise DatasetError("defects must be a list")
    defects: list[Defect] = []
    seen: set[tuple[str, str]] = set()
    seen_ids: set[str] = set()
    for item in defect_payload:
        if not isinstance(item, dict):
            raise DatasetError("defect must be an object")
        kind = _require_str(item, "kind", "defect")
        if kind not in {"errata", "conformance"}:
            raise DatasetError("defect.kind must be errata or conformance")
        defect = Defect(
            defect_id=_require_str(item, "defect_id", "defect"),
            kind=kind,
            section_id=_optional_str(item, "section_id"),
            code_symbol=_optional_str(item, "code_symbol"),
        )
        if defect.section_id == "" and defect.code_symbol == "":
            raise DatasetError("defect needs a section_id or a code_symbol")
        if defect.defect_id in seen_ids or defect.key in seen:
            raise DatasetError("defect identifiers must be unique")
        seen_ids.add(defect.defect_id)
        seen.add(defect.key)
        defects.append(defect)
    return Case(
        case_id=case_id,
        question=_require_str(payload, "question", "case"),
        spec=spec,
        code=code,
        forbidden=tuple(forbidden),
        fix_commit_shas=frozenset(fix_payload),
        defects=tuple(defects),
    )


def dataset_from_json(payload: object) -> tuple[Case, ...]:
    if not isinstance(payload, dict):
        raise DatasetError("dataset must be an object")
    if payload.get("schema_version") != 1:
        raise DatasetError("dataset schema_version must be 1")
    cases_payload = payload.get("cases")
    if not isinstance(cases_payload, list):
        raise DatasetError("cases must be a list")
    cases = tuple(case_from_json(item) for item in cases_payload)
    ids = [case.case_id for case in cases]
    if len(ids) != len(set(ids)):
        raise DatasetError("case_id values must be unique")
    return cases


def findings_from_json(payload: object) -> tuple[Finding, ...]:
    if not isinstance(payload, dict):
        raise DatasetError("findings document must be an object")
    if set(payload) != {"findings"}:
        raise DatasetError("findings document must contain only findings")
    rows = payload.get("findings")
    if not isinstance(rows, list):
        raise DatasetError("findings must be a list")
    findings: list[Finding] = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"section_id", "code_symbol", "quotes"}:
            raise DatasetError("finding fields must be section_id, code_symbol, and quotes")
        section_id = row.get("section_id")
        code_symbol = row.get("code_symbol")
        quotes_payload = row.get("quotes")
        if not isinstance(section_id, str) or not isinstance(code_symbol, str):
            raise DatasetError("section_id and code_symbol must be strings")
        if section_id == "" and code_symbol == "":
            raise DatasetError("finding needs a section_id or a code_symbol")
        if not isinstance(quotes_payload, list):
            raise DatasetError("quotes must be a list")
        quotes: list[Quote] = []
        for quote in quotes_payload:
            if not isinstance(quote, dict) or set(quote) != {"source_id", "section_id", "quote"}:
                raise DatasetError("quote fields must be source_id, section_id, and quote")
            source_id = quote.get("source_id")
            quote_section = quote.get("section_id")
            text = quote.get("quote")
            if not isinstance(source_id, str) or source_id == "":
                raise DatasetError("quote.source_id must be a non-empty string")
            if not isinstance(quote_section, str) or not isinstance(text, str):
                raise DatasetError("quote.section_id and quote.quote must be strings")
            quotes.append(Quote(source_id=source_id, section_id=quote_section, text=text))
        findings.append(
            Finding(section_id=section_id, code_symbol=code_symbol, quotes=tuple(quotes))
        )
    return tuple(findings)
