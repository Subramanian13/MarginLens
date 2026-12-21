import { FlaskConical, RotateCcw, X } from "lucide-react";
import { useState } from "react";
import { api, type Adjustment, type AIAvailability, type AIResponse, type Benchmark, type Profile, type Selection, type Simulation } from "@/lib/api";
import { categoryNames, money, points, ratio, tolerance } from "@/lib/format";
import type { Ask, ScenarioInput } from "@/components/insights/answer";
import { useResource } from "@/lib/use-resource";
import { Limitations, Loading, PageHeading, Panel, RequestError, Unavailable } from "@/components/common";

export const IMPROVEMENT_QUESTION = "Where should I investigate profitability first? Distinguish financial observations from unverified explanations. Suggest conditional next steps only when supported, and say what information is missing.";

export function ImprovementOpportunities({ profile, benchmark, selection, availability, ask, preset, presetRevision, insight, openInvestigation }: {
  profile: Profile; benchmark: Benchmark; selection: Selection; availability?: AIAvailability; ask: Ask;
  preset?: ScenarioInput; presetRevision: number; insight?: AIResponse; openInvestigation: () => void;
}) {
  const allowedExpenses = profile.expenses ?? [];
  const manualAvailable = benchmark.manual_simulation_available && allowedExpenses.length > 0;
  const explain = availability?.status === "available" ? ask : undefined;
  const manual = preset?.kind === "manual" ? preset.adjustments.filter((item) => allowedExpenses.some((row) =>
    row.category_id === item.category_id)) : undefined;
  return <>
    <PageHeading title="Improvement opportunities">Explore hypothetical expense changes and their effect on EBITDA.</PageHeading>
    <Panel title="Explore improvement opportunities" description="Separate what the accounts show from what you could investigate or test.">
      {explain ? <button className="button primary" type="button" onClick={() => explain(IMPROVEMENT_QUESTION)}>
        Investigate improvement opportunities</button>
        : <p className="muted">The what-if calculators are available independently of AI insights.</p>}
      {insight?.answer?.suggested_actions.length ? <div className="improvement-next">
        {(["investigation", "conditional_improvement"] as const).map((kind) => {
          const actions = insight.answer?.suggested_actions.filter((action) => action.action_type === kind) ?? [];
          return actions.length ? <section key={kind}><h3>{kind === "investigation" ? "What to investigate" : "Conditional actions"}</h3>
            <ul>{actions.slice(0, 2).map((action, index) => <li key={index}>{action.description}
              {kind === "conditional_improvement" && <small>{action.conditions.join(" ")}</small>}</li>)}</ul></section> : null;
        })}
        <button type="button" className="text-link" onClick={openInvestigation}>Read the investigation and evidence</button>
      </div> : null}
    </Panel>
    <aside className="assumptions" aria-label="Simulation assumptions">
      <FlaskConical size={19} aria-hidden="true" />
      <div><strong>Hypothetical scenarios</strong>
        <p>Turnover and other expenses stay the same. Implementation costs and indirect effects are excluded. Results are not forecasts or guaranteed savings.</p>
      </div>
    </aside>
    {manualAvailable
      ? <ManualSimulator key={`manual-${presetRevision}`} selection={selection} expenses={allowedExpenses} benchmark={benchmark} preset={manual} explain={explain} />
      : <Unavailable title="Manual simulation unavailable" link="#business">
        <p>A verified detailed P&amp;L and observed expense amounts are required.</p>
      </Unavailable>}
    {benchmark.capability === "full_attribution" && <ReferenceSimulator key={`reference-${presetRevision}`} selection={selection} preset={preset?.kind === "benchmark_reference" ? preset.categoryId : undefined} explain={explain} />}
  </>;
}

function ManualSimulator({ selection, expenses, benchmark, preset, explain }: {
  selection: Selection; expenses: NonNullable<Profile["expenses"]>; benchmark: Benchmark; preset?: Adjustment[]; explain?: Ask;
}) {
  const [inputs, setInputs] = useState<Record<string, string>>(() =>
    Object.fromEntries((preset ?? []).map((line) => [line.category_id, String(Number((Number(line.reduction_percentage) * 100).toFixed(8)))])));
  const entries = Object.entries(inputs);
  const valid = entries.every(([, value]) => value !== "" && Number.isFinite(Number(value)) && Number(value) >= 0 && Number(value) <= 30);
  const adjustments: Adjustment[] = valid
    ? entries.map(([category_id, value]) => ({ category_id, reduction_percentage: String(Number(value) / 100) }))
    : [];
  const simulation = useResource(adjustments.length ? JSON.stringify(adjustments) : null,
    (signal) => api.manual(selection, adjustments, signal), 300);
  const remaining = expenses.filter((expense) => !Object.hasOwn(inputs, expense.category_id));

  function remove(id: string) {
    setInputs((previous) => Object.fromEntries(Object.entries(previous).filter(([key]) => key !== id)));
  }
  return <div className="simulator-grid">
    <Panel title="Manual what-if" description="Choose expenses and adjust each reduction from 0% to 30%.">
      <label className="form-label">Add expense category
        <select value="" disabled={!remaining.length} onChange={(event) => {
          const id = event.target.value;
          if (id) setInputs((previous) => ({ ...previous, [id]: "0" }));
        }}>
          <option value="">{remaining.length ? "Select a category" : "All categories added"}</option>
          {remaining.map(({ category_id }) => <option key={category_id} value={category_id}>{categoryNames[category_id] ?? category_id}</option>)}
        </select>
      </label>
      {entries.length > 0 && <div className="adjustment-list">{entries.map(([id, value]) => {
        const name = categoryNames[id] ?? id;
        const original = expenses.find((expense) => expense.category_id === id)?.amount;
        return <fieldset className="adjustment" key={id}>
          <legend className="sr-only">{name} adjustment</legend>
          <div className="adjustment-title">
            <div><strong>{name}</strong><small>Original expense {money(original)}</small></div>
            <button className="icon-button" type="button" aria-label={`Remove ${name}`} onClick={() => remove(id)}><X size={17} aria-hidden="true" /></button>
          </div>
          <div className="reduction-inputs">
            <input type="range" min="0" max="30" step="0.5" aria-label={`${name} reduction slider`}
              value={Math.min(30, Math.max(0, Number(value) || 0))}
              onChange={(event) => setInputs((previous) => ({ ...previous, [id]: event.target.value }))} />
            <div className="number-field"><input type="number" min="0" max="30" step="any" inputMode="decimal"
              aria-label={`${name} reduction percent`} aria-invalid={value === "" || Number(value) < 0 || Number(value) > 30}
              value={value} onChange={(event) => setInputs((previous) => ({ ...previous, [id]: event.target.value }))} /><span>%</span></div>
          </div>
        </fieldset>;
      })}</div>}
      {!valid && <p className="field-error" role="alert">Enter a percentage from 0 to 30 for each selected expense.</p>}
      <button className="button secondary reset-button" type="button" disabled={!entries.length} onClick={() => setInputs({})}>
        <RotateCcw size={15} aria-hidden="true" /> Reset scenario
      </button>
    </Panel>
    <Panel title="Manual scenario result" className="simulation-output">
      {simulation.loading && <Loading label="Calculating scenario…" />}
      {simulation.error && <RequestError retry={simulation.retry} label="The scenario could not be calculated." />}
      {simulation.data ? <><SimulationResult response={simulation.data} />
        {simulation.data.result && explain && <button type="button" className="button secondary ai-panel-action" onClick={() => explain(
          `Explain the hypothetical effect on EBITDA and EBITDA margin of these expense adjustments with other things held constant: ${entries.map(([id, value]) => `${categoryNames[id]} reduced by ${value}%`).join(", ")}.`,
        )}>Explain this scenario</button>}</> : !simulation.loading && !simulation.error && <>
        <dl className="fact-list">
          <div><dt>Current EBITDA</dt><dd>{money(benchmark.customer_ebitda)}</dd></div>
          <div><dt>Current EBITDA margin</dt><dd>{ratio(benchmark.customer_margin)}</dd></div>
        </dl>
        <p className="simulation-note">{valid ? "Add an expense to calculate a hypothetical result." : "A valid adjustment is required to calculate this scenario."}</p>
      </>}
    </Panel>
  </div>;
}

function ReferenceSimulator({ selection, preset, explain }: { selection: Selection; preset?: string; explain?: Ask }) {
  const options = useResource("reference-options", async (signal) =>
    (await api.expenses(selection, "positive", "above", signal)).expenses);
  const [categoryId, setCategoryId] = useState(preset ?? "");
  const [active, setActive] = useState<string | null>(null);
  const scenario = useResource(active, (signal) => api.reference(selection, active!, signal));

  return <Panel title="Benchmark-reference scenario" description="Calculate the effect of matching one above-peer expense ratio to the peer reference.">
    {options.loading && !options.data && <Loading label="Loading comparable categories…" />}
    {options.error && <RequestError retry={options.retry} label="Comparable categories could not be loaded." />}
    {options.data?.length ? <div className="reference-form">
      <label className="form-label">Above-peer expense
        <select value={categoryId} onChange={(event) => { setCategoryId(event.target.value); setActive(null); }}>
          <option value="">Select a category</option>
          {options.data.filter((expense) => expense.customer_status === "observed_positive").map((expense) =>
            <option key={expense.category_id} value={expense.category_id}>{expense.display_name}</option>)}
        </select>
      </label>
      <button type="button" className="button primary" disabled={!categoryId || scenario.loading}
        onClick={() => { if (active === categoryId) scenario.retry(); else setActive(categoryId); }}>Run reference scenario</button>
    </div> : options.data && <p className="inline-empty">No expense categories are above the peer ratio.</p>}
    {scenario.loading && <Loading label="Calculating reference scenario…" />}
    {scenario.error && <RequestError retry={scenario.retry} label="The reference scenario could not be calculated." />}
    {scenario.data && <SimulationResult response={scenario.data} />}
    {scenario.data?.result && explain && active && <button type="button" className="button secondary ai-panel-action" onClick={() => explain(
      `Explain the hypothetical comparison if ${categoryNames[active]} matched the comparable peer expense ratio.`,
    )}>Explain this reference scenario</button>}
  </Panel>;
}

function SimulationResult({ response }: { response: Simulation }) {
  const result = response.result;
  if (!result) return <div className="inline-empty"><strong>Scenario unavailable</strong><Limitations codes={response.limitations} /></div>;
  const reference = response.scenario === "benchmark_reference";
  return <div className="simulation-result">
    <dl className="scenario-comparison" aria-label={reference ? "Reference scenario results" : "Manual scenario results"} aria-live="polite">
      <div><dt>Current EBITDA and margin</dt><dd><span>{money(result.original_ebitda)}</span> · <span>{ratio(result.original_margin)}</span></dd></div>
      <div><dt>Hypothetical EBITDA and margin</dt><dd className="simulation-highlight"><span>{money(result.hypothetical_ebitda)}</span> · <span>{ratio(result.hypothetical_margin)}</span></dd></div>
      <div><dt>Hypothetical change</dt><dd><span>{money(result.total_expense_reduction)}</span> · <span>{points(result.margin_improvement)}</span></dd></div>
    </dl>
    <p className="muted">Remaining peer gap: <span>{result.remaining_signed_gap === null ? "Benchmark unavailable" : points(result.remaining_signed_gap)}</span>.</p>
    <div className="simulation-lines">{result.expenses.map((line) => <section key={line.category_id}>
      <h3>{categoryNames[line.category_id] ?? line.category_id} <span>{tolerance(line.reduction_percentage)} reduction</span></h3>
      <dl><div><dt>Original</dt><dd>{money(line.original_expense)}</dd></div>
        <div><dt>Hypothetical</dt><dd>{money(line.hypothetical_expense)}</dd></div>
        <div><dt>Reduction</dt><dd>{money(line.expense_reduction)}</dd></div></dl>
    </section>)}</div>
  </div>;
}
