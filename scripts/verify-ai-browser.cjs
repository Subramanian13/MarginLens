/* Explicit browser checks. Use playwright-core and an installed Chrome binary. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright-core");

const root = path.resolve(__dirname, "..");
const output = path.join(root, "docs/screenshots");
const base = "http://localhost:5174/";
const disabled = "http://localhost:5173/";
const report = { browser: "", checks: {}, responses: [], captures: [], pageErrors: [] };
const expected = { "SME-004": "Below benchmark", "SME-001": "Above benchmark",
  "SME-002": "Expense attribution unavailable", "SME-003": "Peer benchmark unavailable" };

const navigation = (page, name) => page.getByRole("navigation", { name: "Main navigation" })
  .getByRole("link", { name, exact: true }).click();
const scenario = (page, id) => page.getByLabel("Demo scenario").selectOption(id);
const drawer = (page) => page.getByRole("dialog", { name: "Ask MarginLens" });
const answer = (page) => drawer(page).locator(".assistant-message").last();

async function screenshot(page, name, fullPage = false) {
  await page.evaluate(() => document.fonts.ready);
  const dimensions = await page.evaluate(() => [document.documentElement.clientWidth, document.documentElement.scrollWidth]);
  assert.ok(dimensions[1] <= dimensions[0], `${name} overflows: ${dimensions}`);
  await page.screenshot({ path: path.join(output, `6-9-${name}.png`), fullPage, animations: "disabled" });
  report.captures.push(`docs/screenshots/6-9-${name}.png`);
}

async function check(name, run) {
  try {
    await run();
    report.checks[name] = { status: "passed" };
  } catch (error) {
    report.checks[name] = { status: "failed", error: String(error.message).slice(0, 400) };
  }
}

function tracePage(page) {
  page.on("pageerror", (error) => report.pageErrors.push(error.message));
  page.on("response", async (resp) => {
    const request = resp.request();
    if (request.method() !== "POST" || !/\/(?:ai|memory)\//.test(resp.url())) return;
    try {
      const body = await resp.json();
      report.responses.push({
        route: new URL(resp.url()).pathname, http: resp.status(), request: request.postDataJSON(),
        duration_ms: Math.round(request.timing().responseEnd), body,
      });
    } catch { /* Aborted requests can lack a browser-readable body. */ }
  });
}

async function overview(page, id) {
  await page.getByText(expected[id], { exact: true }).first().waitFor();
  const region = page.getByRole("region", { name: "Profitability insight" });
  await region.locator("[data-response-status]").waitFor({ timeout: 39500 });
  return region;
}

async function ask(page, text) {
  if (!await drawer(page).count()) await page.getByRole("button", { name: "Ask MarginLens", exact: true }).click();
  const count = await drawer(page).locator(".assistant-message").count();
  await drawer(page).getByLabel("Your question").fill(text);
  await drawer(page).getByRole("button", { name: "Send", exact: true }).click();
  await drawer(page).locator(".assistant-message").nth(count).waitFor({ timeout: 39500 });
  return answer(page);
}

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.MARGINLENS_CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    headless: true,
  });
  report.browser = browser.version();
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1 });
  page.setDefaultTimeout(12000);
  tracePage(page);
  try {
    if (process.argv.includes("--targeted")) {
      await page.goto(base + "#expenses");
      await check("Meridian staff expense evidence and screenshot", async () => {
        await page.getByRole("button", { name: "Staff costs", exact: true }).click();
        const expense = page.getByRole("region", { name: "Expense insight" });
        await expense.getByRole("button", { name: "Explain this difference" }).click();
        await expense.locator("[data-response-status]").waitFor({ timeout: 39500 });
        await expense.getByText("Supporting evidence", { exact: true }).click();
        await expense.locator(".ai-evidence").getByText("Your ratio", { exact: true }).first().waitFor();
        await expense.locator(".ai-summary").evaluate((element) => element.scrollIntoView({ block: "start" }));
        await screenshot(page, "meridian-expense-insight");
      });
      await navigation(page, "Improvement opportunities");
      await check("Meridian hypothetical fuel scenario retry", async () => {
        const result = await ask(page, "Using the hypothetical simulation, what happens to EBITDA and margin if I reduce fuel expenses by 10% at unchanged turnover? Explain all scenario assumptions and limitations.");
        const simulation = result.locator(".ai-simulation");
        await simulation.getByRole("heading", { name: "Hypothetical scenario" }).waitFor();
        await simulation.getByText("£144,000.00", { exact: true }).waitFor();
        await simulation.getByText("7.20%", { exact: true }).waitFor();
        await simulation.getByText("Assumptions and limitations", { exact: true }).click();
        await simulation.evaluate((element) => element.scrollIntoView({ block: "start" }));
        await screenshot(page, "meridian-hypothetical");
        await simulation.getByRole("button", { name: "Open in simulator" }).click();
        assert.equal(await page.getByLabel("Fuel reduction percent").inputValue(), "10");
        await page.getByText("£144,000.00", { exact: true }).waitFor();
      });
      await check("Conditional improvement investigation", async () => {
        if (await drawer(page).count()) await page.keyboard.press("Escape");
        const finished = page.waitForResponse((r) => r.request().method() === "POST" && r.url().includes("/ai/investigation"), { timeout: 39500 });
        await page.getByRole("button", { name: "Investigate improvement opportunities" }).click();
        const response = await finished;
        assert.equal(response.status(), 200);
        await drawer(page).locator(".assistant-message").last().waitFor({ timeout: 39500 });
        assert.ok(await answer(page).getByRole("heading", { name: "What we know" }).count());
        await screenshot(page, "meridian-improvements");
      });
      return;
    }
    await page.goto(base);
    await check("Meridian automatic overview", async () => {
      const region = await overview(page, "SME-004");
      assert.equal(await region.locator("[data-response-status]").getAttribute("data-response-status"), "answered");
      const summary = await region.locator(".ai-summary").innerText();
      assert.ok(summary.length > 20);
      await screenshot(page, "meridian-overview");
    });
    await navigation(page, "Expense benchmarking");
    await page.getByRole("button", { name: "Staff costs", exact: true }).click();
    const expense = page.getByRole("region", { name: "Expense insight" });
    await check("Meridian staff expense explanation", async () => {
      await expense.getByRole("button", { name: "Explain this difference" }).click();
      await expense.locator("[data-response-status]").waitFor({ timeout: 39500 });
      await expense.getByText("Supporting evidence", { exact: true }).click();
      await expense.locator(".ai-evidence").getByText("Your ratio", { exact: true }).first().waitFor();
      await expense.scrollIntoViewIfNeeded();
      await screenshot(page, "meridian-expense-insight");
    });
    await check("Meridian staff investigation", async () => {
      await expense.getByRole("button", { name: "Investigate further" }).click();
      await answer(page).waitFor({ timeout: 39500 });
      assert.ok(await answer(page).getByRole("heading", { name: "What we know" }).count());
      await answer(page).getByText("Supporting evidence", { exact: true }).click();
      await screenshot(page, "meridian-assistant");
    });
    if (await drawer(page).count()) await page.keyboard.press("Escape");
    await navigation(page, "Improvement opportunities");
    await check("Meridian hypothetical fuel scenario", async () => {
      const result = await ask(page, "Using the hypothetical simulation, what happens to EBITDA and margin if I reduce fuel expenses by 10% at unchanged turnover?");
      await result.getByRole("heading", { name: "Hypothetical scenario" }).waitFor();
      await result.locator(".ai-simulation").getByText("£144,000.00", { exact: true }).waitFor();
      await result.locator(".ai-simulation").getByText("7.20%", { exact: true }).waitFor();
      await screenshot(page, "meridian-hypothetical");
      await result.getByRole("button", { name: "Open in simulator" }).click();
      assert.equal(await page.getByLabel("Fuel reduction percent").inputValue(), "10");
      await page.getByText("£144,000.00", { exact: true }).waitFor();
    });
    if (await drawer(page).count()) await page.keyboard.press("Escape");
    await navigation(page, "Business profile & data");
    await check("Memory proposal and explicit confirmation", async () => {
      await page.getByLabel("Business update").fill("We started outsourcing half our drivers on 1 October 2025.");
      await page.getByRole("button", { name: "Find proposed updates" }).click();
      await page.getByRole("checkbox", { name: "Select Driver employment model" }).check({ timeout: 39500 });
      await page.getByText("Awaiting confirmation", { exact: false }).first().waitFor();
      assert.equal(await page.getByText("Customer-reported and confirmed", { exact: false }).count(), 0);
      await page.getByRole("region", { name: "Pending business proposals" }).scrollIntoViewIfNeeded();
      await screenshot(page, "memory-proposal");
      await page.getByRole("button", { name: "Confirm and save selected (1)" }).click();
      await page.getByText("Business detail confirmed and saved.", { exact: true }).waitFor();
      await page.getByText("Customer-reported and confirmed", { exact: false }).first().waitFor();
      await page.getByRole("heading", { name: "Business context", exact: true }).scrollIntoViewIfNeeded();
      await screenshot(page, "business-profile-confirmed");
    });
    await check("Investigation uses newly confirmed context", async () => {
      const result = await ask(page, "Use my business context to explain how the way I employed drivers changed during the selected financial year. Distinguish what I confirmed from earlier synthetic context, and don't assume this caused a profit gap.");
      const content = await result.innerText();
      assert.match(content, /outsourc/i);
      assert.match(content, /October|2025-10-01/i);
      assert.match(content, /synthetic|unconfirmed/i);
      await page.setViewportSize({ width: 390, height: 844 });
      await screenshot(page, "mobile-assistant");
    });
    if (await drawer(page).count()) await page.keyboard.press("Escape");
    await page.setViewportSize({ width: 1440, height: 1000 });
    await check("Scenario switch during pending AI request", async () => {
      await page.getByRole("button", { name: "Ask MarginLens", exact: true }).click();
      await drawer(page).getByLabel("Your question").fill("What should I investigate first about my fuel expenses?");
      const outgoing = page.waitForRequest((r) => r.method() === "POST" && r.url().includes("SME-004-2026/ai/investigation"));
      await drawer(page).getByRole("button", { name: "Send", exact: true }).click();
      await outgoing;
      await page.keyboard.press("Escape");
      await scenario(page, "SME-001");
      await navigation(page, "Overview");
      await overview(page, "SME-001");
      await page.getByRole("button", { name: "Ask MarginLens", exact: true }).click();
      assert.equal(await drawer(page).getByText("What should I investigate first about my fuel expenses?", { exact: true }).count(), 0);
      await page.keyboard.press("Escape");
    });
    await check("Atlas above-benchmark overview", async () => {
      await scenario(page, "SME-001");
      await navigation(page, "Overview");
      const region = await overview(page, "SME-001");
      const text = await region.innerText();
      assert.match(text, /ahead|above|higher overall|stronger|better/i);
      await screenshot(page, "atlas-overview");
    });
    await check("Oakfield missing P&L", async () => {
      await scenario(page, "SME-002");
      const region = await overview(page, "SME-002");
      assert.match(await region.innerText(), /P&L|profit and loss|expense breakdown|expense attribution/i);
      await screenshot(page, "oakfield-limitation", true);
    });
    await check("Summit insufficient peers and manual simulation", async () => {
      await scenario(page, "SME-003");
      const region = await overview(page, "SME-003");
      assert.match(await region.innerText(), /too few|insufficient|not enough/i);
      assert.equal(await region.getByText("Eligible peers", { exact: true }).count(), 0);
      await screenshot(page, "summit-limitation");
      await page.setViewportSize({ width: 390, height: 844 });
      await screenshot(page, "mobile-overview", true);
      await page.setViewportSize({ width: 820, height: 1180 });
      await navigation(page, "Improvement opportunities");
      await page.getByLabel("Add expense category").selectOption("staff");
      await page.getByLabel("Staff costs reduction percent").fill("5");
      await page.getByText("Benchmark unavailable", { exact: true }).waitFor();
    });
    await check("AI disabled and keyboard focus", async () => {
      await page.setViewportSize({ width: 1440, height: 1000 });
      await page.goto(disabled);
      await page.getByText("Below benchmark", { exact: true }).waitFor();
      await page.getByText("AI insights are turned off in this workspace.", { exact: false }).first().waitFor();
      await screenshot(page, "ai-unavailable");
      const trigger = page.getByRole("button", { name: "Ask MarginLens", exact: true });
      await trigger.focus();
      await page.keyboard.press("Enter");
      await drawer(page).getByLabel("Your question").waitFor();
      assert.equal(await drawer(page).getByLabel("Your question").evaluate((element) => document.activeElement === element), true);
      await page.keyboard.press("Escape");
      assert.equal(await trigger.evaluate((element) => document.activeElement === element), true);
    });
  } finally {
    await browser.close();
    const file = process.argv[2];
    if (file) fs.writeFileSync(file, JSON.stringify(report, null, 2), { mode: 0o600 });
    for (const [name, result] of Object.entries(report.checks)) console.log(name, result.status, result.error ?? "");
    console.log(`Chrome ${report.browser}; captures ${report.captures.length}; page errors ${report.pageErrors.length}`);
    if (Object.values(report.checks).some((result) => result.status !== "passed") || report.pageErrors.length) process.exitCode = 1;
  }
})().catch((error) => { console.error(error); process.exitCode = 1; });
