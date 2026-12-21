import { ArrowUpRight, Info, Sparkles } from "lucide-react";
import type { Adjustment, AIResponse, Assumption, ConversationTurn, Evidence } from "@/lib/api";
import { effectiveDates, factValue, fieldLabel, sentenceCode } from "@/lib/context-labels";
import { categoryNames, limitations, periodLabel } from "@/lib/format";

export type ScenarioInput = { kind: "manual"; adjustments: Adjustment[] } | { kind: "benchmark_reference"; categoryId: string };
export type Ask = (question: string, categoryId?: string, followUp?: ConversationTurn) => void;

const evidenceTitle: Record<Evidence["kind"], string> = {
  summary: "Reported financials", benchmark: "Peer benchmark", expense_breakdown: "Expense contributions",
  expense_details: "Expense comparison", context: "Business details", simulation: "Hypothetical calculation",
  limitations: "Data availability", methodology: "Comparison methodology",
};
const metricLabels: Record<string, string> = {
  turnover: "Turnover", ebitda: "Reported EBITDA", ebitda_margin: "Reported EBITDA margin",
  peer_margin: "Peer EBITDA margin", peer_count: "Eligible peers", turnover_tolerance: "Turnover range",
  gap_peer_minus_customer: "Gap (peer minus your margin)", gap_equivalent: "Gap equivalent at your turnover",
  customer_amount: "Your expense", customer_ratio: "Your ratio", peer_ratio: "Peer ratio",
  peer_mean_ratio: "Peer mean ratio", peer_median_ratio: "Peer median ratio", peer_q1_ratio: "Peer first quartile",
  peer_q3_ratio: "Peer third quartile", peer_iqr_ratio: "Peer interquartile range", contribution: "Impact on margin difference",
  relative_difference: "Relative difference", monetary_equivalent: "Gap equivalent",
  all_positive_contributions: "Total positive contributions", all_negative_contributions: "Total negative contributions",
  original_ebitda: "Current EBITDA", hypothetical_ebitda: "Hypothetical EBITDA",
  original_margin: "Current EBITDA margin", hypothetical_margin: "Hypothetical EBITDA margin",
  reduction_percentage: "Assumed reduction", expense_reduction: "Hypothetical expense reduction",
  original_expense: "Current expense", hypothetical_expense: "Hypothetical expense", margin_improvement: "Margin change",
  remaining_gap: "Remaining peer gap",
};
const assumptionText: Record<Assumption, string> = {
  turnover_unchanged: "Turnover stays the same.",
  other_expenses_unchanged: "Other expenses stay the same.",
  implementation_costs_excluded: "Implementation costs are excluded.",
  indirect_effects_excluded: "Indirect effects are excluded.",
  hypothetical_not_forecast: "The result is hypothetical.",
  no_guaranteed_savings: "There is no guarantee of achievable savings.",
};

function MetricList({ evidence, keys }: { evidence: Evidence; keys: string[] }) {
  const rows = keys.flatMap((key) => {
    const metric = evidence.metrics[key];
    const [first, second] = key.split(".");
    if (!metric) return [];
    const name = second ? `${categoryNames[first] ?? sentenceCode(first)} · ${metricLabels[second] ?? sentenceCode(second)}`
      : metricLabels[first];
    return name ? [{ key, name, display: metric.display }] : [];
  });
  return rows.length > 0 && <dl className="fact-list">{rows.map(({ key, name, display }) =>
    <div key={key}><dt>{name}</dt><dd>{display}</dd></div>)}</dl>;
}

function EvidenceCard({ item }: { item: Evidence }) {
  const method = item.benchmark_method ?? item.details.method;
  const codes = (item.details.limitations ?? []).filter((code) => limitations[code]);
  return <section className="support-item">
    <h4>{item.details.category_name ?? evidenceTitle[item.kind]}</h4>
    {method && item.available && <p>{method === "median" ? "Peer median" : "Arithmetic mean of eligible peers"}</p>}
    {!item.available && <p>This information is unavailable for the selected period.</p>}
    <MetricList evidence={item} keys={Object.keys(item.metrics)} />
    {item.details.expense_mean_sensitivity && <p>{sentenceCode(item.details.expense_mean_sensitivity)} sensitivity in the expense comparison.</p>}
    {codes.length > 0 && <ul>{codes.map((code) => <li key={code}>{limitations[code]}</li>)}</ul>}
    {item.details.fields && <dl className="fact-list">
      {Object.entries(item.details.fields).map(([field, value]) => <div key={field}>
        <dt>{fieldLabel(field)}</dt><dd>{("versions" in value ? value.versions : [value]).map((version, i) =>
          <span className="support-version" key={i}>{factValue(version)}
            <small>{effectiveDates(version)} · {version.source === "customer_reported" ? "Confirmed by you" : "Synthetic demo data, unconfirmed"}</small></span>)}</dd>
      </div>)}
    </dl>}
    {item.details.unavailable_fields?.length ? <details className="disclosure"><summary>Missing business details</summary>
      <p>{item.details.unavailable_fields.map(fieldLabel).join(", ")}.</p></details> : null}
    {item.kind === "methodology" && <ul>
      {[item.details.contribution_sign ?? item.details.contribution, item.details.gap, item.details.sensitivity, item.details.median, item.details.simulation]
        .filter(Boolean).map((text) => <li key={text}>{text}</li>)}
    </ul>}
  </section>;
}

function preset(item: Evidence): ScenarioInput | null {
  const adjustments = Object.entries(item.metrics).flatMap(([key, metric]) => {
    const [category_id, name] = key.split(".");
    return name === "reduction_percentage" && categoryNames[category_id] && metric.unit === "ratio"
      && /^\d+(?:\.\d+)?$/.test(metric.value) && Number(metric.value) >= 0 && Number(metric.value) <= 1
      ? [{ category_id, reduction_percentage: metric.value }] : [];
  });
  if (item.details.scenario === "benchmark_reference" && adjustments.length === 1) {
    return { kind: "benchmark_reference", categoryId: adjustments[0].category_id };
  }
  return item.details.scenario === "manual" && adjustments.length &&
    adjustments.every((item) => Number(item.reduction_percentage) <= 0.3) ? { kind: "manual", adjustments } : null;
}

export function InsightAnswer({ result, ask, openScenario, compact = false, categoryId }: {
  result: AIResponse; ask: Ask; openScenario: (preset: ScenarioInput) => void; compact?: boolean; categoryId?: string;
}) {
  const answer = result.answer;
  if (!answer) return <p className="ai-note">I can’t help with that request. You can ask about this business and its available financial data.</p>;
  const simulations = result.evidence.filter((item) => item.kind === "simulation" && item.available);
  const investigations = answer.suggested_actions.filter((action) => action.action_type === "investigation");
  const actions = answer.suggested_actions.filter((action) => action.action_type === "conditional_improvement");
  const observations = answer.verified_observations;
  function observed(index: number) {
    const item = observations[index];
    const evidence = result.evidence.filter((entry) => item.evidence_refs.includes(entry.reference));
    return <li key={index}><p>{item.text}</p>
      {result.status !== "refused" && <button type="button" className="text-link ai-small-action"
        onClick={() => ask(`Investigate this observation and explain what evidence would help: ${item.text}`, categoryId)}>
        Investigate this observation <ArrowUpRight size={13} aria-hidden="true" />
      </button>}
      {evidence.length > 0 && <details className="ai-evidence-inline"><summary>Evidence for this observation</summary>
        {evidence.map((entry) => <EvidenceCard item={entry} key={entry.reference} />)}</details>}
    </li>;
  }
  return <div className="ai-answer" data-response-status={result.status}>
    {result.status === "limited" && <span className="ai-status"><Info size={15} aria-hidden="true" /> Available data has limits</span>}
    {result.status === "refused" && <span className="ai-status"><Info size={15} aria-hidden="true" /> I can’t help with that request</span>}
    <p className="ai-summary">{answer.summary}</p>
    {simulations.map((item) => {
      const scenario = preset(item);
      return <section className="ai-simulation" key={item.reference}>
        <h3>Hypothetical scenario</h3>
        <MetricList evidence={item} keys={["original_ebitda", "hypothetical_ebitda", "original_margin", "hypothetical_margin",
          "expense_reduction", "margin_improvement",
          ...Object.keys(item.metrics).filter((metric) => metric.endsWith(".reduction_percentage"))]} />
        <p className="scenario-basis">Turnover and other expenses stay the same. Implementation costs and indirect effects are excluded.</p>
        <details className="disclosure"><summary>Assumptions and limitations</summary>
          <ul>{answer.simulation_assumptions.map((code) => <li key={code}>{assumptionText[code]}</li>)}</ul>
        </details>
        {scenario && <button type="button" className="button secondary" onClick={() => openScenario(scenario)}>Open in simulator</button>}
      </section>;
    })}
    {observations.length > 0 && <details className="disclosure ai-section">
      <summary>What we know</summary><ul className="ai-observations">{observations.map((_, i) => observed(i))}</ul>
    </details>}
    {answer.hypotheses.length > 0 && <details className="disclosure">
      <summary>Possible explanations · unverified</summary>
      <ul>{answer.hypotheses.map((item, i) => <li key={i}><p>{item.description}</p>
        <small>Information needed: {item.information_needed}</small></li>)}</ul>
    </details>}
    {[{ title: "What to investigate", rows: investigations }, { title: "Conditional actions", rows: actions }].map(({ title, rows }) =>
      rows.length > 0 && <section key={title} className="ai-section"><h3>{title}</h3><ul>
        {rows.map((item, i) => <li key={i}><p>{item.description}</p><small>Conditions: {item.conditions.join(" ")}</small></li>)}
      </ul></section>)}
    {answer.limitations.length > 0 && (compact && result.status !== "limited"
      ? <div className="ai-limits"><p>{answer.limitations[0].description}</p>{answer.limitations.length > 1 && <details className="disclosure">
        <summary>Other limitations</summary><ul>{answer.limitations.slice(1).map((item, i) => <li key={i}>{item.description}</li>)}</ul>
      </details>}</div>
      : <details className="disclosure" open={result.status === "limited" || undefined}>
        <summary>Limitations</summary><ul>{answer.limitations.map((item, i) => <li key={i}>{item.description}</li>)}</ul>
      </details>)}
    {result.evidence.length > 0 && <details className="disclosure ai-evidence"><summary>Supporting evidence</summary>
      {result.scope && <p className="muted">Accounting period {periodLabel(result.scope)}</p>}
      {result.evidence.map((item) => <EvidenceCard key={item.reference} item={item} />)}
    </details>}
    {answer.follow_up_question && result.status !== "refused" && <div className="ai-follow-up">
      <p>{answer.follow_up_question}</p>
      <button type="button" className="text-link" onClick={() => ask("", categoryId, {
        question: answer.follow_up_question!, summary: answer.summary,
      })}>Continue in assistant <ArrowUpRight size={13} aria-hidden="true" /></button>
    </div>}
  </div>;
}

export function insightError(code: string) {
  if (code === "ai_disabled") return "AI insights are turned off in this workspace. Your financial dashboard is available.";
  if (code === "execution_timeout") return "This took longer than expected. You can try again.";
  if (code === "network") return "Couldn’t connect. Check your connection and try again.";
  if (["service_unavailable", "provider_not_configured", "semantic_reviewer_unavailable"].includes(code) || code.startsWith("provider_"))
    return "AI insights are temporarily unavailable. You can still use your financial dashboard.";
  return "We couldn’t provide a supported explanation for this request. Try again or ask a more specific question.";
}

export function InsightLoading({ cancel }: { cancel?: () => void }) {
  return <div className="ai-progress" role="status"><Sparkles size={17} aria-hidden="true" />
    <span>Preparing an explanation…</span>{cancel && <button type="button" className="text-link" onClick={cancel}>Cancel</button>}
  </div>;
}

export function InsightError({ error, retry }: { error: string; retry?: () => void }) {
  return <div className="ai-note" role="status"><p>{insightError(error)}</p>
    {retry && error !== "ai_disabled" && <button type="button" className="button secondary" onClick={retry}>Try again</button>}</div>;
}
