import benchmark from "../web/src/data/benchmark.json" with { type: "json" };

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/api/analyze") {
      if (request.method !== "POST") {
        return new Response("method not allowed", { status: 405 });
      }
      return Response.json({
        schema_version: benchmark.schema_version,
        corpus_status: benchmark.corpus_status,
        result: benchmark.corpus_status === "ready" ? "present" : "absent",
      });
    }
    return env.ASSETS.fetch(request);
  },
};
