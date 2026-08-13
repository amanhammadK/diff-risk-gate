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

function detectLanguage(filename) {
    const ext = filename.split(".").pop().toLowerCase();
    const map = {
        ts: "typescript", tsx: "typescript", js: "javascript", jsx: "javascript",
        py: "python", rb: "ruby", go: "go", rs: "rust", java: "java",
        php: "php", cs: "csharp", cpp: "cpp", c: "c", swift: "swift",
        kt: "kotlin", sql: "sql", sh: "shell", bash: "shell",
        yml: "yaml", yaml: "yaml", json: "json", xml: "xml",
        html: "html", css: "css", scss: "scss", less: "less",
        md: "markdown", dockerfile: "docker", tf: "terraform",
    };
    return map[ext] || ext;
}

function isConfigFile(filename) {
    return /\b(package\.json|tsconfig|eslint|prettier|\.env|\.gitignore|docker|Makefile|Gemfile|requirements|setup\.py|pyproject|cargo)\b/i.test(filename);
}

function isTestFile(filename) {
    return /\b(test|spec|__tests__|__mocks__|\.test\.|\.spec\.|_test\.|_spec\.)/i.test(filename);
}

function calculateComplexity(patch) {
    if (!patch) return { cyclomatic: 0, nesting: 0, functions: 0 };
    const lines = patch.split("\n").filter(l => l.startsWith("+") && !l.startsWith("+++"));

    let cyclomatic = 1;
    let maxNesting = 0;
    let currentNesting = 0;
    let functions = 0;

    for (const line of lines) {
        const trimmed = line.replace(/^\+/, "").trim();

        if (/\b(if|else if|elsif|elif|case|when|catch|except|&&|\|\|)\b/.test(trimmed)) cyclomatic++;
        if (/\b(for|while|do|loop|repeat|each|map|filter|reduce)\b/.test(trimmed)) cyclomatic++;
        if (/\b(switch|match)\b/.test(trimmed)) cyclomatic += 2;

        const opens = (trimmed.match(/[{(]/g) || []).length;
        const closes = (trimmed.match(/[})]/g) || []).length;
        currentNesting += opens - closes;
        if (currentNesting < 0) currentNesting = 0;
        if (currentNesting > maxNesting) maxNesting = currentNesting;

        if (/\b(function|def|func|fn|const\s+\w+\s*=\s*(?:async\s*)?\(|=>\s*{)/.test(trimmed)) functions++;
    }

    return { cyclomatic, nesting: maxNesting, functions };
}

function detectSecurityIssues(patch, filename) {
    const issues = [];
    if (!patch) return issues;

    const addedLines = patch.split("\n")
        .filter(l => l.startsWith("+") && !l.startsWith("+++"))
        .map(l => l.replace(/^\+/, ""));

    const addedText = addedLines.join("\n");
    const addedLineNums = [];
    let lineNum = 0;
    for (const line of patch.split("\n")) {
        if (line.startsWith("@@")) {
            const m = line.match(/\+(\d+)/);
            if (m) lineNum = parseInt(m[1]) - 1;
        } else if (line.startsWith("+") && !line.startsWith("+++")) {
            lineNum++;
            addedLineNums.push({ line: lineNum, text: line.replace(/^\+/, "") });
        } else if (!line.startsWith("-") || line.startsWith("---")) {
            lineNum++;
        }
    }

    const secretPatterns = [
        { pattern: /\b(password|secret|api[_-]?key|token|private[_-]?key|access[_-]?key|auth[_-]?token)\s*[:=]\s*["'`][^"'`]+["'`]/i, severity: "critical", message: "Hardcoded secret or credential detected" },
        { pattern: /(?:aws[_-]?(?:access[_-]?key|secret))\s*[:=]\s*["'`][A-Z0-9]+["'`]/i, severity: "critical", message: "AWS credential hardcoded" },
        { pattern: /\b(sk_live|pk_live|rk_live|sk_test)\b/, severity: "critical", message: "Stripe API key exposed" },
        { pattern: /\bghp_[A-Za-z0-9]{36}\b/, severity: "critical", message: "GitHub personal access token exposed" },
        { pattern: /\b(AIza[A-Za-z0-9_-]{35})\b/, severity: "critical", message: "Google API key exposed" },
        { pattern: /\b(eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,})\b/, severity: "warning", message: "JWT token in code (may be test data)" },
    ];

    const injectionPatterns = [
        { pattern: /\bexec\s*\(\s*['"`]/i, severity: "critical", message: "Shell command injection risk â€” user input in exec()" },
        { pattern: /\beval\s*\(/i, severity: "critical", message: "eval() usage â€” code injection risk" },
        { pattern: /\bnew\s+Function\s*\(/i, severity: "critical", message: "Dynamic function creation â€” code injection risk" },
        { pattern: /\binnerHTML\s*=/i, severity: "critical", message: "innerHTML assignment â€” XSS vulnerability" },
        { pattern: /\bdocument\.write\s*\(/i, severity: "warning", message: "document.write() â€” XSS risk if input not sanitized" },
        { pattern: /\$\{.*\}.*(?:SELECT|INSERT|UPDATE|DELETE|DROP|CREATE|ALTER)/i, severity: "critical", message: "SQL injection â€” template literal in SQL query" },
        { pattern: /\+\s*['"`].*(?:SELECT|INSERT|UPDATE|DELETE)\s/i, severity: "critical", message: "SQL injection â€” string concatenation in SQL query" },
        { pattern: /dangerouslySetInnerHTML/i, severity: "warning", message: "React dangerouslySetInnerHTML â€” potential XSS" },
        { pattern: /\breq\.(params|query|body)\b(?!\.)/g, severity: "warning", message: "Unvalidated request parameter â€” ensure server-side validation" },
        { pattern: /\bos\.system\s*\(/i, severity: "critical", message: "os.system() â€” shell injection risk in Python" },
        { pattern: /\bsubprocess\.\w+\(.*shell\s*=\s*True/i, severity: "critical", message: "subprocess with shell=True â€” shell injection risk" },
    ];

    const cryptoPatterns = [
        { pattern: /\b(md5|sha1)\b(?![\w.]*(?:hash|lib))/i, severity: "warning", message: "Weak hash algorithm (MD5/SHA1) â€” use SHA-256+" },
        { pattern: /\bMath\.random\b/, severity: "warning", message: "Math.random() â€” not cryptographically secure" },
        { pattern: /\brandom\.random\b/i, severity: "warning", message: "Python random.random() â€” not secure for tokens/keys" },
    ];

    const allPatterns = [...secretPatterns, ...injectionPatterns, ...cryptoPatterns];

    for (const { pattern, severity, message } of allPatterns) {
        for (const { line, text } of addedLineNums) {
            if (pattern.test(text)) {
                issues.push({ severity, category: "security", file: filename, line, message });
            }
        }
    }

    if (filename.includes(".env") || filename.includes(".env.")) {
        issues.push({ severity: "critical", category: "security", file: filename, line: null, message: "Environment file changes â€” ensure no secrets are committed" });
    }

    if (filename.includes("docker") && addedText.includes("EXPOSE")) {
        issues.push({ severity: "warning", category: "security", file: filename, line: null, message: "Docker EXPOSE â€” verify ports are intentionally public" });
    }

    return issues;
}

function detectCodeSmells(patch, filename) {
    const smells = [];
    if (!patch) return smells;

    const addedLines = patch.split("\n")
        .filter(l => l.startsWith("+") && !l.startsWith("+++"))
        .map(l => l.replace(/^\+/, "").trim());

    const addedText = addedLines.join("\n");

    let lineNum = 0;
    for (const line of patch.split("\n")) {
        if (line.startsWith("@@")) {
            const m = line.match(/\+(\d+)/);
            if (m) lineNum = parseInt(m[1]) - 1;
        } else if (line.startsWith("+") && !line.startsWith("+++")) {
            lineNum++;
            const text = line.replace(/^\+/, "").trim();

            if (/\bconsole\.(log|debug|info|warn|error)\s*\(/.test(text) && !filename.includes("test")) {
                smells.push({ severity: "suggestion", category: "style", file: filename, line: lineNum, message: "Debug logging left in code" });
            }
            if (/\/\/\s*TODO|\/\/\s*FIXME|\/\/\s*HACK|\/\/\s*XXX|\/\/\s*BUG|\/\/\s*WORKAROUND/i.test(text)) {
                smells.push({ severity: "suggestion", category: "style", file: filename, line: lineNum, message: `Unresolved ${text.match(/\/\/\s*(TODO|FIXME|HACK|XXX|BUG|WORKAROUND)/i)?.[0] || "TODO"} comment` });
            }
            if (/\bvar\s+/.test(text)) {
                smells.push({ severity: "suggestion", category: "style", file: filename, line: lineNum, message: "Use const/let instead of var" });
            }

            const magicNums = text.match(/(?<![\w.])\b(?:[2-9]\d{2,}|[1-9]\d{3,})\b(?![\w.])/g);
            if (magicNums && !/import|require|version|test|mock/.test(text)) {
                smells.push({ severity: "suggestion", category: "logic", file: filename, line: lineNum, message: `Magic number(s): ${magicNums.join(", ")} â€” consider named constants` });
            }
        } else if (!line.startsWith("-") || line.startsWith("---")) {
            lineNum++;
        }
    }

    const addedTextLines = addedLines.join("\n");
    const longFunctions = addedTextLines.match(/(?:function|def|func|fn)\s+\w+[\s\S]*?{[\s\S]*?}/g);
    if (longFunctions) {
        for (const fn of longFunctions) {
            if (fn.split("\n").length > 40) {
                smells.push({ severity: "warning", category: "logic", file: filename, line: null, message: `Large function (${fn.split("\n").length} lines) â€” consider splitting` });
            }
        }
    }

    if (addedTextLines.match(/\b(catch\s*\(\s*\w*\s*\)\s*\{\s*\})/g)) {
        smells.push({ severity: "warning", category: "logic", file: filename, line: null, message: "Empty catch block â€” silently swallows errors" });
    }

    if (addedTextLines.match(/\b(process\.env\.\w+)/g) && !filename.includes("env")) {
        smells.push({ severity: "suggestion", category: "security", file: filename, line: null, message: "Direct process.env access â€” validate and type-check at boundaries" });
    }

    return smells;
}

function detectBestPracticeViolations(patch, filename) {
    const violations = [];
    if (!patch) return violations;

    const addedLines = patch.split("\n")
        .filter(l => l.startsWith("+") && !l.startsWith("+++"))
        .map(l => l.replace(/^\+/, "").trim());

    const addedText = addedLines.join("\n");
    const lang = detectLanguage(filename);

    if (/\bfetch\s*\(/.test(addedText) && !/\.catch|await|try/.test(addedText)) {
        violations.push({ severity: "warning", category: "logic", file: filename, line: null, message: "fetch() without error handling â€” add .catch() or try/catch" });
    }

    if (/\baxios\.\w+\(/.test(addedText) && !/\.catch|await|try/.test(addedText)) {
        violations.push({ severity: "warning", category: "logic", file: filename, line: null, message: "Axios call without error handling" });
    }

    if (/\bJSON\.parse\s*\(/.test(addedText) && !/try/.test(addedText)) {
        violations.push({ severity: "warning", category: "logic", file: filename, line: null, message: "JSON.parse without try/catch â€” throws on malformed input" });
    }

    if (/\bNumber\s*\(/.test(addedText) || /\bparseInt\s*\(/.test(addedText)) {
        if (!/isNaN|validate|check/.test(addedText)) {
            violations.push({ severity: "suggestion", category: "logic", file: filename, line: null, message: "Numeric conversion without NaN check" });
        }
    }

    if (/\bnew\s+Date\s*\(\s*\)/.test(addedText)) {
        violations.push({ severity: "suggestion", category: "style", file: filename, line: null, message: "new Date() â€” consider a date utility library for timezone handling" });
    }

    if (/\bsetTimeout\s*\(\s*(?:function|\()/.test(addedText) && !/clearTimeout|\.cancel/.test(addedText)) {
        violations.push({ severity: "suggestion", category: "logic", file: filename, line: null, message: "setTimeout without cleanup â€” potential memory leak" });
    }

    if (/\bsetInterval\s*\(/.test(addedText) && !/clearInterval/.test(addedText)) {
        violations.push({ severity: "suggestion", category: "logic", file: filename, line: null, message: "setInterval without clearInterval â€” potential memory leak" });
    }

    if (/\bawait\s+/.test(addedText) && !/async/.test(addedText) && (lang === "typescript" || lang === "javascript")) {
        if (!addedLines.some(l => /\basync\b/.test(l))) {
            violations.push({ severity: "warning", category: "logic", file: filename, line: null, message: "await used without async context" });
        }
    }

    if (/==(?!=)/.test(addedText) && !/null|undefined/.test(addedText)) {
        if (lang === "typescript" || lang === "javascript") {
            violations.push({ severity: "suggestion", category: "style", file: filename, line: null, message: "Use === instead of ==" });
        }
    }

    return violations;
}

function detectTestCoverage(files, diffSummary) {
    const changedNonTestFiles = files.filter(f => !isTestFile(f.filename));
    const testFiles = files.filter(f => isTestFile(f.filename));
    const hasTests = testFiles.length > 0;

    const coverage = [];
    const uncovered = [];

    for (const file of changedNonTestFiles) {
        const hasMatchingTest = testFiles.some(t =>
            t.filename.includes(file.filename.replace(/\.\w+$/, "")) ||
            t.filename.includes(file.filename.split("/").pop()?.replace(/\.\w+$/, "") || "")
        );

        if (hasMatchingTest) {
            coverage.push(file.filename);
        } else {
            uncovered.push(file.filename);
        }
    }

    const report = {
        hasTests,
        testFilesChanged: testFiles.length,
        coveredFiles: coverage,
        uncoveredFiles: uncovered,
        coverageRatio: changedNonTestFiles.length > 0
            ? Math.round((coverage.length / changedNonTestFiles.length) * 100)
            : 100,
    };

    const issues = [];
    if (!hasTests && changedNonTestFiles.length > 0) {
        issues.push({
            severity: "warning",
            category: "testing",
            file: null,
            line: null,
            message: `No test files in this PR â€” ${changedNonTestFiles.length} source file(s) changed without tests`
        });
    }

    const largeChanges = changedNonTestFiles.filter(f => f.additions > 50 && !isConfigFile(f.filename));
    for (const file of largeChanges) {
        issues.push({
            severity: "warning",
            category: "testing",
            file: file.filename,
            line: null,
            message: `Large change (+${file.additions} lines) without dedicated test file`
        });
    }

    return { report, issues };
}

function calculateOverallScore(findings) {
    let score = 100;

    for (const f of findings) {
        if (f.severity === "critical") score -= 20;
        else if (f.severity === "warning") score -= 8;
        else if (f.severity === "suggestion") score -= 2;
    }

    return Math.max(0, Math.min(100, score));
}

export function analyzeWithPatterns(diffSummary) {
    const findings = [];
    const securityIssues = [];
    const codeSmells = [];
    const bestPracticeViolations = [];
    const testCoverageResult = { report: null, issues: [] };

    const testFiles = diffSummary.files.filter(f => isTestFile(f.filename));

    for (const file of diffSummary.files) {
        securityIssues.push(...detectSecurityIssues(file.patch, file.filename));
        codeSmells.push(...detectCodeSmells(file.patch, file.filename));
        bestPracticeViolations.push(...detectBestPracticeViolations(file.patch, file.filename));
    }

    const testResult = detectTestCoverage(diffSummary.files, diffSummary);
    testCoverageResult.report = testResult.report;
    testCoverageResult.issues = testResult.issues;

    findings.push(...securityIssues, ...codeSmells, ...bestPracticeViolations, ...testResult.issues);

    const allLanguageStats = {};
    for (const file of diffSummary.files) {
        const lang = detectLanguage(file.filename);
        if (!allLanguageStats[lang]) allLanguageStats[lang] = { files: 0, additions: 0, deletions: 0 };
        allLanguageStats[lang].files++;
        allLanguageStats[lang].additions += file.additions;
        allLanguageStats[lang].deletions += file.deletions;
    }

    const complexityStats = [];
    for (const file of diffSummary.files) {
        if (file.patch) {
            const c = calculateComplexity(file.patch);
            if (c.cyclomatic > 1 || c.nesting > 2 || c.functions > 0) {
                complexityStats.push({ file: file.filename, ...c });
            }
        }
    }

    const criticalCount = findings.filter(f => f.severity === "critical").length;
    const warningCount = findings.filter(f => f.severity === "warning").length;
    const suggestionCount = findings.filter(f => f.severity === "suggestion").length;

    let decision = "APPROVED";
    if (criticalCount > 0) decision = "REQUEST_CHANGES";
    else if (warningCount > 3) decision = "REQUEST_CHANGES";
    else if (warningCount > 0) decision = "COMMENT";

    const overallScore = calculateOverallScore(findings);

    const recommendations = [];
    if (criticalCount > 0) recommendations.push(`Fix ${criticalCount} critical issue(s) before merging`);
    if (warningCount > 0) recommendations.push(`Address ${warningCount} warning(s)`);
    if (!testResult.report?.hasTests) recommendations.push("Add tests for changed source files");
    if (diffSummary.totalAdditions > 200) recommendations.push("Large PR â€” consider breaking into smaller changes");
    if (complexityStats.some(c => c.cyclomatic > 10)) recommendations.push("High cyclomatic complexity detected â€” refactor complex functions");

    const summary = [
        `Analyzed ${diffSummary.changedFiles} files (+${diffSummary.totalAdditions}/-${diffSummary.totalDeletions}).`,
        `Languages: ${Object.entries(allLanguageStats).map(([l, s]) => `${l}(${s.files})`).join(", ")}.`,
        `Found ${criticalCount} critical, ${warningCount} warning(s), ${suggestionCount} suggestion(s).`,
        `Test coverage: ${testResult.report?.coverageRatio || 0}% of changed source files have matching tests.`,
    ].join(" ");

    return {
        decision,
        summary,
        overall_score: overallScore,
        security_issues: securityIssues,
        code_smells: codeSmells,
        best_practice_violations: bestPracticeViolations,
        test_coverage: testResult.report,
        findings,
        complexity: complexityStats,
        language_stats: allLanguageStats,
        recommendations,
    };
}
