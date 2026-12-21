import { lazy, Suspense, type ReactNode } from "react";
import { ArrowDownRight, ArrowRight, ArrowUpRight, ChartNoAxesColumn, CircleDollarSign, Percent, Scale } from "lucide-react";
import type { Attribution, Benchmark, Expense, Profile } from "@/lib/api";
import { money, periodLabel, points, ratio, reliabilityNames, tolerance } from "@/lib/format";
import { Limitations, Loading, PageHeading, Panel, RequestError, Unavailable } from "@/components/common";
import { Card } from "@/components/ui/card";
import { Methodology } from "@/components/methodology";

const MarginComparison = lazy(() => import("@/components/charts").then((module) => ({ default: module.MarginComparison })));

interface Props {
  profile: Profile;
  benchmark: Benchmark;
  attribution: Attribution | null;
  expenses?: Expense[] | null;
  expenseLoading: boolean;
  expenseError: boolean;
  retryExpenses: () => void;
  insight?: ReactNode;
}

export function Overview({ profile, benchmark, attribution, expenses, expenseLoading, expenseError, retryExpenses, insight }: Props) {
  const gap = benchmark.margin_gap;
  const hasBenchmark = benchmark.benchmark_margin !== null;
  const position = gap === null ? null : Number(gap) > 0 ? "Below benchmark" : Number(gap) < 0 ? "Above benchmark" : "In line with benchmark";
  const metrics = [
    { label: "Annual turnover", value: money(benchmark.customer_turnover, true), icon: CircleDollarSign },
    { label: "Reported EBITDA", value: money(benchmark.customer_ebitda, true), icon: ChartNoAxesColumn },
    { label: "Your EBITDA margin", value: ratio(benchmark.customer_margin), icon: Percent },
    { label: "Peer EBITDA benchmark", value: hasBenchmark ? ratio(benchmark.benchmark_margin) : "Unavailable", icon: Scale },
  ];
  const above = expenses?.filter((row) => Number(row.contribution) > 0).slice(0, 2) ?? [];
  const below = expenses?.filter((row) => Number(row.contribution) < 0).slice(0, 2) ?? [];
  return <>
    <PageHeading title="Profitability overview">Compare your performance with businesses of a similar size.</PageHeading>
    <section className="metric-grid" aria-label="Financial summary">
      {metrics.map(({ label, value, icon: Icon }) => <Card key={label} className="metric-card">
        <span className="metric-icon"><Icon size={17} aria-hidden="true" /></span>
        <div><p>{label}</p><strong>{value}</strong></div>
      </Card>)}
    </section>
    <div className="overview-grid">
      <Panel title="EBITDA margin comparison" description={periodLabel(benchmark)} className="comparison-panel">
        {hasBenchmark ? <>
          <div className="comparison-values">
            <div><span>Your margin</span><strong>{ratio(benchmark.customer_margin)}</strong></div>
            <div><span>Peer benchmark</span><strong>{ratio(benchmark.benchmark_margin)}</strong></div>
            {position && <span className={`status-pill ${Number(gap) > 0 ? "amber" : "teal"}`}>{position}</span>}
          </div>
          <Suspense fallback={<Loading label="Loading margin chart…" />}><MarginComparison benchmark={benchmark} /></Suspense>
          <dl className="gap-strip">
            <div><dt>Margin gap <small>Peer minus your margin</small></dt><dd>{points(gap)}</dd></div>
            {attribution && <div><dt>Value of the margin difference <small>At your turnover</small></dt><dd>{money(attribution.monetary_equivalent)}</dd></div>}
          </dl>
          {benchmark.limitations.includes("MEAN_SENSITIVITY_MODERATE") && <p className="qualification">The peer average has moderate sensitivity to unusual observations.</p>}
        </> : <div className="inline-empty">
          <strong>Peer benchmark unavailable</strong>
          <Limitations codes={benchmark.limitations} />
          <p>Your reported financial metrics are shown above.</p>
        </div>}
      </Panel>
      <div className="overview-insight-column">{insight}</div>
    </div>
    {attribution ? <Panel title="Expense drivers" description="Impact on the margin difference, in percentage points.">
      {expenseLoading && !expenses && <Loading label="Loading expense comparisons…" />}
      {expenseError && <RequestError retry={retryExpenses} label="Expense comparisons could not be loaded." />}
      {expenses && <div className="driver-grid">
        <DriverList title="Above peer ratio" rows={above} direction="above" />
        <DriverList title="Below peer ratio" rows={below} direction="below" />
      </div>}
      <a className="text-link panel-link" href="#expenses">Explore expense benchmarking <ArrowRight size={15} aria-hidden="true" /></a>
    </Panel> : <Unavailable title="Expense attribution unavailable" link="#business">
      <Limitations codes={benchmark.limitations} />
    </Unavailable>}
    <Panel title="Benchmark context" className="context-panel">
      <details className="disclosure overview-method"><summary>How the comparison was made</summary>
        <dl className="fact-list">
          <div><dt>Business activity</dt><dd>{profile.company.industry}<small>SIC {profile.company.sic_code}</small></dd></div>
          <div><dt>Accounting periods</dt><dd>{hasBenchmark ? "Exact dates matched" : "Exact dates required"}</dd></div>
          {benchmark.peer_count !== null && <div><dt>Eligible peers</dt><dd>{benchmark.peer_count}</dd></div>}
          {benchmark.selected_turnover_tolerance !== null && <div><dt>Turnover range</dt><dd>±{tolerance(benchmark.selected_turnover_tolerance)}</dd></div>}
          {benchmark.selected_method && <div><dt>Benchmark method</dt><dd>{benchmark.selected_method === "median" ? "Median" : "Peer average"}</dd></div>}
          <div><dt>Reliability</dt><dd>{reliabilityNames[benchmark.reliability] ?? "Unavailable"}</dd></div>
        </dl>
        <Methodology benchmark={benchmark} />
      </details>
    </Panel>
  </>;
}

function DriverList({ title, rows, direction }: { title: string; rows: Expense[]; direction: "above" | "below" }) {
  const Icon = direction === "above" ? ArrowUpRight : ArrowDownRight;
  return <div className="driver-list"><h3><Icon className={direction === "above" ? "amber-text" : "teal-text"} size={16} aria-hidden="true" /> {title}</h3>
    {rows.length ? <ul>{rows.map((row) => <li key={row.category_id}><span>{row.display_name}</span>
      <strong className={direction === "above" ? "amber-text" : "teal-text"}>{points(row.contribution)}</strong></li>)}</ul>
      : <p>No categories in this group.</p>}
  </div>;
}
