import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import axios from "axios";
import { appRoutes } from "../app/router";
import { normalizeAxiosError } from "../lib/api/client";
import * as healthApi from "../lib/api/health.api";
import * as companiesApi from "../lib/api/companies.api";

describe("FinResearch AI Frontend Foundation", () => {
  it("renders Dashboard route and layout even if backend is offline", async () => {
    vi.spyOn(healthApi, "fetchHealth").mockRejectedValueOnce(new Error("offline"));
    vi.spyOn(companiesApi, "fetchCompanies").mockRejectedValueOnce(new Error("offline"));
    const memRouter = createMemoryRouter(appRoutes, { initialEntries: ["/"] });
    render(<RouterProvider router={memRouter} />);
    expect(
      await screen.findByRole("heading", { name: "Financial Research Dashboard" })
    ).toBeInTheDocument();
    expect(screen.getByText("FinResearch AI")).toBeInTheDocument();
  });

  it("navigates to /research, /companies/:ticker, and fallback 404", async () => {
    vi.spyOn(healthApi, "fetchHealth").mockResolvedValue({
      status: "healthy",
      application: "FinResearch AI",
      version: "0.7.2",
      environment: "development",
      database: { status: "healthy", details: {} },
      ollama: { status: "healthy", details: {} },
    });

    const r1 = createMemoryRouter(appRoutes, { initialEntries: ["/research"] });
    render(<RouterProvider router={r1} />);
    expect(await screen.findByRole("heading", { name: "Financial Research" })).toBeInTheDocument();

    const r2 = createMemoryRouter(appRoutes, { initialEntries: ["/companies/aapl"] });
    render(<RouterProvider router={r2} />);
    expect(await screen.findByRole("heading", { name: "Company Detail: AAPL" })).toBeInTheDocument();

    const r3 = createMemoryRouter(appRoutes, { initialEntries: ["/does-not-exist"] });
    render(<RouterProvider router={r3} />);
    expect(await screen.findByRole("heading", { name: "Page Not Found" })).toBeInTheDocument();
  });

  it("normalizes Axios network and HTTP errors safely", () => {
    const netErr = Object.assign(new Error("Network Error"), { isAxiosError: true });
    vi.spyOn(axios, "isAxiosError").mockReturnValueOnce(true);
    const normNet = normalizeAxiosError(netErr);
    expect(normNet.isNetworkError).toBe(true);
    expect(normNet.code).toBe("NETWORK_ERROR");

    const http503 = Object.assign(new Error("Service Unavailable"), {
      isAxiosError: true,
      response: { status: 503, data: { detail: "Ollama unavailable" } },
    });
    vi.spyOn(axios, "isAxiosError").mockReturnValueOnce(true);
    const norm503 = normalizeAxiosError(http503);
    expect(norm503.status).toBe(503);
    expect(norm503.message).toBe("Ollama unavailable");
  });
});
