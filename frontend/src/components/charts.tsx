import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Attribution, Benchmark } from "@/lib/api";
import { categoryNames, points, ratio, shortCategories } from "@/lib/format";

const ink = "#20364c";
const teal = "#087b70";
const amber = "#af661e";
const grid = "#e6edf0";

export function MarginComparison({ benchmark }: { benchmark: Benchmark }) {
  const data = [{ name: "Your margin", margin: Number(benchmark.customer_margin) }];
  if (benchmark.benchmark_margin !== null) data.push({ name: "Peer benchmark", margin: Number(benchmark.benchmark_margin) });

  if (benchmark.customer_margin === null) return null;
  const lower = Math.min(0, ...data.map((item) => item.margin));
  const upper = Math.max(0, ...data.map((item) => item.margin));
  return <figure className="comparison-figure">
    <figcaption className="sr-only">
      Your margin is {ratio(benchmark.customer_margin)}. Peer benchmark {benchmark.benchmark_margin === null ? "unavailable" : ratio(benchmark.benchmark_margin)}.
    </figcaption>
    <div className="comparison-chart">
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <BarChart data={data} layout="vertical" margin={{ top: 6, right: 24, bottom: 0, left: 0 }}>
          <CartesianGrid horizontal={false} stroke={grid} strokeDasharray="3 3" />
          <XAxis type="number" domain={[lower, upper || (lower === 0 ? 0.01 : 0)]} tickFormatter={(value: number) => `${Number((value * 100).toFixed(2))}%`}
            tick={{ fontSize: 11, fill: "#536579" }} axisLine={false} tickLine={false} minTickGap={24} />
          <YAxis type="category" dataKey="name" width={96} tick={{ fontSize: 11, fill: "#44566c" }} axisLine={false} tickLine={false} />
          <ReferenceLine x={0} stroke="#8a9ca9" />
          <Tooltip formatter={(value) => ratio(Number(value))} cursor={{ fill: "#edf5f5" }} />
          <Bar dataKey="margin" name="EBITDA margin" barSize={18} radius={3} isAnimationActive={false}>
            {data.map((item, index) => <Cell key={item.name} fill={index === 0 ? teal : ink} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  </figure>;
}

function range(start: string | number, end: string | number) {
  return [Math.min(Number(start), Number(end)), Math.max(Number(start), Number(end))];
}

export function Waterfall({ attribution }: { attribution: Attribution }) {
  const movements = attribution.waterfall.map((step) => ({
    name: categoryNames[step.category_id] ?? step.category_id,
    shortName: shortCategories[step.category_id] ?? step.category_id,
    range: range(step.start_margin, step.end_margin),
    description: points(step.contribution),
    fill: Number(step.contribution) > 0 ? amber : Number(step.contribution) < 0 ? teal : "#9aadb8",
  }));
  const data = [
    { name: "Your EBITDA margin", shortName: "Your margin", range: range(0, attribution.customer_margin), description: ratio(attribution.customer_margin), fill: ink },
    ...movements,
    { name: "Peer EBITDA benchmark", shortName: "Peer margin", range: range(0, attribution.peer_margin), description: ratio(attribution.peer_margin), fill: ink },
  ];
  return <>
    <figure className="waterfall-figure" aria-label="Profitability waterfall">
      <figcaption className="chart-key">
        <span><i className="dot amber" /> Above-peer expense</span>
        <span><i className="dot teal" /> Below-peer expense</span>
        <span><i className="dot navy" /> EBITDA margin</span>
      </figcaption>
      <div className="waterfall-chart">
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          <BarChart data={data} layout="vertical" margin={{ top: 8, right: 32, bottom: 6, left: 0 }}>
            <CartesianGrid horizontal={false} stroke={grid} strokeDasharray="3 3" />
            <XAxis type="number" domain={["auto", "auto"]} tickFormatter={(value: number) => `${Number((value * 100).toFixed(2))}%`}
              tick={{ fontSize: 11, fill: "#536579" }} axisLine={false} tickLine={false} minTickGap={20} />
            <YAxis type="category" dataKey="shortName" width={95} tick={{ fontSize: 11, fill: "#44566c" }} axisLine={false} tickLine={false} />
            <ReferenceLine x={0} stroke="#8a9ca9" />
            <Tooltip content={({ active, payload }) => {
              const item = payload?.[0]?.payload as (typeof data)[number] | undefined;
              return active && item ? <div className="chart-tooltip"><strong>{item.name}</strong><span>{item.description}</span></div> : null;
            }} cursor={{ fill: "#edf5f5" }} />
            <Bar dataKey="range" name="Margin contribution" barSize={15} radius={2} isAnimationActive={false}>
              {data.map((item) => <Cell key={item.name} fill={item.fill} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </figure>
    <details className="disclosure">
      <summary>View waterfall as a table</summary>
      <div className="table-wrap">
        <table className="data-table waterfall-table">
          <caption className="sr-only">Waterfall steps in reconciliation order</caption>
          <thead><tr><th scope="col">Step</th><th scope="col">Starting margin</th><th scope="col">Contribution</th><th scope="col">Ending margin</th></tr></thead>
          <tbody>
            <tr><th scope="row">Your EBITDA margin</th><td>—</td><td>—</td><td>{ratio(attribution.customer_margin)}</td></tr>
            {attribution.waterfall.map((step) => <tr key={step.category_id}>
              <th scope="row">{categoryNames[step.category_id] ?? step.category_id}</th>
              <td>{ratio(step.start_margin)}</td><td>{points(step.contribution)}</td><td>{ratio(step.end_margin)}</td>
            </tr>)}
            <tr><th scope="row">Peer EBITDA benchmark</th><td>—</td><td>—</td><td>{ratio(attribution.peer_margin)}</td></tr>
          </tbody>
        </table>
      </div>
    </details>
  </>;
}
