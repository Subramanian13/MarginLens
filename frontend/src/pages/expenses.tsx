import { ChevronRight, X } from "lucide-react";
import { lazy, Suspense, useEffect, useRef, useState, type ReactNode } from "react";
import { api, type AIAvailability, type Attribution, type Benchmark, type Expense, type ExpenseFilter, type ExpenseOrder, type Selection } from "@/lib/api";
import { money, points, ratio, relative } from "@/lib/format";
import { useResource } from "@/lib/use-resource";
import { Limitations, Loading, PageHeading, Panel, RequestError, Unavailable } from "@/components/common";
import { ExpenseInsight } from "@/components/insights/contextual";
import type { Ask, ScenarioInput } from "@/components/insights/answer";
const Waterfall = lazy(() => import("@/components/charts").then((module) => ({ default: module.Waterfall })));

interface Props {
  selection: Selection;
  benchmark: Benchmark;
  attribution: Attribution | null;
  defaultExpenses?: Expense[] | null;
  defaultLoading: boolean;
  defaultError: boolean;
  retryDefault: () => void;
  availability?: AIAvailability;
  ask: Ask;
  openScenario: (input: ScenarioInput) => void;
  changeCategory: (category?: string) => void;
}

const expenseStatus = {
  observed_positive: "Reported expense",
  observed_zero: "Reported zero",
  verified_non_applicable: "Not applicable",
};

export function ExpenseBenchmarking({
  selection, benchmark, attribution, defaultExpenses, defaultLoading, defaultError, retryDefault,
  availability, ask, openScenario, changeCategory,
}: Props) {
  const [filter, setFilter] = useState<ExpenseFilter>("all");
  const [order, setOrder] = useState<ExpenseOrder>("absolute");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const isDefault = filter === "all" && order === "absolute";
  const filtered = useResource(!attribution || isDefault ? null : `${order}:${filter}`, async (signal) =>
    (await api.expenses(selection, order, filter, signal)).expenses);
  const rows = isDefault ? defaultExpenses : filtered.data;
  const loading = isDefault ? defaultLoading : filtered.loading;
  const error = isDefault ? defaultError : filtered.error;
  const selectedExpense = rows?.find((row) => row.category_id === selectedId);

  function select(next: string | null) {
    setSelectedId(next);
    changeCategory(next ?? undefined);
  }

  return <>
    <PageHeading title="Expense benchmarking">See how each expense ratio contributes to the EBITDA margin gap.</PageHeading>
    {!attribution ? <Unavailable title="Expense benchmarking unavailable" link="#business">
      <Limitations codes={benchmark.limitations} />
      {benchmark.limitations.includes("CUSTOMER_PNL_UNAVAILABLE") && <>
        <p>Gather the detailed profit and loss statement for this period to compare expense categories.</p>
        {availability?.status === "available" && <button type="button" className="button secondary"
          onClick={() => ask("What financial information would help explain my expense differences for this period?")}>
          Ask what data would help
        </button>}
      </>}
    </Unavailable> : <>
      <Panel title="Profitability waterfall" description="From your EBITDA margin to the unified peer benchmark.">
        <div className="waterfall-totals">
          <div><span>Starting margin</span><strong>{ratio(attribution.customer_margin)}</strong></div>
          <div><span>Net margin gap</span><strong>{points(attribution.net_gap)}</strong></div>
          <div><span>Peer benchmark</span><strong>{ratio(attribution.peer_margin)}</strong></div>
        </div>
        <Suspense fallback={<Loading label="Loading waterfall…" />}><Waterfall attribution={attribution} /></Suspense>
      </Panel>
      <Panel title="Expense comparison" description="Select an expense category to inspect the peer distribution.">
        <div className="table-controls">
          <label>Show categories
            <select value={filter} onChange={(event) => { setFilter(event.target.value as ExpenseFilter); select(null); }}>
              <option value="all">All categories</option><option value="above">Above peer ratio</option>
              <option value="below">Below peer ratio</option><option value="equal">Equal to peer ratio</option>
            </select>
          </label>
          <label>Sort by
            <select value={order} onChange={(event) => { setOrder(event.target.value as ExpenseOrder); select(null); }}>
              <option value="absolute">Absolute margin contribution</option><option value="positive">Positive margin contribution</option>
              <option value="relative">Relative expense difference</option><option value="amount">Customer expense amount</option>
            </select>
          </label>
        </div>
        {loading && !rows && <Loading label="Loading expense comparisons…" />}
        {error && <RequestError retry={isDefault ? retryDefault : filtered.retry} label="Expense comparisons could not be loaded." />}
        {rows?.length === 0 && <p className="inline-empty" role="status">No categories match this filter.</p>}
        {rows && rows.length > 0 && <ExpenseTable rows={rows} selectedId={selectedId} select={select} />}
        {selectedExpense && <ExpenseDetail key={selectedExpense.category_id} expense={selectedExpense} close={() => {
          document.getElementById(`expense-${selectedExpense.category_id}`)?.focus();
          select(null);
        }}><ExpenseInsight selection={selection} expense={selectedExpense} availability={availability}
          ask={ask} scenario={openScenario} /></ExpenseDetail>}
      </Panel>
    </>}
  </>;
}

function ExpenseTable({ rows, selectedId, select }: {
  rows: Expense[]; selectedId: string | null; select: (id: string | null) => void;
}) {
  return <div className="table-wrap">
    <table className="data-table expense-table" role="table">
      <caption className="sr-only">Customer and peer expense ratios</caption>
      <thead role="rowgroup"><tr role="row">
        <th scope="col">Expense category</th><th scope="col">Your expense</th><th scope="col">Your ratio</th>
        <th scope="col">Peer ratio</th><th scope="col">Difference</th><th scope="col">Relative diff.</th><th scope="col">Value of margin difference</th>
      </tr></thead>
      <tbody role="rowgroup">{rows.map((row) => {
        const difference = Number(row.contribution);
        return <tr key={row.category_id} role="row">
          <th scope="row" role="rowheader">
            <button id={`expense-${row.category_id}`} className="category-button" type="button" aria-expanded={selectedId === row.category_id}
              aria-controls={selectedId === row.category_id ? "category-detail" : undefined}
              onClick={() => select(selectedId === row.category_id ? null : row.category_id)}>
              {row.display_name}<ChevronRight size={14} aria-hidden="true" />
            </button>
            {row.customer_status !== "observed_positive" && <small>{expenseStatus[row.customer_status]}</small>}
          </th>
          <td role="cell" data-label="Your expense">{row.customer_status === "verified_non_applicable" ? "—" : money(row.customer_amount)}</td>
          <td role="cell" data-label="Your ratio">{ratio(row.customer_ratio)}</td>
          <td role="cell" data-label="Peer ratio">{ratio(row.peer_mean_ratio)}</td>
          <td role="cell" data-label="Difference" className={difference > 0 ? "amber-text" : difference < 0 ? "teal-text" : ""}>
            {points(row.contribution)}{difference !== 0 && <small>{difference > 0 ? "Above peer" : "Below peer"}</small>}
          </td>
          <td role="cell" data-label="Relative diff.">{relative(row.relative_difference)}</td>
          <td role="cell" data-label="Value of margin difference">{money(row.monetary_equivalent)}</td>
        </tr>;
      })}</tbody>
    </table>
  </div>;
}

function ExpenseDetail({ expense, close, children }: { expense: Expense; close: () => void; children: ReactNode }) {
  const detail = useRef<HTMLElement>(null);
  useEffect(() => { detail.current?.focus(); }, []);
  return <section ref={detail} tabIndex={-1} className="expense-detail" id="category-detail" aria-labelledby="category-heading">
    <div className="expense-detail-heading"><h3 id="category-heading">{expense.display_name} detail</h3>
      <button className="icon-button" type="button" aria-label="Close expense detail" onClick={close}><X size={16} aria-hidden="true" /></button>
    </div>
    <dl className="detail-grid expense-key-metrics">
      <div><dt>Your expense ratio</dt><dd>{ratio(expense.customer_ratio)}</dd></div>
      <div><dt>Peer average ratio</dt><dd>{ratio(expense.peer_mean_ratio)}</dd></div>
      <div><dt>Impact on margin difference</dt><dd>{points(expense.contribution)}</dd></div>
    </dl>
    {children}
    <details className="disclosure">
      <summary>Expense figures and peer distribution</summary>
      <dl className="detail-grid">
        <div><dt>Expense status</dt><dd>{expenseStatus[expense.customer_status]}</dd></div>
        <div><dt>Your expense</dt><dd>{expense.customer_status === "verified_non_applicable" ? "—" : money(expense.customer_amount)}</dd></div>
        <div><dt>Peer median</dt><dd>{ratio(expense.peer_median_ratio)}</dd></div>
        <div><dt>Middle 50% of comparable businesses</dt><dd>{ratio(expense.peer_first_quartile)} – {ratio(expense.peer_third_quartile)}</dd></div>
        <div><dt>Value of the margin difference</dt><dd>{money(expense.monetary_equivalent)}</dd></div>
        <div><dt>Outlier sensitivity</dt><dd>{expense.reliability === "moderate" ? "Moderate sensitivity" : "Low sensitivity"}</dd></div>
      </dl>
    </details>
    {expense.relative_difference === null && <p>Relative difference is undefined when the peer ratio is zero.</p>}
    {expense.customer_status === "verified_non_applicable" && <p>This category has no applicable expenditure in the synthetic taxonomy.</p>}
  </section>;
}
