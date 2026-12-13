from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from fastembed.rerank.cross_encoder import TextCrossEncoder

RERANKER_MODEL = "BAAI/bge-reranker-base"
BM25_K1 = 1.5
BM25_B = 0.75

_HEADER = re.compile(r"^(\d+(?:\.\d+)*)\.\s+(\S.*?)\s*$")
_CLAUSE = re.compile(r"^\(([0-9]+|[a-z])\)\s+\S")
_CODE_DEF = re.compile(r"^(?:pub\s+)?(?:async\s+)?(?:def|class|function|fn)\s+(\w+)")
_NORMATIVE = re.compile(r"\b(?:MUST NOT|SHALL NOT|MUST|SHALL|SHOULD|REQUIRED|MAY)\b")
_TOKEN = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    source_id: str
    section_id: str
    clause_index: int
    text: str
    char_start: int
    char_end: int
    normative: bool


class Reranker(Protocol):
    def score(self, query: str, passages: Sequence[str]) -> Sequence[float]:
        pass


class LexicalReranker:
    model_name = "lexical-overlap"

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        terms = set(_tokenize(query))
        scores: list[float] = []
        for passage in passages:
            tokens = set(_tokenize(passage))
            if not tokens or not terms:
                scores.append(0.0)
                continue
            scores.append(float(sum(1 for token in terms if token in tokens)))
        return scores


class FastEmbedReranker:
    model_name = RERANKER_MODEL

    def __init__(self) -> None:
        self._model = TextCrossEncoder(model_name=self.model_name)

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        return [float(value) for value in self._model.rerank(query, list(passages))]


def _lines(text: str) -> list[tuple[int, str]]:
    rows: list[tuple[int, str]] = []
    offset = 0
    for line in text.splitlines(keepends=True):
        rows.append((offset, line))
        offset += len(line)
    return rows


def _make_chunk(
    source_id: str,
    section_id: str,
    clause_index: int,
    text: str,
    char_start: int,
) -> Chunk:
    return Chunk(
        chunk_id=f"{source_id}:{section_id}:{clause_index}",
        source_id=source_id,
        section_id=section_id,
        clause_index=clause_index,
        text=text,
        char_start=char_start,
        char_end=char_start + len(text),
        normative=_NORMATIVE.search(text) is not None,
    )


def _split_clauses(source_id: str, section_id: str, section_text: str, base: int) -> list[Chunk]:
    cuts = [0]
    for offset, line in _lines(section_text):
        if offset == 0:
            continue
        if _CLAUSE.match(line.rstrip("\r\n")):
            cuts.append(offset)
    cuts.append(len(section_text))
    chunks: list[Chunk] = []
    clause_index = 0
    for start, end in zip(cuts, cuts[1:]):
        body = section_text[start:end]
        if body == "":
            continue
        chunks.append(_make_chunk(source_id, section_id, clause_index, body, base + start))
        clause_index += 1
    return chunks


def _chunk_unsectioned(source_id: str, text: str) -> tuple[Chunk, ...]:
    defs = [(offset, _CODE_DEF.match(line.rstrip("\r\n"))) for offset, line in _lines(text)]
    defs = [(offset, match) for offset, match in defs if match is not None]
    if not defs:
        if text == "":
            return ()
        return (_make_chunk(source_id, "", 0, text, 0),)
    chunks: list[Chunk] = []
    if defs[0][0] != 0:
        chunks.extend(_split_clauses(source_id, "", text[: defs[0][0]], 0))
    for index, (offset, match) in enumerate(defs):
        end = defs[index + 1][0] if index + 1 < len(defs) else len(text)
        symbol = match.group(1)
        prior = sum(1 for chunk in chunks if chunk.section_id == symbol)
        body = text[offset:end]
        chunks.append(_make_chunk(source_id, symbol, prior, body, offset))
    return tuple(chunks)


def chunk_document(source_id: str, text: str) -> tuple[Chunk, ...]:
    rows = _lines(text)
    header_rows = [index for index, (_, line) in enumerate(rows) if _HEADER.match(line.rstrip("\r\n"))]
    if not header_rows:
        return _chunk_unsectioned(source_id, text)
    chunks: list[Chunk] = []
    if header_rows[0] != 0:
        preamble_end = rows[header_rows[0]][0]
        chunks.extend(_split_clauses(source_id, "", text[:preamble_end], 0))
    for position, row_index in enumerate(header_rows):
        start = rows[row_index][0]
        match = _HEADER.match(rows[row_index][1].rstrip("\r\n"))
        if match is None:
            continue
        end = rows[header_rows[position + 1]][0] if position + 1 < len(header_rows) else len(text)
        chunks.extend(_split_clauses(source_id, match.group(1), text[start:end], start))
    return tuple(chunks)


def _tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def bm25_scores(query: str, chunks: Sequence[Chunk]) -> list[float]:
    documents = [_tokenize(chunk.text) for chunk in chunks]
    terms = _tokenize(query)
    count = len(documents)
    if count == 0:
        return []
    average = sum(len(document) for document in documents) / count
    document_frequency: dict[str, int] = {}
    for document in documents:
        for term in set(document):
            document_frequency[term] = document_frequency.get(term, 0) + 1
    scores: list[float] = []
    for document in documents:
        frequency: dict[str, int] = {}
        for term in document:
            frequency[term] = frequency.get(term, 0) + 1
        length = len(document)
        score = 0.0
        for term in terms:
            seen = frequency.get(term, 0)
            if seen == 0 or average == 0:
                continue
            df = document_frequency[term]
            idf = math.log((count - df + 0.5) / (df + 0.5) + 1.0)
            denominator = seen + BM25_K1 * (1.0 - BM25_B + BM25_B * length / average)
            score += idf * (seen * (BM25_K1 + 1.0)) / denominator
        scores.append(score)
    return scores


def retrieve(
    documents: Sequence[tuple[str, str]],
    query: str,
    reranker: Reranker,
    bm25_k: int = 20,
    final_k: int = 8,
) -> dict[str, object]:
    if bm25_k < 1 or final_k < 1:
        raise ValueError("bm25_k and final_k must be at least 1")
    chunks: list[Chunk] = []
    for source_id, text in documents:
        chunks.extend(chunk_document(source_id, text))
    lexical = bm25_scores(query, chunks)
    ranked = sorted(
        range(len(chunks)),
        key=lambda index: (-lexical[index], chunks[index].chunk_id),
    )[:bm25_k]
    passages = [chunks[index].text for index in ranked]
    rerank_scores = list(reranker.score(query, passages))
    if len(rerank_scores) != len(passages):
        raise ValueError("reranker returned a score per passage")
    order = sorted(
        range(len(ranked)),
        key=lambda index: (
            -float(rerank_scores[index]),
            -lexical[ranked[index]],
            chunks[ranked[index]].chunk_id,
        ),
    )[:final_k]
    rows = []
    for rank, index in enumerate(order, start=1):
        chunk = chunks[ranked[index]]
        rows.append(
            {
                "chunk_id": chunk.chunk_id,
                "source_id": chunk.source_id,
                "section_id": chunk.section_id,
                "clause_index": chunk.clause_index,
                "char_start": chunk.char_start,
                "char_end": chunk.char_end,
                "text": chunk.text,
                "normative": chunk.normative,
                "bm25_score": lexical[ranked[index]],
                "rerank_score": float(rerank_scores[index]),
                "rank": rank,
            }
        )
    model_name = getattr(reranker, "model_name", "")
    return {
        "query": query,
        "reranker_model": model_name if isinstance(model_name, str) else "",
        "chunks": rows,
    }
