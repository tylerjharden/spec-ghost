from __future__ import annotations

import json

import pytest

from spec_ghost.packer import pack_case, sha256_text
from spec_ghost.tokens import TOKENIZER_ID, count_tokens
from spec_ghost.types import DatasetError, dataset_from_json

SPEC_TEXT = "2.1. Client timeout\n\nThe client MUST wait 10 seconds.\n"
ERRATA = "ERRATA the timeout is 30 seconds."
FIX_SHA = "f" * 40
SPEC_SHA = "a" * 40
CODE_SHA = "b" * 40


def _dataset(spec_text: str = SPEC_TEXT, code_text: str | None = None, question: str | None = None) -> dict:
    code = "def parse_timeout():\n    return 10\n" if code_text is None else code_text
    return {
        "schema_version": 1,
        "cases": [
            {
                "case_id": "mini-1",
                "question": question or "Which requirement does the code violate?",
                "spec": {
                    "source_id": "rfc:9999",
                    "spec_id": "RFC9999",
                    "commit_sha": SPEC_SHA,
                    "text": spec_text,
                },
                "code": [
                    {
                        "source_id": "code:demo",
                        "spec_id": "",
                        "commit_sha": CODE_SHA,
                        "text": code,
                    }
                ],
                "forbidden": [
                    {"label": "errata", "text": ERRATA},
                    {"label": "fix", "text": "return 30"},
                ],
                "fix_commit_shas": [FIX_SHA],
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


def test_clean_snapshot_passes_and_records_identity():
    case = dataset_from_json(_dataset())[0]
    packed = pack_case(case)

    assert packed.leakage_check == "PASS"
    assert packed.text_hits == ()
    assert packed.commit_hits == ()
    assert packed.tokenizer == TOKENIZER_ID
    assert ERRATA not in packed.prompt
    assert "return 30" not in packed.prompt
    assert FIX_SHA not in packed.prompt

    spec_record, code_record = packed.records
    assert spec_record.spec_id == "RFC9999"
    assert spec_record.commit_sha == SPEC_SHA
    assert spec_record.sha256 == sha256_text(SPEC_TEXT)
    assert spec_record.token_count == count_tokens(SPEC_TEXT)
    assert code_record.commit_sha == CODE_SHA
    assert code_record.sha256 == sha256_text(case.code[0].text)
    assert code_record.token_count == count_tokens(case.code[0].text)
    assert spec_record.sha256 in packed.prompt
    assert spec_record.commit_sha in packed.prompt
    assert f"token_count: {spec_record.token_count}" in packed.prompt
    assert packed.prompt_tokens == count_tokens(packed.prompt)


def test_errata_text_in_the_snapshot_fails():
    dirty = SPEC_TEXT + ERRATA + "\n"
    packed = pack_case(dataset_from_json(_dataset(spec_text=dirty))[0])

    assert packed.leakage_check == "FAIL"
    assert packed.text_hits == (ERRATA,)


def test_fix_commit_used_as_the_snapshot_fails():
    payload = _dataset()
    payload["cases"][0]["code"][0]["commit_sha"] = FIX_SHA
    packed = pack_case(dataset_from_json(payload)[0])

    assert packed.leakage_check == "FAIL"
    assert FIX_SHA in packed.commit_hits


def test_fix_line_in_the_code_snapshot_fails():
    packed = pack_case(dataset_from_json(_dataset(code_text="def parse_timeout():\n    return 30\n"))[0])

    assert packed.leakage_check == "FAIL"
    assert "return 30" in packed.text_hits


def test_question_that_quotes_the_errata_fails():
    packed = pack_case(dataset_from_json(_dataset(question=f"Explain this note: {ERRATA}"))[0])

    assert packed.leakage_check == "FAIL"
    assert packed.text_hits == (ERRATA,)


def test_duplicate_defect_key_is_rejected():
    payload = _dataset()
    payload["cases"][0]["defects"].append(
        {
            "defect_id": "E2",
            "kind": "errata",
            "section_id": "2.1",
            "code_symbol": "parse_timeout",
        }
    )
    with pytest.raises(DatasetError):
        dataset_from_json(payload)


def test_loader_rejects_a_missing_spec_id():
    payload = _dataset()
    payload["cases"][0]["spec"]["spec_id"] = ""
    with pytest.raises(DatasetError):
        dataset_from_json(payload)


def test_round_trip_json_matches_the_object_loader():
    payload = _dataset()
    encoded = json.loads(json.dumps(payload))
    case = dataset_from_json(encoded)[0]
    assert case.case_id == "mini-1"
    assert case.defects[0].kind == "conformance"
    assert case.fix_commit_shas == frozenset({FIX_SHA})
