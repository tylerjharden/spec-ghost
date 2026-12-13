import benchmark from "../data/benchmark.json";
import { XrayScreen } from "../components/xray/XrayScreen";

export default function Page() {
  return <XrayScreen summary={benchmark} />;
}
