import { beforeEach, describe, expect, it } from "vitest";

import { answerCaAdvisor } from "@/lib/caAdvisor";
import {
  addDocumentToVault,
  deleteLegacyVault,
  hasLegacyVault,
  importLegacyVaultIntoScope,
  LEGACY_STORAGE_KEY,
  loadDocumentVault,
  resetSampleDocumentVault,
} from "@/lib/docVault";
import { currentIndianFY, fromPaise, roundRupeeHalfUp, toPaise } from "@/lib/money";
import {
  computeTaxComparison,
  deriveTaxProfileFromSources,
  findTaxSavingGaps,
  runAuditReconciliation,
} from "@/lib/taxEngine";

describe("Phase 1 financial correctness & zero fabrication", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("handles canonical paise, rounding, and Indian FY conventions", () => {
    expect(toPaise(10.005)).toBe(1001);
    expect(fromPaise(toPaise(1234.56))).toBe(1234.56);
    expect(roundRupeeHalfUp(100.5)).toBe(101);
    expect(currentIndianFY(new Date("2026-03-31T10:00:00Z"))).toBe("FY 2025-26");
    expect(currentIndianFY(new Date("2026-04-01T10:00:00Z"))).toBe("FY 2026-27");
  });

  it("never auto-seeds demo documents for authenticated accounts and isolates users", () => {
    const userA = { userId: "user-a", isGuest: false };
    const userB = { userId: "user-b", isGuest: false };
    const guest = { userId: "guest-1", isGuest: true };

    expect(loadDocumentVault(userA)).toEqual([]);
    expect(loadDocumentVault(userB)).toEqual([]);
    expect(() => resetSampleDocumentVault(userA)).toThrow();

    // Guest gets explicit demo samples marked isDemoSample=true
    const guestDocs = loadDocumentVault(guest);
    expect(guestDocs.length).toBeGreaterThan(0);
    expect(guestDocs.every((d) => d.isDemoSample)).toBe(true);

    // Adding a document for user A does not leak to user B
    addDocumentToVault("Form 16 A", "Gross Salary: ₹12,00,000\nTDS Deducted: ₹80,000", 120, userA);
    expect(loadDocumentVault(userA)).toHaveLength(1);
    expect(loadDocumentVault(userB)).toHaveLength(0);
  });

  it("keeps legacy vault untouched until explicit import/delete and skips demo samples", () => {
    localStorage.setItem(
      LEGACY_STORAGE_KEY,
      JSON.stringify([
        { id: "doc-form16-2526", title: "Sample", docType: "form16", sizeBytes: 10, uploadedAt: "", chunks: [], extracted: {} },
        { id: "real-doc-1", title: "My Real Form 16", docType: "form16", sizeBytes: 50, uploadedAt: "", chunks: [], extracted: { grossIncome: 1_000_000 } },
      ])
    );
    const userA = { userId: "user-a", isGuest: false };
    expect(hasLegacyVault()).toBe(true);
    // Loading user A vault must NOT silently migrate legacy docs
    expect(loadDocumentVault(userA)).toEqual([]);

    const res = importLegacyVaultIntoScope(userA);
    expect(res.imported).toBe(1);
    expect(res.skippedDemo).toBe(1);
    expect(hasLegacyVault()).toBe(false);
    expect(loadDocumentVault(userA)[0]?.id).toBe("real-doc-1");
    deleteLegacyVault();
  });

  it("leaves missing tax facts null/unknown and reports incomplete instead of inventing salary", () => {
    const profile = deriveTaxProfileFromSources([]);
    expect(profile.grossSalary).toBeNull();
    expect(profile.tdsPaid).toBeNull();
    expect(profile.deduction80C).toBeNull();

    const comp = computeTaxComparison(profile);
    expect(comp.status).toBe("incomplete");
    expect(comp.recommended).toBeNull();
    expect(comp.newRegime).toBeNull();

    const gaps = findTaxSavingGaps(profile);
    expect(gaps.every((g) => g.used === null && g.remaining === null)).toBe(true);
  });

  it("detects real Form 16 vs AIS TDS mismatch instead of fabricating a match", () => {
    const userScope = { userId: "u1", isGuest: false };
    addDocumentToVault("Form 16", "Gross Salary: ₹15,00,000\nTDS Deducted: ₹1,50,000", 100, userScope);
    addDocumentToVault("AIS 26AS", "Annual Information Statement\nSalary TDS Reported: ₹1,40,000", 100, userScope);
    const docs = loadDocumentVault(userScope);

    const audit = runAuditReconciliation(docs, []);
    const tdsCheck = audit.checks.find((c) => c.id === "chk-form16");
    expect(tdsCheck?.status).toBe("warning");
    expect(tdsCheck?.detail).toContain("mismatch");
    expect(tdsCheck?.detail).not.toContain("HDFC ERGO");
    expect(tdsCheck?.detail).not.toContain("1,96,000");
  });

  it("never fabricates SQL or semantic-search tool traces in local CA advisor", () => {
    const res = answerCaAdvisor("Compare Old vs New tax regime", [], { userId: "u-empty", isGuest: false });
    expect(res.tool_trace).toEqual([]);
    expect(res.reply).toContain("(Incomplete)");
    expect(res.reply).toContain("no database SQL query was executed");
  });
});
