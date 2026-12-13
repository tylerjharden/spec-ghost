import benchmark from "../web/src/data/benchmark.json" with { type: "json" };

export function analyzeBody(summary) {
  return {
    schema_version: summary.schema_version,
    corpus_status: summary.corpus_status,
    result: summary.corpus_status === "ready" ? "present" : "absent",
  };
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/api/analyze") {
      if (request.method !== "POST") {
        return new Response("method not allowed", { status: 405 });
      }
      return Response.json(analyzeBody(benchmark));
    }
    return env.ASSETS.fetch(request);
  },
};
