import assert from "node:assert/strict";
import test from "node:test";

import worker from "./worker.mjs";

test("POST /api/analyze reports the corpus as absent until live runs land", async () => {
  const response = await worker.fetch(new Request("https://spec.test/api/analyze", { method: "POST" }), {
    ASSETS: { fetch() { throw new Error("assets should not be read"); } },
  });
  assert.equal(response.status, 200);
  const body = await response.json();
  assert.equal(body.corpus_status, "pending");
  assert.equal(body.result, "absent");
  assert.equal(body.schema_version, 1);
});

test("GET /api/analyze is rejected", async () => {
  const response = await worker.fetch(new Request("https://spec.test/api/analyze"), {
    ASSETS: { fetch() { throw new Error("assets should not be read"); } },
  });
  assert.equal(response.status, 405);
});

test("other paths are served from assets", async () => {
  const response = await worker.fetch(new Request("https://spec.test/"), {
    ASSETS: { fetch() { return new Response("page", { status: 200 }); } },
  });
  assert.equal(response.status, 200);
  assert.equal(await response.text(), "page");
});
