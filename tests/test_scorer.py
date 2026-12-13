from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from spec_ghost.scorer import (
    RunResult,
    CODE_LOCATIONS,
    PIN_MAJORITY,
    clopper_pearson_95,
    location_match,
    mcnemar_exact_p,
    normalize_section,
    primary_hit,
    score_summary,
    strict_hit,
    wilson_95,
)
from spec_ghost.types import Arm, Case, DatasetError, Defect, Finding, Quote, dataset_from_json

SCHEMA = json.loads(Path("schema/benchmark-v1.json").read_text(encoding="utf-8"))
SPEC = "2.1. Client timeout\n\nThe client MUST wait 10 seconds.\n"
CODE = "def parse_timeout():\n    return 10\n"


def _case() -> Case:
    payload = {
        "schema_version": 1,
        "cases": [
            {
                "case_id": "mini-1",
                "question": "Which requirement does the code violate?",
                "spec": {
                    "source_id": "rfc:9999",
                    "spec_id": "RFC9999",
                    "commit_sha": "a" * 40,
                    "text": SPEC,
                },
                "code": [
                    {
                        "source_id": "code:demo",
                        "spec_id": "",
                        "commit_sha": "b" * 40,
                        "text": CODE,
                    }
                ],
                "forbidden": [{"label": "errata", "text": "ERRATA the timeout is 30 seconds."}],
                "fix_commit_shas": ["f" * 40],
                "defects": [
                    {
                        "defect_id": "E1",
                        "kind": "conformance",
                        "section_id": "2.1",
                        "code_symbol": "parse_timeout",
                    }
                ],
            }
        ],
    }
    return dataset_from_json(payload)[0]


def _finding(
    section_id: str = "2.1",
    code_symbol: str = "parse_timeout",
    quote: str = "The client MUST wait 10 seconds.",
    source_id: str = "rfc:9999",
    quote_section: str = "2.1",
) -> Finding:
    return Finding(
        section_id=section_id,
        code_symbol=code_symbol,
        quotes=(Quote(source_id=source_id, section_id=quote_section, text=quote),),
    )


def _summary(findings: tuple[Finding, ...], runs: int = 1) -> dict:
    case = _case()
    arm_runs = tuple(
        RunResult(Arm.FULL, index, case.case_id, findings) for index in range(runs)
    )
    return score_summary((case,), {Arm.FULL: arm_runs})


def test_quote_court_separates_declared_any_source_and_null():
    case = _case()
    findings = (
        Finding(
            section_id="2.1",
            code_symbol="parse_timeout",
            quotes=(
                Quote("rfc:9999", "2.1", "The client MUST wait 10 seconds."),
                Quote("rfc:9999", "2.1", "return 10"),
                Quote("code:demo", "2.1", "return 10"),
                Quote("code:demo", "2.1", "not in either document"),
                Quote("rfc:9999", "2.1", ""),
            ),
        ),
    )
    summary = score_summary(
        (case,),
        {Arm.FULL: (RunResult(Arm.FULL, 0, case.case_id, findings),)},
    )
    court = summary["scores"]["full"]
    assert court["quote_declared"]["k"] == 2
    assert court["quote_any_source"]["k"] == 3
    assert court["quote_null"]["k"] == 2
    assert court["quote_declared"]["n"] == 5
    declared = court["quote_declared"]["k"]
    any_source = court["quote_any_source"]["k"]
    nulls = court["quote_null"]["k"]
    assert declared + (any_source - declared) + nulls == 5


def test_one_character_change_is_a_null_quote():
    summary = _summary((_finding(quote="The client MUST wait 10 second."),))
    court = summary["scores"]["full"]
    assert court["quote_null"]["k"] == 1
    assert court["quote_declared"]["k"] == 0
    assert court["quote_any_source"]["k"] == 0


def test_defect_recall_and_precision_are_exact_key_matches():
    hit = _summary((_finding(), _finding(section_id="9.9", code_symbol="other")))
    assert hit["scores"]["full"]["recall"] == {
        "k": 1,
        "n": 1,
        "estimate": 1.0,
        "ci95": list(wilson_95(1, 1)),
    }
    assert hit["scores"]["full"]["precision"]["k"] == 1
    assert hit["scores"]["full"]["precision"]["n"] == 2

    miss = _summary((_finding(section_id="9.9", code_symbol="other"),))
    assert miss["scores"]["full"]["recall"]["k"] == 0
    assert miss["scores"]["full"]["precision"]["k"] == 0
    assert miss["scores"]["full"]["precision"]["n"] == 1


def test_citation_match_uses_the_quote_section_not_the_finding_section():
    finding = _finding(section_id="2.1", quote_section="9.9")
    summary = _summary((finding,))
    assert summary["scores"]["full"]["recall"]["k"] == 1
    assert summary["scores"]["full"]["citation_match"]["k"] == 0
    assert summary["scores"]["full"]["citation_match"]["n"] == 1


def test_duplicate_finding_key_counts_once_toward_precision():
    summary = _summary((_finding(), _finding()))
    assert summary["scores"]["full"]["precision"]["k"] == 1
    assert summary["scores"]["full"]["precision"]["n"] == 1
    assert summary["scores"]["full"]["citation_match"]["n"] == 2


def test_clopper_pearson_matches_published_beta_quantiles():
    assert clopper_pearson_95(0, 10) == (0.0, pytest.approx(0.3084971078187607))
    assert clopper_pearson_95(10, 10)[0] == pytest.approx(0.6915028921812392)
    assert clopper_pearson_95(10, 10)[1] == 1.0
    lower, upper = clopper_pearson_95(1, 10)
    assert lower == pytest.approx(0.0025285785444617848)
    assert upper == pytest.approx(0.4450161170281954)
    lower, upper = clopper_pearson_95(5, 10)
    assert lower == pytest.approx(0.18708602844739855)
    assert upper == pytest.approx(0.8129139715526015)
    lower, upper = clopper_pearson_95(3, 3)
    assert lower == pytest.approx(0.2924017738212866)
    assert upper == 1.0
    assert clopper_pearson_95(1, 1) == (pytest.approx(0.025), 1.0)


def test_interval_contains_the_estimate_and_the_endpoints_are_closed():
    for k, n in ((0, 3), (1, 3), (2, 3), (3, 3), (2, 5)):
        lower, upper = clopper_pearson_95(k, n)
        assert 0.0 <= lower <= k / n <= upper <= 1.0
    with pytest.raises(ValueError):
        clopper_pearson_95(4, 3)


def test_three_paired_runs_report_an_exact_mcnemar_p_value():
    case = _case()
    full = tuple(RunResult(Arm.FULL, index, case.case_id, (_finding(),)) for index in range(3))
    rag = tuple(
        RunResult(Arm.FAIR_RAG, index, case.case_id, (_finding(section_id="9.9", code_symbol="other"),))
        for index in range(3)
    )
    summary = score_summary((case,), {Arm.FULL: full, Arm.FAIR_RAG: rag})
    assert summary["runs_per_arm"] == 3
    strict = summary["comparison"].pop("strict_id_match")
    assert summary["comparison"] == {
        "pairs": 3,
        "full_only": 3,
        "fair_rag_only": 0,
        "mcnemar_p": 0.25,
    }
    assert strict == summary["comparison"]
    assert [row["fair_rag"] for row in summary["cases"]] == ["missed"]
    assert mcnemar_exact_p(1, 1) == 1.0
    assert mcnemar_exact_p(0, 0) == 1.0
    assert mcnemar_exact_p(2, 0) == 0.5
    jsonschema.validate(summary, SCHEMA)


def test_agreement_across_arms_has_p_value_one():
    case = _case()
    findings = (_finding(),)
    full = tuple(RunResult(Arm.FULL, index, case.case_id, findings) for index in range(3))
    rag = tuple(RunResult(Arm.FAIR_RAG, index, case.case_id, findings) for index in range(3))
    summary = score_summary((case,), {Arm.FULL: full, Arm.FAIR_RAG: rag})
    assert summary["comparison"]["full_only"] == 0
    assert summary["comparison"]["fair_rag_only"] == 0
    assert summary["comparison"]["pairs"] == 3
    assert summary["comparison"]["mcnemar_p"] == 1.0


def test_recall_over_three_runs_uses_one_trial_per_run():
    case = _case()
    runs = (
        RunResult(Arm.FULL, 0, case.case_id, (_finding(),)),
        RunResult(Arm.FULL, 1, case.case_id, (_finding(),)),
        RunResult(Arm.FULL, 2, case.case_id, ()),
    )
    summary = score_summary((case,), {Arm.FULL: runs})
    recall = summary["scores"]["full"]["recall"]
    assert recall["k"] == 2
    assert recall["n"] == 3
    assert recall["ci95"][0] == pytest.approx(0.2076596008020477)
    assert recall["ci95"][1] == pytest.approx(0.9385080552796037)
    assert summary["comparison"] is None


def test_duplicate_source_id_is_rejected():
    payload = {
        "schema_version": 1,
        "cases": [
            {
                "case_id": "mini-1",
                "question": "Which requirement does the code violate?",
                "spec": {
                    "source_id": "same",
                    "spec_id": "RFC9999",
                    "commit_sha": "a" * 40,
                    "text": SPEC,
                },
                "code": [
                    {
                        "source_id": "same",
                        "commit_sha": "b" * 40,
                        "text": CODE,
                    }
                ],
                "forbidden": [],
                "fix_commit_shas": [],
                "defects": [],
            }
        ],
    }
    with pytest.raises(DatasetError):
        dataset_from_json(payload)



RULE_CASES = json.loads(
    Path("tests/fixtures/primary-rule-cases.json").read_text(encoding="utf-8")
)


def _defect(case_id: str) -> Defect:
    gold = RULE_CASES["gold"][case_id]
    return Defect(
        defect_id=case_id,
        kind="conformance",
        section_id=gold["section_id"],
        code_symbol=gold["code_symbol"],
    )


def _from_fixture(row: dict) -> Finding:
    return Finding(
        section_id=row["section_id"],
        code_symbol=row["code_symbol"],
        quotes=tuple(
            Quote(source_id=q["source_id"], section_id=q["section_id"], text=q["quote"])
            for q in row["quotes"]
        ),
    )


def test_section_ids_normalize_to_the_dotted_number():
    assert normalize_section("RFC 9113 §6.8") == "6.8"
    assert normalize_section("RFC7541-4.2") == "4.2"
    assert normalize_section("rfc-7540 8.1.2.6 (malformed)") == "8.1.2.6"
    assert normalize_section("6.8.1") == "6.8.1"
    assert normalize_section("RFC 9113") == ""


@pytest.mark.parametrize(
    "case_id,label",
    [(row["case_id"], row["label"]) for row in RULE_CASES["ideal"]],
)
def test_ideal_answers_hit(case_id: str, label: str):
    row = next(r for r in RULE_CASES["ideal"] if r["case_id"] == case_id and r["label"] == label)
    assert primary_hit(_from_fixture(row["finding"]), _defect(case_id)), label


@pytest.mark.parametrize(
    "case_id,label",
    [(row["case_id"], row["label"]) for row in RULE_CASES["decoy"]],
)
def test_decoy_answers_miss(case_id: str, label: str):
    row = next(r for r in RULE_CASES["decoy"] if r["case_id"] == case_id and r["label"] == label)
    assert not primary_hit(_from_fixture(row["finding"]), _defect(case_id)), label


def test_location_sets_match_the_frozen_fixture():
    for case_id, location in CODE_LOCATIONS.items():
        frozen = RULE_CASES["locations"][case_id]
        assert list(location.exact) == frozen["exact"]
        assert list(location.area) == frozen["area"]
        assert list(location.excluded) == frozen["excluded"]


def test_location_match_reports_exact_area_and_excluded():
    assert location_match("(*serverConn).processData", "SG-03") == "exact"
    assert location_match("(*stream).endStream", "SG-03") == "area"
    assert location_match("TestTransportReadHeadResponseWithBody", "SG-03") == ""
    assert location_match("(*clientConnReadLoop).endStream", "SG-03") == ""
    assert location_match("anything", "E1") == ""


def test_strict_id_match_is_a_hit_and_unlisted_defects_are_strict_only():
    goaway = _defect("SG-01")
    strict = Finding(section_id="6.8", code_symbol=goaway.code_symbol, quotes=())
    assert strict_hit(strict, goaway)
    assert primary_hit(strict, goaway)
    other = Defect(defect_id="E9", kind="conformance", section_id="6.8", code_symbol="x")
    loose = Finding(section_id="RFC 9113 §6.8", code_symbol="GoAway::load", quotes=())
    assert not primary_hit(loose, other)


def test_fair_rag_pin_needs_a_majority_of_runs():
    case = _case()
    hit = (_finding(),)
    miss = (_finding(section_id="9.9", code_symbol="other"),)
    full = tuple(RunResult(Arm.FULL, index, case.case_id, hit) for index in range(3))
    one = (
        RunResult(Arm.FAIR_RAG, 0, case.case_id, hit),
        RunResult(Arm.FAIR_RAG, 1, case.case_id, miss),
        RunResult(Arm.FAIR_RAG, 2, case.case_id, miss),
    )
    two = (
        RunResult(Arm.FAIR_RAG, 0, case.case_id, hit),
        RunResult(Arm.FAIR_RAG, 1, case.case_id, hit),
        RunResult(Arm.FAIR_RAG, 2, case.case_id, miss),
    )
    assert score_summary((case,), {Arm.FULL: full, Arm.FAIR_RAG: one})["cases"][0]["fair_rag"] == "missed"
    assert score_summary((case,), {Arm.FULL: full, Arm.FAIR_RAG: two})["cases"][0]["fair_rag"] == "caught"
    assert PIN_MAJORITY == 2


def test_wilson_interval_closes_at_the_endpoints():
    assert wilson_95(0, 12) == (0.0, pytest.approx(0.24249400665524085))
    assert wilson_95(12, 12)[1] == 1.0
    lower, upper = wilson_95(2, 3)
    assert lower < 2 / 3 < upper
