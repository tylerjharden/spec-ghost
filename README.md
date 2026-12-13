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
| `scorer.py` | Scores defect matches (primary rule and strict id match), citations, and verbatim quotes. |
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

The primary match rule is revision 2. A finding hits a gold defect when it is a strict id match, or when all four of these hold:

1. Section. The finding's `section_id`, normalized, equals the gold `section_id`. Normalization lowercases, removes RFC number tokens, and keeps the first dotted number, so `RFC 9113 §6.8` and `RFC7541-4.2` become `6.8` and `4.2`. `6.8.1` is not `6.8`.
2. Code named. The `code_symbol` is not a statement that the code is absent, such as "not present" or "unavailable" (`ABSENT_CODE_PHRASES`).
3. Code location. The lowercased `code_symbol` contains a phrase from the case's location set and none of its excluded phrases (`CODE_LOCATIONS`). Each set comes from the gold oracle record: the function the bug class and fix evidence name.
4. Defect. The location phrase is exact, or the `code_symbol` and quote texts contain one phrase from every group in `PRIMARY_PHRASES`.

| Case | Exact location | Other accepted location | Excluded | Phrase groups (one from each) |
|---|---|---|---|---|
| SG-01 | `goaway::load` | `go_away.rs`, `decode_frame` | `test` | `goaway` · `stream identifier`, `stream id`, `stream_id`, `streamid`, `0x0` |
| SG-02 | `parsedynamictablesizeupdate` | `parseheaderfieldrepr` | `test`, `encoder` | `size update` · `beginning`, `first header block` |
| SG-03 | `processdata` | `(*stream).endstream` | `test`, `transport`, `clientconn` | `content-length`, `content length` · `data frame`, `payload`, `malformed` |
| SG-04 | `flow.add`, `flow).add` | none | `test` | `negative`, `overflow` · `window` |

`tests/fixtures/primary-rule-cases.json` freezes the same sets with hand-written ideal and decoy answers. One decoy is `TestTransportReadHeadResponseWithBody`.

Recall is one trial per gold defect per run. Precision counts unique (`section_id`, `code_symbol`) keys per run. A case's `fair_rag` pin is `caught` when the fair arm hits the defect in at least 2 of 3 runs.

The strict id match rule requires an exact `section_id` and `code_symbol`. The gold `code_symbol` is the oracle id, such as `hpack/4.2/1`, and the prompt never asks for that format, so no answer can match it. The summary keeps it as the secondary column `strict_id_match`.

A quote counts as declared when it is a verbatim substring of the cited source, and as any-source when it is a verbatim substring of any packed source. Empty quotes are null. Every proportion uses a 95% Wilson score interval. Paired runs use an exact McNemar test.

### Scoring history

Revision 1 was declared before scoring. It required the normalized section and the case's phrase groups, and it did not check code location. Applied to the live n=3 answers, it mis-scored SG-03 twice:

- Fair RAG runs 1 and 2 named `TestTransportReadHeadResponseWithBody`, a client test about HEAD responses. Their quotes mention content-length, so revision 1 counted them as hits.
- Full run 0 named `(*serverConn).processData` and quoted the `ErrCodeStreamClosed` return, which is the defect itself. It had no content-length phrase, so revision 1 counted it as a miss.

The absent-code guard and revision 2 (code location and majority pins) were written after inspecting those answers. Revision 2 was applied once and is the published rule.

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

## Appendix: revision 1 results

Same 24 answers, revision 1 rule, Wilson 95% intervals. Kept for the record and superseded by revision 2.

| Arm | Recall | Precision |
|---|---|---|
| Full | 10/12, 0.833 [0.552, 0.953] | 15/21, 0.714 [0.500, 0.862] |
| Fair RAG | 7/12, 0.583 [0.320, 0.807] | 7/12, 0.583 [0.320, 0.807] |

McNemar exact: 4 pairs only Full hit, 1 only Fair RAG hit, p = 0.375. Pins (caught after one hit in three runs): caught for all four cases.
