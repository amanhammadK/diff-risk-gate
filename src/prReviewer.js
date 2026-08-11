import { Octokit } from "@octokit/rest";

const octokit = process.env.GITHUB_TOKEN
    ? new Octokit({ auth: process.env.GITHUB_TOKEN })
    : null;

function parseRepo(repo) {
    if (repo.includes("github.com")) {
        const parts = repo.replace(/\.git$/, "").split("/").slice(-2);
        return { owner: parts[0], repo: parts[1] };
    }
    const [owner, repoName] = repo.split("/");
    return { owner, repo: repoName };
}

export async function fetchPrDiff(owner, repo, prNumber) {
    const { data: pr } = await octokit.pulls.get({ owner, repo, pull_number: prNumber });
    const { data: files } = await octokit.pulls.listFiles({ owner, repo, pull_number: prNumber, per_page: 100 });

    const diffs = files.map(f => ({
        filename: f.filename,
        status: f.status,
        additions: f.additions,
        deletions: f.deletions,
        patch: f.patch || ""
    }));

    return {
        title: pr.title,
        body: pr.body || "",
        author: pr.user.login,
        baseBranch: pr.base.ref,
        headBranch: pr.head.ref,
        files: diffs,
        totalAdditions: files.reduce((s, f) => s + f.additions, 0),
        totalDeletions: files.reduce((s, f) => s + f.deletions, 0),
        changedFiles: files.length
    };
}

export async function listRecentPrs(repoStr, state = "open", perPage = 10) {
    const { owner, repo } = parseRepo(repoStr);
    const { data: prs } = await octokit.pulls.list({
        owner,
        repo,
        state,
        per_page: perPage,
        sort: "updated",
        direction: "desc"
    });

    return prs.map(pr => ({
        number: pr.number,
        title: pr.title,
        author: pr.user.login,
        state: pr.state,
        draft: pr.draft,
        createdAt: pr.created_at,
        updatedAt: pr.updated_at,
        additions: pr.additions,
        deletions: pr.deletions,
        changedFiles: pr.changed_files,
        url: pr.html_url
    }));
}

export async function analyzeWithOpenAI(diffSummary) {
    if (!process.env.OPENAI_API_KEY) return null;

    const resp = await fetch("https://api.openai.com/v1/chat/completions", {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            "Authorization": `Bearer ${process.env.OPENAI_API_KEY}`
        },
        body: JSON.stringify({
            model: process.env.OPENAI_MODEL || "gpt-4o-mini",
            messages: [
                {
                    role: "system",
                    content: `You are a senior code reviewer. Analyze the following PR diff and provide a structured review.
Return JSON with:
{
  "decision": "APPROVED" | "REQUEST_CHANGES" | "COMMENT",
  "summary": "brief overall summary",
  "findings": [
    { "severity": "critical|warning|suggestion", "category": "security|performance|style|logic|testing", "file": "filename", "line": "approx line or null", "message": "description" }
  ]
}
Be specific, reference actual code. Focus on real issues, not style nitpicks.`
                },
                {
                    role: "user",
                    content: `PR: ${diffSummary.title}\nAuthor: ${diffSummary.author}\nChanges: +${diffSummary.totalAdditions}/-${diffSummary.totalDeletions} in ${diffSummary.changedFiles} files\n\n${diffSummary.files.map(f => `--- ${f.filename} (${f.status})\n${f.patch}`).join("\n\n")}`
                }
            ],
            temperature: 0.2,
            response_format: { type: "json_object" }
        })
    });

    if (!resp.ok) return null;
    const data = await resp.json();
    try {
        return JSON.parse(data.choices[0].message.content);
    } catch {
        return null;
    }
}

const PATTERN_RULES = [
    { pattern: /\b(password|secret|api[_-]?key|token|private[_-]?key)\s*[:=]/i, severity: "critical", category: "security", message: "Possible hardcoded secret or credential detected" },
    { pattern: /\beval\s*\(/i, severity: "critical", category: "security", message: "Use of eval() is a security risk" },
    { pattern: /exec\s*\(\s*['"`]/i, severity: "critical", category: "security", message: "Shell command injection risk" },
    { pattern: /\bselect\s+\*\s+from\b/i, severity: "warning", category: "security", message: "SQL query without parameterized input" },
    { pattern: /\bcatch\s*\(\s*\w*\s*\)\s*\{\s*\}/g, severity: "warning", category: "logic", message: "Empty catch block silently swallows errors" },
    { pattern: /\bconsole\.(log|debug|info)\s*\(/g, severity: "suggestion", category: "style", message: "Debug logging left in code" },
    { pattern: /\/\/\s*TODO|\/\/\s*FIXME|\/\/\s*HACK|\/\/\s*XXX/gi, severity: "suggestion", category: "style", message: "Unresolved TODO/FIXME comment" },
    { pattern: /\bsetTimeout\s*\(/g, severity: "warning", category: "logic", message: "setTimeout used — verify this isn't a race condition" },
    { pattern: /\bsetInterval\s*\(/g, severity: "warning", category: "logic", message: "setInterval used — ensure proper cleanup" },
    { pattern: /JSON\.parse\s*\([^)]*\)/g, severity: "suggestion", category: "logic", message: "JSON.parse without try/catch — may throw on malformed input" },
    { pattern: /\+\s*\d+\s*\.\s*\d+/g, severity: "suggestion", category: "logic", message: "Floating point arithmetic — verify precision requirements" },
    { pattern: /\bnew\s+Function\s*\(/i, severity: "critical", category: "security", message: "Dynamic function creation — code injection risk" },
    { pattern: /\brequire\s*\(\s*['"`]\s*\.\./i, severity: "warning", category: "security", message: "Path traversal in require" },
    { pattern: /process\.env\.\w+/g, severity: "suggestion", category: "security", message: "Environment variable access — ensure secrets are not logged" },
];

export function analyzeWithPatterns(diffSummary) {
    const findings = [];
    let hasTests = false;

    for (const file of diffSummary.files) {
        if (/\btest|spec\b/i.test(file.filename)) hasTests = true;
        if (!file.patch) continue;

        for (const rule of PATTERN_RULES) {
            const matches = file.patch.match(rule.pattern);
            if (matches) {
                findings.push({
                    severity: rule.severity,
                    category: rule.category,
                    file: file.filename,
                    line: null,
                    message: rule.message,
                    matchCount: matches.length
                });
            }
        }

        if (file.status === "added" && file.additions > 50 && !hasTests) {
            findings.push({
                severity: "warning",
                category: "testing",
                file: file.filename,
                line: null,
                message: `Large addition (${file.additions} lines) without corresponding test file`
            });
        }

        if (file.filename.includes("package.json") && file.patch.includes("+")) {
            const depAdditions = (file.patch.match(/^\+\s*"/gm) || []).length;
            if (depAdditions > 5) {
                findings.push({
                    severity: "suggestion",
                    category: "logic",
                    file: file.filename,
                    line: null,
                    message: `${depAdditions} dependencies added — verify they are all necessary`
                });
            }
        }
    }

    if (!hasTests && diffSummary.changedFiles > 0) {
        findings.push({
            severity: "suggestion",
            category: "testing",
            file: null,
            line: null,
            message: "No test files found in this PR"
        });
    }

    const criticalCount = findings.filter(f => f.severity === "critical").length;
    const warningCount = findings.filter(f => f.severity === "warning").length;

    let decision = "APPROVED";
    if (criticalCount > 0) decision = "REQUEST_CHANGES";
    else if (warningCount > 2) decision = "REQUEST_CHANGES";
    else if (warningCount > 0) decision = "COMMENT";

    return {
        decision,
        summary: criticalCount > 0
            ? `Found ${criticalCount} critical issue(s) and ${warningCount} warning(s).`
            : warningCount > 0
            ? `Looks reasonable but has ${warningCount} warning(s) to address.`
            : "No significant issues found. Code looks good.",
        findings
    };
}
