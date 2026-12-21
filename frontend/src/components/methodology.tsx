import type { Benchmark } from "@/lib/api";

export function Methodology({ benchmark }: { benchmark: Benchmark }) {
  return <details className="disclosure">
    <summary>Benchmark methodology</summary>
    <div className="methodology">
      <dl>
        <div><dt>Eligibility</dt><dd>Peers share the exact SIC code and accounting dates. The comparison uses valid statements from businesses with similar turnover.</dd></div>
        <div><dt>Minimum cohort</dt><dd>The policy requires at least {benchmark.minimum_peer_count} eligible peers. Turnover ranges can widen within the same SIC code.</dd></div>
        <div><dt>Unified benchmark</dt><dd>When full expense attribution is available, the EBITDA margin and every expense ratio use the same complete P&amp;L cohort.</dd></div>
        <div><dt>Mean and median</dt><dd>The mean averages company ratios. The median is the middle observation and may be used when the mean is sensitive to unusual observations.</dd></div>
        <div><dt>Synthetic data</dt><dd>These fictional figures demonstrate the workflow. Peer aggregates do not establish causation, representativeness or achievable savings.</dd></div>
      </dl>
    </div>
  </details>;
}
