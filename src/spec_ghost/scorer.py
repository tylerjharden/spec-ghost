from __future__ import annotations

from collections.abc import Mapping

from scipy.stats import beta, binomtest

from spec_ghost.rag_baseline import RERANKER_MODEL
from spec_ghost.types import Arm, Case, Finding, Quote

FULL_MODEL = "subq-savant-1.4"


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
    lower, upper = clopper_pearson_95(k, n)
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
        recall_n += len(gold)
        recall_hits += len(gold & predicted)
        precision_n += len(predicted)
        precision_hits += len(gold & predicted)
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
    }


def _comparison(
    cases: tuple[Case, ...],
    full_runs: tuple[RunResult, ...],
    rag_runs: tuple[RunResult, ...],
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
            full_keys = {finding.key for finding in full_index[(case.case_id, run_index)].findings}
            rag_keys = {finding.key for finding in rag_index[(case.case_id, run_index)].findings}
            for defect in case.defects:
                pairs += 1
                full_hit = defect.key in full_keys
                rag_hit = defect.key in rag_keys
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
    return {
        "schema_version": 1,
        "corpus_status": "ready" if cases else "pending",
        "arms": [arm.value for arm in arms],
        "runs_per_arm": runs_per_arm,
        "models": {"full": FULL_MODEL, "reranker": RERANKER_MODEL},
        "cases": [
            {
                "case_id": case.case_id,
                "spec_id": case.spec.spec_id,
                "commit_shas": _commit_shas(case),
            }
            for case in cases
        ],
        "scores": scores,
        "comparison": comparison,
    }
