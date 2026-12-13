"use client";

import { Badge } from "@/components/ui/badge";
import { Spinner } from "@/components/ui/spinner";

export type ReadoutStatus = "streaming" | "verifying" | "complete" | "error";

function clock(ms: number): string {
  const total = Math.max(0, ms) / 1000;
  const minutes = Math.floor(total / 60);
  const seconds = total - minutes * 60;
  return `${String(minutes).padStart(2, "0")}:${seconds.toFixed(1).padStart(4, "0")}`;
}

export function LiveReadout({
  status,
  tool,
  step,
  steps,
  elapsedMs,
}: {
  status: ReadoutStatus;
  tool: string;
  step: number;
  steps: number;
  elapsedMs: number;
}) {
  const label = status === "verifying" ? "VERIFYING" : status === "complete" ? "COMPLETE" : status === "error" ? "ERROR" : "STREAMING";
  return (
    <div className={`live live-${status}`} role="status" aria-live="polite">
      {status === "verifying" || status === "streaming" ? <Spinner className="live-spin" /> : <span className="pulse" />}
      <Badge variant={status === "error" ? "destructive" : "outline"} className="live-badge">
        {label}
      </Badge>
      <span className="kv">
        tool <b>{tool}</b>
      </span>
      <span className="kv">
        step <b>{step}/{steps}</b>
      </span>
      <span className="kv">
        <b className="mono">{clock(elapsedMs)}</b>
      </span>
    </div>
  );
}
