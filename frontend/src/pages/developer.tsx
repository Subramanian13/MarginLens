import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiBaseUrl } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { Loading, Panel } from "@/components/common";
import { Activity, LockKeyhole, RotateCw } from "lucide-react";

export const developerEnabled = import.meta.env.VITE_DEVELOPER_VIEW === "true";
type Counts = Record<string, number>;
type Rate = { numerator: number; denominator: number; value: number | null };
type Trace = {
  request_id: string; started_at: string; request_type: string; company_id: string | null; statement_id: string | null;
  outcome: string; model: string | null; reviewer_model: string | null; failure_category: string | null;
  duration_ms: number; generation_ms: number | null; review_ms: number | null; correction_ms: number | null; tool_ms: number | null;
  generation_rounds: number; provider_calls: number; usage_reports: number;
  input_tokens: number | null; cached_input_tokens: number | null; output_tokens: number | null; estimated_cost_usd: string | null;
  initial_validation: string | null; final_validation: string | null; semantic_review: string | null; review_stages?: string[];
  correction_outcome: string | null; memory_outcome: string | null; memory_items: number | null;
  tools: { name: string; outcome: string }[];
};
type Report = {
  days: number; truncated: boolean; requests: Trace[];
  metrics: {
    total_ai_requests: number; provider_calls: number; usage_reports: number; outcomes: Counts;
    initial_validation: Rate; correction_rate: Rate; correction_recovery: Rate; semantic_review: Counts;
    p50_ms: number | null; p95_ms: number | null; input_tokens: number | null; output_tokens: number | null; cached_input_tokens: number | null;
    estimated_total_usd: string | null; estimated_per_completed_usd: string | null;
    priced_completed_requests: number; completed_requests: number;
    tools: { name: string; outcome: string; count: number }[];
    memory: { request_type: string; outcome: string; count: number }[];
  };
};
const outcomeNames: Record<string, string> = {
  answered: "Released explanation", supported_limitation: "Supported limitation", refused: "Refusal",
  withheld: "Withheld response", technical_failure: "Technical failure",
  memory_completed: "Memory operation completed", memory_conflict: "Memory operation declined",
};
const requestNames: Record<string, string> = {
  overview: "Overview", expense: "Expense", investigation: "Investigation", memory_extraction: "Memory proposal",
  memory_confirm: "Memory confirmation", memory_reject: "Memory rejection", memory_correct: "Memory correction",
  memory_withdraw: "Memory withdrawal",
};
const number = new Intl.NumberFormat("en-GB");
const formatNumber = (value: number | null) => value === null ? "—" : number.format(value);
const seconds = (value: number | null) => value === null ? "—" : `${(value / 1000).toFixed(2)} s`;
const usd = (value: string | null) => value === null ? "—" : `$${Number(value).toFixed(4)}`;
const rateDisplay = (value: Rate) => value.value === null ? "—" : `${(value.value * 100).toFixed(1)}% (${value.numerator}/${value.denominator})`;
const label = (value: string | null) => value?.replaceAll("_", " ") ?? "—";
const timestamp = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "medium", timeZone: "UTC" });

type Filters = { days: string; outcome: string; request_type: string; model: string };
const defaultFilters = { days: "7", outcome: "", request_type: "", model: "" };

export default function Developer() {
  const [access, setAccess] = useState("");
  const [draft, setDraft] = useState("");
  if (!developerEnabled) return <main className="developer-view"><h1>Page unavailable</h1><a href="/">Return to MarginLens</a></main>;
  return <main className="developer-view">
    <header className="developer-heading"><div><p><Activity size={17} aria-hidden="true" /> MarginLens developer tools</p>
      <h1>Request observability</h1><p>Runtime metrics for the synthetic demo.</p></div>
      {access && <button type="button" className="button secondary" onClick={() => setAccess("")}>Lock view</button>}
    </header>
    {!access ? <Panel title="Developer access">
      <form className="developer-access" onSubmit={(event) => { event.preventDefault(); setAccess(draft.trim()); setDraft(""); }}>
        <label>Access token<input type="password" aria-label="Access token" autoComplete="off" value={draft}
          onChange={(event) => setDraft(event.target.value)} required /></label>
        <button className="button primary" disabled={!draft.trim()}><LockKeyhole size={15} aria-hidden="true" /> Open dashboard</button>
      </form>
    </Panel> : <RuntimeReport access={access} />}
  </main>;
}

function RuntimeReport({ access }: { access: string }) {
  const [filters, setFilters] = useState(defaultFilters);
  const [error, setError] = useState<number>();
  const [activeId, setActiveId] = useState<string>();
  const [modelText, setModelText] = useState("");
  const params = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  const result = useResource(params.toString(), async (signal) => {
    const response = await fetch(`${apiBaseUrl}/api/v1/developer/requests?${params}`, {
      cache: "no-store", headers: { Authorization: `Bearer ${access}` },
      signal: AbortSignal.any([signal, AbortSignal.timeout(10000)]),
    });
    if (!response.ok) {
      if (!signal.aborted) setError(response.status);
      throw new Error("Developer request unavailable");
    }
    if (!signal.aborted) setError(undefined);
    return response.json() as Promise<Report>;
  });

  const all = result.data;
  const active = all?.requests.find((row) => row.request_id === activeId);
  const metrics = all?.metrics;
  const chart = Object.entries(metrics?.outcomes ?? {}).map(([outcome, count]) => ({
    name: outcomeNames[outcome] ?? label(outcome), count,
  }));
  function filter(name: keyof Filters, value: string) {
    setActiveId(undefined);
    setFilters((current) => ({ ...current, [name]: value }));
  }
  return <>
    <form className="developer-filters" onSubmit={(event) => { event.preventDefault(); filter("model", modelText.trim()); }}>
      <label>Period<select value={filters.days} onChange={(event) => filter("days", event.target.value)}>
        <option value="1">Last 24 hours</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option>
      </select></label>
      <label>Outcome<select value={filters.outcome} onChange={(event) => filter("outcome", event.target.value)}>
        <option value="">All outcomes</option>{Object.entries(outcomeNames).map(([value, title]) => <option key={value} value={value}>{title}</option>)}
      </select></label>
      <label>Request type<select value={filters.request_type} onChange={(event) => filter("request_type", event.target.value)}>
        <option value="">All request types</option>{Object.entries(requestNames).map(([value, title]) => <option key={value} value={value}>{title}</option>)}
      </select></label>
      <label>Configured model<input value={modelText} onChange={(event) => setModelText(event.target.value)} placeholder="Any model" maxLength={120} /></label>
      <button type="submit" className="button secondary">Apply model</button>
      <button type="button" className="button secondary" onClick={result.retry}><RotateCw size={15} aria-hidden="true" /> Refresh</button>
    </form>
    {result.loading && !all && <Loading label="Loading request metrics…" />}
    {result.error && <p className="ai-note" role="alert">{error === 401 ? "Access token rejected. Lock the view and enter the configured token." :
      error === 404 ? "Developer observability is disabled or has no configured access token." :
      "Metrics are unavailable. Check the backend and migration, then refresh."}</p>}
    {metrics && all && <>
      {all.truncated && <p className="ai-note" role="status">Showing the latest 5,000 matching requests.</p>}
      <div className="developer-metrics">
        <Panel title="Traffic"><Facts rows={[
          ["AI requests", formatNumber(metrics.total_ai_requests)], ["Provider calls", formatNumber(metrics.provider_calls)],
          ["Provider usage reports", formatNumber(metrics.usage_reports)],
          ["Released explanations", formatNumber(metrics.outcomes.answered ?? 0)],
          ["Supported limitations", formatNumber(metrics.outcomes.supported_limitation ?? 0)],
          ["Refusals", formatNumber(metrics.outcomes.refused ?? 0)],
          ["Withheld", formatNumber(metrics.outcomes.withheld ?? 0)],
          ["Technical failures", formatNumber(metrics.outcomes.technical_failure ?? 0)],
        ]} /></Panel>
        <Panel title="Validation and latency"><Facts rows={[
          ["Initial validation passed", rateDisplay(metrics.initial_validation)], ["Correction attempted", rateDisplay(metrics.correction_rate)],
          ["Correction recovered an answer", rateDisplay(metrics.correction_recovery)], ["P50 request time", seconds(metrics.p50_ms)],
          ["P95 request time", seconds(metrics.p95_ms)], ...Object.entries(metrics.semantic_review).map(([result, count]) =>
            [`Review · ${label(result)}`, formatNumber(count)] as [string, string]),
        ]} /></Panel>
        <Panel title="Reported usage and estimates"><Facts rows={[
          ["Input tokens", formatNumber(metrics.input_tokens)], ["Cached input tokens", formatNumber(metrics.cached_input_tokens)],
          ["Output tokens", formatNumber(metrics.output_tokens)], ["Estimated total", usd(metrics.estimated_total_usd)],
          ["Estimated per completed request", usd(metrics.estimated_per_completed_usd)],
          ["Completed requests with full pricing", `${metrics.priced_completed_requests}/${metrics.completed_requests}`],
        ]} /></Panel>
      </div>
      <div className="developer-secondary">
        <Panel title="AI request outcomes">
          {chart.length === 0 ? <p>No AI requests match these filters.</p> :
            <div className="developer-chart" aria-label="AI request outcomes chart">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chart} layout="vertical" margin={{ left: 12, right: 12 }}>
                  <CartesianGrid horizontal={false} stroke="#dce5ea" />
                  <XAxis type="number" allowDecimals={false} />
                  <YAxis type="category" dataKey="name" width={120} tick={{ fontSize: 11 }} />
                  <Tooltip formatter={(value) => [value, "Requests"]} />
                  <Bar dataKey="count" fill="#08756b" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>}
        </Panel>
        <Panel title="Tools and business memory">
          {metrics.tools.length === 0 && metrics.memory.length === 0 && <p>No tools or memory operations match these filters.</p>}
          <Facts rows={[
            ...metrics.tools.map(({ name, outcome, count }) => [`${label(name)} · ${label(outcome)}`, formatNumber(count)] as [string, string]),
            ...metrics.memory.map(({ request_type, outcome, count }) =>
              [`${requestNames[request_type]} · ${label(outcome)}`, formatNumber(count)] as [string, string]),
          ]} />
        </Panel>
      </div>
      <Panel title="Recent requests" description="The latest 50 matching requests. Times shown in UTC.">
        {all.requests.length === 0 ? <p>No recorded requests match these filters.</p> :
          <div className="developer-table"><table className="data-table"><thead><tr>
            <th>Time</th><th>Request</th><th>Scope</th><th>Model</th><th>Outcome</th><th>Latency</th><th>Provider calls</th><th>Stages</th>
          </tr></thead><tbody>{all.requests.map((row) => <tr key={row.request_id}>
            <td>{timestamp.format(new Date(row.started_at))}</td><td>{requestNames[row.request_type]}</td>
            <td>{row.company_id ?? "—"}{row.statement_id && <small>{row.statement_id}</small>}</td>
            <td>{row.model ?? "—"}</td><td>{outcomeNames[row.outcome] ?? label(row.outcome)}</td><td>{seconds(row.duration_ms)}</td>
            <td>{row.provider_calls}</td><td><button className="text-link" type="button" aria-expanded={row.request_id === activeId}
              onClick={() => setActiveId(row.request_id === activeId ? undefined : row.request_id)}>Inspect stages</button></td>
          </tr>)}</tbody></table></div>}
        {active && <section className="developer-stages" aria-label="Request stages">
          <h3>{requestNames[active.request_type]} stages</h3><p className="muted">{active.request_id}</p>
          <Facts rows={[
            ["Configured reviewer", active.reviewer_model ?? "—"], ["Generation rounds", String(active.generation_rounds)],
            ["Generation stage", seconds(active.generation_ms)], ["Tools within generation", seconds(active.tool_ms)],
            ["Semantic review", seconds(active.review_ms)], ["Correction stage", seconds(active.correction_ms)],
            ["Initial validation", label(active.initial_validation)], ["Final validation", label(active.final_validation)],
            ["Review verdicts", active.review_stages?.length ? active.review_stages.map(label).join(" → ") : label(active.semantic_review)],
            ["Correction outcome", label(active.correction_outcome)], ["Failure category", label(active.failure_category)],
            ["Memory outcome", label(active.memory_outcome)], ["Memory items", formatNumber(active.memory_items)],
            ["Estimated cost", usd(active.estimated_cost_usd)], ...active.tools.map((tool) =>
              [label(tool.name), label(tool.outcome)] as [string, string]),
          ]} />
        </section>}
      </Panel>
      <Panel title="Metric definitions">
        <p>AI requests count explanations, investigations and memory extraction once each. Provider calls include tools-related generation, review, and correction attempts. Refusals and supported limitations have their own outcomes.</p>
        <p>Initial validation uses evaluated candidates. Correction attempts use all AI requests. Recovery uses correction attempts. Latency includes failed and withheld AI requests. Cost per completion includes only completed requests with full pricing. Estimates cover reported usage.</p>
      </Panel>
    </>}
  </>;
}

function Facts({ rows }: { rows: [string, string][] }) {
  return <dl className="fact-list">{rows.map(([name, value], index) => <div key={`${name}-${index}`}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>;
}
