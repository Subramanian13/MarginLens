import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.resetModules();
});

test("developer view is separately disabled by default", async () => {
  vi.stubEnv("VITE_DEVELOPER_VIEW", "false");
  const { default: Page } = await import("./developer");
  render(<Page />);
  expect(screen.getByRole("heading", { name: "Page unavailable" })).toBeTruthy();
  expect(screen.queryByRole("navigation")).toBeNull();
});

test("developer access uses a request header and handles an empty runtime dataset", async () => {
  vi.stubEnv("VITE_DEVELOPER_VIEW", "true");
  const none = { numerator: 0, denominator: 0, value: null };
  const report = { days: 7, truncated: false, requests: [], metrics: {
    total_ai_requests: 0, provider_calls: 0, usage_reports: 0, outcomes: {}, semantic_review: {},
    initial_validation: none, correction_rate: none, correction_recovery: none, p50_ms: null, p95_ms: null,
    input_tokens: null, cached_input_tokens: null, output_tokens: null, estimated_total_usd: null,
    estimated_per_completed_usd: null, priced_completed_requests: 0, completed_requests: 0, tools: [], memory: [],
  } };
  const fetch = vi.fn(async () => Response.json(report));
  vi.stubGlobal("fetch", fetch);
  const { default: Page } = await import("./developer");
  render(<Page />);
  fireEvent.change(screen.getByLabelText("Access token"), { target: { value: "test-developer-token" } });
  fireEvent.click(screen.getByRole("button", { name: "Open dashboard" }));
  await screen.findByText("No recorded requests match these filters.");
  expect(fetch).toHaveBeenCalledWith(expect.stringContaining("/api/v1/developer/requests"), expect.objectContaining({
    cache: "no-store", headers: { Authorization: "Bearer test-developer-token" },
  }));
  expect(screen.queryByText("test-developer-token")).toBeNull();
  fireEvent.change(screen.getByLabelText("Outcome"), { target: { value: "withheld" } });
  await screen.findByText("No recorded requests match these filters.");
  expect(fetch).toHaveBeenLastCalledWith(expect.stringContaining("outcome=withheld"), expect.any(Object));
});

test("developer view does not render metrics after the backend rejects credentials", async () => {
  vi.stubEnv("VITE_DEVELOPER_VIEW", "true");
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({}, { status: 401 })));
  const { default: Page } = await import("./developer");
  render(<Page />);
  fireEvent.change(screen.getByLabelText("Access token"), { target: { value: "wrong" } });
  fireEvent.click(screen.getByRole("button", { name: "Open dashboard" }));
  await screen.findByText(/Access token rejected/);
  expect(screen.queryByRole("heading", { name: "Recent requests" })).toBeNull();
});
