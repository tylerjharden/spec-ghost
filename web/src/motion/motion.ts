// SubQ Contextmaxxing v2 · motion tokens for motion/react (Framer Motion)
// npm i motion   ·   import { motion, AnimatePresence, useReducedMotion } from "motion/react";
// Rule: animate transform + opacity only. Layout moves use layout / layoutId (FLIP, transform-based).
import type { Transition, Variants } from "motion/react";

export const duration = {
  instant: 0, micro: 0.12, short: 0.2, base: 0.32, long: 0.56, reveal: 0.9, scan: 2.4,
} as const; // seconds (motion uses seconds)

export const stagger = { tight: 0.024, base: 0.048, loose: 0.09, tokenTick: 0.016 } as const;

export const ease = {
  out: [0.22, 1, 0.36, 1],
  outExpo: [0.16, 1, 0.3, 1],
  inOut: [0.65, 0, 0.35, 1],
  in: [0.55, 0, 1, 0.45],
  snap: [0.2, 0.9, 0.1, 1],
} as const satisfies Record<string, readonly [number, number, number, number]>;

export const spring = {
  snappy: { type: "spring", stiffness: 520, damping: 38, mass: 0.8 },
  settle: { type: "spring", stiffness: 320, damping: 32, mass: 1 },
  layout: { type: "spring", stiffness: 400, damping: 40, mass: 1 },
  tether: { type: "spring", stiffness: 180, damping: 12, mass: 0.9 }, // visible wobble, SpecGhost slack
  drift:  { type: "spring", stiffness: 110, damping: 22, mass: 1.2 }, // slow float, Restatement Radar scrap
} as const satisfies Record<string, Transition>;

export const t = {
  enter: { duration: duration.base, ease: ease.out } as Transition,
  exit: { duration: duration.short, ease: ease.in } as Transition,
  draw: { duration: duration.long, ease: ease.outExpo } as Transition,
  reveal: { duration: duration.reveal, ease: ease.outExpo } as Transition,
  scrub: { duration: duration.long, ease: ease.inOut } as Transition,
  chip: { duration: duration.short, ease: ease.snap } as Transition,
};

/** Reduced motion: opacity only, instant. Use: const v = useReducedMotion() ? reduced(variants) : variants */
export const reduced = (v: Variants): Variants =>
  Object.fromEntries(Object.entries(v).map(([k, s]) => {
    const o = typeof s === "object" && s && "opacity" in s ? { opacity: (s as any).opacity } : {};
    return [k, { ...o, transition: { duration: 0 } }];
  }));

/* ---------- shared variants ---------- */
export const fadeUp: Variants = {
  hidden: { opacity: 0, y: 8 },
  show: { opacity: 1, y: 0, transition: t.enter },
  exit: { opacity: 0, y: -4, transition: t.exit },
};
export const list = (each: number = stagger.base, delay = 0): Variants => ({
  hidden: {}, show: { transition: { staggerChildren: each, delayChildren: delay } },
});
export const row: Variants = { hidden: { opacity: 0, y: 6 }, show: { opacity: 1, y: 0, transition: { duration: duration.short, ease: ease.out } } };
export const pop: Variants = { hidden: { opacity: 0, scale: 0.96 }, show: { opacity: 1, scale: 1, transition: spring.snappy } };
export const draw: Variants = { hidden: { pathLength: 0, opacity: 0 }, show: { pathLength: 1, opacity: 1, transition: t.draw } };
export const revealDraw: Variants = { hidden: { pathLength: 0 }, show: { pathLength: 1, transition: t.reveal } };
export const scaleXIn: Variants = { hidden: { scaleX: 0, originX: 0 }, show: { scaleX: 1, transition: t.draw } };

/* ---------- AI SDK tool-part state visuals ---------- */
export type ToolState = "input-streaming" | "input-available" | "output-available" | "output-error";
export const toolState: Record<ToolState, { label: string; color: string; icon: "shimmer" | "spinner" | "check" | "x" }> = {
  "input-streaming": { label: "streaming", color: "var(--state-streaming)", icon: "shimmer" },
  "input-available": { label: "running", color: "var(--state-available)", icon: "spinner" },
  "output-available": { label: "output", color: "var(--state-output)", icon: "check" },
  "output-error": { label: "error", color: "var(--state-error)", icon: "x" },
};
export const stateSwap: Transition = t.chip; // icon + label crossfade via AnimatePresence mode="popLayout"

/* ---------- per-demo choreography ---------- */
export const bisectZero = {
  tapeFrames: list(stagger.tight, 0.08),
  tapeFrame: { hidden: { opacity: 0, scaleY: 0.6 }, show: { opacity: 1, scaleY: 1, transition: spring.snappy } } as Variants,
  bisectCut: scaleXIn, // originX set to 0.5 on each cut
  playhead: spring.layout, // animate x
  thread: revealDraw, // at 4.1 s, after git_bisect part reaches output-available
  inspectorLayoutId: (sha: string) => `frame-${sha}`,
};
export const restatementRadar = {
  frontSheet: { hidden: { opacity: 0, y: 24 }, show: { opacity: 1, y: 0, transition: spring.settle } } as Variants,
  backSheets: list(stagger.loose, 0.5),
  backSheet: { hidden: { opacity: 0, y: 40 }, show: { opacity: 1, y: 0, transition: spring.settle } } as Variants,
  scrap: { rest: { x: 0, y: 0, rotate: -1 }, drift: { x: 180, y: -40, rotate: -3.5, transition: spring.drift } } as Variants,
  residueStrike: scaleXIn,
  cutoffBlade: scaleXIn,
};
export const specGhost = {
  film: { hidden: { opacity: 0, scale: 1.01 }, show: { opacity: 1, scale: 1, transition: { duration: duration.long, ease: ease.out } } } as Variants,
  codeLines: list(stagger.tight),
  tautTether: draw,
  anchor: pop,
  ghostSearch: { hidden: { pathLength: 0 }, search: { pathLength: 0.55, transition: { duration: duration.reveal, ease: ease.inOut } } } as Variants,
  slack: spring.tether, // animate the path's control-point group via transform (y, rotate), not d
  splitLower: spring.layout, // lower code block uses layout; void uses scaleY with originY 0
  scan: { animate: { y: [0, 68, 0] }, transition: { duration: duration.scan, ease: "linear" as const, repeat: Infinity } },
};
