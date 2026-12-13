# SpecGhost

SpecGhost checks whether a model can read a whole specification and the implementation that claims to follow it, then name the normative clauses the code does not enforce.

The scored corpus is four public HTTP/2 defects. Each one has a pre-fix revision and a later fix. A clause counts only when its oracle fails at the pre-fix revision and passes at the fix. Failures at both revisions are pre-existing and are not scored.

## Architecture

`src/spec_ghost/` is the benchmark. `web/` is a static viewer. `deploy/` serves that viewer and a status route.

| Module | Role |
|---|---|
| `manifest.py` | Loads `benchmark/datasets/specghost-dataset.json` and the core RFC texts. |
| `packer.py` | Builds the model prompt and records source id, revision, SHA-256, and token count. |
| `rag_baseline.py` | Splits normative sections, ranks them with BM25, then reranks. |
| `scorer.py` | Scores exact defect matches, citations, and verbatim quotes. |
| `subq.py` | Savant client. Tests inject the transport. This repository does not call the API. |
| `harness.py` | Writes prompts, raw JSON, and `benchmark/cached/summary.json`. |

The full arm sends the core RFC corpus and the pre-fix implementation under `benchmark/datasets/snapshots/<id>/`. The fair arm sends that case's question plus the top passages from BM25 and a reranker. Each case has its own question, so the fair-arm query is case-specific. Offline runs use a lexical stand-in so the suite does not download model weights. `--live` uses `FastEmbedReranker` (`BAAI/bge-reranker-base`).

The viewer is the x-ray tether. Each locked case is a pin, and a `data-tether` part with a null anchor draws the slack tether into the void. Scorecard numbers stay marked `[sample fixture]` until a live summary with `corpus_status: "ready"` replaces `web/src/data/benchmark.json`.

## Methodology

Targets are SG-01 through SG-04 in the dataset manifest.

| ID | Tree | Oracle |
|---|---|---|
| SG-01 | hyperium/h2 | `cargo test` `read_goaway_stream_id_not_zero` |
| SG-02 | golang/net hpack | h2spec `hpack/4.2/1` |
| SG-03 | golang/net http2 | h2spec `http2/8.1.2.6/2` |
| SG-04 | golang/net http2 | h2spec `http2/6.9.2/2` |

The prompt is that case's question, the RFC files, and the pre-fix source. The packer reads `.rs`, `.go`, and `.toml` files under `benchmark/datasets/snapshots/<id>/` and skips changelog names. A full pack stays under 1,000,000 tokens. Measured with tiktoken `cl100k_base`:

| Case | Full pack | Fair pack | Code |
|---|---|---|---|
| SG-01 | 445,722 | 7,620 | 197,084 |
| SG-02 | 488,021 | 45,326 | 239,938 |
| SG-03 | 488,678 | 138,354 | 240,431 |
| SG-04 | 488,634 | 9,040 | 240,578 |

Fix SHAs, fix references, bug notes, upstream discussion, and errata corrections are forbidden spans. `leakage_check` is `PASS` only when none of those strings appear in the prompt and no packed revision is a fix SHA. Errata `orig_text` stays in the RFC, because that is the text the model is supposed to read. The correction and the note do not.

Token counts use tiktoken `cl100k_base`. The id is stored on every pack. It is the counter for this benchmark, not a claim about the serving tokenizer.

The scorer matches a defect only when both `section_id` and `code_symbol` are exact. A quote counts as declared when it is a verbatim substring of the cited source, and as any-source when it is a verbatim substring of any packed source. Empty quotes are null. Recall and precision use 95% Clopper-Pearson intervals. Paired runs use an exact McNemar test.

`scripts/verify_oracles.py` runs the SG-01 cargo oracle and the SG-02, SG-03, and SG-04 Go unit tests. A target whose test fails at the pre-fix revision and passes at the fix is `PASS`. A target that fails at both, after the test binary actually ran, is `FAIL` and is left out of scoring when you pass `--oracle-report`. A missing toolchain, or a build that never starts the test, is `SKIPPED` or `INCONCLUSIVE`. Those are not treated as clean flips.

The script uses `rustup run stable cargo` when rustup is present. Cargo 1.83 cannot parse the edition 2024 crates in the current h2 tree. `benchmark/datasets/oracle-report.json` records SG-01 through SG-04 as `PASS`. SG-01 flipped from exit 101 to exit 0 on rustc 1.100.1. The planted test expected an error and observed a `GOAWAY` frame with `NO_ERROR` and stream id 0. SG-02 fails `TestDynamicSizeUpdate` at pre-fix, SG-03 fails `TestServer_Rejects_TooSmall` with `STREAM_CLOSED`, and SG-04 fails `TestFlowAddOverflow`. Each passes at its fix. h2spec is not required for those flips.

## Reproduce

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
.venv/bin/python scripts/verify_oracles.py --self-test
.venv/bin/python -m spec_ghost.harness --runs 1 --output benchmark/cached
```

`--live` calls Savant only when `SPECGHOST_ALLOW_LIVE=1` and `SUBQ_API_KEY` is set. The client uses `reasoning_effort=high`, `max_tokens=64000`, a 1800 second deadline, the findings JSON schema, backoff on HTTP 429, and a 5,000,000 concurrent input-token cap. The fair arm then reranks with `BAAI/bge-reranker-base`.

```bash
SPECGHOST_ALLOW_LIVE=1 SUBQ_API_KEY="$SUBQ_API_KEY" python -m spec_ghost.harness --live --runs 3 --output benchmark/results
```

Oracle check for the Rust target:

```bash
python3 scripts/verify_oracles.py --execute SG-01
```

Add `--execute all` when `h2spec` is on `PATH`. The Go targets need GOPATH mode, `golang.org/x/text`, and a local TLS server on port 8443, as written in `benchmark/datasets/specghost-dataset.md`.

Viewer:

```bash
cd web
npm ci
npm test
npm run build
```

`deploy/build-worker.sh` runs that build. `deploy/wrangler.toml` publishes `web/out` and `POST /api/analyze`. It has no account id. Paths under `/api/` are handled by the worker before static assets. The route returns `result: "absent"` while the corpus is pending. A summary becomes `ready` only when every requested arm, case, and run has an answer. An empty or partial answers file stays `pending`.

The published worker is [spec-ghost.exos.workers.dev](https://spec-ghost.exos.workers.dev).

```bash
node --test deploy/analyze.test.mjs
```
