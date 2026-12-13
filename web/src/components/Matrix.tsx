"use client";

import { useEffect, useMemo, useState, type KeyboardEvent } from "react";

import { DEFAULT_CLAUSE, MAPPINGS, SAMPLE_TAG, SCORE, SECTIONS } from "../data/fixture";
import { filterSections, showFixtureBadge, visibleRows } from "../lib/clauses";
import type { ClauseMapping, ClauseSection, ClauseStatus, CodeLine } from "../lib/types";

const CHIPS: Array<{ status: ClauseStatus; label: string; className: string }> = [
  { status: "ok", label: "Compliant 158", className: "pill pass" },
  { status: "omission", label: "Omission 7", className: "pill omit" },
  { status: "partial", label: "Partial 8", className: "pill drift" },
];

export function Matrix({ corpusStatus }: { corpusStatus: string }) {
  const fixture = showFixtureBadge(corpusStatus);
  const [query, setQuery] = useState("");
  const [enabled, setEnabled] = useState<Record<ClauseStatus, boolean>>({
    ok: true,
    omission: true,
    partial: true,
  });
  const [open, setOpen] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(SECTIONS.map((section) => [section.id, section.open])),
  );
  const [selected, setSelected] = useState(DEFAULT_CLAUSE);
  const [paper, setPaper] = useState(false);

  const shown = useMemo(
    () => filterSections(SECTIONS, { query, enabled }),
    [query, enabled],
  );
  const ids = visibleRows(shown);
  const active = ids.includes(selected) ? selected : ids[0] ?? DEFAULT_CLAUSE;
  const mapping = MAPPINGS[active] ?? MAPPINGS[DEFAULT_CLAUSE];

  useEffect(() => {
    setPaper(document.documentElement.getAttribute("data-theme") === "paper");
  }, []);

  function toggleTheme() {
    const next = !paper;
    setPaper(next);
    if (next) {
      document.documentElement.setAttribute("data-theme", "paper");
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
    const url = new URL(window.location.href);
    if (next) {
      url.searchParams.set("theme", "paper");
    } else {
      url.searchParams.delete("theme");
    }
    window.history.replaceState(null, "", url);
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const index = ids.indexOf(active);
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") {
      return;
    }
    event.preventDefault();
    const step = event.key === "ArrowDown" ? 1 : -1;
    const next = ids[index + step];
    if (next) {
      setSelected(next);
    }
  }

  return (
    <div className="app" data-app="sg">
      <header className="top">
        <div className="brand">
          <div className="mark">th</div>
          <span className="domain">tylerjharden.dev</span>
        </div>
        <div className="sep" />
        <div className="appname">
          Spec<b>Ghost</b>
        </div>
        <span className="tag">RFC-to-Code Compliance Matrix</span>
        <div className="spacer" />
        <div className="case">
          <span className="k">case 04/09</span>
          RFC 9113 · HTTP/2 · fixture-h2d server
        </div>
        <span className="pill acc nc">
          <span className="dot" />
          n=3
        </span>
        <span className="pill">Savant vs Fair RAG+RR</span>
        <div className="sep" />
        <span className="handle">@tylerjharden</span>
      </header>
      <main className="main">
        <div className="hrow">
          <div>
            <div className="lbl" style={{ color: "var(--accent)" }}>
              173 normative clauses mapped · 7 silent omissions
            </div>
            <h1 className="h-hero">
              A MUST with <em>no code behind it</em>, reproduced by h2spec
            </h1>
          </div>
          <div className="spacer" />
          <span className="pill omit">
            <span className="dot" />
            Ghost detected
          </span>
        </div>
        <Scorecard fixture={fixture} />
        <section className="body">
          <aside className="panel tree">
            <div className="ph">
              <span className="lbl">Normative clauses · RFC 9113</span>
              <div className="spacer" />
              <span className="lbl">173</span>
            </div>
            <div className="filters">
              <label className="search">
                <SearchIcon />
                <input
                  value={query}
                  placeholder="MUST | MUST NOT · §6"
                  aria-label="Search normative clauses"
                  onChange={(event) => setQuery(event.target.value)}
                />
              </label>
              <div className="chips">
                {CHIPS.map((chip) => (
                  <button
                    key={chip.status}
                    type="button"
                    className={chip.className}
                    aria-pressed={enabled[chip.status]}
                    onClick={() =>
                      setEnabled((current) => ({ ...current, [chip.status]: !current[chip.status] }))
                    }
                  >
                    {chip.label}
                  </button>
                ))}
              </div>
            </div>
            <div
              className="nodes"
              role="listbox"
              aria-label="Normative clauses"
              tabIndex={0}
              onKeyDown={onKeyDown}
            >
              {shown.length === 0 ? <p className="empty">No clauses match.</p> : null}
              {shown.map((section) => (
                <Section
                  key={section.id}
                  section={section}
                  expanded={query.trim() !== "" || open[section.id] === true}
                  selected={active}
                  onToggle={() =>
                    setOpen((current) => ({ ...current, [section.id]: !current[section.id] }))
                  }
                  onSelect={setSelected}
                />
              ))}
            </div>
          </aside>
          <MappingView mapping={mapping} />
        </section>
      </main>
      <footer className="foot">
        <span>tylerjharden.dev</span>
        <span>·</span>
        <span>@tylerjharden</span>
        <span>·</span>
        <span>SubQ Contextmaxxing</span>
        <span>·</span>
        <span>SpecGhost</span>
        <div className="spacer" />
        <button type="button" className="theme" onClick={toggleTheme}>
          {paper ? "Dark" : "Paper"}
        </button>
        {fixture ? <span className="fixture">MOCKUP FIXTURE · WIRE TO LIVE BENCHMARK JSON</span> : null}
      </footer>
    </div>
  );
}

function Scorecard({ fixture }: { fixture: boolean }) {
  return (
    <section className="score" aria-label="Savant versus Fair RAG">
      <div className="sh">
        <span className="t">
          Savant vs Fair RAG+reranker <span>· n=3 runs · 9 RFC/server pairs</span>
        </span>
        <div className="spacer" />
        {fixture ? <span className="lbl">{SAMPLE_TAG}</span> : null}
      </div>
      <div className="sgrid">
        <HeaderCells />
        <ArmCells who="Savant" detail="RFC + full repo" swatch="var(--savant)" row="rs" values={SCORE.savant} />
        <ArmCells who="Fair RAG+RR" detail="top-k 20" swatch="var(--fair)" row="rf" values={SCORE.fair} muted />
      </div>
      <div className="scard">
        <div className="hd"><span className="lbl">Metric</span></div>
        <div className="hd"><span className="lbl">Savant</span></div>
        <div className="hd"><span className="lbl">Fair</span></div>
        <CardRow label="Silent-omission recall" savant="92%" fair="33%" />
        <CardRow label="Zero-halluc. precision" savant="100%" fair="71%" />
        <CardRow label="Harness-verified" savant="3/3" fair="1/3" />
        <CardRow label="Median latency" savant="18.4s" fair="10.1s" />
        <CardRow label="pass@3" savant="3/3" fair="1/3" />
      </div>
    </section>
  );
}

function HeaderCells() {
  return (
    <>
      <div className="hd"><span className="lbl">System</span></div>
      <div className="hd"><span className="lbl">Silent-omission recall</span></div>
      <div className="hd"><span className="lbl">Zero-halluc. precision</span></div>
      <div className="hd"><span className="lbl">Harness-verified</span></div>
      <div className="hd"><span className="lbl">Median latency</span></div>
      <div className="hd"><span className="lbl">pass@3</span></div>
    </>
  );
}

function ArmCells({
  who,
  detail,
  swatch,
  row,
  values,
  muted,
}: {
  who: string;
  detail: string;
  swatch: string;
  row: "rs" | "rf";
  values: { recall: string; precision: string; harness: string; latency: string; pass: string; ok: boolean };
  muted?: boolean;
}) {
  const valueClass = row === "rs" ? "vs" : "vf";
  return (
    <>
      <div className={row}>
        <span className="who" style={muted ? { color: "var(--text-2)" } : undefined}>
          <span className="sw" style={{ background: swatch }} />
          {who} <small>{detail}</small>
        </span>
      </div>
      <div className={row}><span className={valueClass}>{values.recall}<span className="u">%</span></span></div>
      <div className={row}><span className={valueClass}>{values.precision}<span className="u">%</span></span></div>
      <div className={row}><span className={valueClass}>{values.harness}</span></div>
      <div className={row}><span className={valueClass}>{values.latency}<span className="u">s</span></span></div>
      <div className={row}>
        <span className={values.ok ? "chk ok" : "chk no"}>
          <i>{values.ok ? "✓" : "✕"}</i>
          {values.pass}
        </span>
      </div>
    </>
  );
}

function CardRow({ label, savant, fair }: { label: string; savant: string; fair: string }) {
  return (
    <>
      <div className="rs"><span className="lbl">{label}</span></div>
      <div className="rs"><span className="vs" style={{ fontSize: 15 }}>{savant}</span></div>
      <div className="rf"><span className="vf">{fair}</span></div>
    </>
  );
}

function Section({
  section,
  expanded,
  selected,
  onToggle,
  onSelect,
}: {
  section: ClauseSection;
  expanded: boolean;
  selected: string;
  onToggle: () => void;
  onSelect: (id: string) => void;
}) {
  return (
    <div>
      <button type="button" className={expanded ? "sec open" : "sec"} onClick={onToggle}>
        <span>{expanded ? "▾" : "▸"}</span>
        <span>{section.label}</span>
        <span className={section.ghost ? "c ghost" : "c"}>{section.count}</span>
      </button>
      {expanded
        ? section.rows.map((row) => (
            <button
              key={row.id}
              type="button"
              role="option"
              aria-selected={row.id === selected}
              className={row.id === selected ? "cl sel" : "cl"}
              onClick={() => onSelect(row.id)}
            >
              <span className={dotClass(row.status)} />
              <span className="kw" style={row.status === "omission" ? { color: "var(--omission)" } : undefined}>
                {row.keyword}
              </span>
              <span className="tx">{row.text}</span>
            </button>
          ))
        : null}
    </div>
  );
}

function dotClass(status: ClauseStatus): string {
  switch (status) {
    case "ok":
      return "st ok";
    case "omission":
      return "st om";
    case "partial":
      return "st pa";
    default: {
      const neverStatus: never = status;
      return neverStatus;
    }
  }
}

function MappingView({ mapping }: { mapping: ClauseMapping }) {
  return (
    <div className="panel map">
      <div className="ph">
        <span className="lbl">Clause ↔ module mapping</span>
        <span className="pill omit" style={{ height: 19 }}>
          <span className="dot" />
          {mapping.ghost ? "Ghost / omission detected" : "Clause enforced"}
        </span>
        <div className="spacer" />
        <span className="lbl">{mapping.failed ? "conf 0.97 · 3/3 runs agree" : "harness pass"}</span>
      </div>
      <div className="cols">
        <div className="rfc">
          <div className="rh">
            <b>{mapping.heading}</b>
            <span className="lbl">{mapping.note}</span>
          </div>
          <blockquote>
            {mapping.quote.map((part, index) =>
              part.kind === "k" ? <strong key={index}>{part.text}</strong> : <span key={index}>{part.text}</span>,
            )}
          </blockquote>
          <div className="rm">
            <span>expects</span>
            <span>{mapping.expects}</span>
            <span>harness</span>
            <span>{mapping.harness}</span>
          </div>
        </div>
        <div className="link" aria-hidden="true">
          <svg viewBox="0 0 56 260" preserveAspectRatio="none">
            <path
              d="M0 70 C28 70 28 168 56 168"
              stroke="#FF7A45"
              strokeWidth="1.5"
              strokeDasharray="4 4"
              fill="none"
            />
            <circle cx="0" cy="70" r="3.5" fill="#A98BFF" />
            <circle cx="56" cy="168" r="3.5" fill="#FF7A45" />
          </svg>
        </div>
        <div className="src">
          <div className="fh">
            <span className="file">{mapping.file}</span>
            <span>· {mapping.symbol}</span>
            <div className="spacer" />
            <span>{mapping.span}</span>
          </div>
          {mapping.before.map((row) => (
            <CodeRow key={row.n} line={row} />
          ))}
          {mapping.ghost ? (
            <div className="ghost" aria-label="Expected guard. This block is not source code.">
              <span className="gt">GHOST · EXPECTED GUARD ABSENT</span>
              {mapping.ghost.lines.map((text) => (
                <div key={text} className="gl">
                  {text}
                </div>
              ))}
              <div className="gn">{mapping.ghost.note}</div>
            </div>
          ) : null}
          {mapping.after.map((row) => (
            <CodeRow key={row.n} line={row} />
          ))}
        </div>
      </div>
      <div className={mapping.failed ? "vstrip" : "vstrip pass"}>
        <div className="term">
          <span className="p">$ </span>
          {mapping.command}
          {"\n"}
          {mapping.failed ? (
            <>
              <span className="x">✕ </span>
              6.4/2: Sends a RST_STREAM frame on an idle stream <span className="d">expected</span> GOAWAY
              PROTOCOL_ERROR <span className="d">actual</span> <span className="x">Timeout</span>
            </>
          ) : (
            <span>pass</span>
          )}
        </div>
        <div className="vres">
          <span className="vbig">{mapping.verdict}</span>
          <span className="lbl">tls-anvil · n/a (TLS clauses only)</span>
        </div>
      </div>
    </div>
  );
}

function CodeRow({ line }: { line: CodeLine }) {
  return (
    <div className="cl2">
      <span className="ln">{line.n}</span>
      <span>
        {line.tokens.map((token, index) => (
          <span key={`${line.n}-${index}`} className={token.kind}>
            {token.text}
          </span>
        ))}
      </span>
    </div>
  );
}

function SearchIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
      <circle cx="5" cy="5" r="3.6" stroke="currentColor" fill="none" strokeWidth="1.3" />
      <path d="M8 8l3 3" stroke="currentColor" strokeWidth="1.3" />
    </svg>
  );
}
