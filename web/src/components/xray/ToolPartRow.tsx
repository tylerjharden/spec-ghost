"use client";

import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Item, ItemContent, ItemMedia, ItemTitle } from "@/components/ui/item";
import { toolState, type ToolState } from "@/motion/motion";

export function ToolPartRow({
  name,
  summary,
  state,
  detail,
}: {
  name: string;
  summary: string;
  state: ToolState | "streaming";
  detail: string;
}) {
  const visual = state === "streaming" ? toolState["input-streaming"] : toolState[state];
  return (
    <Collapsible className="part-wrap">
      <Item className="part" size="sm" variant="default">
        <ItemMedia className={`ic ${visual.icon}`}>
          {visual.icon === "check" ? "✓" : visual.icon === "x" ? "✕" : visual.icon === "spinner" ? "•" : ""}
        </ItemMedia>
        <ItemTitle className="tn">{name}</ItemTitle>
        <ItemContent className="tx">
          <CollapsibleTrigger className="tx-btn">
            <code>{summary}</code>
          </CollapsibleTrigger>
        </ItemContent>
        <span className={`sx ${visual.icon}`}>{visual.label}</span>
      </Item>
      <CollapsibleContent className="part-json">
        <pre>{detail}</pre>
      </CollapsibleContent>
    </Collapsible>
  );
}
