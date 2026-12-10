import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Logo } from "@/components/brand/Logo";

describe("design system components", () => {
  it("Button renders with accessible name and fires onClick", () => {
    let clicked = false;
    render(
      <Button onClick={() => (clicked = true)} variant="primary">
        Create account
      </Button>
    );
    const btn = screen.getByRole("button", { name: "Create account" });
    btn.click();
    expect(clicked).toBe(true);
    expect(btn).toHaveAttribute("type", "button"); // never submits forms by accident
  });

  it("Button supports disabled state", () => {
    render(<Button disabled>Busy</Button>);
    expect(screen.getByRole("button", { name: "Busy" })).toBeDisabled();
  });

  it("Alert with error role announces itself", () => {
    render(<Alert variant="error">Incorrect email or password.</Alert>);
    expect(screen.getByRole("alert")).toHaveTextContent("Incorrect email or password.");
  });

  it("Badge shows status text", () => {
    render(<Badge variant="warning">pending</Badge>);
    expect(screen.getByText("pending")).toBeInTheDocument();
  });

  it("Logo exposes an accessible label", () => {
    render(<Logo />);
    expect(screen.getByRole("img", { name: /Nuavantra Tech logo/i })).toBeInTheDocument();
    expect(screen.getByText(/Nuavantra\s*Tech/)).toBeInTheDocument();
  });
});
