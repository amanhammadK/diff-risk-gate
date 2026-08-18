import { analyzeWithPatterns } from "../src/prReviewer.js";

describe("code-review-agent", () => {
  const mockDiffSummary = {
    title: "Test PR",
    author: "testuser",
    body: "Test description",
    baseBranch: "main",
    headBranch: "feature",
    files: [
      {
        filename: "src/auth.js",
        status: "modified",
        additions: 10,
        deletions: 2,
        patch: '+ const password = "secret123";\n+ eval(userInput);\n+ console.log("debug");'
      },
      {
        filename: "src/utils.js",
        status: "modified",
        additions: 5,
        deletions: 1,
        patch: '+ if (x == y) {\n+   var z = 12345;\n+ }'
      }
    ],
    totalAdditions: 15,
    totalDeletions: 3,
    changedFiles: 2
  };

  test("detects hardcoded secrets", () => {
    const result = analyzeWithPatterns(mockDiffSummary);
    const securityIssues = result.security_issues;
    expect(securityIssues.some(i => i.message.includes("Hardcoded secret"))).toBe(true);
  });

  test("detects eval() usage", () => {
    const result = analyzeWithPatterns(mockDiffSummary);
    const securityIssues = result.security_issues;
    expect(securityIssues.some(i => i.message.includes("eval()"))).toBe(true);
  });

  test("detects console.log", () => {
    const result = analyzeWithPatterns(mockDiffSummary);
    const codeSmells = result.code_smells;
    expect(codeSmells.some(s => s.message.includes("Debug logging"))).toBe(true);
  });

  test("detects var usage", () => {
    const result = analyzeWithPatterns(mockDiffSummary);
    const codeSmells = result.code_smells;
    expect(codeSmells.some(s => s.message.includes("const/let instead of var"))).toBe(true);
  });

  test("detects ==", () => {
    const result = analyzeWithPatterns(mockDiffSummary);
    const violations = result.best_practice_violations;
    expect(violations.some(v => v.message.includes("==="))).toBe(true);
  });

  test("returns decision", () => {
    const result = analyzeWithPatterns(mockDiffSummary);
    expect(["APPROVED", "REQUEST_CHANGES", "COMMENT"]).toContain(result.decision);
  });

  test("returns overall score", () => {
    const result = analyzeWithPatterns(mockDiffSummary);
    expect(result.overall_score).toBeGreaterThanOrEqual(0);
    expect(result.overall_score).toBeLessThanOrEqual(100);
  });

  test("returns language stats", () => {
    const result = analyzeWithPatterns(mockDiffSummary);
    expect(result.language_stats).toBeDefined();
    expect(result.language_stats.javascript).toBeDefined();
  });

  test("clean code gets high score", () => {
    const cleanDiff = {
      ...mockDiffSummary,
      files: [{
        filename: "src/utils.ts",
        status: "modified",
        additions: 5,
        deletions: 1,
        patch: '+ const x = 1;\n+ const y = 2;\n+ export function add(a: number, b: number) {\n+   return a + b;\n+ }'
      }],
      totalAdditions: 5,
      totalDeletions: 1,
      changedFiles: 1
    };
    const result = analyzeWithPatterns(cleanDiff);
    expect(result.overall_score).toBeGreaterThan(70);
    expect(result.security_issues.length).toBe(0);
  });
});
