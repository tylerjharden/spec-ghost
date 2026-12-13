"use client";

import { useLayoutEffect, useState } from "react";
import { motion, useReducedMotion } from "motion/react";

import { reduced, specGhost } from "@/motion/motion";

type Curve = { d: string; x: number; y: number };

export function TetherLayer({
  pinId,
  revealed,
  active,
}: {
  pinId: string;
  revealed: boolean;
  active: boolean;
}) {
  const reduce = useReducedMotion();
  const [curve, setCurve] = useState<Curve | null>(null);

  useLayoutEffect(() => {
    const root = document.querySelector(".grid");
    if (!root) {
      return;
    }
    const measure = () => {
      const pin = root.querySelector(`[data-pin="${pinId}"] .dot`);
      const hole = root.querySelector("[data-tether-end]");
      if (!(pin instanceof HTMLElement) || !(hole instanceof HTMLElement)) {
        setCurve(null);
        return;
      }
      const box = root.getBoundingClientRect();
      const from = pin.getBoundingClientRect();
      const to = hole.getBoundingClientRect();
      const x1 = from.left + from.width / 2 - box.left;
      const y1 = from.top + from.height / 2 - box.top;
      const x2 = to.left - 8 - box.left;
      const y2 = to.top + to.height / 2 - box.top;
      const d = `M ${x1} ${y1} C ${x1 + 56} ${y1}, ${x1 + 24} ${y2 - 8}, ${x2} ${y2}`;
      setCurve({ d, x: x2, y: y2 });
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(root);
    window.addEventListener("resize", measure);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, [pinId, revealed]);

  if (!curve || !active) {
    return null;
  }
  const draw = reduce ? reduced(specGhost.tautTether) : specGhost.ghostSearch;
  return (
    <svg className="teth" aria-hidden="true">
      <defs>
        <linearGradient id="tg" x1="0" x2="1">
          <stop offset="0" stopColor="#A98BFF" />
          <stop offset="1" stopColor="#FF7A45" />
        </linearGradient>
      </defs>
      <motion.g
        animate={reduce || !revealed ? { y: 0, rotate: 0 } : { y: 14, rotate: 2 }}
        transition={reduce ? { duration: 0 } : specGhost.slack}
      >
        <motion.path
          d={curve.d}
          stroke="url(#tg)"
          strokeWidth="2"
          fill="none"
          variants={revealed ? specGhost.tautTether : draw}
          initial="hidden"
          animate={revealed ? "show" : "search"}
        />
        <path
          d={`M ${curve.x} ${curve.y} l -9 -6 M ${curve.x} ${curve.y} l -10 1 M ${curve.x} ${curve.y} l -7 7`}
          stroke="#FF7A45"
          strokeWidth="1.2"
        />
      </motion.g>
    </svg>
  );
}
