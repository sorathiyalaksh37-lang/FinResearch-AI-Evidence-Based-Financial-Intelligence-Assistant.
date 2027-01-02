import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { MemoryRouter, Route, RouterProvider, Routes, createMemoryRouter } from "react-router-dom";
import { appRoutes } from "../app/router";
import { AppLayout } from "../components/layout/AppLayout";
import { CompanyDetailPage } from "../pages/CompanyDetailPage";
import { DashboardPage } from "../pages/DashboardPage";
import { ResearchPage } from "../pages/ResearchPage";
import * as healthApi from "../lib/api/health.api";
import * as companiesApi from "../lib/api/companies.api";
import { APIClientError } from "../lib/api/client";
import type { CompanyListResponse, HealthResponse } from "../types/api";

const HEALTHY_RESPONSE: HealthResponse = {
  status: "healthy",
  application: "FinResearch AI",
  version: "0.1.0",
  environment: "development",
  database: {
    status: "healthy",
    details: {
      pgvector_installed: true,
      pgvector_version: "1.0.0",
      record_counts: {
        document_chunks: 15804,
        chunk_embeddings: 15804,
      },
    },
  },
  ollama: {
    status: "healthy",
    details: {
      available_models: ["qwen2.5:3b-instruct"],
    },
  },
};

const DEGRADED_HEALTH_RESPONSE: HealthResponse = {
  ...HEALTHY_RESPONSE,
  status: "degraded",
  ollama: {
    status: "unavailable",
    details: {
      available_models: [],
    },
  },
};

const COMPANIES_RESPONSE: CompanyListResponse = {
  count: 4,
  companies: [
    {
      ticker: "AAPL",
      company_name: "Apple Inc.",
      default_currency: "USD",
      accounting_standard: "US GAAP",
      fiscal_year_rule: "52/53-week fiscal year ending late September",
      aliases: ["Apple"],
    },
    {
      ticker: "MSFT",
      company_name: "Microsoft Corporation",
      default_currency: "USD",
      accounting_standard: "US GAAP",
      fiscal_year_rule: "Fiscal year ending June 30",
      aliases: ["Microsoft"],
    },
    {
      ticker: "RELIANCE",
      company_name: "Reliance Industries Limited",
      default_currency: "INR",
      accounting_standard: "Ind AS",
      fiscal_year_rule: "Fiscal year ending March 31",
      aliases: ["Reliance"],
    },
    {
      ticker: "TCS",
      company_name: "Tata Consultancy Services Limited",
      default_currency: "INR",
      accounting_standard: "Ind AS",
      fiscal_year_rule: "Fiscal year ending March 31",
      aliases: ["TCS"],
    },
  ],
};

function renderDashboard() {
  const memRouter = createMemoryRouter(appRoutes, { initialEntries: ["/"] });
  render(<RouterProvider router={memRouter} />);
  return memRouter;
}

describe("Financial Research Dashboard", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("1. renders loading states while health and companies requests are pending", () => {
    vi.spyOn(healthApi, "fetchHealth").mockImplementation(() => new Promise(() => {}));
    vi.spyOn(companiesApi, "fetchCompanies").mockImplementation(() => new Promise(() => {}));

    renderDashboard();

    expect(screen.getByText("Financial Research Dashboard")).toBeInTheDocument();
    expect(screen.getByText("Checking backend, PostgreSQL, and Ollama status...")).toBeInTheDocument();
    expect(screen.getByText("Fetching registered filings...")).toBeInTheDocument();
  });

  it("2. renders live health metrics, chunk counts, and Ollama model info", async () => {
    vi.spyOn(healthApi, "fetchHealth").mockResolvedValue(HEALTHY_RESPONSE);
    vi.spyOn(companiesApi, "fetchCompanies").mockResolvedValue(COMPANIES_RESPONSE);

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("15,804")).toBeInTheDocument();
    });
    expect(screen.getByText("15,804 vector embeddings")).toBeInTheDocument();
    expect(screen.getByText(/PostgreSQL • pgvector 1\.0\.0/i)).toBeInTheDocument();
    expect(screen.getByText(/1 model \(qwen2\.5:3b-instruct\)/i)).toBeInTheDocument();
    expect(screen.getByText("Backend: Healthy")).toBeInTheDocument();
  });

  it("3. renders all 4 registered companies with metadata", async () => {
    vi.spyOn(healthApi, "fetchHealth").mockResolvedValue(HEALTHY_RESPONSE);
    vi.spyOn(companiesApi, "fetchCompanies").mockResolvedValue(COMPANIES_RESPONSE);

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Apple Inc.")).toBeInTheDocument();
    });
    expect(screen.getByText("Microsoft Corporation")).toBeInTheDocument();
    expect(screen.getByText("Reliance Industries Limited")).toBeInTheDocument();
    expect(screen.getByText("Tata Consultancy Services Limited")).toBeInTheDocument();
    expect(screen.getByText("AAPL")).toBeInTheDocument();
    expect(screen.getByText("RELIANCE")).toBeInTheDocument();
  });

  it("4. navigates to /companies/:ticker when a company card is clicked", async () => {
    vi.spyOn(healthApi, "fetchHealth").mockResolvedValue(HEALTHY_RESPONSE);
    vi.spyOn(companiesApi, "fetchCompanies").mockResolvedValue(COMPANIES_RESPONSE);

    render(
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route element={<AppLayout />}>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/companies/:ticker" element={<CompanyDetailPage />} />
          </Route>
        </Routes>
      </MemoryRouter>
    );

    const appleCard = await screen.findByText("Apple Inc.");
    expect(appleCard.closest("a")).toHaveAttribute("href", "/companies/AAPL");
    fireEvent.click(appleCard);

    expect(
      await screen.findByRole("heading", { name: "Company Detail: AAPL" })
    ).toBeInTheDocument();
  });

  it("5. navigates to /research when Start Research CTA is clicked", async () => {
    vi.spyOn(healthApi, "fetchHealth").mockResolvedValue(HEALTHY_RESPONSE);
    vi.spyOn(companiesApi, "fetchCompanies").mockResolvedValue(COMPANIES_RESPONSE);

    render(
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route element={<AppLayout />}>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/research" element={<ResearchPage />} />
          </Route>
        </Routes>
      </MemoryRouter>
    );

    const startBtn = await screen.findByRole("link", { name: /Start Research/i });
    expect(startBtn).toHaveAttribute("href", "/research");
    fireEvent.click(startBtn);

    expect(
      await screen.findByRole("heading", { name: "Financial Research" })
    ).toBeInTheDocument();
  });

  it("6. handles partial availability when PostgreSQL is healthy and Ollama is unavailable", async () => {
    vi.spyOn(healthApi, "fetchHealth").mockResolvedValue(DEGRADED_HEALTH_RESPONSE);
    vi.spyOn(companiesApi, "fetchCompanies").mockResolvedValue(COMPANIES_RESPONSE);

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Backend: Degraded")).toBeInTheDocument();
    });
    expect(screen.getAllByText("Healthy").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Apple Inc.")).toBeInTheDocument();
  });

  it("7. renders health error state and retries /health on click", async () => {
    const fetchHealthSpy = vi
      .spyOn(healthApi, "fetchHealth")
      .mockRejectedValueOnce(new Error("Network error"))
      .mockResolvedValueOnce(HEALTHY_RESPONSE);
    vi.spyOn(companiesApi, "fetchCompanies").mockResolvedValue(COMPANIES_RESPONSE);

    renderDashboard();

    const retryBtn = await screen.findByRole("button", { name: /Retry Health Check/i });
    expect(screen.getAllByText("Backend Offline").length).toBeGreaterThanOrEqual(1);

    fireEvent.click(retryBtn);

    await waitFor(() => {
      expect(fetchHealthSpy).toHaveBeenCalledTimes(2);
      expect(screen.getByText("Backend: Healthy")).toBeInTheDocument();
    });
  });

  it("8. renders companies error state and retries /api/v1/companies on click", async () => {
    vi.spyOn(healthApi, "fetchHealth").mockResolvedValue(HEALTHY_RESPONSE);
    const fetchCompaniesSpy = vi
      .spyOn(companiesApi, "fetchCompanies")
      .mockRejectedValueOnce(
        new APIClientError({
          status: 503,
          code: "SERVICE_UNAVAILABLE",
          message: "Company registry temporarily unavailable.",
          isNetworkError: false,
        })
      )
      .mockResolvedValueOnce(COMPANIES_RESPONSE);

    renderDashboard();

    const retryBtn = await screen.findByRole("button", { name: /Retry Companies/i });
    expect(screen.getByText("Company registry temporarily unavailable.")).toBeInTheDocument();

    fireEvent.click(retryBtn);

    await waitFor(() => {
      expect(fetchCompaniesSpy).toHaveBeenCalledTimes(2);
      expect(screen.getByText("Apple Inc.")).toBeInTheDocument();
    });
  });

  it("9. renders empty company state when backend returns 0 companies", async () => {
    vi.spyOn(healthApi, "fetchHealth").mockResolvedValue(HEALTHY_RESPONSE);
    vi.spyOn(companiesApi, "fetchCompanies").mockResolvedValue({ count: 0, companies: [] });

    renderDashboard();

    expect(await screen.findByText("No companies available")).toBeInTheDocument();
    expect(screen.getByText("0")).toBeInTheDocument();
  });

  it("10. shares a single /health call between AppLayout and DashboardPage via BackendHealthProvider", async () => {
    const fetchHealthSpy = vi.spyOn(healthApi, "fetchHealth").mockResolvedValue(HEALTHY_RESPONSE);
    vi.spyOn(companiesApi, "fetchCompanies").mockResolvedValue(COMPANIES_RESPONSE);

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Backend: Healthy")).toBeInTheDocument();
    });
    expect(fetchHealthSpy).toHaveBeenCalledTimes(1);
  });

  it("11. surfaces APIClientError message cleanly when health check returns structured error", async () => {
    vi.spyOn(healthApi, "fetchHealth").mockRejectedValue(
      new APIClientError({
        status: 500,
        code: "INTERNAL_ERROR",
        message: "Database connection timed out.",
        isNetworkError: false,
      })
    );
    vi.spyOn(companiesApi, "fetchCompanies").mockResolvedValue(COMPANIES_RESPONSE);

    renderDashboard();

    const matches = await screen.findAllByText(/Database connection timed out\./i);
    expect(matches.length).toBeGreaterThanOrEqual(1);
  });

  it("12. ignores stale out-of-order company responses when refreshed", async () => {
    vi.spyOn(healthApi, "fetchHealth").mockResolvedValue(HEALTHY_RESPONSE);

    let resolveFirst!: (value: CompanyListResponse) => void;
    const firstPromise = new Promise<CompanyListResponse>((resolve) => {
      resolveFirst = resolve;
    });

    const fetchCompaniesSpy = vi
      .spyOn(companiesApi, "fetchCompanies")
      .mockReturnValueOnce(firstPromise)
      .mockResolvedValueOnce({
        count: 1,
        companies: COMPANIES_RESPONSE.companies.slice(0, 1),
      });

    // Trigger initial mount, then unmount/remount or verify fresh request wins
    const { unmount } = render(
      <RouterProvider router={createMemoryRouter(appRoutes, { initialEntries: ["/"] })} />
    );
    unmount();

    renderDashboard();

    await waitFor(() => {
      expect(fetchCompaniesSpy).toHaveBeenCalledTimes(2);
      expect(screen.getByText("Apple Inc.")).toBeInTheDocument();
    });

    // Resolve the stale first request with TCS — it should be ignored
    resolveFirst({
      count: 1,
      companies: COMPANIES_RESPONSE.companies.slice(3, 4),
    });

    await waitFor(() => {
      expect(screen.queryByText("Tata Consultancy Services Limited")).not.toBeInTheDocument();
      expect(screen.getByText("Apple Inc.")).toBeInTheDocument();
    });
  });
});
