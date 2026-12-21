export const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/+$/, "");

export type Decimal = string;
export type Capability = "full_attribution" | "margin_only" | "unavailable";
export type ExpenseOrder = "absolute" | "positive" | "relative" | "amount";
export type ExpenseFilter = "all" | "above" | "below" | "equal";

export interface Period {
  statement_id: string;
  period_start: string;
  period_end: string;
}

export interface DemoCompany {
  company_id: string;
  company_name: string;
  periods: Period[];
}

export interface Profile {
  company: {
    company_id: string;
    company_name: string;
    industry: string;
    sic_code: string;
    employee_count: number | null;
    is_demo_customer: boolean;
    source: string;
  };
  statement: Period & {
    company_id: string;
    turnover: Decimal;
    reported_ebitda: Decimal;
    currency: string;
    accounting_basis: string;
    source: string;
    has_detailed_pnl: boolean;
  };
  ebitda_margin: Decimal | null;
  expenses: { expense_id: string; category_id: string; amount: Decimal }[] | null;
  context: {
    context_id: string;
    context_key: string;
    context_value: Record<string, unknown>;
    effective_from: string;
    effective_until: string | null;
    source: string;
    confirmation_status: "unconfirmed" | "confirmed";
  }[];
}

export interface Benchmark extends Period {
  customer_turnover: Decimal | null;
  customer_ebitda: Decimal | null;
  customer_margin: Decimal | null;
  availability: "mean_available" | "median_only" | "unavailable";
  selected_method: "arithmetic_mean" | "median" | null;
  benchmark_margin: Decimal | null;
  margin_gap: Decimal | null;
  selected_turnover_tolerance: Decimal | null;
  peer_count: number | null;
  minimum_peer_count: number;
  reliability: string;
  limitations: string[];
  capability: Capability;
  manual_simulation_available: boolean;
  policy_version: string;
}

export interface Attribution {
  customer_margin: Decimal;
  peer_margin: Decimal;
  net_gap: Decimal;
  positive_contributions: Decimal;
  negative_contributions: Decimal;
  monetary_equivalent: Decimal;
  reconciliation_residual: Decimal;
  waterfall: {
    category_id: string;
    start_margin: Decimal;
    contribution: Decimal;
    end_margin: Decimal;
  }[];
}

export interface Expense {
  category_id: string;
  display_name: string;
  customer_status: "observed_positive" | "observed_zero" | "verified_non_applicable";
  customer_amount: Decimal;
  customer_ratio: Decimal;
  peer_mean_ratio: Decimal;
  peer_median_ratio: Decimal;
  peer_first_quartile: Decimal;
  peer_third_quartile: Decimal;
  peer_iqr: Decimal;
  contribution: Decimal;
  relative_difference: Decimal | null;
  monetary_equivalent: Decimal;
  reliability: "low" | "moderate";
}

export interface Simulation {
  statement_id: string;
  scenario: "manual" | "benchmark_reference";
  availability: "available" | "unavailable";
  limitations: string[];
  assumptions: {
    turnover_unchanged: true;
    other_expenses_unchanged: true;
    implementation_costs_included: false;
    indirect_financial_or_operational_effects_included: false;
    hypothetical: true;
    forecast: false;
    achievable_savings_guaranteed: false;
  };
  result: {
    expenses: {
      category_id: string;
      original_expense: Decimal;
      hypothetical_expense: Decimal;
      expense_reduction: Decimal;
      reduction_percentage: Decimal;
    }[];
    total_expense_reduction: Decimal;
    original_ebitda: Decimal;
    hypothetical_ebitda: Decimal;
    original_margin: Decimal;
    hypothetical_margin: Decimal;
    margin_improvement: Decimal;
    remaining_signed_gap: Decimal | null;
  } | null;
}

export interface Adjustment {
  category_id: string;
  reduction_percentage: string;
}

export type Selection = { companyId: string; statementId: string };

async function request<T>(path: string, signal?: AbortSignal, body?: object): Promise<T> {
  const timeout = AbortSignal.timeout(10000);
  const response = await fetch(`${apiBaseUrl}${path}`, {
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    ...(body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  });
  if (!response.ok) throw new Error(`API request failed with HTTP ${response.status}`);
  return response.json() as Promise<T>;
}

const companies = "/api/v1/demo/companies";
function statementPath({ companyId, statementId }: Selection) {
  return `${companies}/${encodeURIComponent(companyId)}/statements/${encodeURIComponent(statementId)}`;
}

export const api = {
  companies: (signal: AbortSignal) => request<DemoCompany[]>(companies, signal),
  profile: (selection: Selection, signal: AbortSignal) =>
    request<Profile>(`${statementPath(selection)}/profile`, signal),
  attribution: (selection: Selection, signal: AbortSignal) =>
    request<{ benchmark: Benchmark; attribution: Attribution | null }>(`${statementPath(selection)}/attribution`, signal),
  expenses: (selection: Selection, order: ExpenseOrder, filter: ExpenseFilter, signal: AbortSignal) =>
    request<{ benchmark: Benchmark; expenses: Expense[] | null }>(
      `${statementPath(selection)}/expenses?${new URLSearchParams({ sort: order, category_filter: filter })}`, signal,
    ),
  manual: (selection: Selection, adjustments: Adjustment[], signal: AbortSignal) =>
    request<Simulation>(`${statementPath(selection)}/simulations/manual`, signal, { adjustments }),
  reference: (selection: Selection, categoryId: string, signal: AbortSignal) =>
    request<Simulation>(`${statementPath(selection)}/simulations/benchmark-reference`, signal, { category_id: categoryId }),
};

export type AIAvailability = { status: "available" | "disabled" | "unavailable" };
export type Interaction = "overview" | "expense" | "investigation";
export type ConversationTurn = { question: string; summary: string };
export type EvidenceMetric = { value: string; unit: "GBP" | "ratio" | "ratio_delta" | "count"; display: string };
export type EvidenceContext = {
  value: FactValue; unit: string | null; source: string; confirmation_status: string;
  effective_from: string | null; effective_until: string | null; revision_kind: string;
};
export interface Evidence {
  reference: string;
  kind: "summary" | "benchmark" | "expense_breakdown" | "expense_details" | "context" | "simulation" | "limitations" | "methodology";
  available: boolean;
  metrics: Record<string, EvidenceMetric>;
  details: {
    category_id?: string; category_name?: string; scenario?: "manual" | "benchmark_reference";
    method?: "arithmetic_mean" | "median"; limitations?: string[];
    fields?: Record<string, EvidenceContext | { versions: EvidenceContext[] }>;
    unavailable_fields?: string[]; expense_mean_sensitivity?: string;
    capability?: Benchmark["capability"]; detailed_pnl_available?: boolean;
    benchmark_available?: boolean; manual_simulation_available?: boolean;
    contribution_sign?: string; contribution?: string; gap?: string; sensitivity?: string; median?: string; simulation?: string;
  };
  benchmark_method?: "arithmetic_mean" | "median" | null;
}
export type Assumption = "turnover_unchanged" | "other_expenses_unchanged" | "implementation_costs_excluded"
  | "indirect_effects_excluded" | "hypothetical_not_forecast" | "no_guaranteed_savings";
type References = { evidence_refs: string[] };
export interface AIAnswer {
  status: "answered" | "limited" | "refused";
  summary: string;
  verified_observations: (References & {
    text: string; topic: "summary" | "benchmark" | "expense" | "context" | "simulation" | "limitation" | "methodology";
    numerical_claims: { evidence_ref: string; metric: string; value: string; unit: EvidenceMetric["unit"] }[];
  })[];
  hypotheses: { description: string; status: "unverified"; supporting_context_refs: string[]; information_needed: string }[];
  suggested_actions: (References & { description: string; action_type: "investigation" | "conditional_improvement"; conditions: string[] })[];
  limitations: (References & { description: string })[];
  follow_up_question: string | null;
  simulation_assumptions: Assumption[];
}
export interface AIResponse {
  request_id: string;
  interaction: Interaction;
  status: AIAnswer["status"] | "unavailable" | "not_found";
  reason: string | null;
  scope: (Period & { company_id: string; request_id: string }) | null;
  answer: AIAnswer | null;
  evidence: Evidence[];
}
export type FactValue = number | string | string[];
export type FactInput = {
  value: FactValue; unit: string | null; effective_from: string | null; effective_until: string | null;
};
export interface ContextFact extends FactInput {
  context_id: string; field: string; value_type: string; source: string; confirmation_status: string;
  state: "active" | "corrected" | "withdrawn"; revision_kind: "recorded" | "change" | "correction" | "confirmation";
  recorded_at: string; supersedes_id: string | null; revision_token: string;
}
export interface ContextView {
  company_id: string; statement_id: string | null; facts: ContextFact[]; undated: ContextFact[]; unavailable_fields: string[];
}
export interface Proposal {
  proposal_id: string; company_id: string; statement_id: string | null; field: string;
  proposed: { fact: FactInput; intent: "fact" | "change" | "correction"; clarification_required: boolean; requires_effective_dates: boolean };
  existing: ContextFact | null; status: "pending" | "expired" | "confirmed" | "rejected"; expires_at: string;
}
export interface FieldRule { kind: "integer" | "choice" | "choices"; choices: string[]; unit: string | null; maximum: number | null }
export interface Extraction {
  status: "proposed" | "no_update" | "clarification_required" | "unavailable";
  proposals: Proposal[];
}
export class ServiceError extends Error {
  constructor(public code: string) { super(code); }
}

async function contextualRequest<T>(path: string, signal: AbortSignal, body?: object, timeout = 38000): Promise<T> {
  const deadline = AbortSignal.timeout(timeout);
  try {
    const response = await fetch(`${apiBaseUrl}${path}`, {
      signal: AbortSignal.any([signal, deadline]),
      ...(body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
    });
    const payload = await response.json();
    if (!response.ok) throw new ServiceError(
      typeof payload.reason === "string" ? payload.reason : typeof payload.detail === "string" ? payload.detail :
        response.status === 504 ? "execution_timeout" : response.status === 503 ? "service_unavailable" :
        response.status === 409 ? "context_conflict" : response.status === 422 ? "invalid_input" : "request_failed",
    );
    return payload as T;
  } catch (error) {
    if (deadline.aborted) throw new ServiceError("execution_timeout");
    throw error;
  }
}

function memoryPath({ companyId }: Selection) { return `${companies}/${encodeURIComponent(companyId)}/memory`; }

export const insights = {
  availability: (signal: AbortSignal) => contextualRequest<AIAvailability>("/api/v1/demo/ai/availability", signal, undefined, 10000),
  async explain(selection: Selection, interaction: Interaction, body: {
    question?: string; category_id?: string; history?: ConversationTurn[];
  }, signal: AbortSignal) {
    const result = await contextualRequest<AIResponse>(`${statementPath(selection)}/ai/${interaction}`, signal, body);
    if (result.interaction !== interaction || (result.scope &&
      (result.scope.company_id !== selection.companyId || result.scope.statement_id !== selection.statementId ||
        result.request_id !== result.scope.request_id))) throw new ServiceError("scope_mismatch");
    if (!result.answer && result.status !== "refused") throw new ServiceError(result.reason ?? "request_failed");
    if (result.answer && (!result.scope || result.answer.status !== result.status)) throw new ServiceError("scope_mismatch");
    return result;
  },
};

export const memory = {
  view: (selection: Selection, inPeriod: boolean, signal: AbortSignal) => contextualRequest<ContextView>(
    `${memoryPath(selection)}${inPeriod ? `?${new URLSearchParams({ statement_id: selection.statementId })}` : ""}`, signal),
  fields: (selection: Selection, signal: AbortSignal) => contextualRequest<Record<string, FieldRule>>(`${memoryPath(selection)}/fields`, signal),
  history: (selection: Selection, signal: AbortSignal) => contextualRequest<ContextFact[]>(`${memoryPath(selection)}/history`, signal),
  pending: (selection: Selection, signal: AbortSignal) => contextualRequest<Proposal[]>(`${memoryPath(selection)}/proposals`, signal),
  extract: (selection: Selection, message: string, signal: AbortSignal) => contextualRequest<Extraction>(
    `${memoryPath(selection)}/proposals/extract`, signal, { message, statement_id: selection.statementId }),
  confirm: (selection: Selection, proposals: { proposal_id: string; edit?: FactInput }[], signal: AbortSignal) =>
    contextualRequest<{ proposal_id: string; fact: ContextFact }[]>(`${memoryPath(selection)}/proposals/confirm`, signal, { confirm: true, proposals }),
  reject: (selection: Selection, id: string, signal: AbortSignal) => contextualRequest<Proposal>(
    `${memoryPath(selection)}/proposals/${encodeURIComponent(id)}/reject`, signal, {}),
  confirmDetail: (selection: Selection, fact: ContextFact, signal: AbortSignal) =>
    contextualRequest<ContextFact>(`${memoryPath(selection)}/facts/${encodeURIComponent(fact.context_id)}/confirm`, signal,
      { statement_id: selection.statementId, confirm: true, expected_revision: fact.revision_token }),
  correct: (selection: Selection, id: string, fact: Pick<FactInput, "value" | "unit">, signal: AbortSignal) =>
    contextualRequest<ContextFact>(`${memoryPath(selection)}/facts/${encodeURIComponent(id)}/correct`, signal, { confirm: true, ...fact }),
  withdraw: (selection: Selection, id: string, signal: AbortSignal) => contextualRequest<ContextFact>(
    `${memoryPath(selection)}/facts/${encodeURIComponent(id)}/withdraw`, signal, { confirm: true }),
};
