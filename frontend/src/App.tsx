import { Activity, Building2, CalendarDays, ChartNoAxesColumn, FlaskConical, LayoutGrid, RefreshCw, ScanLine, MessageSquareText } from "lucide-react";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { api, insights, type ContextFact, type ConversationTurn, type DemoCompany, type Period, type Selection } from "@/lib/api";
import { periodLabel } from "@/lib/format";
import { useResource } from "@/lib/use-resource";
import { useTask } from "@/lib/use-task";
import { Loading, RequestError, Unavailable } from "@/components/common";
import { BusinessProfile } from "@/pages/business";
import { ExpenseBenchmarking } from "@/pages/expenses";
import { Overview } from "@/pages/overview";
import { Assistant, useAssistant } from "@/components/insights/assistant";
import { OverviewInsight, useOverviewInsight } from "@/components/insights/contextual";
import { BusinessMemory } from "@/components/insights/business-memory";
import type { ScenarioInput } from "@/components/insights/answer";
import { IMPROVEMENT_QUESTION, ImprovementOpportunities } from "@/pages/simulator";

const pages = [
  { id: "overview", name: "Overview", icon: LayoutGrid },
  { id: "expenses", name: "Expense benchmarking", icon: ChartNoAxesColumn },
  { id: "opportunities", name: "Improvement opportunities", icon: Activity },
  { id: "business", name: "Business profile & data", icon: Building2 },
] as const;
type Page = typeof pages[number]["id"];

function pageFromHash(): Page {
  return pages.find((page) => `#${page.id}` === window.location.hash)?.id ?? "overview";
}

export function App() {
  const [page, setPage] = useState(pageFromHash);
  const [companyId, setCompanyId] = useState("SME-004");
  const [statementId, setStatementId] = useState("");
  const catalog = useResource("demo-catalog", api.companies);
  const company = catalog.data?.find((item) => item.company_id === companyId) ?? catalog.data?.[0];
  const period = company?.periods.find((item) => item.statement_id === statementId) ?? company?.periods[0];

  useEffect(() => {
    const update = () => setPage(pageFromHash());
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);

  return <div className="app-layout">
    <a className="skip-link" href="#main-content" onClick={(event) => {
      event.preventDefault();
      document.getElementById("main-content")?.focus();
    }}>Skip to content</a>
    <aside className="sidebar">
      <a className="brand" href="#overview">
        <span className="brand-mark"><ScanLine size={23} strokeWidth={2} aria-hidden="true" /></span>
        <span>MarginLens<small>Profitability intelligence</small></span>
      </a>
      <nav className="main-nav" aria-label="Main navigation">{pages.map(({ id, name, icon: Icon }) =>
        <a key={id} href={`#${id}`} aria-current={page === id ? "page" : undefined}>
          <Icon size={18} aria-hidden="true" /><span>{name}</span>
        </a>)}
      </nav>
      <div className="sidebar-footer"><FlaskConical size={16} aria-hidden="true" /> Prototype workspace</div>
    </aside>
    <div className="app-body">
      <ContextBar
        catalog={catalog.data ?? []} company={company} period={period}
        selectCompany={(id) => { setCompanyId(id); setStatementId(""); }} selectPeriod={setStatementId}
      />
      <main className="main-content" id="main-content" tabIndex={-1}>
        {catalog.loading && !catalog.data && <Loading label="Loading demo companies…" />}
        {catalog.error && <RequestError retry={catalog.retry} label="Demo companies could not be loaded." />}
        {catalog.data && !company && <Unavailable title="No demo companies found">
          <p>Seed the synthetic demo dataset and retry.</p>
          <button className="button secondary" type="button" onClick={catalog.retry}>Retry</button>
        </Unavailable>}
        {company && !period && <Unavailable title="No accounting periods available">
          <p>Choose another demo company to continue.</p>
        </Unavailable>}
        {company && period && <Workspace key={`${company.company_id}:${period.statement_id}`}
          selection={{ companyId: company.company_id, statementId: period.statement_id }} page={page} />}
      </main>
    </div>
  </div>;
}

function ContextBar({ catalog, company, period, selectCompany, selectPeriod }: {
  catalog: DemoCompany[]; company?: DemoCompany; period?: Period;
  selectCompany: (id: string) => void; selectPeriod: (id: string) => void;
}) {
  return <header className="topbar">
    <div className="account-context">
      <span className="account-icon"><Building2 size={19} aria-hidden="true" /></span>
      <div className="account-text">
        <strong>{company?.company_name ?? "Demo workspace"}</strong>
        {period && <>
          <div className="period-control">
            <CalendarDays size={14} aria-hidden="true" />
            {company && company.periods.length > 1
              ? <select aria-label="Accounting period" value={period.statement_id} onChange={(event) => selectPeriod(event.target.value)}>
                {company.periods.map((item) => <option key={item.statement_id} value={item.statement_id}>{periodLabel(item)}</option>)}
              </select>
              : <span><span className="sr-only">Accounting period </span>{periodLabel(period)}</span>}
          </div>
        </>}
      </div>
    </div>
    <div className="demo-control">
      <span className="demo-badge"><FlaskConical size={13} aria-hidden="true" /> Synthetic demo</span>
      <label>Demo scenario
        <select value={company?.company_id ?? ""} disabled={!catalog.length}
          onChange={(event) => selectCompany(event.target.value)}>
          {!catalog.length && <option value="">No scenarios</option>}
          {[...catalog].sort((a, b) => a.company_id === "SME-004" ? -1 : b.company_id === "SME-004" ? 1 : a.company_name.localeCompare(b.company_name))
            .map((item) => <option key={item.company_id} value={item.company_id}>{item.company_name}</option>)}
        </select>
      </label>
    </div>
  </header>;
}

function Workspace({ selection, page }: { selection: Selection; page: Page }) {
  const workspace = useResource("workspace", async (signal) => {
    const [profile, analysis] = await Promise.all([
      api.profile(selection, signal),
      api.attribution(selection, signal),
    ]);
    return { profile, ...analysis };
  });
  const availability = useResource("ai-availability", insights.availability);
  const overview = useOverviewInsight(selection, page === "overview" && Boolean(workspace.data), availability.data?.status === "available");
  const assistant = useAssistant(selection);
  const previousPage = useRef(page);
  const clearExpenseContext = useEffectEvent(() => assistant.changeCategory());
  useEffect(() => {
    if (previousPage.current === "expenses" && page !== "expenses") clearExpenseContext();
    previousPage.current = page;
  }, [page]);
  const [draft, setDraft] = useState("");
  const memoryMutation = useTask<ContextFact[]>();
  const [preset, setPreset] = useState<{ input: ScenarioInput; revision: number }>();
  const enabled = availability.data?.status === "available";

  function openScenario(input: ScenarioInput) {
    setPreset((current) => ({ input, revision: (current?.revision ?? 0) + 1 }));
    assistant.setOpen(false);
    window.location.hash = "#opportunities";
    document.getElementById("main-content")?.focus();
  }
  function reviewDetail(message: string) {
    setDraft(message);
    window.location.hash = "#business";
  }
  function memoryChanged(facts: ContextFact[]) {
    const statement = workspace.data?.profile.statement;
    if (!statement) return;
    if (facts.some((fact) => fact.effective_from && fact.effective_from <= statement.period_end &&
      (!fact.effective_until || fact.effective_until >= statement.period_start))) {
      overview.invalidate();
      assistant.invalidate();
    }
  }
  function updateMemory(operation: (signal: AbortSignal) => Promise<ContextFact[]>, affectsContext: boolean) {
    return memoryMutation.run(async (signal) => {
      const facts = await operation(signal);
      if (affectsContext && !signal.aborted) memoryChanged(facts);
      return facts;
    });
  }
  const expenseData = useResource(
    (page === "overview" || page === "expenses") && workspace.data?.attribution ? "default-expenses" : null,
    async (signal) => (await api.expenses(selection, "absolute", "all", signal)).expenses,
  );
  function refresh() {
    workspace.retry();
    expenseData.retry();
  }
  if (!workspace.data) {
    if (workspace.error) return <><h1 className="loading-title">{pages.find((item) => item.id === page)?.name}</h1><RequestError retry={refresh} /></>;
    return <><h1 className="loading-title">{pages.find((item) => item.id === page)?.name}</h1><Loading /></>;
  }

  const { profile, benchmark, attribution } = workspace.data;
  const suggested = {
    overview: ["What should I investigate first?", "What can I learn from this comparison?"],
    expenses: ["Which expense differences are most significant?"],
    opportunities: ["What information would help me assess improvement opportunities?"],
    business: ["What do you know about my business for this period?"],
  }[page];
  function ask(question: string, categoryId?: string, followUp?: ConversationTurn) {
    if (enabled) assistant.ask(question, categoryId, followUp);
    else assistant.setOpen(true);
  }
  return <div className="workspace">
    <div className="workspace-actions">
      {workspace.loading && <span role="status">Refreshing financial data…</span>}
      <button type="button" className="button secondary refresh-button" onClick={refresh} disabled={workspace.loading}
        aria-label="Refresh financial data">
        <RefreshCw size={14} aria-hidden="true" /> <span>Refresh</span>
      </button>
      <button type="button" className="button primary assistant-launch" onClick={() => { if (page === "expenses") assistant.setOpen(true); else assistant.openGeneral(); }}
        aria-haspopup="dialog" aria-expanded={assistant.open}><MessageSquareText size={17} aria-hidden="true" /> Ask MarginLens</button>
    </div>
    {workspace.error && <RequestError retry={refresh} label="Refresh failed. Showing the last available data for this period." />}
    {page === "overview" && <Overview profile={profile} benchmark={benchmark} attribution={attribution}
      expenses={expenseData.data} expenseLoading={expenseData.loading} expenseError={expenseData.error}
      retryExpenses={expenseData.retry} insight={<OverviewInsight controller={overview}
        availability={availability.data ?? (availability.error ? { status: "unavailable" } : undefined)} ask={ask} scenario={openScenario} />} />}
    {page === "expenses" && <ExpenseBenchmarking selection={selection} benchmark={benchmark} attribution={attribution}
      defaultExpenses={expenseData.data} defaultLoading={expenseData.loading} defaultError={expenseData.error}
      retryDefault={expenseData.retry} availability={availability.data} ask={ask} openScenario={openScenario}
      changeCategory={assistant.changeCategory} />}
    {page === "opportunities" && <ImprovementOpportunities profile={profile} benchmark={benchmark} selection={selection}
      availability={availability.data} ask={ask} preset={preset?.input} presetRevision={preset?.revision ?? 0}
      openInvestigation={assistant.openGeneral} insight={assistant.turns.slice().reverse().find((turn) => turn.question === IMPROVEMENT_QUESTION)?.result} />}
    {page === "business" && <BusinessProfile profile={profile} benchmark={benchmark} memory={
      <BusinessMemory selection={selection} availability={availability.data} draft={draft} setDraft={setDraft}
        mutation={{ ...memoryMutation, run: updateMemory }} />} />}
    {assistant.stale && !assistant.open && page !== "overview" && <div className="ai-note" role="status">
      <p>Your business details changed for this period.</p>
      <button type="button" className="button secondary" onClick={assistant.refresh}>Refresh last investigation</button>
    </div>}
    <Assistant controller={assistant} name={profile.company.company_name} availability={availability.data} suggested={suggested}
      scenario={openScenario} reviewDetail={reviewDetail} />
  </div>;
}
