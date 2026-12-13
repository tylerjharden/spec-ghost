import type { ComponentProps } from "react";

import benchmark from "../data/benchmark.json";
import { XrayScreen } from "../components/xray/XrayScreen";

// The JSON import types fair_rag as string; the viewer narrows it to missed | caught.
type Summary = ComponentProps<typeof XrayScreen>["summary"];

export default function Page() {
  return <XrayScreen summary={benchmark as Summary} />;
}
