import { afterEach, describe, expect, it, vi } from "vitest";
import { isInvitedEtfSyntheticMode } from "@/lib/products/invited-etf-mode";

vi.mock("server-only", () => ({}));

afterEach(() => vi.unstubAllEnvs());

describe("invited ETF runtime mode", () => {
  it("enables the invited landing only for the exact server-side synthetic value", () => {
    vi.stubEnv("INVITED_ETF_MODE", "synthetic");
    expect(isInvitedEtfSyntheticMode()).toBe(true);

    vi.stubEnv("INVITED_ETF_MODE", "");
    expect(isInvitedEtfSyntheticMode()).toBe(false);

    vi.stubEnv("INVITED_ETF_MODE", "true");
    expect(isInvitedEtfSyntheticMode()).toBe(false);
  });
});
