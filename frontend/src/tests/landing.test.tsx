import { render, screen, fireEvent } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MemoryRouter } from "react-router-dom";
import LandingPage from "@/features/landing/LandingPage";

function renderLanding() {
  return render(
    <MemoryRouter>
      <LandingPage />
    </MemoryRouter>
  );
}

describe("landing page", () => {
  it("renders the brand and the three required CTAs", () => {
    renderLanding();
    expect(screen.getAllByText(/Nuavantra\s*Tech/i).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: /Create Agency Account/i }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: /Admin Login/i }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: /Employee Login/i }).length).toBeGreaterThan(0);
  });

  it("links to the signup, admin login and employee login routes", () => {
    renderLanding();
    const hrefs = screen.getAllByRole("link").map((a) => a.getAttribute("href"));
    expect(hrefs).toContain("/signup");
    expect(hrefs).toContain("/admin-login");
    expect(hrefs).toContain("/employee-login");
  });

  it("has no fabricated metric numbers in the hero illustration", () => {
    const { container } = renderLanding();
    // The hero illustration must stay abstract — no fake KPI digits.
    const heroText = container.querySelector("main")?.textContent ?? "";
    expect(heroText).not.toMatch(/\$[\d,]+/);
    expect(heroText).not.toMatch(/CTR\s*[:=]?\s*\d/);
    expect(heroText).not.toMatch(/\d+%?\s*(ROAS|impressions|conversions)/i);
  });

  it("toggles FAQ entries", () => {
    renderLanding();
    const q = screen.getByRole("button", { name: /What is Nuavantra Tech\?/i });
    expect(q.getAttribute("aria-expanded")).toBe("true");
    fireEvent.click(q);
    expect(q.getAttribute("aria-expanded")).toBe("false");
  });

  it("shows an honest pricing placeholder (no fake prices)", () => {
    renderLanding();
    expect(screen.getByText(/Simple pricing, coming soon/i)).toBeInTheDocument();
    expect(screen.getByText(/finalising plans/i)).toBeInTheDocument();
    expect(screen.queryAllByText(/\$\d+/)).toHaveLength(0);
  });
});
