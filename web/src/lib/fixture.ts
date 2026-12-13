export const SAMPLE_TAG = "[sample fixture]";

export function showFixtureBadge(corpusStatus: string): boolean {
  return corpusStatus !== "ready";
}
