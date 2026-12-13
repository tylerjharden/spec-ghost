"use client";

import { useEffect, useMemo, useState } from "react";
import { useReducedMotion } from "motion/react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { HoverCard, HoverCardContent, HoverCardTrigger } from "@/components/ui/hover-card";
import { Kbd } from "@/components/ui/kbd";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Progress } from "@/components/ui/progress";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import {
  CASES,
  fairPin,
  filterCases,
  ghostFoot,
  messageFor,
  tetherPart,
  type GhostCase,
  type PinStatus,
} from "@/data/cases";
import { SAMPLE_TAG, showFixtureBadge } from "@/lib/fixture";

import { LiveReadout, type ReadoutStatus } from "./LiveReadout";
import { TetherLayer } from "./TetherLayer";
import { ToolPartRow } from "./ToolPartRow";
import { XrayFilm } from "./XrayFilm";

type Summary = {
  corpus_status: string;
  cases?: Array<{ case_id: string; fair_rag?: "missed" | "caught" }>;
  scores?: {
    full?: { recall?: { estimate: number | null; k: number; n: number }; precision?: { estimate: number | null; k: number; n: number } };
    fair_rag?: { recall?: { estimate: number | null; k: number; n: number }; precision?: { estimate: number | null; k: number; n: number } };
  };
};

const FIXTURE_ROWS = [
  { label: "Omission recall", savant: "92", fair: "33", unit: "%" },
  { label: "Zero-halluc. prec.", savant: "100", fair: "71", unit: "%" },
  { label: "Harness-verified", savant: "3/3", fair: "1/3", unit: "" },
  { label: "Median latency", savant: "18.4", fair: "10.1", unit: "s" },
  { label: "pass@3", savant: "✓ 3/3", fair: "✕ 1/3", unit: "" },
];

export function XrayScreen({ summary }: { summary: Summary }) {
  const reduce = useReducedMotion();
  const fixture = showFixtureBadge(summary.corpus_status);
  const [hero, setHero] = useState(true);
  const [narrow, setNarrow] = useState(false);
  const [phone, setPhone] = useState(false);
  const [loading, setLoading] = useState(false);
  const [phase, setPhase] = useState(4);
  const [selected, setSelected] = useState<GhostCase["id"]>("SG-01");
  const [query, setQuery] = useState("");
  const [enabled, setEnabled] = useState<PinStatus[]>(["omission", "compliant", "partial"]);
  const [open, setOpen] = useState(false);
  const [theme, setTheme] = useState<"dark" | "paper">("dark");

  useEffect(() => {
    const root = document.documentElement;
    const params = new URLSearchParams(window.location.search);
    const isHero = params.get("hero") === "1" || root.dataset.hero === "1";
    const isPaper = root.dataset.theme === "paper";
    setHero(isHero);
    setTheme(isPaper ? "paper" : "dark");
    setLoading(params.get("loading") === "1" && !isHero);
    const media = window.matchMedia("(max-width: 1279px)");
    const phoneMedia = window.matchMedia("(max-width: 799px)");
    const apply = () => {
      setNarrow(media.matches);
      setPhone(phoneMedia.matches);
    };
    apply();
    media.addEventListener("change", apply);
    phoneMedia.addEventListener("change", apply);
    if (!isHero && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setPhase(0);
      const timers = [180, 420, 980, 1500].map((at, index) => window.setTimeout(() => setPhase(index + 1), at));
      return () => {
        media.removeEventListener("change", apply);
        phoneMedia.removeEventListener("change", apply);
        timers.forEach((timer) => window.clearTimeout(timer));
      };
    }
    return () => {
      media.removeEventListener("change", apply);
      phoneMedia.removeEventListener("change", apply);
    };
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const flags: Record<PinStatus, boolean> = {
    omission: enabled.includes("omission"),
    compliant: enabled.includes("compliant"),
    partial: enabled.includes("partial"),
  };
  const shown = filterCases(CASES, query, flags);
  const item = CASES.find((entry) => entry.id === selected) ?? CASES[0];
  const message = useMemo(() => messageFor(item), [item]);
  const tether = tetherPart(message);
  const revealed = phase >= 3;
  const rows = ledgerRows(summary, fixture);
  const readout = readoutFor(item, phase);

  const pins = (
    <section className="col pins" aria-label="Locked defects">
      <div className="secth">
        <span className="idx">
          <i>02</i> Clauses
        </span>
        <span className="sp" />
        <span className="kv">§ · MUST</span>
      </div>
      <ToggleGroup
        type="multiple"
        value={enabled}
        onValueChange={(value) => setEnabled(value as PinStatus[])}
        className="chips"
        aria-label="Clause status"
      >
        <ToggleGroupItem value="compliant">Compliant</ToggleGroupItem>
        <ToggleGroupItem value="omission">Omission</ToggleGroupItem>
        <ToggleGroupItem value="partial">Partial</ToggleGroupItem>
      </ToggleGroup>
      {shown.length === 0 ? (
        <Empty className="pin-empty">
          <EmptyHeader>
            <EmptyTitle>No clauses</EmptyTitle>
            <EmptyDescription>Nothing matches this filter.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <div role="listbox" aria-label="Normative clauses">
          {shown.map((entry) => (
            <Tooltip key={entry.id}>
              <TooltipTrigger asChild>
                <button
                  type="button"
                  role="option"
                  aria-selected={entry.id === item.id}
                  data-pin={entry.id}
                  className={`pin ${entry.status === "omission" ? "g" : ""} ${entry.id === item.id ? "on" : ""}`}
                  onClick={() => setSelected(entry.id)}
                >
                  <span className="kw">{entry.keyword}</span>
                  <span className="pt">{entry.title}</span>
                  <span className="sc">§{entry.section}</span>
                  <span className="pf">
                    {entry.id} ·{" "}
                    {entry.status === "omission" ? ghostFoot(fairPin(entry, fixture, summary.cases)) : entry.symbol}
                  </span>
                  <span className="dot" />
                </button>
              </TooltipTrigger>
              <TooltipContent>{entry.clause}</TooltipContent>
            </Tooltip>
          ))}
        </div>
      )}
    </section>
  );

  const film = loading ? (
    <Skeleton className="film-skeleton" />
  ) : (
    <XrayFilm item={item} revealed={revealed} hero={hero || reduce === true}>
      <div className="ftrace">
        {phase >= 1 ? (
          <ToolPartRow
            name="grep"
            state={phase >= 2 ? "output-available" : "input-available"}
            summary={`${item.symbol} · 0 hits`}
            detail={JSON.stringify({ pattern: item.symbol, hits: 0 }, null, 2)}
          />
        ) : null}
        {phase >= 2 ? (
          <ToolPartRow
            name="run_harness"
            state="output-available"
            summary={`${item.oracleId} · ${item.verdict === "fail-then-pass" ? "reproduced" : "skipped"}`}
            detail={JSON.stringify({ command: item.command, actual: item.actual }, null, 2)}
          />
        ) : null}
        {phase >= 3 ? (
          <ToolPartRow name="text" state="streaming" summary={item.finding} detail={item.finding} />
        ) : null}
      </div>
    </XrayFilm>
  );

  const side = (
    <div className="col side">
      <section>
        <div className="secth">
          <span className="idx">
            <i>03</i> Reproduction
          </span>
          <span className="sp" />
          <span className="kv">tool part · output</span>
        </div>
        <pre className="term">
          <span className="p">$</span> {item.command}
          {"\n"}
          <span className="x">{item.verdict === "fail-then-pass" ? "✕" : "·"}</span> {item.oracleId}
          {"\n"}
          {"  "}
          <span className="d">expected</span> {item.expected}
          {"\n"}
          {"  "}
          <span className="d">actual</span>   {item.actual}
        </pre>
        <div className={`verdict ${item.verdict}`}>
          <Badge variant={item.verdict === "fail-then-pass" ? "destructive" : "outline"}>{item.verdictLabel}</Badge>
        </div>
        <div className="kv note">tls-anvil · n/a, TLS clauses only</div>
      </section>
      <section>
        <div className="secth">
          <span className="idx">
            <i>04</i> Head-to-head
          </span>
          <span className="sp" />
          {fixture ? <span className="sfx">{SAMPLE_TAG}</span> : <span className="kv">run live</span>}
        </div>
        <Table className="ledger">
          <TableHeader>
            <TableRow>
              <TableHead>n=3 runs</TableHead>
              <TableHead>Savant</TableHead>
              <TableHead>Fair RAG</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((row) => (
              <TableRow key={row.label}>
                <TableCell>{row.label}</TableCell>
                <TableCell className="num savant">
                  <HoverCard>
                    <HoverCardTrigger asChild>
                      <button type="button" className="cell-btn">
                        {row.savant}
                        {row.unit ? <small>{row.unit}</small> : null}
                      </button>
                    </HoverCardTrigger>
                    <HoverCardContent>
                      {fixture
                        ? "Layout fixture. These cells are not a measured n=3 run."
                        : `${row.label}: ${row.savant}${row.unit} from the live summary.`}
                    </HoverCardContent>
                  </HoverCard>
                </TableCell>
                <TableCell className="num fair">
                  {row.fair}
                  {row.unit ? <small>{row.unit}</small> : null}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </section>
    </div>
  );

  const body = phone ? (
    <div className="stack-flow">
      {pins}
      {film}
      {side}
    </div>
  ) : narrow ? (
    <ResizablePanelGroup direction="vertical" className="stack">
      <ResizablePanel defaultSize={28} minSize={16}>
        {pins}
      </ResizablePanel>
      <ResizableHandle />
      <ResizablePanel defaultSize={42} minSize={20}>
        {film}
      </ResizablePanel>
      <ResizableHandle />
      <ResizablePanel defaultSize={30} minSize={16}>
        {side}
      </ResizablePanel>
    </ResizablePanelGroup>
  ) : (
    <div className="grid">
      {pins}
      {film}
      {side}
      <TetherLayer pinId={item.id} revealed={revealed} active={tether?.anchor === null && shown.some((entry) => entry.id === item.id)} />
    </div>
  );

  return (
    <div className="xray" data-app="sg">
      <header className="top">
        <div className="mark">th</div>
        <span className="dom">tylerjharden.dev</span>
        <span className="slash">/</span>
        <span className="an">
          Spec<b>Ghost</b>
        </span>
        <span className="kv">x-ray tether</span>
        <span className="sp" />
        <Popover open={open} onOpenChange={setOpen}>
          <PopoverTrigger asChild>
            <Button variant="outline" className="case-btn">
              case <b>{item.id}</b> · RFC {item.rfc}
              <Kbd>⌘K</Kbd>
            </Button>
          </PopoverTrigger>
          <PopoverContent className="case-pop" align="end">
            <Command>
              <CommandInput placeholder="SG-01 · section · repo" value={query} onValueChange={setQuery} />
              <CommandList>
                <CommandEmpty>No case.</CommandEmpty>
                <CommandGroup heading="Locked corpus">
                  {CASES.map((entry) => (
                    <CommandItem
                      key={entry.id}
                      value={`${entry.id} ${entry.title}`}
                      onSelect={() => {
                        setSelected(entry.id);
                        setOpen(false);
                      }}
                    >
                      {entry.id} · RFC {entry.rfc} §{entry.section}
                      {entry.status === "omission" ? ` · ${ghostFoot(fairPin(entry, fixture, summary.cases))}` : ""}
                    </CommandItem>
                  ))}
                </CommandGroup>
              </CommandList>
            </Command>
          </PopoverContent>
        </Popover>
        <Separator orientation="vertical" className="vr" />
        <span className="kv">
          <b>n=3</b> · Savant vs Fair RAG+RR
        </span>
        <Separator orientation="vertical" className="vr" />
        <span className="kv">
          <b>@tylerjharden</b>
        </span>
      </header>
      <main className="main">
        <div className="hdr">
          <div>
            <div className="idx">
              <i>01</i> X-ray · {CASES.length} locked defects · pre-fix snapshots attached
            </div>
            <h1 className="disp">
              RFC {item.rfc} says <em>{item.keyword}</em>.<br />
              <span className="dim">The code says nothing.</span>
            </h1>
          </div>
          <span className="sp" />
          <div className="readout">
            <LiveReadout {...readout} />
            {narrow && !hero ? <Progress value={Math.min(100, phase * 25)} className="live-progress" /> : null}
          </div>
        </div>
        {body}
      </main>
      <footer className="foot">
        <span>tylerjharden.dev · @tylerjharden · SubQ Contextmaxxing · SpecGhost v2</span>
        <span className="sp" />
        <Button
          variant="ghost"
          className="theme-btn"
          onClick={() => {
            const next = theme === "paper" ? "dark" : "paper";
            setTheme(next);
            if (next === "paper") {
              document.documentElement.setAttribute("data-theme", "paper");
            } else {
              document.documentElement.removeAttribute("data-theme");
            }
          }}
        >
          {theme === "paper" ? "Dark" : "Paper"}
        </Button>
        {fixture ? <span className="fixture">MOCKUP FIXTURE · WIRE TO LIVE BENCHMARK JSON</span> : null}
      </footer>
      <table className="sr-only">
        <caption>Tethers for the locked corpus</caption>
        <thead>
          <tr>
            <th>Case</th>
            <th>Section</th>
            <th>Anchor</th>
            <th>Fair RAG</th>
          </tr>
        </thead>
        <tbody>
          {CASES.map((entry) => (
            <tr key={entry.id}>
              <td>{entry.id}</td>
              <td>{entry.section}</td>
              <td>{tetherPart(messageFor(entry))?.anchor ?? "none"}</td>
              <td>{entry.status === "omission" ? ghostFoot(fairPin(entry, fixture, summary.cases)) : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function readoutFor(item: GhostCase, phase: number): {
  status: ReadoutStatus;
  tool: string;
  step: number;
  steps: number;
  elapsedMs: number;
} {
  if (phase < 2) {
    return { status: "streaming", tool: "grep", step: 1, steps: 3, elapsedMs: 400 };
  }
  if (phase < 4) {
    return { status: "verifying", tool: item.oracleTool, step: 2, steps: 3, elapsedMs: 1600 };
  }
  return { status: "verifying", tool: item.oracleTool, step: 3, steps: 3, elapsedMs: 2400 };
}

function ledgerRows(summary: Summary, fixture: boolean): { label: string; savant: string; fair: string; unit: string }[] {
  const full = summary.scores?.full;
  const fair = summary.scores?.fair_rag;
  if (fixture || !full?.recall || !full.precision || !fair?.recall || !fair.precision) {
    return FIXTURE_ROWS;
  }
  return [
    { label: "Omission recall", savant: pct(full.recall.estimate), fair: pct(fair.recall.estimate), unit: "%" },
    { label: "Zero-halluc. prec.", savant: pct(full.precision.estimate), fair: pct(fair.precision.estimate), unit: "%" },
    { label: "Harness-verified", savant: ratio(full.recall), fair: ratio(fair.recall), unit: "" },
    { label: "Median latency", savant: "n/a", fair: "n/a", unit: "" },
    { label: "pass@3", savant: ratio(full.precision), fair: ratio(fair.precision), unit: "" },
  ];
}

function pct(estimate: number | null): string {
  if (estimate == null) {
    return "n/a";
  }
  return String(Math.round(estimate * 100));
}

function ratio(value: { k: number; n: number }): string {
  return `${value.k}/${value.n}`;
}
