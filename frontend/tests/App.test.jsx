import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import App from "../src/App";

describe("QuotaForge Frontend", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders landing page with headline and demo evaluation buttons", async () => {
    global.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 401,
      headers: new Headers({ "content-type": "application/json" }),
      json: async () => ({ detail: "unauthenticated" }),
    });

    render(<App />);
    expect(
      await screen.findByText(/Give every participant AI access\. Keep every request accountable\./i)
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Explore Admin Demo/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Explore Participant Demo/i })).toBeInTheDocument();
  });

  it("navigates to admin dashboard on demo login and renders KPIs", async () => {
    global.fetch = vi.fn(async (url) => {
      if (String(url).includes("/api/auth/me")) {
        return {
          ok: false,
          status: 401,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({}),
        };
      }
      if (String(url).includes("/api/auth/demo-login")) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({
            user: { id: 1, name: "Alex Rivera", email: "admin@quotaforge.local", role: "admin" },
            csrf_token: "csrf-123",
            operating_mode: "demo",
            is_demo_mode: true,
          }),
        };
      }
      if (String(url).includes("/api/admin/analytics/overview")) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({
            operating_mode: "demo",
            is_demo_mode: true,
            kpis: {
              total_participants: 50,
              active_participants: 46,
              active_api_keys: 46,
              total_requests: 180,
              successful_requests: 155,
              failed_requests: 25,
              total_input_tokens: 95000,
              total_output_tokens: 45000,
              total_estimated_cost_usd: "14.250000",
              total_allocated_participant_usd: "650.000000",
              remaining_org_budget_usd: "2485.750000",
              outstanding_reserved_usd: "0.500000",
              budget_utilization_pct: 0.59,
              avg_latency_ms: 82,
              p95_latency_ms: 210,
            },
            charts: {
              requests_over_time: [],
              tokens_over_time: [],
              cost_over_time: [],
              model_distribution: [],
              budget_consumption: [],
              top_consumers: [],
              status_distribution: [],
              participant_activity: [],
            },
            warnings: [],
          }),
        };
      }
      return {
        ok: true,
        status: 200,
        headers: new Headers({ "content-type": "application/json" }),
        json: async () => ({ items: [] }),
      };
    });

    render(<App />);
    const btn = await screen.findByRole("button", { name: /Explore Admin Demo/i });
    fireEvent.click(btn);

    await waitFor(() => {
      expect(screen.getByText(/Organization Overview/i)).toBeInTheDocument();
      expect(screen.getByText(/46 \/ 50/)).toBeInTheDocument();
    });
  });
});
