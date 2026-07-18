import { describe, it, expect } from "vitest";
import { analyze, getStatus } from "../src/agent.js";
describe("pr-review-bot", () => {
  it("should analyze input", async () => {
    const r = await analyze("test input");
    expect(r).toHaveProperty("analysis");
    expect(r).toHaveProperty("confidence");
  });
  it("should return status", async () => {
    const r = await getStatus();
    expect(r).toHaveProperty("status", "ready");
  });
});
