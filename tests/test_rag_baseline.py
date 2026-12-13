from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from spec_ghost.rag_baseline import (
    RERANKER_MODEL,
    FastEmbedReranker,
    chunk_document,
    retrieve,
)

FIXTURE = Path("tests/fixtures/normative.txt").read_text(encoding="utf-8")
CODE = Path("tests/fixtures/code_sample.py").read_text(encoding="utf-8")


class FlatReranker:
    model_name = "flat"

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        return [0.0] * len(passages)


class ReverseReranker:
    model_name = "reverse"

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        return [float(index) for index in range(len(passages))]


def test_normative_chunks_follow_section_and_clause_boundaries():
    chunks = chunk_document("rfc:9999", FIXTURE)

    assert [chunk.section_id for chunk in chunks] == ["1", "2", "2.1", "2.1", "2.1", "2.1", "3"]
    for chunk in chunks:
        assert FIXTURE[chunk.char_start : chunk.char_end] == chunk.text
    clauses = [chunk for chunk in chunks if chunk.section_id == "2.1"]
    assert [chunk.clause_index for chunk in clauses] == [0, 1, 2, 3]
    assert clauses[0].text.startswith("2.1. Client timeout")
    assert "The client MUST wait 10 seconds." in clauses[0].text
    assert clauses[1].text.startswith("(1) The timer starts")
    assert clauses[2].text.startswith("(2) The timer stops")
    assert clauses[3].text.startswith("(3) The client MUST NOT retry.")
    assert [chunk.normative for chunk in clauses] == [True, False, False, True]
    notes = [chunk for chunk in chunks if chunk.section_id == "3"]
    assert notes[0].normative is False
    assert "not negotiated" in notes[0].text


def test_code_chunks_split_on_function_definitions():
    chunks = chunk_document("code:demo", CODE)

    assert [chunk.section_id for chunk in chunks] == ["parse_timeout", "format_error"]
    for chunk in chunks:
        assert CODE[chunk.char_start : chunk.char_end] == chunk.text
    assert chunks[0].text.startswith("def parse_timeout")
    assert chunks[1].text.startswith("def format_error")


def test_bm25_prefers_the_timeout_clause_and_the_reranker_can_flip_it():
    documents = (("rfc:9999", FIXTURE),)
    lexical = retrieve(documents, "client timeout seconds", FlatReranker(), bm25_k=20, final_k=20)
    flipped = retrieve(documents, "client timeout seconds", ReverseReranker(), bm25_k=20, final_k=20)

    assert lexical["reranker_model"] == "flat"
    top = lexical["chunks"][0]
    assert top["section_id"] == "2.1"
    assert top["normative"] is True
    assert "MUST wait 10 seconds" in top["text"]
    notes_rank = [row["rank"] for row in lexical["chunks"] if row["section_id"] == "3"][0]
    assert top["rank"] < notes_rank
    lexical_ids = [row["chunk_id"] for row in lexical["chunks"]]
    flipped_ids = [row["chunk_id"] for row in flipped["chunks"]]
    assert flipped_ids == list(reversed(lexical_ids))
    assert flipped["chunks"][0]["rerank_score"] > flipped["chunks"][-1]["rerank_score"]
    assert "bm25_score" in flipped["chunks"][0]


def test_fastembed_reranker_names_the_bge_model_without_loading_weights():
    assert FastEmbedReranker.model_name == RERANKER_MODEL
    assert RERANKER_MODEL == "BAAI/bge-reranker-base"


def test_reranker_length_mismatch_is_rejected():
    class Short:
        model_name = "short"

        def score(self, query: str, passages: Sequence[str]) -> list[float]:
            return [1.0]

    with pytest.raises(ValueError):
        retrieve((("rfc:9999", FIXTURE),), "timeout", Short(), bm25_k=2, final_k=2)
