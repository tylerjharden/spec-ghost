import type { ClauseSection, ClauseStatus } from "./types";

export interface ClauseFilter {
  query: string;
  enabled: Record<ClauseStatus, boolean>;
}

export function filterSections(sections: ClauseSection[], filter: ClauseFilter): ClauseSection[] {
  const query = filter.query.trim().toLowerCase();
  const sectionQuery = query.match(/§\s*([0-9.]+)/)?.[1] ?? "";
  const wantsMustNot = query.includes("must not");
  const wantsMust = query.includes("must") && !wantsMustNot;
  const words = query
    .replace(/§\s*[0-9.]+/g, " ")
    .replace(/\bmust not\b/g, " ")
    .replace(/\bmust\b/g, " ")
    .split(/[^a-z0-9]+/)
    .filter((word) => word.length > 1);

  return sections
    .map((section) => {
      if (sectionQuery && !section.id.startsWith(sectionQuery) && section.id !== sectionQuery) {
        const rows = section.rows.filter((row) => row.text.toLowerCase().includes(query));
        return { ...section, rows };
      }
      const rows = section.rows.filter((row) => {
        if (!filter.enabled[row.status]) {
          return false;
        }
        if (wantsMustNot && row.keyword !== "MUST NOT") {
          return false;
        }
        if (wantsMust && row.keyword !== "MUST") {
          return false;
        }
        const haystack = `${row.keyword} ${row.text}`.toLowerCase();
        return words.every((word) => haystack.includes(word));
      });
      return { ...section, rows };
    })
    .filter((section) => section.rows.length > 0 || (sectionQuery !== "" && section.id.startsWith(sectionQuery)));
}

export function visibleRows(sections: ClauseSection[]): string[] {
  return sections.flatMap((section) => section.rows.map((row) => row.id));
}

export function showFixtureBadge(status: string): boolean {
  return status !== "ready";
}
