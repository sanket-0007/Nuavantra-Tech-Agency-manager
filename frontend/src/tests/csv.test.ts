import { describe, expect, it, vi } from "vitest";
import { downloadCsv, escapeCsvCell, toCsv } from "@/lib/csv";

describe("escapeCsvCell — formula-injection protection (§17.6)", () => {
  it("prefixes formula triggers with a single quote", () => {
    expect(escapeCsvCell('=HYPERLINK("http://evil","click")')).toBe(
      `"'=HYPERLINK(""http://evil"",""click"")"`
    );
    expect(escapeCsvCell("=1+1")).toBe("'=1+1");
    expect(escapeCsvCell("+cmd|'/c calc'!A0")).toBe("'+cmd|'/c calc'!A0");
    expect(escapeCsvCell("-2+3+cmd")).toBe("'-2+3+cmd");
    expect(escapeCsvCell("@SUM(A1)")).toBe("'@SUM(A1)");
    expect(escapeCsvCell("\tTAB")).toBe("'\tTAB");
    expect(escapeCsvCell("\rCR")).toBe('"\'\rCR"');
  });

  it("quotes commas, quotes and newlines", () => {
    expect(escapeCsvCell("a,b")).toBe('"a,b"');
    expect(escapeCsvCell('say "hi"')).toBe('"say ""hi"""');
    expect(escapeCsvCell("line1\nline2")).toBe('"line1\nline2"');
  });

  it("passes plain text and numbers through unchanged", () => {
    expect(escapeCsvCell("Acme Co")).toBe("Acme Co");
    expect(escapeCsvCell(1500)).toBe("1500");
    expect(escapeCsvCell(0)).toBe("0");
    expect(escapeCsvCell(null)).toBe("");
    expect(escapeCsvCell(undefined)).toBe("");
  });

  it("still quotes an injected cell that also contains a comma", () => {
    expect(escapeCsvCell("=A1,B2")).toBe('"\'=A1,B2"');
  });
});

describe("toCsv", () => {
  it("joins headers and rows with a trailing newline", () => {
    const csv = toCsv(["Name", "Amount"], [["Acme", 100], ["Beta, Inc", 50]]);
    expect(csv).toBe("Name,Amount\nAcme,100\n\"Beta, Inc\",50\n");
  });

  it("neutralises injected cells inside rows", () => {
    const csv = toCsv(["Note"], [["=cmd|'/c calc'!A0"]]);
    expect(csv).toContain("'=cmd");
    expect(csv).not.toMatch(/\n=/);
  });
});

describe("downloadCsv", () => {
  it("creates a BOM-prefixed blob and triggers a download", () => {
    const createObjectURL = vi.fn((_blob: Blob) => "blob:mock");
    const revokeObjectURL = vi.fn();
    vi.stubGlobal("URL", { createObjectURL, revokeObjectURL });
    const click = vi.fn();
    const origCreate = document.createElement.bind(document);
    vi.spyOn(document, "createElement").mockImplementation((tag: string) => {
      const el = origCreate(tag);
      if (tag === "a") {
        Object.defineProperty(el, "click", { value: click });
      }
      return el;
    });

    downloadCsv("invoices.csv", "A,B\n1,2\n");

    expect(createObjectURL).toHaveBeenCalledTimes(1);
    const blob = createObjectURL.mock.calls[0][0];
    expect(blob.type).toContain("text/csv");
    expect(click).toHaveBeenCalledTimes(1);
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:mock");

    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });
});
