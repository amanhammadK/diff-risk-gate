# Code Review Agent

MCP server for AI-powered PR code review with security scanning, code smell detection, and best practice analysis.

## Features

- **2 tools** — `review_pr` (full PR analysis) and `list_recent_prs` (list recent PRs)
- **Security scanning** — hardcoded secrets, injection vulnerabilities, XSS, weak crypto
- **Code smell detection** — debug logging, TODO comments, magic numbers, empty catch blocks
- **Best practice checks** — missing error handling, `==` vs `===`, async/await issues
- **Test coverage analysis** — detects which changed files have matching tests
- **Complexity metrics** — cyclomatic complexity, nesting depth, function count
- **AI-powered review** — optional OpenAI integration for deeper analysis
- **Pattern-based fallback** — works without API keys using regex pattern matching

## Install

```bash
npm install
```

## Configure

```bash
cp .env.example .env
```

Required: `GITHUB_TOKEN` (for fetching PRs)
Optional: `OPENAI_API_KEY` (for AI-powered review)

## Usage

### With Claude Desktop

Add to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "code-review": {
      "command": "node",
      "args": ["/path/to/code-review-agent/index.js"],
      "env": { "GITHUB_TOKEN": "ghp_xxx" }
    }
  }
}
```

### With opencode

Add to your `opencode.json`:

```json
{
  "mcp": {
    "code-review": {
      "command": "node",
      "args": ["./index.js"],
      "env": { "GITHUB_TOKEN": "ghp_xxx" }
    }
  }
}
```

## Tools

| Tool | Description |
|------|-------------|
| `review_pr` | Fetch a GitHub PR, analyze its diff, and return structured review findings |
| `list_recent_prs` | List recent pull requests for a repository |

## Review Output

The `review_pr` tool returns:

- **decision** — APPROVED, REQUEST_CHANGES, or COMMENT
- **overall_score** — 0-100 quality score
- **security_issues** — hardcoded secrets, injection risks, XSS vulnerabilities
- **code_smells** — debug logging, TODO comments, magic numbers
- **best_practice_violations** — missing error handling, type coercion issues
- **test_coverage** — which files have matching tests
- **complexity** — cyclomatic complexity per file
- **recommendations** — actionable next steps

## License

MIT
