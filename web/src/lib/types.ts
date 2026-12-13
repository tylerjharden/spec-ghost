export type CorpusStatus = "pending" | "ready";

export interface BenchmarkSummary {
  schema_version: 1;
  corpus_status: CorpusStatus;
  arms: Array<"full" | "fair_rag">;
  runs_per_arm: number;
  models: { full: string; reranker: string };
  cases: Array<{ case_id: string; spec_id: string; commit_shas: string[] }>;
  scores: Record<string, unknown>;
  comparison: null | {
    pairs: number;
    full_only: number;
    fair_rag_only: number;
    mcnemar_p: number;
  };
}

export type ClauseStatus = "ok" | "omission" | "partial";

export interface ClauseRow {
  id: string;
  keyword: "MUST" | "MUST NOT";
  text: string;
  status: ClauseStatus;
}

export interface ClauseSection {
  id: string;
  label: string;
  count: string;
  ghost: boolean;
  open: boolean;
  rows: ClauseRow[];
}

export interface CodeToken {
  text: string;
  kind?: "k" | "f" | "c" | "w";
}

export interface CodeLine {
  n: number;
  tokens: CodeToken[];
}

export interface ClauseMapping {
  clauseId: string;
  heading: string;
  note: string;
  quote: CodeToken[];
  expects: string;
  harness: string;
  file: string;
  symbol: string;
  span: string;
  before: CodeLine[];
  ghost: { lines: string[]; note: string } | null;
  after: CodeLine[];
  failed: boolean;
  command: string;
  verdict: string;
}
