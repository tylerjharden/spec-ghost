import { describe, expect, it } from "vitest";

import benchmark from "../data/benchmark.json";
import { SECTIONS, SAMPLE_TAG } from "../data/fixture";
import { filterSections, showFixtureBadge, visibleRows } from "./clauses";

const all = { ok: true, omission: true, partial: true };

describe("clause filter", () => {
  it("keeps the idle stream row when the query names it", () => {
    const sections = filterSections(SECTIONS, { query: "idle", enabled: all });
    const ids = visibleRows(sections);
    expect(ids).toContain("rst-idle");
    expect(ids).not.toContain("rst-zero");
  });

  it("filters by section number", () => {
    const sections = filterSections(SECTIONS, { query: "§6.4", enabled: all });
    expect(sections.map((section) => section.id)).toEqual(["6.4"]);
  });

  it("drops omission rows when that chip is off", () => {
    const sections = filterSections(SECTIONS, {
      query: "",
      enabled: { ok: true, omission: false, partial: true },
    });
    expect(visibleRows(sections)).not.toContain("rst-idle");
    expect(visibleRows(sections)).toContain("settings-ack");
  });
});

describe("fixture badge", () => {
  it("tags the pending corpus as a sample", () => {
    expect(benchmark.corpus_status).toBe("pending");
    expect(showFixtureBadge(benchmark.corpus_status)).toBe(true);
    expect(showFixtureBadge("ready")).toBe(false);
    expect(SAMPLE_TAG).toBe("[SAMPLE FIXTURE]");
  });
});
