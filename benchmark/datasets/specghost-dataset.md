# SpecGhost dataset lock (SubQ Slot #3 candidate)

Owner: Tyler Harden, personal. Public RFC + OSS only. Retrieved 2026-12-13 12:26-12:40 ET.
Files: specghost-dataset.json, rfc/rfc{9113,7540,7541,9110,8446}.txt, rfc/errata-verified.json.

## RFC corpus
| RFC | Bytes | ~Tokens | Core |
|---|---|---|---|
| 9113 HTTP/2 | 191,811 | 47,953 | yes |
| 7540 HTTP/2 original | 209,580 | 52,395 | yes |
| 7541 HPACK | 117,827 | 29,457 | yes |
| 9110 HTTP Semantics | 502,941 | 125,735 | yes |
| 8446 TLS 1.3 | 337,736 | 84,434 | optional |

Core corpus: ~255,540 tokens.

## Verified errata
| RFC | EID | Type | Sec | Summary |
|---|---|---|---|---|
| 9113 | 7013 | Editorial | 6.1 | "STREAM frame" should read DATA frame |
| 7540 | 5031 | Editorial | 3.5 | Typo |
| 7541 | none | | | 0 Verified (2 Held) |
| 8446 | 16 IDs | mixed | | optional, see errata-verified.json |

## Targets (h2spec v2.6.0 @ af83a65f0b6273ef38bf778d400d98892e7653d8)
| ID | Repo | Pre-fix SHA | Fix SHA | Expected FAIL at pre-fix | RFC clause | ~Tokens |
|---|---|---|---|---|---|---|
| SG-01 | hyperium/h2 (Rust) | cb9574bb2c18d1904eca74e98b31c8986b0d8b32 | d4a37fcac2c382746b6ff3509d8bd5871235ab37 (PR #951) | test read_goaway_stream_id_not_zero; h2spec http2/6.8/1 PASSES (blind spot) | 9113 6.8 | 445,722 |
| SG-02 | golang/net hpack (Go) | cbb82b59bc5199680c5bf34109e12097095dca9b | d11bb6cd8e3c4e60239c9cb20ef68586d74500d0 | hpack/4.2/1 | 7541 4.2 | 488,021 |
| SG-03 | golang/net http2 (Go) | 8e0cdda24ed423affc8f35c241e5e9b16180338e | 9ef9f5bb98a1fdc41f8cf6c250a4404b4085e389 | http2/8.1.2.6/2 | 7540 8.1.2.6 | 488,678 |
| SG-04 | golang/net http2 (Go) | e514e69ffb8bc3c76a71ae40de0118d794855992 | d1d521f6884855bc0e59c3d011574bd0678f18bc | http2/6.9.2/2 | 7540 6.9.2 | 488,634 |

Go totals count the http2/ package only. Adding the full x/net repo brings each to about 1.3M tokens.

## Ground truth rule
A clause counts only if its oracle FAILS at the pre-fix SHA and PASSES at the fix SHA. Failures at both commits are pre-existing and not scored. Fix SHAs, commit messages, issues and later history stay out of model input.

## Run notes
- h2spec binary: https://github.com/summerwind/h2spec/releases/download/v2.6.0/h2spec_linux_amd64.tar.gz
- SG-01: `git checkout cb9574bb && cargo build --example server && ./target/debug/examples/server` (127.0.0.1:5928). Oracle: `git checkout d4a37fca -- tests/h2-tests/tests/codec_read.rs && cargo test -p h2-tests --test codec_read read_goaway_stream_id_not_zero`. It should fail at pre-fix and pass at fix.
- SG-02..04: `GO111MODULE=off` with x/net at the pre-fix SHA and golang.org/x/text v0.3.0. Plant the fix's test file, run the unit test named in `scripts/verify_oracles.py`, then repeat at the fix SHA. h2spec is not required for the flip.

## Dropped
- golang/net 039a4258 (5.1/11): reverted in ed066c81 (golang/go#28204).
- golang/net 292b43bb (5.1/6): not in the #25023 failure list. Reserve only.
- tls-anvil target: not locked in time box.
- golang/go #26321..26323: still open.

## Snapshots
Pre-fix source is vendored under `snapshots/<id>/`. SG-01 is `src/`, `examples/`, and `Cargo.toml`. SG-02, SG-03, and SG-04 are `http2/` at that case's pre-fix revision. Fix SHAs, commit messages, and errata corrections are not copied in.

## Oracles
SG-01 flips on `cargo test` `read_goaway_stream_id_not_zero`. SG-02, SG-03, and SG-04 flip on the upstream unit test named in `scripts/verify_oracles.py` (`TestDynamicSizeUpdate`, `TestServer_Rejects_TooSmall`, `TestFlowAddOverflow`) without h2spec. A target that does not flip FAIL to PASS is dropped.

## Caveats
1. h2spec is not required for the flip. The unit-test oracle is the one recorded in `oracle-report.json`.
2. SG-04 mapping confidence is medium.
3. SG-02..04 are one codebase. Add python-hyper/h2 or h2o next round for language diversity.
4. The target table is the measured full-pack size in tiktoken cl100k_base tokens.
