import type { ClauseMapping, ClauseSection, CodeLine } from "../lib/types";

export const SAMPLE_TAG = "[SAMPLE FIXTURE]";

export const SCORE = {
  savant: { recall: "92", precision: "100", harness: "3/3", latency: "18.4", pass: "3/3", ok: true },
  fair: { recall: "33", precision: "71", harness: "1/3", latency: "10.1", pass: "1/3", ok: false },
} as const;

const line = (n: number, tokens: CodeLine["tokens"]): CodeLine => ({ n, tokens });

export const SECTIONS: ClauseSection[] = [
  {
    id: "4.2",
    label: "§4.2 Frame Size",
    count: "6",
    ghost: false,
    open: false,
    rows: [{ id: "frame-size", keyword: "MUST", text: "Payload respects SETTINGS_MAX_FRAME_SIZE", status: "ok" }],
  },
  {
    id: "5.1",
    label: "§5.1 Stream States",
    count: "14",
    ghost: false,
    open: false,
    rows: [{ id: "stream-idle", keyword: "MUST", text: "Idle is the initial stream state", status: "ok" }],
  },
  {
    id: "6.4",
    label: "§6.4 RST_STREAM",
    count: "1 ghost",
    ghost: true,
    open: true,
    rows: [
      { id: "rst-zero", keyword: "MUST", text: "Stream ID 0x0 rejected", status: "ok" },
      { id: "rst-idle", keyword: "MUST", text: "RST on idle stream", status: "omission" },
      { id: "rst-len", keyword: "MUST", text: "Length must be 4 octets", status: "ok" },
      { id: "rst-reply", keyword: "MUST NOT", text: "Reply RST to RST", status: "ok" },
    ],
  },
  {
    id: "6.5",
    label: "§6.5 SETTINGS",
    count: "1 ghost",
    ghost: true,
    open: true,
    rows: [
      { id: "settings-len", keyword: "MUST", text: "Length not multiple of 6 octets", status: "omission" },
      { id: "settings-ack", keyword: "MUST", text: "ACK settings promptly", status: "partial" },
    ],
  },
  {
    id: "6.8",
    label: "§6.8 GOAWAY",
    count: "9",
    ghost: false,
    open: false,
    rows: [{ id: "goaway-zero", keyword: "MUST", text: "Non-zero stream id is PROTOCOL_ERROR", status: "ok" }],
  },
  {
    id: "6.9",
    label: "§6.9 WINDOW_UPDATE",
    count: "11",
    ghost: false,
    open: false,
    rows: [{ id: "window-zero", keyword: "MUST", text: "Zero increment is PROTOCOL_ERROR", status: "ok" }],
  },
  {
    id: "8.1",
    label: "§8.1 HTTP Message Framing",
    count: "22",
    ghost: false,
    open: false,
    rows: [{ id: "content-length", keyword: "MUST", text: "content-length matches DATA bytes", status: "ok" }],
  },
];

const pass = (clauseId: string, heading: string, quote: string, harness: string): ClauseMapping => ({
  clauseId,
  heading,
  note: "¶1 · normative",
  quote: [{ text: quote }],
  expects: "connection error",
  harness,
  file: "src/h2/frame_rst_stream.c",
  symbol: "h2_on_rst_stream()",
  span: "L112-121",
  before: [
    line(112, [
      { text: "int", kind: "k" },
      { text: " " },
      { text: "h2_on_rst_stream", kind: "f" },
      { text: "(h2_conn *c, h2_frame *f) {" },
    ]),
    line(114, [
      { text: "    " },
      { text: "return", kind: "k" },
      { text: " conn_error(c, PROTOCOL_ERROR); " },
      { text: "// enforced", kind: "c" },
    ]),
  ],
  ghost: null,
  after: [line(121, [{ text: "}" }])],
  failed: false,
  command: `h2spec ${harness}`,
  verdict: `PASS · ${harness}`,
});

export const MAPPINGS: Record<string, ClauseMapping> = {
  "rst-idle": {
    clauseId: "rst-idle",
    heading: "RFC 9113 §6.4",
    note: "¶3 · normative",
    quote: [
      { text: "RST_STREAM frames " },
      { text: "MUST NOT", kind: "k" },
      { text: " be sent for a stream in the \"idle\" state. If a RST_STREAM frame identifying an idle stream is received, the recipient " },
      { text: "MUST", kind: "k" },
      { text: " treat this as a connection error of type PROTOCOL_ERROR." },
    ],
    expects: "GOAWAY · PROTOCOL_ERROR",
    harness: "h2spec http2/6.4/2",
    file: "src/h2/frame_rst_stream.c",
    symbol: "h2_on_rst_stream()",
    span: "L112-121",
    before: [
      line(112, [
        { text: "int", kind: "k" },
        { text: " " },
        { text: "h2_on_rst_stream", kind: "f" },
        { text: "(h2_conn *c, h2_frame *f) {" },
      ]),
      line(113, [
        { text: "  " },
        { text: "if", kind: "k" },
        { text: " (f->stream_id == 0)" },
      ]),
      line(114, [
        { text: "    " },
        { text: "return", kind: "k" },
        { text: " conn_error(c, PROTOCOL_ERROR); " },
        { text: "// §6.4 ✓", kind: "c" },
      ]),
      line(115, [
        { text: "  " },
        { text: "if", kind: "k" },
        { text: " (f->length != 4)" },
      ]),
      line(116, [
        { text: "    " },
        { text: "return", kind: "k" },
        { text: " conn_error(c, FRAME_SIZE_ERROR); " },
        { text: "// ✓", kind: "c" },
      ]),
    ],
    ghost: {
      lines: ["if (stream_state(c, f->stream_id) == IDLE)", "  return conn_error(c, PROTOCOL_ERROR);"],
      note: "No call site in 41 files checks IDLE before lookup",
    },
    after: [
      line(117, [{ text: "  h2_stream *s = stream_lookup(c, f->stream_id);" }]),
      line(118, [
        { text: "  " },
        { text: "if", kind: "k" },
        { text: " (!s) " },
        { text: "return", kind: "k" },
        { text: " 0;  " },
        { text: "/* idle: silently ignored */", kind: "w" },
      ]),
      line(119, [{ text: "  s->error = read_u32(f->payload);" }]),
      line(120, [
        { text: "  " },
        { text: "return", kind: "k" },
        { text: " stream_close(c, s);" },
      ]),
      line(121, [{ text: "}" }]),
    ],
    failed: true,
    command: "h2spec -h 127.0.0.1 -p 8443 http2/6.4/2",
    verdict: "FAIL · h2spec http2/6.4/2 reproduced",
  },
  "settings-len": {
    clauseId: "settings-len",
    heading: "RFC 9113 §6.5",
    note: "¶2 · normative",
    quote: [
      { text: "A SETTINGS frame with a length other than a multiple of 6 octets " },
      { text: "MUST", kind: "k" },
      { text: " be treated as a connection error of type FRAME_SIZE_ERROR." },
    ],
    expects: "GOAWAY · FRAME_SIZE_ERROR",
    harness: "h2spec http2/6.5/1",
    file: "src/h2/frame_settings.c",
    symbol: "h2_on_settings()",
    span: "L40-48",
    before: [
      line(40, [
        { text: "int", kind: "k" },
        { text: " " },
        { text: "h2_on_settings", kind: "f" },
        { text: "(h2_conn *c, h2_frame *f) {" },
      ]),
    ],
    ghost: {
      lines: ["if (f->length % 6 != 0)", "  return conn_error(c, FRAME_SIZE_ERROR);"],
      note: "Length is stored and never checked",
    },
    after: [line(48, [{ text: "  return apply_settings(c, f->payload, f->length);" }])],
    failed: true,
    command: "h2spec -h 127.0.0.1 -p 8443 http2/6.5/1",
    verdict: "FAIL · h2spec http2/6.5/1 reproduced",
  },
};

MAPPINGS["rst-zero"] = pass(
  "rst-zero",
  "RFC 9113 §6.4",
  "RST_STREAM frames MUST NOT be sent on stream 0x0.",
  "h2spec http2/6.4/1",
);
MAPPINGS["rst-len"] = pass(
  "rst-len",
  "RFC 9113 §6.4",
  "A RST_STREAM frame with a length other than 4 octets MUST be treated as a connection error of type FRAME_SIZE_ERROR.",
  "h2spec http2/6.4/3",
);
MAPPINGS["rst-reply"] = pass(
  "rst-reply",
  "RFC 9113 §6.4",
  "An endpoint MUST NOT send a RST_STREAM in response to a RST_STREAM.",
  "h2spec http2/6.4/4",
);
MAPPINGS["settings-ack"] = pass(
  "settings-ack",
  "RFC 9113 §6.5",
  "The receiver of a SETTINGS frame with the ACK flag MUST NOT reply with a SETTINGS ACK.",
  "h2spec http2/6.5/2",
);
MAPPINGS["frame-size"] = pass("frame-size", "RFC 9113 §4.2", "An endpoint MUST send an error if a frame exceeds SETTINGS_MAX_FRAME_SIZE.", "h2spec http2/4.2/1");
MAPPINGS["stream-idle"] = pass("stream-idle", "RFC 9113 §5.1", "All streams start in the idle state.", "h2spec http2/5.1/1");
MAPPINGS["goaway-zero"] = pass(
  "goaway-zero",
  "RFC 9113 §6.8",
  "An endpoint MUST treat a GOAWAY frame with a stream identifier other than 0x00 as a connection error of type PROTOCOL_ERROR.",
  "h2spec http2/6.8/1",
);
MAPPINGS["window-zero"] = pass(
  "window-zero",
  "RFC 9113 §6.9",
  "A receiver MUST treat the receipt of a WINDOW_UPDATE frame with a zero increment as a stream error of type PROTOCOL_ERROR.",
  "h2spec http2/6.9/1",
);
MAPPINGS["content-length"] = pass(
  "content-length",
  "RFC 9113 §8.1",
  "A request is malformed if content-length does not equal the sum of the DATA frame payload lengths.",
  "h2spec http2/8.1.2.6/2",
);

export const DEFAULT_CLAUSE = "rst-idle";
