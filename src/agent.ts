import { analyzeWithPatterns } from './prReviewer.js';

export async function analyze(input: string, context: any = {}): Promise<any> {
  let diffSummary;
  try {
    diffSummary = JSON.parse(input);
  } catch {
    diffSummary = { files: [], changedFiles: 0, totalAdditions: 0, totalDeletions: 0 };
  }
  const result = analyzeWithPatterns(diffSummary);
  return {
    agent: "pr-review-bot",
    input,
    analysis: result.summary,
    confidence: result.findings.length > 0 ? 0.9 : 0.6,
    recommendations: result.findings.map((f: any) => `${f.severity}: ${f.message}`),
    timestamp: new Date().toISOString(),
    context,
    decision: result.decision,
    findings: result.findings
  };
}

export async function getStatus(): Promise<any> {
  return {
    agent: "pr-review-bot",
    status: "ready",
    version: "1.0.0",
    uptime: process.uptime(),
    hasOpenAI: !!process.env.OPENAI_API_KEY
  };
}