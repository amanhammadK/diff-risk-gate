# pr-review-bot

AI bot for automated PR code review with security and quality checks

## Quick Start

```bash
npm install
cp .env.example .env
# Edit .env with your credentials
npm run dev
```

## Environment Variables

| Variable | Required |
|----------|----------|
| `GITHUB_TOKEN` | Required |
| `OPENAI_API_KEY` | Required |

Copy `.env.example` to `.env` and fill in values.


## Tools

- **review_pr** — Analyze PR diff for issues
- **list_recent_prs** — List recent PRs

## Docker

```bash
docker build -t pr-review-bot .
docker run -p 8080:8080 --env-file .env pr-review-bot
```

## Health Check

```bash
curl http://localhost:8080/health
```

## API

Connect via MCP protocol:
- **SSE endpoint:** `http://localhost:8080/sse`
- **Message endpoint:** `http://localhost:8080/message`

## License

MIT
