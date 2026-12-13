"""Score SpecGhost answers.

Primary match rule, revision 2
------------------------------
A finding hits a gold defect when it is a strict id match, or when all of
these hold:

1. Section. The finding's `section_id`, normalized, equals the defect's
   `section_id`. Normalization lowercases the text, removes RFC number
   tokens ("RFC 9113", "RFC7541", "rfc-7540"), and keeps the first dotted
   number that remains. "RFC 9113 §6.8" becomes "6.8". "6.8.1" is not "6.8".
2. Code named. The `code_symbol` does not say the code is absent
   (`ABSENT_CODE_PHRASES`).
3. Code location. The lowercased `code_symbol` contains a phrase from the
   case's location set in `CODE_LOCATIONS` and none of the case's excluded
   phrases. The sets come from the gold oracle record (the function the fix
   changed, per the bug class and fix evidence), never from model answers.
4. Defect. Either the location phrase is one of the case's exact locations,
   or the `code_symbol` and quote texts, lowercased with whitespace
   collapsed, contain one phrase from every group in `PRIMARY_PHRASES`.

A strict id match means `section_id` and `code_symbol` are both exact. A
defect with no frozen location set can only be hit by a strict id match.

Recall is one trial per gold defect per run, hit when any finding in that run
hits it. Precision counts unique finding keys (`section_id`, `code_symbol`)
per run, and a key is a true positive when one of its findings hits a gold
defect. The exact McNemar test pairs the two arms per case, run, and defect.
A case's `fair_rag` pin is "caught" when the fair arm hits the defect in at
least `PIN_MAJORITY` of its runs (2 of 3), otherwise "missed".

The exact id rule is still reported as `strict_id_match`. Its gold symbol is
the oracle id, which the prompt never asks for. Every proportion uses a 95%
Wilson score interval. README "Scoring history" records revision 1.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass

from scipy.stats import beta, binomtest

from spec_ghost.rag_baseline import RERANKER_MODEL
from spec_ghost.types import Arm, Case, Defect, Finding, Quote

FULL_MODEL = "subq-savant-latest"

WILSON_Z = 1.959963984540054

PRIMARY_PHRASES: dict[str, tuple[tuple[str, ...], ...]] = {
    "SG-01": (
        ("goaway",),
        ("stream identifier", "stream id", "stream_id", "streamid", "0x0"),
    ),
    "SG-02": (
        ("size update",),
        ("beginning", "first header block"),
    ),
    "SG-03": (
        ("content-length", "content length"),
        ("data frame", "payload", "malformed"),
    ),
    "SG-04": (
        ("negative", "overflow"),
        ("window",),
    ),
}

PIN_MAJORITY = 2


@dataclass(frozen=True)
class CodeLocation:
    exact: tuple[str, ...]
    area: tuple[str, ...]
    excluded: tuple[str, ...]


# From the gold oracle records: bug_class and fix evidence in the dataset.
CODE_LOCATIONS: dict[str, CodeLocation] = {
    # GoAway::load never received the frame head; the frame head reaches it from decode_frame.
    "SG-01": CodeLocation(
        exact=("goaway::load",),
        area=("goaway::load", "go_away.rs", "decode_frame"),
        excluded=("test",),
    ),
    # The HPACK decoder accepted a dynamic table size update anywhere in a header block.
    "SG-02": CodeLocation(
        exact=("parsedynamictablesizeupdate",),
        area=("parsedynamictablesizeupdate", "parseheaderfieldrepr"),
        excluded=("test", "encoder"),
    ),
    # The server reset a body over the declared content-length with STREAM_CLOSED.
    "SG-03": CodeLocation(
        exact=("processdata",),
        area=("processdata", "(*stream).endstream"),
        excluded=("test", "transport", "clientconn"),
    ),
    # flow.add overflowed once the window was negative.
    "SG-04": CodeLocation(
        exact=("flow.add", "flow).add"),
        area=("flow.add", "flow).add"),
        excluded=("test",),
    ),
}

ABSENT_CODE_PHRASES: tuple[str, ...] = (
    "not present",
    "unavailable",
    "none in provided",
    "not provided",
    "no source",
    "n/a",
)

_RFC_TOKEN = re.compile(r"rfc[\s\-_]*\d+")
_DOTTED = re.compile(r"\d+(?:\.\d+)*")


class RunResult:
    def __init__(
        self,
        arm: Arm,
        run_index: int,
        case_id: str,
        findings: tuple[Finding, ...],
    ) -> None:
        self.arm = arm
        self.run_index = run_index
        self.case_id = case_id
        self.findings = findings


def clopper_pearson_95(k: int, n: int) -> tuple[float, float]:
    if n < 1 or k < 0 or k > n:
        raise ValueError("k and n must satisfy 0 <= k <= n and n >= 1")
    alpha = 0.05
    lower = 0.0 if k == 0 else float(beta.ppf(alpha / 2, k, n - k + 1))
    upper = 1.0 if k == n else float(beta.ppf(1 - alpha / 2, k + 1, n - k))
    return lower, upper


def wilson_95(k: int, n: int) -> tuple[float, float]:
    if n < 1 or k < 0 or k > n:
        raise ValueError("k and n must satisfy 0 <= k <= n and n >= 1")
    z = WILSON_Z
    p = k / n
    denominator = 1.0 + z * z / n
    centre = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    lower = 0.0 if k == 0 else max(0.0, centre - half)
    upper = 1.0 if k == n else min(1.0, centre + half)
    return lower, upper


def normalize_section(section_id: str) -> str:
    text = _RFC_TOKEN.sub(" ", section_id.lower())
    match = _DOTTED.search(text)
    return match.group(0) if match else ""


def strict_hit(finding: Finding, defect: Defect) -> bool:
    return finding.key == defect.key


def location_match(code_symbol: str, defect_id: str) -> str:
    """Return "exact", "area", or "" for a code symbol against a case's location set."""
    location = CODE_LOCATIONS.get(defect_id)
    if location is None:
        return ""
    symbol = " ".join(code_symbol.lower().split())
    if any(phrase in symbol for phrase in location.excluded):
        return ""
    if any(phrase in symbol for phrase in location.exact):
        return "exact"
    if any(phrase in symbol for phrase in location.area):
        return "area"
    return ""


def primary_hit(finding: Finding, defect: Defect) -> bool:
    if strict_hit(finding, defect):
        return True
    if normalize_section(finding.section_id) != normalize_section(defect.section_id):
        return False
    symbol = " ".join(finding.code_symbol.lower().split())
    if any(phrase in symbol for phrase in ABSENT_CODE_PHRASES):
        return False
    location = location_match(finding.code_symbol, defect.defect_id)
    if location == "":
        return False
    if location == "exact":
        return True
    groups = PRIMARY_PHRASES.get(defect.defect_id, ())
    text = " ".join(" ".join([finding.code_symbol, *(q.text for q in finding.quotes)]).lower().split())
    return bool(groups) and all(any(phrase in text for phrase in group) for group in groups)


def mcnemar_exact_p(full_only: int, fair_rag_only: int) -> float:
    if full_only < 0 or fair_rag_only < 0:
        raise ValueError("discordant counts must be non-negative")
    discordant = full_only + fair_rag_only
    if discordant == 0:
        return 1.0
    return float(binomtest(full_only, discordant, 0.5, alternative="two-sided").pvalue)


def _proportion(k: int, n: int) -> dict[str, object]:
    if n == 0:
        return {"k": 0, "n": 0, "estimate": None, "ci95": None}
    lower, upper = wilson_95(k, n)
    return {"k": k, "n": n, "estimate": k / n, "ci95": [lower, upper]}


def _corpus(case: Case) -> dict[str, str]:
    documents = {case.spec.source_id: case.spec.text}
    for source in (*case.corpus, *case.code):
        documents[source.source_id] = source.text
    return documents


def _quote_flags(quote: Quote, documents: Mapping[str, str]) -> tuple[bool, bool]:
    if quote.text == "":
        return False, False
    declared = quote.text in documents.get(quote.source_id, "")
    anywhere = any(quote.text in text for text in documents.values())
    return declared, anywhere


def _arm_counts(cases: tuple[Case, ...], runs: tuple[RunResult, ...]) -> dict[str, dict[str, object]]:
    by_case = {case.case_id: case for case in cases}
    recall_hits = 0
    recall_n = 0
    strict_recall_hits = 0
    strict_recall_n = 0
    strict_precision_hits = 0
    strict_precision_n = 0
    precision_hits = 0
    precision_n = 0
    citation_hits = 0
    citation_n = 0
    declared_hits = 0
    any_hits = 0
    null_hits = 0
    quote_n = 0
    seen: set[tuple[str, int]] = set()
    for run in runs:
        slot = (run.case_id, run.run_index)
        if slot in seen:
            raise ValueError("duplicate run for a case")
        seen.add(slot)
        case = by_case.get(run.case_id)
        if case is None:
            raise ValueError("run case_id is not in the dataset")
        gold = {defect.key for defect in case.defects}
        predicted = {finding.key for finding in run.findings}
        strict_recall_n += len(gold)
        strict_recall_hits += len(gold & predicted)
        strict_precision_n += len(predicted)
        strict_precision_hits += len(gold & predicted)
        recall_n += len(case.defects)
        recall_hits += sum(
            1
            for defect in case.defects
            if any(primary_hit(finding, defect) for finding in run.findings)
        )
        precision_n += len(predicted)
        precision_hits += sum(
            1
            for key in predicted
            if any(
                primary_hit(finding, defect)
                for finding in run.findings
                if finding.key == key
                for defect in case.defects
            )
        )
        documents = _corpus(case)
        for finding in run.findings:
            for quote in finding.quotes:
                citation_n += 1
                quote_n += 1
                if (quote.section_id, finding.code_symbol) in gold:
                    citation_hits += 1
                declared, anywhere = _quote_flags(quote, documents)
                if declared:
                    declared_hits += 1
                if anywhere:
                    any_hits += 1
                else:
                    null_hits += 1
    return {
        "recall": _proportion(recall_hits, recall_n),
        "precision": _proportion(precision_hits, precision_n),
        "citation_match": _proportion(citation_hits, citation_n),
        "quote_declared": _proportion(declared_hits, quote_n),
        "quote_any_source": _proportion(any_hits, quote_n),
        "quote_null": _proportion(null_hits, quote_n),
        "strict_id_match": {
            "recall": _proportion(strict_recall_hits, strict_recall_n),
            "precision": _proportion(strict_precision_hits, strict_precision_n),
        },
    }


def _hit(runs: tuple[Finding, ...], defect: Defect, strict: bool) -> bool:
    match = strict_hit if strict else primary_hit
    return any(match(finding, defect) for finding in runs)


def _comparison(
    cases: tuple[Case, ...],
    full_runs: tuple[RunResult, ...],
    rag_runs: tuple[RunResult, ...],
    strict: bool = False,
) -> dict[str, object]:
    full_index = {(run.case_id, run.run_index): run for run in full_runs}
    rag_index = {(run.case_id, run.run_index): run for run in rag_runs}
    full_only = 0
    fair_rag_only = 0
    pairs = 0
    for case in cases:
        indexes = {
            run_index
            for case_id, run_index in full_index
            if case_id == case.case_id and (case_id, run_index) in rag_index
        }
        for run_index in indexes:
            full_findings = full_index[(case.case_id, run_index)].findings
            rag_findings = rag_index[(case.case_id, run_index)].findings
            for defect in case.defects:
                pairs += 1
                full_hit = _hit(full_findings, defect, strict)
                rag_hit = _hit(rag_findings, defect, strict)
                if full_hit and not rag_hit:
                    full_only += 1
                elif rag_hit and not full_hit:
                    fair_rag_only += 1
    return {
        "pairs": pairs,
        "full_only": full_only,
        "fair_rag_only": fair_rag_only,
        "mcnemar_p": mcnemar_exact_p(full_only, fair_rag_only),
    }


def _fair_pin(case: Case, rag_runs: tuple[RunResult, ...]) -> str:
    hits = sum(
        1
        for run in rag_runs
        if run.case_id == case.case_id
        and any(_hit(run.findings, defect, False) for defect in case.defects)
    )
    return "caught" if hits >= PIN_MAJORITY else "missed"


def _commit_shas(case: Case) -> list[str]:
    shas = [
        case.spec.commit_sha,
        *(source.commit_sha for source in case.corpus),
        *(source.commit_sha for source in case.code),
    ]
    if case.snapshot_sha and case.snapshot_sha not in shas:
        shas.append(case.snapshot_sha)
    return shas


def score_summary(
    cases: tuple[Case, ...],
    runs_by_arm: Mapping[Arm, tuple[RunResult, ...]],
) -> dict[str, object]:
    arms = [arm for arm in (Arm.FULL, Arm.FAIR_RAG) if arm in runs_by_arm]
    scores = {arm.value: _arm_counts(cases, runs_by_arm[arm]) for arm in arms}
    run_indexes = [run.run_index for runs in runs_by_arm.values() for run in runs]
    runs_per_arm = (max(run_indexes) + 1) if run_indexes else 0
    comparison = None
    if Arm.FULL in runs_by_arm and Arm.FAIR_RAG in runs_by_arm:
        comparison = _comparison(cases, runs_by_arm[Arm.FULL], runs_by_arm[Arm.FAIR_RAG])
        comparison["strict_id_match"] = _comparison(
            cases, runs_by_arm[Arm.FULL], runs_by_arm[Arm.FAIR_RAG], strict=True
        )
    rag_runs = runs_by_arm.get(Arm.FAIR_RAG)
    rows: list[dict[str, object]] = []
    for case in cases:
        row: dict[str, object] = {
            "case_id": case.case_id,
            "spec_id": case.spec.spec_id,
            "commit_shas": _commit_shas(case),
        }
        if rag_runs:
            row["fair_rag"] = _fair_pin(case, tuple(rag_runs))
        rows.append(row)
    return {
        "schema_version": 1,
        "corpus_status": "ready" if cases else "pending",
        "arms": [arm.value for arm in arms],
        "runs_per_arm": runs_per_arm,
        "models": {"full": FULL_MODEL, "reranker": RERANKER_MODEL},
        "cases": rows,
        "scores": scores,
        "comparison": comparison,
    }
