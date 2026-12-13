import benchmark from "../data/benchmark.json";
import { Matrix } from "../components/Matrix";

export default function Page() {
  return <Matrix corpusStatus={benchmark.corpus_status} />;
}
