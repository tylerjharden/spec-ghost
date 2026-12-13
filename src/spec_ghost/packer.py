from __future__ import annotations

import hashlib

from spec_ghost.tokens import TOKENIZER_ID, count_tokens
from spec_ghost.types import Case, PackedContext, SourceDoc, SourceRecord


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _record(source: SourceDoc) -> SourceRecord:
    return SourceRecord(
        source_id=source.source_id,
        kind=source.kind,
        spec_id=source.spec_id,
        commit_sha=source.commit_sha,
        sha256=sha256_text(source.text),
        token_count=count_tokens(source.text),
    )


def _render_source(record: SourceRecord, text: str) -> str:
    return "\n".join(
        [
            f"source_id: {record.source_id}",
            f"kind: {record.kind}",
            f"spec_id: {record.spec_id}",
            f"commit_sha: {record.commit_sha}",
            f"sha256: {record.sha256}",
            f"token_count: {record.token_count}",
            "text:",
            text,
        ]
    )


def check_leakage(
    text: str,
    forbidden_texts: tuple[str, ...],
    snapshot_shas: tuple[str, ...],
    fix_commit_shas: frozenset[str],
) -> tuple[str, tuple[str, ...], tuple[str, ...]]:
    text_hits = tuple(span for span in forbidden_texts if span and span in text)
    commit_hits = tuple(sha for sha in snapshot_shas if sha in fix_commit_shas)
    for sha in fix_commit_shas:
        if sha and sha in text and sha not in commit_hits:
            commit_hits = commit_hits + (sha,)
    status = "PASS" if not text_hits and not commit_hits else "FAIL"
    return status, text_hits, commit_hits


def pack_case(case: Case) -> PackedContext:
    sources = (case.spec, *case.corpus, *case.code)
    records = tuple(_record(source) for source in sources)
    body = "\n\n".join(
        _render_source(record, source.text) for record, source in zip(records, sources, strict=True)
    )
    prompt = f"Question\n{case.question}\n\nSources\n{body}\n"
    status, text_hits, commit_hits = check_leakage(
        prompt,
        tuple(span.text for span in case.forbidden),
        tuple(record.commit_sha for record in records),
        case.fix_commit_shas,
    )
    return PackedContext(
        case_id=case.case_id,
        leakage_check=status,
        text_hits=text_hits,
        commit_hits=commit_hits,
        prompt=prompt,
        prompt_sha256=sha256_text(prompt),
        prompt_tokens=count_tokens(prompt),
        tokenizer=TOKENIZER_ID,
        records=records,
    )


def pack_passages(
    case: Case,
    passages: tuple[tuple[SourceDoc, str], ...],
) -> PackedContext:
    snapshots: list[SourceRecord] = []
    blocks: list[str] = []
    for source, passage in passages:
        snapshot = _record(source)
        if snapshot.source_id not in {item.source_id for item in snapshots}:
            snapshots.append(snapshot)
        shown = SourceRecord(
            source_id=source.source_id,
            kind=source.kind,
            spec_id=source.spec_id,
            commit_sha=source.commit_sha,
            sha256=sha256_text(passage),
            token_count=count_tokens(passage),
        )
        blocks.append(_render_source(shown, passage))
    prompt = f"Question\n{case.question}\n\nSources\n" + "\n\n".join(blocks) + "\n"
    status, text_hits, commit_hits = check_leakage(
        prompt,
        tuple(span.text for span in case.forbidden),
        tuple(record.commit_sha for record in snapshots),
        case.fix_commit_shas,
    )
    return PackedContext(
        case_id=case.case_id,
        leakage_check=status,
        text_hits=text_hits,
        commit_hits=commit_hits,
        prompt=prompt,
        prompt_sha256=sha256_text(prompt),
        prompt_tokens=count_tokens(prompt),
        tokenizer=TOKENIZER_ID,
        records=tuple(snapshots),
    )
