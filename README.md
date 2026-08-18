# PR Review Bot

[![MCP](https://img.shields.io/badge/MCP-Compatible-blue)](https://modelcontextprotocol.io)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.6-blue)](https://www.typescriptlang.org)
[![GitHub](https://img.shields.io/badge/GitHub-API-orange)](https://docs.github.com/en/rest)
[![Docker](https://img.shields.io/badge/Docker-Ready-blue)](https://www.docker.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)

AI-powered MCP server for automated pull request code review — security scanning, code smell detection, and best practice analysis.

## Features

- **Security Vulnerability Detection** — Identifies SQL injection, XSS, CSRF, hardcoded secrets, and insecure configurations
- **Code Smell Detection** — Finds dead code, complex methods, duplicate logic, and naming issues
- **Best Practice Analysis** — Checks error handling, type safety, test coverage, and documentation
- **Performance Analysis** — Detects N+1 queries, memory leaks, unnecessary re-renders, and blocking operations
- **Architecture Review** — Evaluates separation of concerns, dependency direction, and module coupling
- **GitHub Integration** — Fetches PRs via GitHub API and posts review comments
- **Docker Ready** — Containerized deployment for CI/CD pipelines

## Tools

| Tool | Description |
|------|-------------|
| `review_pr` | Run comprehensive review on a pull request |
| `analyze_diff` | Analyze a code diff for issues |
| `review_file` | Review a single file |
| `review_security` | Security-focused scan |
| `review_performance` | Performance-focused analysis |
| `review_architecture` | Architecture review |

## Installation

### Docker (Recommended)

```bash
docker pull your-org/pr-review-bot:latest
docker run -e GITHUB_TOKEN=ghp_xxx -p 3000:3000 your-org/pr-review-bot:latest
```

### npm

```bash
npm install pr-review-bot
```

### From Source

```bash
git clone https://github.com/your-org/pr-review-bot.git
cd pr-review-bot
npm install
npm run build
```

## Usage

### MCP Server Configuration

```json
{
  "mcpServers": {
    "pr-review": {
      "command": "node",
      "args": ["path/to/pr-review-bot/dist/index.js"],
      "env": {
        "GITHUB_TOKEN": "ghp_your_token_here"
      }
    }
  }
}
```

### Review a Pull Request

```typescript
const result = await client.callTool({
  name: "review_pr",
  arguments: {
    owner: "your-org",
    repo: "your-repo",
    pullNumber: 42
  }
});

// Returns:
// {
//   "summary": {
//     "totalIssues": 12,
//     "critical": 2,
//     "high": 3,
//     "medium": 4,
//     "low": 3,
//     "securityScore": 72,
//     "codeQualityScore": 85
//   },
//   "issues": [...],
//   "suggestions": [...]
// }
```

### Analyze a Code Diff

```typescript
const result = await client.callTool({
  name: "analyze_diff",
  arguments: {
    diff: `+ const password = "admin123";
+ const query = \`SELECT * FROM users WHERE id = \${userId}\`;`,
    context: "authentication module"
  }
});
```

### Security-Focused Review

```typescript
const result = await client.callTool({
  name: "review_security",
  arguments: {
    files: [
      {
        path: "src/auth/login.ts",
        content: "..."
      }
    ]
  }
});
```

## Detection Categories

### Security Vulnerabilities

| Category | Severity | Detection |
|----------|----------|-----------|
| SQL Injection | Critical | String concatenation in queries |
| XSS | High | Unsanitized user input in HTML |
| Hardcoded Secrets | Critical | API keys, passwords, tokens in code |
| Insecure Config | High | Debug mode, verbose errors in production |
| Path Traversal | High | Unsanitized file paths |
| Command Injection | Critical | User input in shell commands |

### Code Smells

| Category | Severity | Detection |
|----------|----------|-----------|
| Dead Code | Low | Unused functions, variables |
| Complex Method | Medium | High cyclomatic complexity |
| Long Function | Medium | >50 lines |
| Magic Numbers | Low | Hardcoded numeric literals |
| God Class | High | >500 lines, >10 responsibilities |
| Duplicate Code | Medium | Similar code blocks |

### Best Practices

| Category | Severity | Detection |
|----------|----------|-----------|
| Missing Error Handling | High | Uncaught promises, missing try/catch |
| No Type Safety | Medium | `any` types, missing annotations |
| Missing Tests | Medium | Functions without test coverage |
| Hardcoded Values | Low | Config values in code |
| Missing Documentation | Low | Public functions without JSDoc |

## Architecture

```
┌─────────────────────────────────────────────┐
│             MCP Client (IDE/Agent)          │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│           PR Review Bot MCP Server          │
│  ┌─────────────┐  ┌──────────────────────┐  │
│  │  review_pr   │  │   analyze_diff       │  │
│  └──────┬──────┘  └──────────┬───────────┘  │
│         │                    │              │
│         ▼                    ▼              │
│  ┌──────────────────────────────────────┐   │
│  │         Review Engine                │   │
│  │  ┌──────────┐ ┌───────────────────┐  │   │
│  │  │ Security │ │ Code Quality      │  │   │
│  │  │ Scanner  │ │ Analyzer         │  │   │
│  │  └──────────┘ └───────────────────┘  │   │
│  │  ┌──────────┐ ┌───────────────────┐  │   │
│  │  │Performance│ │ Architecture     │  │   │
│  │  │ Analyzer │ │ Reviewer         │  │   │
│  │  └──────────┘ └───────────────────┘  │   │
│  └──────────────────────────────────────┘   │
│                    │                        │
│                    ▼                        │
│  ┌──────────────────────────────────────┐   │
│  │       GitHub API Integration         │   │
│  │  • Fetch PR diffs                    │   │
│  │  • Post review comments              │   │
│  │  • Status checks                     │   │
│  └──────────────────────────────────────┘   │
└─────────────────────────────────────────────┘
```

## Review Output Format

```json
{
  "summary": {
    "totalIssues": 8,
    "critical": 1,
    "high": 2,
    "medium": 3,
    "low": 2,
    "filesReviewed": 5,
    "linesChanged": 247,
    "securityScore": 78,
    "codeQualityScore": 82,
    "overallScore": 80
  },
  "issues": [
    {
      "file": "src/db/queries.ts",
      "line": 42,
      "severity": "critical",
      "category": "security",
      "title": "SQL Injection vulnerability",
      "description": "User input directly interpolated into SQL query",
      "suggestion": "Use parameterized queries: db.query('SELECT * FROM users WHERE id = $1', [userId])",
      "rule": "no-sql-injection"
    }
  ],
  "suggestions": [
    "Consider adding input validation middleware",
    "Add error boundaries for React components"
  ]
}
```

## Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `GITHUB_TOKEN` | GitHub personal access token | Yes |

### Generating a GitHub Token

1. Go to GitHub → Settings → Developer settings → Personal access tokens
2. Click "Generate new token"
3. Select scopes: `repo`, `read:org`
4. Copy the token

## CI/CD Integration

### GitHub Actions

```yaml
name: PR Review
on:
  pull_request:
    types: [opened, synchronize]

jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Run PR Review Bot
        uses: your-org/pr-review-bot-action@v1
        with:
          github-token: ${{ secrets.GITHUB_TOKEN }}
```

### Docker Compose

```yaml
version: '3.8'
services:
  pr-review:
    image: your-org/pr-review-bot:latest
    environment:
      - GITHUB_TOKEN=${GITHUB_TOKEN}
    ports:
      - "3000:3000"
```

## Testing

```bash
npm test
```

## License

MIT
