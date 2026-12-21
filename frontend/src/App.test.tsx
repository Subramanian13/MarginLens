import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { StrictMode } from "react";
import demo from "./test/fixtures/demo-api.json";
import { money, periodLabel, points, ratio, relative } from "./lib/format";

type DemoId = keyof typeof demo.scenarios;
type MockCall = [string, RequestInit];

function responseFor(url: string, options?: RequestInit) {
  const path = new URL(url);
  if (path.pathname.endsWith("/companies")) return Response.json(demo.companies);
  const segments = path.pathname.split("/");
  const scenario = demo.scenarios[segments[5] as DemoId];
  if (path.pathname.endsWith("/api/v1/demo/ai/availability")) return Response.json({ status: "disabled" });
  if (segments[6] === "memory") {
    if (segments[7] === "fields") return Response.json({ fleet_size: { kind: "integer", choices: [], unit: "vehicles", maximum: 100000 } });
    if (segments[7]) return Response.json([]);
    return Response.json({ facts: scenario.profile.context.map((fact) => ({
      context_id: fact.context_id, field: fact.context_key, value: fact.context_value.value,
      unit: "unit" in fact.context_value ? fact.context_value.unit : null, source: fact.source, confirmation_status: fact.confirmation_status,
      effective_from: fact.effective_from, effective_until: fact.effective_until, state: "active", revision_kind: "recorded",
      revision_token: "a".repeat(64),
    })), undated: [], unavailable_fields: [] });
  }
  const route = segments[8];
  if (route === "profile" || route === "attribution") return Response.json(scenario[route]);
  if (route === "expenses") {
    if ("above" in scenario && path.searchParams.get("category_filter") === "above") return Response.json(scenario.above);
    if ("below" in scenario && path.searchParams.get("category_filter") === "below") return Response.json(scenario.below);
    return Response.json(scenario.expenses);
  }
  if (segments[9] === "benchmark-reference" && "reference" in scenario) return Response.json(scenario.reference);
  if (segments[9] === "manual" && "manual" in scenario) {
    const body = JSON.parse(String(options?.body));
    return Response.json("manual_combined" in scenario && body.adjustments.length > 1 ? scenario.manual_combined : scenario.manual);
  }
  return Response.json({}, { status: 404 });
}

const fetchMock = vi.fn<(url: string, options?: RequestInit) => Promise<Response>>();
function mockDefault() {
  fetchMock.mockImplementation(async (url, options) => responseFor(url, options));
}
function navigate(hash: string) {
  act(() => {
    window.history.replaceState(null, "", hash);
    window.dispatchEvent(new Event("hashchange"));
  });
}
async function chooseCompany(id: DemoId) {
  fireEvent.change(await screen.findByLabelText("Demo scenario"), { target: { value: id } });
}
function simulationCalls(suffix: string) {
  return fetchMock.mock.calls.filter(([url]) => url.endsWith(`/simulations/${suffix}`)) as MockCall[];
}

beforeEach(() => {
  window.history.replaceState(null, "", "/");
  mockDefault();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  cleanup();
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

test("formats API ratios, signed differences, negative money and UTC accounting dates", () => {
  expect(ratio("0.11102439")).toBe("11.10%");
  expect(ratio("-0.05")).toBe("-5.00%");
  expect(points("0.06102439")).toBe("+6.10 pp");
  expect(points("-0.0092")).toBe("-0.92 pp");
  expect(points("-0.00000001")).toBe("0.00 pp");
  expect(relative("0.2")).toBe("+20%");
  expect(money("-18400")).toBe("-£18,400.00");
  expect(ratio(null)).toBe("—");
  expect(periodLabel(demo.companies[0].periods[0])).toBe("1 Apr 2025 – 31 Mar 2026");
});

test("defaults to Meridian and renders the real below-benchmark overview", async () => {
  render(<App />);
  expect(screen.getByRole("status").textContent).toContain("Loading");
  expect(await screen.findByText("Below benchmark")).toBeTruthy();
  expect(screen.getAllByText("11.10%").length).toBeGreaterThan(0);
  expect(screen.getByText("£122,048.78")).toBeTruthy();
  expect(await screen.findByText("Above peer ratio")).toBeTruthy();
  expect(screen.getByText("Below peer ratio")).toBeTruthy();
  expect((screen.getByLabelText("Demo scenario") as HTMLSelectElement).value).toBe("SME-004");
});

test("switches to Atlas above benchmark and preserves selection across navigation", async () => {
  render(<App />);
  await screen.findByText("Below benchmark", {}, { timeout: 3000 });
  await chooseCompany("SME-001");
  expect(await screen.findByText("Above benchmark")).toBeTruthy();
  expect(screen.getByText("-£18,400.00")).toBeTruthy();
  navigate("#expenses");
  expect(await screen.findByRole("heading", { name: "Profitability waterfall" })).toBeTruthy();
  expect(await screen.findByRole("button", { name: "Other operating expenses" })).toBeTruthy();
  expect((screen.getByLabelText("Demo scenario") as HTMLSelectElement).value).toBe("SME-001");
});

test("Oakfield retains a margin benchmark while expense data and simulations are unavailable", async () => {
  render(<App />);
  await chooseCompany("SME-002");
  expect(await screen.findByRole("heading", { name: "Expense attribution unavailable" })).toBeTruthy();
  expect(screen.getAllByText("9.56%").length).toBeGreaterThan(0);
  navigate("#expenses");
  expect(screen.getByRole("heading", { name: "Expense benchmarking unavailable" })).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "Profitability waterfall" })).toBeNull();
  navigate("#opportunities");
  expect(screen.getByRole("heading", { name: "Manual simulation unavailable" })).toBeTruthy();
  expect(screen.queryByLabelText("Add expense category")).toBeNull();
});

test("Summit withholds peer results but can simulate its own expenses", async () => {
  render(<App />);
  await chooseCompany("SME-003");
  expect(await screen.findByText("Peer benchmark unavailable")).toBeTruthy();
  expect(screen.getByText("14.00%")).toBeTruthy();
  expect(screen.queryByText("Eligible peers")).toBeNull();
  navigate("#opportunities");
  fireEvent.change(screen.getByLabelText("Add expense category"), { target: { value: "staff" } });
  fireEvent.change(screen.getByLabelText("Staff costs reduction percent"), { target: { value: "10" } });
  expect(await screen.findByText("Benchmark unavailable")).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "Benchmark-reference scenario" })).toBeNull();
});

test("expense filters and sorting are sent to the backend and the waterfall uses supplied balances", async () => {
  window.history.replaceState(null, "", "#expenses");
  render(<App />);
  await screen.findByRole("heading", { name: "Profitability waterfall" });
  const table = await screen.findByRole("table", { name: "Waterfall steps in reconciliation order", hidden: true });
  fireEvent.click(screen.getByText("View waterfall as a table"));
  const totals = demo.scenarios["SME-004"].attribution.attribution;
  expect(within(within(table).getByRole("row", { name: /Your EBITDA margin/ })).getByText(ratio(totals.customer_margin))).toBeTruthy();
  expect(within(table).getAllByText(ratio(totals.peer_margin)).length).toBeGreaterThan(0);
  fireEvent.change(screen.getByLabelText("Show categories"), { target: { value: "below" } });
  fireEvent.change(screen.getByLabelText("Sort by"), { target: { value: "amount" } });
  await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => url.endsWith("expenses?sort=amount&category_filter=below"))).toBe(true));
  const comparison = await screen.findByRole("table", { name: "Customer and peer expense ratios" });
  expect(within(comparison).queryByRole("button", { name: "Fuel" })).toBeNull();
  fireEvent.click(within(comparison).getByRole("button", { name: "Vehicle and equipment maintenance" }));
  expect(screen.getByRole("heading", { name: "Vehicle and equipment maintenance detail" })).toBeTruthy();
  expect(screen.getByText("Middle 50% of comparable businesses")).toBeTruthy();
});

test("manual simulation debounces input, requests ratios and resets results", async () => {
  window.history.replaceState(null, "", "#opportunities");
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Add expense category"), { target: { value: "fuel" } });
  const slider = screen.getByRole("slider", { name: "Fuel reduction slider" });
  expect(slider.getAttribute("max")).toBe("30");
  fireEvent.change(screen.getByLabelText("Fuel reduction percent"), { target: { value: "5" } });
  fireEvent.change(screen.getByLabelText("Fuel reduction percent"), { target: { value: "10" } });
  expect(await screen.findByText("£144,000.00")).toBeTruthy();
  expect(simulationCalls("manual")).toHaveLength(1);
  expect(JSON.parse(String(simulationCalls("manual")[0][1].body))).toEqual({
    adjustments: [{ category_id: "fuel", reduction_percentage: "0.1" }],
  });
  fireEvent.change(screen.getByLabelText("Add expense category"), { target: { value: "staff" } });
  fireEvent.change(screen.getByLabelText("Staff costs reduction percent"), { target: { value: "5" } });
  expect(await screen.findByText("£179,000.00")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Reset scenario" }));
  expect(screen.queryByText("£179,000.00")).toBeNull();
  expect(screen.queryByRole("slider")).toBeNull();
});

test("benchmark-reference simulation submits an eligible category", async () => {
  window.history.replaceState(null, "", "#opportunities");
  render(<App />);
  const reference = await screen.findByLabelText("Above-peer expense");
  await within(reference).findByRole("option", { name: "Fuel" });
  fireEvent.change(reference, { target: { value: "fuel" } });
  fireEvent.click(screen.getByRole("button", { name: "Run reference scenario" }));
  expect(await screen.findByText("£136,614.68")).toBeTruthy();
  expect(JSON.parse(String(simulationCalls("benchmark-reference")[0][1].body))).toEqual({ category_id: "fuel" });
  expect(screen.getByText("8.32% reduction")).toBeTruthy();
});

test("late workspace responses cannot restore the previous scenario", async () => {
  let finish: (response: Response) => void = () => {};
  fetchMock.mockImplementation(async (url, options) => url.endsWith("SME-004-2026/attribution")
    ? new Promise<Response>((resolve) => { finish = resolve; }) : responseFor(url, options));
  render(<App />);
  await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => url.endsWith("SME-004-2026/attribution"))).toBe(true));
  await chooseCompany("SME-001");
  expect(await screen.findByText("Above benchmark")).toBeTruthy();
  await act(async () => finish(Response.json(demo.scenarios["SME-004"].attribution)));
  expect(screen.queryByText("Below benchmark")).toBeNull();
  expect(screen.getByText("Above benchmark")).toBeTruthy();
});

test("an older simulation response cannot replace a newer adjustment", async () => {
  let finish: (response: Response) => void = () => {};
  fetchMock.mockImplementation(async (url, options) => {
    if (url.endsWith("/simulations/manual") && String(options?.body).includes('"0.05"')) {
      return new Promise<Response>((resolve) => { finish = resolve; });
    }
    return responseFor(url, options);
  });
  window.history.replaceState(null, "", "#opportunities");
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Add expense category"), { target: { value: "fuel" } });
  fireEvent.change(screen.getByLabelText("Fuel reduction percent"), { target: { value: "5" } });
  await waitFor(() => expect(simulationCalls("manual")).toHaveLength(1));
  fireEvent.change(screen.getByLabelText("Fuel reduction percent"), { target: { value: "10" } });
  expect(await screen.findByText("£144,000.00")).toBeTruthy();
  await act(async () => finish(Response.json(demo.scenarios["SME-004"].manual_combined)));
  expect(screen.queryByText("£179,000.00")).toBeNull();
  expect(screen.getByText("£144,000.00")).toBeTruthy();
});

test("loading, API error and retry can recover the catalog", async () => {
  fetchMock.mockResolvedValueOnce(Response.json({}, { status: 503 }));
  render(<App />);
  expect(screen.getByRole("status").textContent).toContain("Loading demo companies");
  expect((await screen.findByRole("alert")).textContent).toContain("Demo companies could not be loaded");
  fireEvent.click(screen.getByRole("button", { name: "Retry" }));
  expect(await screen.findByText("Below benchmark")).toBeTruthy();
});

test("clearly handles an empty catalog", async () => {
  fetchMock.mockResolvedValueOnce(Response.json([]));
  render(<App />);
  expect(await screen.findByRole("heading", { name: "No demo companies found" })).toBeTruthy();
  expect(screen.getByLabelText("Demo scenario").hasAttribute("disabled")).toBe(true);
});

test("business profile shows known and unknown context and accessible navigation", async () => {
  window.history.replaceState(null, "", "#business");
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Business profile & data" })).toBeTruthy();
  const nav = screen.getByRole("navigation");
  expect(within(nav).getAllByRole("link")).toHaveLength(4);
  expect(within(nav).getByRole("link", { name: "Business profile & data" }).getAttribute("aria-current")).toBe("page");
  expect(await screen.findByText("Fleet size")).toBeTruthy();
  expect(screen.getByText("Unknown")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Skip to content" })).toBeTruthy();
  expect(screen.getByLabelText("Business update")).toBeTruthy();
});

function aiPayload(url: string, message = "Verified dashboard explanation.", status: "answered" | "limited" | "refused" = "answered") {
  const parts = new URL(url).pathname.split("/");
  const evidence = [{ reference: "E1", kind: "summary", available: true,
    metrics: { turnover: { value: "2000000.00", unit: "GBP", display: "£2,000,000.00" } }, details: {} }];
  return {
    request_id: crypto.randomUUID(), interaction: parts.at(-1), status, reason: null,
    scope: { company_id: parts[5], statement_id: parts[7], period_start: "2025-04-01", period_end: "2026-03-31" },
    answer: {
      status, summary: message, verified_observations: status === "refused" ? [] : [{
        text: "The reported turnover is £2,000,000.00.", topic: "summary", evidence_refs: ["E1"], numerical_claims: [],
      }], hypotheses: [], suggested_actions: [], follow_up_question: "Which costs are worth investigating?",
      limitations: [], simulation_assumptions: [],
    }, evidence,
  };
}
function aiResponse(url: string, message?: string, status?: "limited" | "refused") {
  const data = aiPayload(url, message, status);
  return Response.json({ ...data, scope: { ...data.scope, request_id: data.request_id } });
}
function available(override?: (url: string, options?: RequestInit) => Response | Promise<Response> | undefined) {
  fetchMock.mockImplementation(async (url, options) => {
    const custom = override?.(url, options);
    if (custom) return custom;
    if (url.endsWith("/ai/availability")) return Response.json({ status: "available" });
    if (url.includes("/statements/") && url.includes("/ai/")) return aiResponse(url);
    return responseFor(url, options);
  });
}
function aiCalls(route: string) {
  return fetchMock.mock.calls.filter(([url]) => url.endsWith(`/ai/${route}`));
}
async function sendQuestion(text: string) {
  const panel = await screen.findByRole("dialog", { name: "Ask MarginLens" });
  fireEvent.change(within(panel).getByLabelText("Your question"), { target: { value: text } });
  fireEvent.click(within(panel).getByRole("button", { name: "Send" }));
  return panel;
}

test("automatically explains the overview once in StrictMode and exposes labelled supporting evidence", async () => {
  available();
  render(<StrictMode><App /></StrictMode>);
  await screen.findByText("Verified dashboard explanation.");
  const region = screen.getByRole("region", { name: "Profitability insight" });
  fireEvent.click(within(region).getByText("Supporting evidence"));
  expect(within(region).getAllByText("Reported financials").length).toBeGreaterThan(0);
  expect(within(region).getAllByText("£2,000,000.00").length).toBeGreaterThan(0);
  expect(within(region).queryByText("E1")).toBeNull();
  navigate("#opportunities");
  navigate("#overview");
  expect(await screen.findByText("Verified dashboard explanation.")).toBeTruthy();
  expect(aiCalls("overview")).toHaveLength(1);
});

test("expense explanation is explicit and category-bound", async () => {
  available();
  navigate("#expenses");
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Staff costs" }));
  expect(aiCalls("expense")).toHaveLength(0);
  fireEvent.click(await screen.findByRole("button", { name: "Explain this difference" }));
  await screen.findByText("Verified dashboard explanation.");
  expect(JSON.parse(aiCalls("expense")[0][1]!.body as string)).toEqual({ category_id: "staff" });
});

test("assistant supports suggested questions, bounded history and Escape focus restoration", async () => {
  available((url, options) => url.endsWith("/ai/investigation") ? aiResponse(url,
    JSON.parse(options?.body as string).question === "What should I investigate first?" ? "First validated result." : "Follow-up validated result.") : undefined);
  render(<App />);
  const button = await screen.findByRole("button", { name: "Ask MarginLens" });
  await screen.findByText("Verified dashboard explanation.");
  button.focus();
  fireEvent.click(button);
  const panel = await screen.findByRole("dialog");
  expect(document.activeElement).toBe(within(panel).getByLabelText("Your question"));
  fireEvent.click(within(panel).getByRole("button", { name: "What should I investigate first?" }));
  await within(panel).findByText("First validated result.");
  fireEvent.click(within(panel).getByRole("button", { name: "Continue in assistant" }));
  await sendQuestion("Why is that?");
  await within(panel).findByText("Follow-up validated result.");
  expect(JSON.parse(aiCalls("investigation")[1][1]!.body as string).history).toEqual([
    { question: "What should I investigate first?", summary: "First validated result." },
    { question: "Which costs are worth investigating?", summary: "First validated result." },
  ]);
  fireEvent.keyDown(panel, { key: "Escape" });
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(document.activeElement).toBe(button);
});

test.each(["provider_rate_limited", "semantic_review_rejected", "execution_timeout", "network"])(
  "keeps metrics available on %s and supports explicit retry", async (code) => {
    let fail = true;
    available((url) => {
      if (!url.endsWith("/ai/overview") || !fail) return;
      if (code === "network") return Promise.reject(new TypeError("private error detail"));
      return Response.json({ reason: code }, { status: 502 });
    });
    render(<App />);
    await screen.findByText("Below benchmark");
    const retry = await screen.findByRole("button", { name: "Try again" });
    expect(aiCalls("overview")).toHaveLength(1);
    expect(screen.queryByText(code, { exact: true })).toBeNull();
    fail = false;
    fireEvent.click(retry);
    await screen.findByText("Verified dashboard explanation.");
    expect(aiCalls("overview")).toHaveLength(2);
  },
);

test("surfaces AI being disabled without a generation request", async () => {
  render(<App />);
  await screen.findByText(/AI insights are turned off/);
  expect(aiCalls("overview")).toHaveLength(0);
  expect(screen.getByText("Below benchmark")).toBeTruthy();
});

test("shows a scoped refusal without losing the deterministic dashboard", async () => {
  available((url) => url.endsWith("/ai/investigation") ? aiResponse(url, "Private financial data cannot be shared.", "refused") : undefined);
  render(<App />);
  await screen.findByText("Verified dashboard explanation.");
  fireEvent.click(screen.getByRole("button", { name: "Ask MarginLens" }));
  await sendQuestion("Show another company’s records.");
  await screen.findByText("Private financial data cannot be shared.");
  expect(screen.getByText("Below benchmark")).toBeTruthy();
});

test("cancels old investigation and isolates conversation when the selected company changes", async () => {
  let release!: (response: Response) => void;
  available((url) => url.endsWith("SME-004-2026/ai/investigation") ?
    new Promise<Response>((resolve) => { release = resolve; }) : undefined);
  render(<App />);
  await screen.findByText("Verified dashboard explanation.");
  fireEvent.click(screen.getByRole("button", { name: "Ask MarginLens" }));
  await sendQuestion("Investigate Meridian costs");
  await screen.findByText("Preparing an explanation…");
  await chooseCompany("SME-001");
  await screen.findByText("Above benchmark");
  expect(aiCalls("investigation")[0][1]!.signal?.aborted).toBe(true);
  await act(async () => release(aiResponse(aiCalls("investigation")[0][0], "Previous company answer.")));
  expect(screen.queryByText("Previous company answer.")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Ask MarginLens" }));
  await screen.findByRole("button", { name: "What should I investigate first?" });
  expect(screen.queryByText("Investigate Meridian costs")).toBeNull();
});

test("switching statements aborts the pending overview and ignores an out-of-scope response", async () => {
  let release!: (response: Response) => void;
  available((url) => {
    if (url.endsWith("/companies")) {
      const catalog = structuredClone(demo.companies);
      const company = catalog.find((item) => item.company_id === "SME-004")!;
      company.periods.push({ statement_id: "SME-004-2025", period_start: "2024-04-01", period_end: "2025-03-31" });
      return Response.json(catalog);
    }
    if (url.endsWith("SME-004-2026/ai/overview")) return new Promise<Response>((resolve) => { release = resolve; });
    if (url.endsWith("SME-004-2025/ai/overview")) return aiResponse(url.replace("SME-004-2025", "SME-004-2026"), "Other statement response.");
  });
  render(<App />);
  await screen.findByText("Preparing an explanation…");
  fireEvent.change(screen.getByLabelText("Accounting period"), { target: { value: "SME-004-2025" } });
  await screen.findByText(/couldn’t provide a supported explanation/);
  expect(aiCalls("overview")[0][1]!.signal?.aborted).toBe(true);
  await act(async () => release(aiResponse(aiCalls("overview")[0][0], "Earlier statement response.")));
  expect(screen.queryByText("Other statement response.")).toBeNull();
  expect(screen.queryByText("Earlier statement response.")).toBeNull();
});

test("renders deterministic AI simulation metrics and sends the validated inputs to the existing simulator", async () => {
  available((url) => {
    if (!url.endsWith("/ai/investigation")) return;
    const payload = aiPayload(url, "The fuel scenario is hypothetical.");
    payload.evidence.push({ reference: "E2", kind: "simulation", available: true, details: { scenario: "manual" },
      metrics: {
        hypothetical_ebitda: { display: "£144,000.00", value: "144000.00", unit: "GBP" },
        hypothetical_margin: { display: "7.20%", value: "0.072", unit: "ratio" },
        "fuel.reduction_percentage": { display: "10.00%", value: "0.10", unit: "ratio" },
      } } as unknown as typeof payload.evidence[number]);
    return Response.json({ ...payload, scope: { ...payload.scope, request_id: payload.request_id } });
  });
  navigate("#opportunities");
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Investigate improvement opportunities" }));
  await screen.findByRole("heading", { name: "Hypothetical scenario" });
  expect(screen.getAllByText("7.20%", { exact: true }).length).toBeGreaterThan(0);
  fireEvent.click(screen.getByRole("button", { name: "Open in simulator" }));
  expect((await screen.findByLabelText("Fuel reduction percent") as HTMLInputElement).value).toBe("10");
  await waitFor(() => expect(simulationCalls("manual")).toHaveLength(1));
  expect(aiCalls("investigation")).toHaveLength(1);
});

const draftFact = { value: 23, unit: "vehicles", effective_from: "2025-10-01", effective_until: null };
const proposed = {
  proposal_id: "test-fleet", statement_id: "SME-004-2026", company_id: "SME-004", field: "fleet_size", status: "pending",
  proposed: { fact: draftFact, intent: "change", clarification_required: false, requires_effective_dates: false }, existing: null,
};

test("confirms the reviewed historical card in a dialog and invalidates the cached overview", async () => {
  const historical = {
    context_id: "meridian-driver-april", field: "driver_employment_model", value: "directly employed", unit: null,
    effective_from: "2025-04-01", effective_until: "2025-09-30", confirmation_status: "unconfirmed",
    source: "synthetic_demo_supplement", state: "active", revision_kind: "recorded", revision_token: "a".repeat(64),
  };
  const successor = {
    ...historical, context_id: "meridian-driver-october", value: "partially_outsourced",
    effective_from: "2025-10-01", effective_until: null, confirmation_status: "confirmed", source: "customer_reported",
  };
  const confirmed = {
    ...historical, context_id: "confirmed-april", confirmation_status: "confirmed",
    source: "customer_reported", revision_kind: "confirmation", supersedes_id: historical.context_id,
  };
  let saved = false;
  available((url) => {
    if (url.includes("/memory?")) return Response.json({ facts: [saved ? confirmed : historical, successor],
      undated: [], unavailable_fields: ["overtime_patterns"] });
    if (url.endsWith("/facts/meridian-driver-april/confirm")) { saved = true; return Response.json(confirmed); }
  });
  render(<App />);
  await screen.findByText("Verified dashboard explanation.");
  navigate("#business");
  const past = (await screen.findByText("Directly employed")).closest("article")!;
  const newer = screen.getByText("Partially outsourced").closest("article")!;
  const open = within(past).getByRole("button", { name: "Confirm detail" });
  expect(within(past).getByRole("button", { name: "Correct value" })).toBeTruthy();
  expect(within(past).getByRole("button", { name: "Withdraw" })).toBeTruthy();
  expect(within(newer).queryByRole("button", { name: "Confirm detail" })).toBeNull();
  fireEvent.click(open);
  const dialog = await screen.findByRole("dialog", { name: "Confirm business detail" });
  expect(within(dialog).getByText("Directly employed")).toBeTruthy();
  expect(within(dialog).getByText("1 Apr 2025 – 30 Sept 2025")).toBeTruthy();
  expect(saved).toBe(false);
  fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(saved).toBe(false);
  fireEvent.click(open);
  fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Confirm detail" }));
  await screen.findByText("Business detail confirmed and saved.");
  const requests = fetchMock.mock.calls.filter(([url, init]) => url.includes("/memory") && init?.method === "POST");
  expect(requests).toHaveLength(1);
  expect(new URL(requests[0][0]).pathname).toMatch(/\/facts\/meridian-driver-april\/confirm$/);
  expect(JSON.parse(String(requests[0][1]?.body))).toEqual({
    confirm: true, statement_id: "SME-004-2026", expected_revision: historical.revision_token,
  });
  const updated = screen.getByText("Directly employed").closest("article")!;
  expect(within(updated).getByText("1 Apr 2025 – 30 Sept 2025 · Confirmed by you")).toBeTruthy();
  expect(within(updated).queryByRole("button", { name: "Confirm detail" })).toBeNull();
  expect(within(newer).getByText("From 1 Oct 2025 · Confirmed by you")).toBeTruthy();
  navigate("#overview");
  await screen.findByRole("button", { name: "Refresh overview insight" });
  expect(aiCalls("overview")).toHaveLength(1);
});

test("offers confirmation for known current and undated values and reloads after a stale approval", async () => {
  const current = {
    context_id: "current-count", field: "employee_count", value: 0, unit: "people",
    effective_from: "2025-04-01", effective_until: null, confirmation_status: "unconfirmed",
    source: "synthetic_demo_supplement", state: "active", revision_kind: "recorded", revision_token: "b".repeat(64),
  };
  const undated = { ...current, context_id: "undated-month", field: "peak_trading_months", unit: null, value: ["july"], effective_from: null };
  const unknown = { ...current, context_id: "unknown-fuel", field: "fuel_procurement_model", unit: null, value: "unknown" };
  let changed = false;
  available((url) => {
    if (url.endsWith("/memory")) return Response.json({
      facts: [changed ? { ...current, value: 1, revision_token: "c".repeat(64) } : current, unknown],
      undated: [undated], unavailable_fields: ["overtime_patterns"],
    });
    if (url.endsWith("/facts/current-count/confirm")) {
      changed = true;
      return Response.json({ detail: "stale_context_fact" }, { status: 409 });
    }
  });
  navigate("#business");
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Current facts" }));
  const count = (await screen.findByText("0 people")).closest("article")!;
  expect(within(screen.getByText("July").closest("article")!).getByRole("button", { name: "Confirm detail" })).toBeTruthy();
  expect(within(screen.getByText("Unknown", { exact: true }).closest("article")!).queryByRole("button", { name: "Confirm detail" })).toBeNull();
  fireEvent.click(within(count).getByRole("button", { name: "Confirm detail" }));
  const dialog = await screen.findByRole("dialog");
  fireEvent.click(within(dialog).getByRole("button", { name: "Confirm detail" }));
  await within(dialog).findByRole("alert");
  expect(within(dialog).getByText(/details changed while you were reviewing/)).toBeTruthy();
  fireEvent.click(within(dialog).getByRole("button", { name: "Reload business details" }));
  await screen.findByText("1 people");
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("displays a proposal, records an edited value only on explicit confirmation and offers a refresh", async () => {
  let pending = false;
  available((url) => {
    if (url.endsWith("/proposals/extract")) { pending = true; return Response.json({ status: "proposed", proposals: [proposed] }); }
    if (url.endsWith("/memory/proposals")) return Response.json(pending ? [proposed] : []);
    if (url.endsWith("/proposals/confirm")) { pending = false; return Response.json([{ fact: draftFact }]); }
  });
  render(<App />);
  await screen.findByText("Verified dashboard explanation.");
  navigate("#business");
  fireEvent.change(await screen.findByLabelText("Business update"), { target: { value: "We added a vehicle." } });
  fireEvent.click(screen.getByRole("button", { name: "Find proposed updates" }));
  const proposal = await screen.findByRole("region", { name: "Pending business proposals" });
  expect(within(proposal).getByText("23 vehicles")).toBeTruthy();
  expect(fetchMock.mock.calls.filter(([url]) => url.endsWith("/proposals/confirm"))).toHaveLength(0);
  fireEvent.click(within(proposal).getByRole("button", { name: "Edit proposal" }));
  fireEvent.change(within(proposal).getByRole("spinbutton", { name: "Fleet size" }), { target: { value: "24" } });
  fireEvent.click(within(proposal).getByRole("checkbox", { name: "Select Fleet size" }));
  fireEvent.click(within(proposal).getByRole("button", { name: /Confirm and save selected/ }));
  await screen.findByText("Business detail confirmed and saved.");
  const confirm = fetchMock.mock.calls.find(([url]) => url.endsWith("/proposals/confirm"))!;
  expect(JSON.parse(confirm[1]!.body as string)).toEqual({ confirm: true, proposals: [{ proposal_id: "test-fleet", edit: { ...draftFact, value: 24 } }] });
  navigate("#overview");
  await screen.findByRole("button", { name: "Refresh overview insight" });
  expect(aiCalls("overview")).toHaveLength(1);
});

test("supports rejection, correction and withdrawal with explicit application controls", async () => {
  let pending = true;
  available((url) => {
    if (url.endsWith("/memory/proposals")) return Response.json(pending ? [proposed] : []);
    if (url.endsWith("/test-fleet/reject")) { pending = false; return Response.json(proposed); }
    if (url.endsWith("/correct") || url.endsWith("/withdraw")) return Response.json(draftFact);
  });
  navigate("#business");
  render(<App />);
  const proposals = await screen.findByRole("region", { name: "Pending business proposals" });
  fireEvent.click(within(proposals).getByRole("button", { name: /^Reject$/ }));
  fireEvent.click(within(proposals).getByRole("button", { name: "Confirm rejection" }));
  await screen.findByText("Proposal rejected.");
  const card = screen.getByRole("heading", { name: "Fleet size" }).closest("article")!;
  fireEvent.click(within(card).getByRole("button", { name: "Correct value" }));
  fireEvent.change(within(card).getByRole("spinbutton", { name: "Fleet size" }), { target: { value: "24" } });
  fireEvent.click(within(card).getByRole("button", { name: "Save correction" }));
  await screen.findByText("Correction saved. The earlier version is in the history.");
  fireEvent.click(within(card).getByRole("button", { name: "Withdraw" }));
  fireEvent.click(within(card).getByRole("button", { name: "Confirm withdrawal" }));
  await screen.findByText("Business detail withdrawn. Its history is retained.");
  for (const suffix of ["/correct", "/withdraw"]) {
    const request = fetchMock.mock.calls.find(([url]) => url.endsWith(suffix))!;
    expect(JSON.parse(request[1]!.body as string).confirm).toBe(true);
  }
});

test("changing expense category cancels the old explanation and a late result is discarded", async () => {
  let release!: (response: Response) => void;
  available((url, request) => url.endsWith("/ai/expense") && String(request?.body).includes('"staff"')
    ? new Promise<Response>((resolve) => { release = resolve; }) : undefined);
  navigate("#expenses");
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Staff costs" }));
  fireEvent.click(await screen.findByRole("button", { name: "Explain this difference" }));
  await screen.findByText("Preparing an explanation…");
  fireEvent.click(screen.getByRole("button", { name: "Fuel" }));
  expect(aiCalls("expense")[0][1]!.signal?.aborted).toBe(true);
  fireEvent.click(await screen.findByRole("button", { name: "Explain this difference" }));
  await screen.findByText("Verified dashboard explanation.");
  await act(async () => release(aiResponse(aiCalls("expense")[0][0], "A stale staff response.")));
  expect(screen.queryByText("A stale staff response.")).toBeNull();
});

test("reset cancels an in-flight assistant request and drops the conversation", async () => {
  let release!: (response: Response) => void;
  available((url) => url.endsWith("/ai/investigation") ? new Promise<Response>((resolve) => { release = resolve; }) : undefined);
  navigate("#opportunities");
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Investigate improvement opportunities" }));
  const panel = await screen.findByRole("dialog");
  await within(panel).findByText("Preparing an explanation…");
  fireEvent.click(within(panel).getByRole("button", { name: "Reset conversation" }));
  expect(aiCalls("investigation")[0][1]!.signal?.aborted).toBe(true);
  await act(async () => release(aiResponse(aiCalls("investigation")[0][0], "An old investigation.")));
  expect(screen.queryByText("An old investigation.")).toBeNull();
  expect(within(panel).getByRole("heading", { name: "How can I help?" })).toBeTruthy();
});

test("overview places margin comparison and expense drivers ahead of detailed AI evidence", async () => {
  available();
  render(<App />);
  const heading = await screen.findByRole("heading", { name: "EBITDA margin comparison" });
  const insight = await screen.findByRole("region", { name: "Profitability insight" });
  await within(insight).findByText("Verified dashboard explanation.");
  expect(heading.compareDocumentPosition(insight) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Expense drivers" })).toBeTruthy();
  expect(within(insight).getByText("Supporting evidence").closest("details")?.open).toBe(false);
  expect(within(insight).getByText("What we know").closest("details")?.open).toBe(false);
});

test("confirming period-relevant context discards old assistant output and offers a new investigation", async () => {
  let staged = false;
  available((url) => {
    if (url.endsWith("/proposals/extract")) { staged = true; return Response.json({ status: "proposed", proposals: [proposed] }); }
    if (url.endsWith("/memory/proposals")) return Response.json(staged ? [proposed] : []);
    if (url.endsWith("/proposals/confirm")) { staged = false; return Response.json([{ fact: draftFact }]); }
    if (url.endsWith("/ai/investigation")) return aiResponse(url, "Earlier context analysis.");
  });
  navigate("#opportunities");
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Investigate improvement opportunities" }));
  const panel = await screen.findByRole("dialog");
  await within(panel).findByText("Earlier context analysis.");
  fireEvent.keyDown(panel, { key: "Escape" });
  navigate("#business");
  fireEvent.change(await screen.findByLabelText("Business update"), { target: { value: "Our fleet grew in October." } });
  fireEvent.click(screen.getByRole("button", { name: "Find proposed updates" }));
  fireEvent.click(await screen.findByRole("checkbox", { name: "Select Fleet size" }));
  fireEvent.click(screen.getByRole("button", { name: /Confirm and save selected/ }));
  const refresh = await screen.findByRole("button", { name: "Refresh last investigation" });
  expect(screen.queryByText("Earlier context analysis.")).toBeNull();
  expect(aiCalls("investigation")).toHaveLength(1);
  fireEvent.click(refresh);
  await within(await screen.findByRole("dialog")).findByText("Earlier context analysis.");
  expect(JSON.parse(aiCalls("investigation")[1][1]!.body as string).history).toEqual([]);
});

test("a confirmation that finishes after navigation invalidates the same statement's cached overview", async () => {
  let complete!: (response: Response) => void;
  available((url) => {
    if (url.endsWith("/memory/proposals")) return Response.json([proposed]);
    if (url.endsWith("/proposals/confirm")) return new Promise<Response>((resolve) => { complete = resolve; });
  });
  render(<App />);
  await screen.findByText("Verified dashboard explanation.");
  navigate("#business");
  fireEvent.click(await screen.findByRole("checkbox", { name: "Select Fleet size" }));
  fireEvent.click(screen.getByRole("button", { name: /Confirm and save selected/ }));
  await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => url.endsWith("/proposals/confirm"))).toBeTruthy());
  navigate("#overview");
  await act(async () => complete(Response.json([{ fact: draftFact }])));
  await screen.findByRole("button", { name: "Refresh overview insight" });
  expect(screen.queryByText("Verified dashboard explanation.")).toBeNull();
  expect(aiCalls("overview")).toHaveLength(1);
});
