"use client";

import type { ReactNode } from "react";
import { motion, useReducedMotion } from "motion/react";

import { ScrollArea } from "@/components/ui/scroll-area";
import type { GhostCase } from "@/data/cases";
import { duration, reduced, specGhost } from "@/motion/motion";

export function XrayFilm({
  item,
  revealed,
  hero,
  children,
}: {
  item: GhostCase;
  revealed: boolean;
  hero: boolean;
  children?: ReactNode;
}) {
  const reduce = useReducedMotion();
  const film = reduce ? reduced(specGhost.film) : specGhost.film;
  const lines = reduce ? reduced(specGhost.codeLines) : specGhost.codeLines;
  const scan = !reduce && !hero && revealed;
  return (
    <motion.article
      className="film"
      variants={film}
      initial={hero || reduce ? "show" : "hidden"}
      animate="show"
    >
      <header className="fhd">
        <b>{item.repo}</b>
        <span>{item.symbol}</span>
        <span className="sp" />
        <span>pre-fix {item.preFix} · radiograph</span>
      </header>
      <ScrollArea className="film-scroll">
        <motion.div className="code" variants={lines} initial="hidden" animate="show">
          {item.upper.map((line, index) => (
            <Line key={`${item.id}-u-${index}`} n={line.n} text={line.text} tone={line.tone} />
          ))}
        </motion.div>
        {revealed ? (
          <div className="void" data-void>
            {scan ? (
              <motion.div
                className="scan"
                animate={specGhost.scan.animate}
                transition={specGhost.scan.transition}
              />
            ) : (
              <div className="scan scan-still" />
            )}
            <pre className="sil" aria-hidden="true">
              {item.guard.join("\n")}
            </pre>
            <p className="sr-only">
              Expected guard absent. {item.clause} {item.evidence}.
            </p>
            <span className="vt">VOID · EXPECTED GUARD ABSENT</span>
            <span className="tether-end" data-tether-end>
              TETHER UNANCHORED
            </span>
            <span className="vb">{item.evidence}</span>
          </div>
        ) : null}
        <motion.div className="code" layout={!reduce} transition={{ duration: reduce ? 0 : duration.base }}>
          {item.lower.map((line, index) => (
            <Line key={`${item.id}-l-${index}`} n={line.n} text={line.text} tone={line.tone} />
          ))}
        </motion.div>
      </ScrollArea>
      {children}
    </motion.article>
  );
}

function Line({ n, text, tone }: { n: string; text: string; tone?: "kw" | "note" | "pass" }) {
  return (
    <div className="ln">
      <span className="n">{n}</span>
      <span className={tone ?? ""}>{text}</span>
    </div>
  );
}
