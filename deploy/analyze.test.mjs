import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import worker, { analyzeBody } from "./worker.mjs";

test("pending summaries stay absent and ready summaries are present", () => {
  assert.deepEqual(analyzeBody({ schema_version: 1, corpus_status: "pending" }), {
    schema_version: 1,
    corpus_status: "pending",
    result: "absent",
  });
  assert.deepEqual(analyzeBody({ schema_version: 1, corpus_status: "ready" }), {
    schema_version: 1,
    corpus_status: "ready",
    result: "present",
  });
});

test("POST /api/analyze follows the summary that is checked in", async () => {
  const response = await worker.fetch(new Request("https://spec.test/api/analyze", { method: "POST" }), {
    ASSETS: { fetch() { throw new Error("assets should not be read"); } },
  });
  assert.equal(response.status, 200);
  const body = await response.json();
  assert.equal(body.schema_version, 1);
  assert.ok(body.corpus_status === "pending" || body.corpus_status === "ready");
  assert.equal(body.result, body.corpus_status === "ready" ? "present" : "absent");
});

test("GET /api/analyze is rejected", async () => {
  const response = await worker.fetch(new Request("https://spec.test/api/analyze"), {
    ASSETS: { fetch() { throw new Error("assets should not be read"); } },
  });
  assert.equal(response.status, 405);
});

test("API paths are configured to reach the worker before static assets", () => {
  const toml = readFileSync(new URL("./wrangler.toml", import.meta.url), "utf8");
  assert.match(toml, /run_worker_first\s*=\s*\[\s*"\/api\/\*"\s*\]/);
});

test("other paths are served from assets", async () => {
  const response = await worker.fetch(new Request("https://spec.test/"), {
    ASSETS: { fetch() { return new Response("page", { status: 200 }); } },
  });
  assert.equal(response.status, 200);
  assert.equal(await response.text(), "page");
});
