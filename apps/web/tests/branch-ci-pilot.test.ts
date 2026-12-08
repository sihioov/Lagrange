import { describe, expect, it } from "vitest";

describe("branch CI pilot", () => {
  it("keeps the typecheck failure isolated to this Web test", () => {
    const expected: number = "develop";
    expect(expected).toBe("develop");
  });
});
