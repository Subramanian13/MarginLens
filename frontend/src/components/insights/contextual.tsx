import { Sparkles } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { insights, type AIAvailability, type AIResponse, type Expense, type Selection } from "@/lib/api";
import { useTask } from "@/lib/use-task";
import { Card } from "@/components/ui/card";
import { InsightAnswer, InsightError, InsightLoading, type Ask, type ScenarioInput } from "./answer";

interface Actions { ask: Ask; scenario: (input: ScenarioInput) => void }

export function useOverviewInsight(selection: Selection, onOverview: boolean, enabled: boolean) {
  const task = useTask<AIResponse>();
  const requested = useRef(false);
  const [stale, setStale] = useState(false);
  const { run, cancel } = task;

  useEffect(() => {
    if (!onOverview || !enabled || requested.current) return;
    // A deferred start lets StrictMode clean up its first effect without dispatching a paid request.
    const timer = window.setTimeout(() => {
      if (requested.current) return;
      requested.current = true;
      void run((signal) => insights.explain(selection, "overview", {}, signal));
    }, 0);
    return () => window.clearTimeout(timer);
  }, [onOverview, enabled, run, selection]);

  const refresh = () => {
    requested.current = true;
    setStale(false);
    void run((signal) => insights.explain(selection, "overview", {}, signal));
  };
  const invalidate = () => {
    if (requested.current) {
      cancel();
      setStale(true);
    }
  };
  return { task, refresh, stale, invalidate };
}

export function OverviewInsight({ controller, availability, ask, scenario }: Actions & {
  controller: ReturnType<typeof useOverviewInsight>; availability?: AIAvailability;
}) {
  const { task, refresh, stale } = controller;
  return <Card className="ai-panel" role="region" aria-labelledby="overview-insight-heading">
    <div className="ai-panel-heading">
      <span className="section-icon"><Sparkles size={18} aria-hidden="true" /></span>
      <div><h2 id="overview-insight-heading">Profitability insight</h2></div>
    </div>
    {!availability && <p className="muted">Checking whether AI insights are available…</p>}
    {availability?.status !== "available" && availability &&
      <InsightError error={availability.status === "disabled" ? "ai_disabled" : "service_unavailable"} />}
    {availability?.status === "available" && <>
      {task.busy && <InsightLoading />}
      {task.error && <InsightError error={task.error} retry={refresh} />}
      {task.data && <InsightAnswer result={task.data} ask={ask} openScenario={scenario} compact />}
      {stale && <div className="ai-note"><p>Business details changed for this period.</p>
        <button className="button secondary" type="button" onClick={refresh}>Refresh overview insight</button></div>}
      {task.data && <button type="button" className="button secondary ai-panel-action"
        onClick={() => ask("What should I investigate first about my profitability?")}>Investigate profitability</button>}
    </>}
  </Card>;
}

export function ExpenseInsight({ selection, expense, availability, ask, scenario }: Actions & {
  selection: Selection; expense: Expense; availability?: AIAvailability;
}) {
  const task = useTask<AIResponse>();
  const question = `Investigate my ${expense.display_name.toLowerCase()}. Explain the difference, which possible causes are unverified, and what evidence would help.`;
  const load = () => void task.run((signal) => insights.explain(selection, "expense", { category_id: expense.category_id }, signal));
  const enabled = availability?.status === "available";
  return <section className="expense-ai" aria-label="Expense insight">
    <div className="ai-panel-heading"><span className="section-icon"><Sparkles size={16} aria-hidden="true" /></span>
      <div><h3>Expense insight</h3><p>Understand the comparison and what to investigate next.</p></div>
    </div>
    {!enabled && availability && <InsightError error={availability.status === "disabled" ? "ai_disabled" : "service_unavailable"} />}
    {enabled && <>
      <div className="memory-actions">
        <button className="button secondary" type="button" disabled={task.busy} onClick={load}>
          {task.data ? "Refresh explanation" : "Explain this difference"}</button>
        <button className="button secondary" type="button" onClick={() => ask(question, expense.category_id)}>Investigate further</button>
      </div>
      {task.busy && <InsightLoading cancel={task.cancel} />}
      {task.error && <InsightError error={task.error} retry={load} />}
      {task.data && <InsightAnswer result={task.data} ask={ask} openScenario={scenario} categoryId={expense.category_id} compact />}
    </>}
  </section>;
}
