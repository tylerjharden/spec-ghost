import type { UIMessage } from "ai";

export type PinStatus = "omission" | "compliant" | "partial";

export type FairPin = "missed" | "caught";

export type FilmLine = { n: string; text: string; tone?: "kw" | "note" | "pass" };

export type GhostCase = {
  id: "SG-01" | "SG-02" | "SG-03" | "SG-04";
  repo: string;
  rfc: number;
  section: string;
  keyword: "MUST" | "MUST NOT";
  title: string;
  clause: string;
  symbol: string;
  preFix: string;
  status: PinStatus;
  fairFixture: FairPin;
  oracleTool: "cargo" | "go" | "h2spec";
  oracleId: string;
  command: string;
  expected: string;
  actual: string;
  verdict: "fail-then-pass" | "skipped";
  verdictLabel: string;
  finding: string;
  evidence: string;
  upper: FilmLine[];
  guard: string[];
  lower: FilmLine[];
};

export const CASES: readonly GhostCase[] = [
  {
    id: "SG-01",
    repo: "hyperium/h2",
    rfc: 9113,
    section: "6.8",
    keyword: "MUST",
    title: "GOAWAY stream id is 0x00",
    clause:
      "An endpoint MUST treat a GOAWAY frame with a stream identifier other than 0x00 as a connection error of type PROTOCOL_ERROR.",
    symbol: "read_goaway_stream_id_not_zero",
    preFix: "cb9574bb2c18",
    status: "omission",
    fairFixture: "missed",
    oracleTool: "cargo",
    oracleId: "read_goaway_stream_id_not_zero",
    command: "cargo test -p h2-tests --test codec_read read_goaway_stream_id_not_zero",
    expected: "error",
    actual: "GoAway { NO_ERROR, StreamId(0) }",
    verdict: "fail-then-pass",
    verdictLabel: "FAIL at pre-fix · PASS at fix",
    finding: "§6.8 has no stream-id check on the packed snapshot",
    evidence: "pre-fix accepted GOAWAY NO_ERROR on stream 0",
    upper: [
      { n: "256", text: "expected error;", tone: "kw" },
      { n: "256", text: "actual Some(Ok(GoAway {" },
      { n: "", text: "  error_code: NO_ERROR,", tone: "note" },
      { n: "", text: "  last_stream_id: StreamId(0)" },
    ],
    guard: ["if stream_id != 0x00 {", "    connection_error(PROTOCOL_ERROR);"],
    lower: [
      { n: "fix", text: "test result: ok", tone: "pass" },
      { n: "", text: "    // same test, fix revision", tone: "note" },
    ],
  },
  {
    id: "SG-02",
    repo: "golang/net hpack",
    rfc: 7541,
    section: "4.2",
    keyword: "MUST",
    title: "Table size update at block start",
    clause:
      "This dynamic table size update MUST occur at the beginning of the first header block following the change to the dynamic table size.",
    symbol: "hpack/4.2/1",
    preFix: "cbb82b59bc51",
    status: "omission",
    fairFixture: "caught",
    oracleTool: "go",
    oracleId: "hpack/4.2/1",
    command: "go test -run ^TestDynamicSizeUpdate$ golang.org/x/net/http2/hpack",
    expected: "decode error",
    actual: "late table-size update accepted",
    verdict: "fail-then-pass",
    verdictLabel: "FAIL at pre-fix · PASS at fix",
    finding: "§4.2 accepts a dynamic table size update after the first field",
    evidence: "pre-fix accepted a late table-size update",
    upper: [
      { n: "4.2", text: "dynamic table size update", tone: "kw" },
      { n: "", text: "    MUST occur at the beginning" },
      { n: "", text: "    of the first header block", tone: "note" },
    ],
    guard: ["if update not at block start {", "    return CompressionError;"],
    lower: [
      { n: "pre", text: "    late update accepted", tone: "note" },
      { n: "fix", text: "test result: ok", tone: "pass" },
    ],
  },
  {
    id: "SG-03",
    repo: "golang/net http2",
    rfc: 7540,
    section: "8.1.2.6",
    keyword: "MUST",
    title: "Content-length matches DATA",
    clause:
      "A request or response is also malformed if the value of a content-length header field does not equal the sum of the DATA frame payload lengths.",
    symbol: "http2/8.1.2.6/2",
    preFix: "8e0cdda24ed4",
    status: "omission",
    fairFixture: "missed",
    oracleTool: "go",
    oracleId: "http2/8.1.2.6/2",
    command: "go test -run ^TestServer_Rejects_TooSmall$ golang.org/x/net/http2",
    expected: "PROTOCOL_ERROR",
    actual: "RST_STREAM STREAM_CLOSED",
    verdict: "fail-then-pass",
    verdictLabel: "FAIL at pre-fix · PASS at fix",
    finding: "§8.1.2.6 extra DATA is reset as STREAM_CLOSED",
    evidence: "pre-fix reset extra DATA as STREAM_CLOSED",
    upper: [
      { n: "8.1", text: "content-length vs DATA sum", tone: "kw" },
      { n: "", text: "    mismatch => malformed request" },
    ],
    guard: ["if length != sum(data) {", "    return StreamError(PROTOCOL_ERROR);"],
    lower: [
      { n: "pre", text: "    RST_STREAM STREAM_CLOSED", tone: "note" },
      { n: "fix", text: "test result: ok", tone: "pass" },
    ],
  },
  {
    id: "SG-04",
    repo: "golang/net http2",
    rfc: 7540,
    section: "6.9.2",
    keyword: "MUST",
    title: "Track a negative window",
    clause:
      "A sender MUST track the negative flow-control window and MUST NOT send new flow-controlled frames until the window becomes positive.",
    symbol: "http2/6.9.2/2",
    preFix: "e514e69ffb8b",
    status: "omission",
    fairFixture: "missed",
    oracleTool: "go",
    oracleId: "http2/6.9.2/2",
    command: "go test -run ^TestFlowAddOverflow$ golang.org/x/net/http2",
    expected: "window returns to positive",
    actual: "flow.add(0) rejected",
    verdict: "fail-then-pass",
    verdictLabel: "FAIL at pre-fix · PASS at fix",
    finding: "§6.9.2 cannot add flow back onto a negative window",
    evidence: "pre-fix rejected flow.add(0)",
    upper: [
      { n: "6.9", text: "SETTINGS_INITIAL_WINDOW_SIZE", tone: "kw" },
      { n: "", text: "    can make the window negative" },
    ],
    guard: ["if window < 0 {", "    hold flow-controlled frames;"],
    lower: [
      { n: "pre", text: "    flow.add(0) rejected", tone: "note" },
      { n: "fix", text: "test result: ok", tone: "pass" },
    ],
  },
];

export type SpecMeta = {
  runId: string;
  run: 1 | 2 | 3;
  system: "savant" | "fair_rag_rr";
  step: number;
  steps: number;
  tokens: number;
  elapsedMs: number;
  source: "live" | "fixture";
};

export type SpecData = {
  tether: { clause: string; anchor: number | null };
};

export type SpecTools = {
  grep: { input: { pattern: string; scope: string[] }; output: { hits: number } };
  run_harness: {
    input: { tool: "h2spec" | "tls-anvil" | "cargo" | "go"; testId: string };
    output: { result: "fail" | "pass" | "skipped"; expected: string; actual: string };
  };
};

export type SpecMessage = UIMessage<SpecMeta, SpecData, SpecTools>;

export function messageFor(item: GhostCase): SpecMessage {
  const harnessResult = item.verdict === "fail-then-pass" ? "fail" : "skipped";
  return {
    id: item.id,
    role: "assistant",
    metadata: {
      runId: "replay",
      run: 1,
      system: "savant",
      step: 3,
      steps: 3,
      tokens: 0,
      elapsedMs: 2400,
      source: "fixture",
    },
    parts: [
      {
        type: "tool-grep",
        toolCallId: `${item.id}-grep`,
        state: "output-available",
        input: { pattern: item.symbol, scope: [item.repo] },
        output: { hits: 0 },
      },
      {
        type: "tool-run_harness",
        toolCallId: `${item.id}-harness`,
        state: "output-available",
        input: { tool: item.oracleTool, testId: item.oracleId },
        output: { result: harnessResult, expected: item.expected, actual: item.actual },
      },
      { type: "text", text: item.finding, state: "streaming" },
      { type: "data-tether", data: { clause: item.section, anchor: null } },
    ],
  };
}

export function tetherPart(message: SpecMessage): { clause: string; anchor: number | null } | null {
  for (const part of message.parts) {
    if (part.type === "data-tether") {
      return part.data;
    }
  }
  return null;
}

export function fairPin(
  item: GhostCase,
  fixture: boolean,
  live: readonly { case_id: string; fair_rag?: FairPin }[] | undefined,
): FairPin | null {
  if (item.status !== "omission") {
    return null;
  }
  if (fixture) {
    return item.fairFixture;
  }
  const row = live?.find((entry) => entry.case_id === item.id);
  if (row?.fair_rag === "missed" || row?.fair_rag === "caught") {
    return row.fair_rag;
  }
  return null;
}

export function ghostFoot(fair: FairPin | null): string {
  switch (fair) {
    case "missed":
      return "ghost · ✕ Fair RAG missed";
    case "caught":
      return "ghost · ✓ Fair RAG caught";
    case null:
      return "ghost";
    default: {
      const unexpected: never = fair;
      return unexpected;
    }
  }
}

export function filterCases(
  items: readonly GhostCase[],
  query: string,
  enabled: Record<PinStatus, boolean>,
): GhostCase[] {
  const needle = query.trim().toLowerCase();
  return items.filter((item) => {
    if (!enabled[item.status]) {
      return false;
    }
    if (needle === "") {
      return true;
    }
    const haystack = `${item.id} ${item.title} ${item.section} ${item.keyword} ${item.repo} ${item.symbol}`.toLowerCase();
    return haystack.includes(needle);
  });
}
