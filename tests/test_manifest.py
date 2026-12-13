from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from spec_ghost.manifest import QUESTION, load_manifest, normalize_ws
from spec_ghost.packer import pack_case, pack_passages
from spec_ghost.rag_baseline import LexicalReranker, retrieve
from spec_ghost.types import SourceDoc

PROMPT_TOKEN_CAP = 1_000_000
DATASET = Path("benchmark/datasets")
ERRATA_NOTE = "Since STREAM frame is not defined in HTTP/2"
FIX_NEEDLE = "pull/951"


def test_manifest_packs_without_fix_or_errata_text():
    loaded = load_manifest(DATASET)
    by_id = {case.case_id: case for case in loaded.cases}

    assert list(by_id) == ["SG-01", "SG-02", "SG-03", "SG-04"]
    assert by_id["SG-01"].defects[0].section_id == "6.8"
    assert by_id["SG-01"].defects[0].code_symbol == "read_goaway_stream_id_not_zero"
    assert by_id["SG-02"].defects[0].key == ("4.2", "hpack/4.2/1")
    assert by_id["SG-03"].defects[0].key == ("8.1.2.6", "http2/8.1.2.6/2")
    assert by_id["SG-04"].defects[0].key == ("6.9.2", "http2/6.9.2/2")
    assert loaded.code_attached == {case_id: True for case_id in by_id}
    assert len({case.question for case in loaded.cases}) == len(loaded.cases)

    manifest = json.loads((DATASET / "specghost-dataset.json").read_text(encoding="utf-8"))
    for target in manifest["targets"]:
        case = by_id[target["id"]]
        packed = pack_case(case)
        assert packed.leakage_check == "PASS", packed.text_hits[:3]
        assert target["fix_commit_sha"] not in packed.prompt
        assert target["bug_class"] not in packed.prompt
        assert target["fix_ref"] not in packed.prompt
        assert ERRATA_NOTE not in packed.prompt
        assert FIX_NEEDLE not in packed.prompt
        clause = normalize_ws(target["rfc_clauses"][0]["text"])
        assert clause in normalize_ws(packed.prompt)
        assert case.snapshot_sha == target["pre_fix_commit_sha"]
        assert packed.prompt_tokens <= PROMPT_TOKEN_CAP
        assert QUESTION in case.question
        assert case.case_id in case.question
        assert case.snapshot_sha in case.question
        assert any(record.kind == "code" for record in packed.records)
        assert all(record.token_count >= 0 and record.sha256 for record in packed.records)
        assert packed.prompt_tokens > 0
        assert {record.spec_id for record in packed.records} >= {
            "RFC9113",
            "RFC7540",
            "RFC7541",
            "RFC9110",
        }


def test_rendered_prompts_differ_within_each_arm():
    loaded = load_manifest(DATASET)
    full = []
    fair = []
    reranker = LexicalReranker()
    for case in loaded.cases:
        packed = pack_case(case)
        assert packed.leakage_check == "PASS", packed.text_hits[:3]
        assert packed.prompt_tokens <= PROMPT_TOKEN_CAP
        full.append(packed.prompt)
        sources = (case.spec, *case.corpus, *case.code)
        documents = [(source.source_id, source.text) for source in sources if source.text]
        provenance = retrieve(documents, case.question, reranker)
        passages = []
        chunks = provenance["chunks"]
        assert isinstance(chunks, list)
        for row in chunks:
            assert isinstance(row, dict)
            source = next(source for source in sources if source.source_id == row["source_id"])
            text = row["text"]
            assert isinstance(text, str)
            passages.append((source, text))
        fair_pack = pack_passages(case, tuple(passages))
        assert fair_pack.leakage_check == "PASS", fair_pack.text_hits[:3]
        fair.append(fair_pack.prompt)
    assert len(full) == len(set(full))
    assert len(fair) == len(set(fair))
    assert len({case.question for case in loaded.cases}) == len(loaded.cases)


def test_fix_sha_inside_code_fails_the_leakage_check():
    case = load_manifest(DATASET).cases[0]
    fix_sha = next(iter(case.fix_commit_shas))
    poisoned = replace(
        case,
        code=(
            SourceDoc(
                source_id="code:SG-01:src/lib.rs",
                kind="code",
                spec_id="",
                commit_sha=case.snapshot_sha,
                text=f"// regression {fix_sha}\n",
            ),
        ),
    )
    packed = pack_case(poisoned)
    assert packed.leakage_check == "FAIL"
    assert fix_sha in packed.commit_hits or any(fix_sha in hit for hit in packed.text_hits)


def test_rfc9113_goaway_section_is_retrievable():
    case = load_manifest(DATASET).cases[0]
    provenance = retrieve(
        [(case.spec.source_id, case.spec.text)],
        "GOAWAY frame stream identifier other than 0x00 PROTOCOL_ERROR",
        LexicalReranker(),
        bm25_k=15,
        final_k=5,
    )
    chunks = provenance["chunks"]
    assert isinstance(chunks, list)
    assert any(row["section_id"] == "6.8" for row in chunks)
    packed = pack_passages(case, ((case.spec, chunks[0]["text"]),))
    assert packed.leakage_check == "PASS"
