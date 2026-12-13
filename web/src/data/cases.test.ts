import { describe, expect, it } from "vitest";

import benchmark from "./benchmark.json";
import { CASES, fairPin, filterCases, ghostFoot, messageFor, tetherPart } from "./cases";
import { SAMPLE_TAG, showFixtureBadge } from "../lib/fixture";

describe("locked cases", () => {
  it("lists the four public targets", () => {
    expect(CASES.map((item) => item.id)).toEqual(["SG-01", "SG-02", "SG-03", "SG-04"]);
  });

  it("keeps every tether unanchored until a snapshot is attached", () => {
    for (const item of CASES) {
      const tether = tetherPart(messageFor(item));
      expect(tether).toEqual({ clause: item.section, anchor: null });
    }
  });

  it("names a ghost by whether the fair arm caught it", () => {
    expect(ghostFoot("missed")).toBe("ghost · ✕ Fair RAG missed");
    expect(ghostFoot("caught")).toBe("ghost · ✓ Fair RAG caught");
    expect(ghostFoot(null)).toBe("ghost");
    expect(CASES.map((item) => ghostFoot(fairPin(item, true, [])))).toEqual([
      "ghost · ✕ Fair RAG missed",
      "ghost · ✓ Fair RAG caught",
      "ghost · ✕ Fair RAG missed",
      "ghost · ✕ Fair RAG missed",
    ]);
    expect(ghostFoot(fairPin(CASES[0], false, []))).toBe("ghost");
    expect(ghostFoot(fairPin(CASES[0], false, [{ case_id: "SG-01", fair_rag: "caught" }]))).toBe(
      "ghost · ✓ Fair RAG caught",
    );
  });

  it("filters omissions by the status chips and the query", () => {
    const all = { omission: true, compliant: true, partial: true };
    expect(filterCases(CASES, "goaway", all).map((item) => item.id)).toEqual(["SG-01"]);
    expect(filterCases(CASES, "", { omission: false, compliant: true, partial: true })).toEqual([]);
  });
});

describe("fixture badge", () => {
  it("stays on until the summary is a live run", () => {
    expect(benchmark.corpus_status === "pending" || benchmark.corpus_status === "ready").toBe(true);
    expect(showFixtureBadge("pending")).toBe(true);
    expect(showFixtureBadge("ready")).toBe(false);
    expect(showFixtureBadge(benchmark.corpus_status)).toBe(benchmark.corpus_status !== "ready");
    expect(SAMPLE_TAG).toBe("[sample fixture]");
  });
});
