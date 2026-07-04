# PR Review Bot MCP Server

A professional-grade Model Context Protocol (MCP) server that performs automated pull request reviews based on git diffs.

## Features

- **Automated Review**: Identifies common issues such as hardcoded secrets and missing tests in diffs.
- **Validation**: Strict schema validation using `zod`.
- **Testing**: Includes `jest` tests.
- **Code Quality**: Enforced via `eslint` and `prettier`.

## Tools

### `review_pr`
Perform an automated PR review on a git diff.

**Arguments:**
- `diff` (string): The git diff or PR changes to review.
- `prTitle` (string, optional): The title of the PR.

## Usage with Claude Desktop

Add this to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "pr-review": {
      "command": "node",
      "args": [
        "E:/Projects/nxm-project75-state/pr-review-bot/index.js"
      ]
    }
  }
}
```

## Development

```bash
# Install dependencies
npm install

# Run tests
npm test

# Run linter
npm run lint

# Format code
npm run format
```
