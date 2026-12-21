/* Targeted milestone checks against the running, budgeted final-browser server. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright-core");

const base = "http://localhost:5174";
const deterministic = "http://localhost:5173";
const output = path.join(__dirname, "../docs/screenshots");
const report = { checks: {}, captures: [], responses: [], browserErrors: [] };
const token = process.env.DEVELOPER_ACCESS_TOKEN;
if (!token || token.length < 32) process.exit(2);
const drawer = (page) => page.getByRole("dialog", { name: "Ask MarginLens" });
const nav = (page, name) => page.getByRole("navigation", { name: "Main navigation" }).getByRole("link", { name }).click();
const scope = (page, id) => page.getByLabel("Demo scenario").selectOption(id);
const scenarioQuestion = "Using the hypothetical simulation, what happens to EBITDA and margin if I reduce fuel expenses by 10% at unchanged turnover? Explain all scenario assumptions and limitations.";
async function capture(page, name, locator) {
  if (locator) await locator.evaluate((element) => element.scrollIntoView({ block: "start" }));
  await page.evaluate(() => document.fonts.ready);
  await page.waitForFunction(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth, undefined, { timeout: 5000 });
  const dimensions = await page.evaluate(() => [document.documentElement.clientWidth, document.documentElement.scrollWidth]);
  assert.ok(dimensions[1] <= dimensions[0], `${name} has horizontal overflow: ${dimensions}`);
  const nameOnDisk = `6-10-${name}.png`;
  await page.screenshot({ path: path.join(output, nameOnDisk), animations: "disabled" });
  report.captures.push(`docs/screenshots/${nameOnDisk}`);
}
async function check(name, run) {
  try {
    await run();
    report.checks[name] = { status: "passed" };
  } catch (error) {
    report.checks[name] = { status: "failed", reason: String(error.message).slice(0, 500) };
  }
}
async function ask(page, text) {
  if (!await drawer(page).isVisible()) await page.getByRole("button", { name: "Ask MarginLens", exact: true }).click();
  const count = await drawer(page).locator(".assistant-message").count();
  await drawer(page).getByLabel("Your question").fill(text);
  await drawer(page).getByRole("button", { name: "Send", exact: true }).click();
  const result = drawer(page).locator(".assistant-message").nth(count);
  await result.waitFor({ timeout: 38500 });
  return result;
}
async function closeAssistant(page) {
  if (await drawer(page).isVisible()) await drawer(page).getByRole("button", { name: "Close assistant" }).click();
}

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.MARGINLENS_CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    headless: true,
  });
  report.browser = browser.version();
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  page.setDefaultTimeout(12000);
  page.on("pageerror", (error) => report.browserErrors.push(error.message));
  page.on("response", async (response) => {
    if (response.request().method() !== "POST" || !/\/(ai|memory)\//.test(response.url())) return;
    try {
      const data = await response.json();
      const duration = response.request().timing().responseEnd;
      report.responses.push({ path: new URL(response.url()).pathname, http: response.status(),
        duration_ms: duration >= 0 ? Math.round(duration) : null, response: data });
    } catch { /* An interrupted browser request can have no body. */ }
  });
  try {
    if (process.argv.includes("--targeted")) {
      await page.goto(base + "/#expenses");
      await check("Mobile assistant after resizing a chart page", async () => {
        await page.getByRole("button", { name: "Staff costs", exact: true }).click();
        const response = await ask(page, "Investigate my higher staff costs. Use confirmed driver context, and explain what further records would help.");
        assert.match(await response.innerText(), /staff|payroll/i);
        await page.setViewportSize({ width: 390, height: 844 });
        await capture(page, "mobile-assistant", response.locator(".ai-summary"));
      });
      await closeAssistant(page);
      await page.setViewportSize({ width: 1440, height: 1000 });
      await scope(page, "SME-002");
      await nav(page, "Overview");
      await check("Oakfield supported limitation", async () => {
        const region = page.getByRole("region", { name: "Profitability insight" });
        await region.locator('[data-response-status="limited"]').waitFor({ timeout: 38500 });
        assert.match(await region.innerText(), /expense|P&L|profit and loss/i);
        await capture(page, "oakfield-limitation");
      });
      await page.goto(deterministic + "#opportunities");
      await check("Summit manual simulation without peer gap", async () => {
        await scope(page, "SME-003");
        await page.getByLabel("Add expense category").selectOption("staff");
        await page.getByLabel("Staff costs reduction percent").fill("5");
        await page.getByText("Benchmark unavailable", { exact: false }).first().waitFor();
      });
      return;
    }
    await page.goto(base);
    await check("Meridian automatic overview", async () => {
      await page.getByText("Below benchmark", { exact: true }).waitFor();
      const insight = page.getByRole("region", { name: "Profitability insight" });
      await insight.locator('[data-response-status="answered"]').waitFor({ timeout: 38500 });
      await page.getByRole("heading", { name: "Expense drivers" }).waitFor();
      await capture(page, "meridian-overview");
    });
    await nav(page, "Business profile & data");
    await check("Explicit confirmation in disposable memory", async () => {
      await page.getByLabel("Business update").fill("We started outsourcing half our drivers on 1 October 2025.");
      await page.getByRole("button", { name: "Find proposed updates" }).click();
      const proposals = page.getByRole("region", { name: "Pending business proposals" });
      await proposals.getByRole("checkbox", { name: "Select Driver employment model" }).check({ timeout: 38500 });
      assert.equal(await page.getByText("Confirmed by you", { exact: false }).count(), 0);
      await capture(page, "business-context-confirmation", await proposals.getByText("Pending proposals", { exact: true }));
      await proposals.getByRole("button", { name: "Confirm and save selected (1)" }).click();
      await page.getByText("Business detail confirmed and saved.").waitFor();
      await page.getByText("Confirmed by you", { exact: false }).first().waitFor();
    });
    await nav(page, "Expense benchmarking");
    await check("Expense benchmarking drill-down", async () => {
      await page.getByRole("button", { name: "Staff costs", exact: true }).click();
      const section = page.locator("#category-detail");
      assert.match(await section.innerText(), /35\.00%/);
      await capture(page, "expense-benchmarking", section);
    });
    await check("Staff investigation using scoped context", async () => {
      const response = await ask(page, "Investigate my higher staff costs. Check staff expense details and confirmed driver employment context, and distinguish an accounting contribution from operational causes.");
      assert.match(await response.innerText(), /staff|payroll/i);
      await response.getByText("What we know", { exact: true }).click();
      await capture(page, "staff-investigation", response.locator(".ai-summary"));
      await page.setViewportSize({ width: 390, height: 844 });
      await capture(page, "mobile-assistant", response.locator(".ai-summary"));
    });
    await closeAssistant(page);
    await page.setViewportSize({ width: 1440, height: 1000 });
    await nav(page, "Improvement opportunities");
    await check("Fuel scenario and deterministic handoff", async () => {
      const result = await ask(page, scenarioQuestion);
      const simulation = result.locator(".ai-simulation");
      await simulation.getByText("£144,000.00", { exact: true }).waitFor();
      await simulation.getByText("7.20%", { exact: true }).waitFor();
      await capture(page, "fuel-simulation", simulation);
      await simulation.getByRole("button", { name: "Open in simulator" }).click();
      assert.equal(await page.getByLabel("Fuel reduction percent").inputValue(), "10");
      await page.getByText("£144,000.00", { exact: false }).first().waitFor();
    });
    await closeAssistant(page);
    await nav(page, "Overview");
    await scope(page, "SME-002");
    await check("Oakfield supported limitation", async () => {
      const region = page.getByRole("region", { name: "Profitability insight" });
      await region.locator('[data-response-status="limited"]').waitFor({ timeout: 38500 });
      assert.match(await region.innerText(), /expense|P&L|profit and loss/i);
      await capture(page, "oakfield-limitation");
    });
    await page.goto(deterministic);
    await check("Atlas offset directions and deterministic fallback", async () => {
      await scope(page, "SME-001");
      await page.getByText("Above benchmark", { exact: true }).waitFor();
      await page.getByText("-0.92 pp", { exact: true }).first().waitFor();
      await nav(page, "Expense benchmarking");
      await page.getByRole("button", { name: "Other operating expenses", exact: true }).waitFor();
      await page.getByRole("button", { name: "Vehicle and equipment maintenance", exact: true }).waitFor();
    });
    await check("Summit insufficient peers with manual simulation", async () => {
      await nav(page, "Overview");
      await scope(page, "SME-003");
      await page.getByText("Peer benchmark unavailable", { exact: true }).waitFor();
      await page.getByText("Too few comparable businesses met the benchmark criteria.", { exact: true }).first().waitFor();
      assert.equal(await page.getByText("Eligible peers", { exact: true }).count(), 0);
      await capture(page, "summit-limitation");
      await nav(page, "Improvement opportunities");
      await page.getByLabel("Add expense category").selectOption("staff");
      await page.getByLabel("Staff costs reduction percent").fill("5");
      await page.getByText("Benchmark unavailable", { exact: false }).first().waitFor();
    });
    await check("Developer access and matching live traces", async () => {
      await page.goto(base + "/developer");
      await page.getByLabel("Access token").fill(token);
      await page.getByRole("button", { name: "Open dashboard" }).click();
      await page.getByRole("heading", { name: "Validation and latency" }).waitFor();
      const rows = page.locator(".developer-table tbody tr");
      assert.ok(await rows.count() >= 5);
      await page.getByRole("button", { name: "Inspect stages" }).first().click();
      await page.getByRole("region", { name: "Request stages" }).waitFor();
      const response = await page.request.get("http://localhost:8019/api/v1/developer/requests", { headers: { Authorization: `Bearer ${token}` } });
      assert.equal(response.status(), 200);
      const denied = await page.request.get("http://localhost:8019/api/v1/developer/requests");
      assert.equal(denied.status(), 401);
      const body = await response.json();
      assert.ok(body.metrics.total_ai_requests >= 5 && body.metrics.provider_calls > body.metrics.total_ai_requests);
      assert.ok(body.metrics.memory.some((row) => row.request_type === "memory_confirm" && row.outcome === "confirmed"));
      assert.ok(!JSON.stringify(body).includes("outsourcing half"));
      report.runtime = body;
      await capture(page, "developer-dashboard");
    });
  } finally {
    await browser.close();
    fs.writeFileSync(process.argv[2], JSON.stringify(report, null, 2), { mode: 0o600 });
    for (const [name, outcome] of Object.entries(report.checks)) console.log(name, outcome.status, outcome.reason ?? "");
    if (Object.values(report.checks).some((outcome) => outcome.status === "failed") || report.browserErrors.length) process.exitCode = 1;
  }
})().catch((error) => { console.error(error); process.exitCode = 1; });
