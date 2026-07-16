# PR Review Bot

<p align="center">
  <img src="https://img.shields.io/badge/version-2.0.0-blue.svg" alt="Version 2.0.0">
  <img src="https://img.shields.io/badge/license-MIT-green.svg" alt="MIT License">
  <img src="https://img.shields.io/badge/node-20.x-brightgreen.svg" alt="Node 20.x">
  <img src="https://img.shields.io/badge/nxm.ai-v1-purple.svg" alt="nxm.ai v1">
  <img src="https://img.shields.io/badge/MCP-Server-orange.svg" alt="MCP Server">
</p>

<p align="center">
  <b>Automated Pull Request Review Agent</b><br>
  An intelligent MCP server that simulates code review analysis for pull requests across repositories.
</p>

---

## Table of Contents

- [Architecture](#architecture)
- [Features](#features)
- [Quick Start](#quick-start)
- [API Reference](#api-reference)
- [Configuration](#configuration)
- [Environment Variables](#environment-variables)
- [Docker Usage](#docker-usage)
- [Development Guide](#development-guide)
- [Testing](#testing)
- [Linting and Formatting](#linting-and-formatting)
- [Project Structure](#project-structure)
- [Contributing](#contributing)
- [License](#license)

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                      PR Review Bot                        │
│                                                           │
│  ┌──────────────┐    ┌──────────────┐    ┌────────────┐  │
│  │   HTTP/Stdio  │    │   MCP Core   │    │   Review   │  │
│  │   Transport   │───▶│    Server    │───▶│   Engine   │  │
│  └──────────────┘    └──────────────┘    └────────────┘  │
│                            │                              │
│                     ┌──────▼──────┐                       │
│                     │   Response   │                       │
│                     │   Formatter  │                       │
│                     └─────────────┘                       │
│                                                           │
└─────────────────────────────────────────────────────────┘
         │                    │                    │
         ▼                    ▼                    ▼
  ┌────────────┐     ┌────────────┐     ┌────────────┐
  │  Client    │     │   CI/CD    │     │  Monitor   │
  │  (CLI/GUI) │     │  Pipeline  │     │  (Health)  │
  └────────────┘     └────────────┘     └────────────┘
```

The PR Review Bot follows a modular architecture built on the Model Context Protocol (MCP). It receives pull request data through its transport layer, processes it through the MCP server core, and generates simulated review feedback including approval decisions, change requests, and inline comments.

---

## Features

- **Automated PR Review Simulation** — Analyze pull requests with realistic mock reviews
- **Smart Decision Engine** — Randomly determines approval or change requests with contextual mock comments
- **MCP Protocol Support** — Compliant with the Model Context Protocol standard for AI agent interoperability
- **Health Check Endpoint** — Built-in health monitoring for container orchestration
- **Configurable Review Criteria** — Adjust review parameters via environment configuration
- **Comprehensive Logging** — Structured logging with configurable log levels
- **Multi-Transport Support** — Operates over stdio or HTTP transport layers
- **Lightweight & Fast** — Minimal dependencies for quick startup and low resource usage

---

## Quick Start

### Prerequisites

- [Node.js](https://nodejs.org/) 18.x or 20.x
- npm 9+

### Installation

```bash
# Clone the repository
git clone https://github.com/amanhammadK/pr-review-bot.git
cd pr-review-bot

# Install dependencies
npm install

# Copy environment file
cp .env.example .env
```

### Running

```bash
# Start the server
npm start

# Or with explicit Node.js
node index.js
```

The server will start and listen for MCP connections over stdio.

---

## API Reference

### Tool: `review_pr`

Simulates a pull request review.

| Parameter    | Type   | Required | Description                          |
|-------------|--------|----------|--------------------------------------|
| `prId`      | string | Yes      | Unique identifier for the pull request |
| `repository`| string | Yes      | Repository name (e.g. `owner/repo`)    |

**Example Request:**

```json
{
  "prId": "42",
  "repository": "myorg/my-repo"
}
```

**Example Response:**

```json
{
  "reviewId": "rev-abc123",
  "status": "changes_requested",
  "summary": "Found 3 minor issues.",
  "comments": [
    {
      "file": "src/index.js",
      "line": 15,
      "comment": "Consider using optional chaining here."
    }
  ]
}
```

### Health Check

```
GET /health
```

| Response Code | Description     |
|--------------|-----------------|
| 200          | Service is healthy |
| 503          | Service is unavailable |

---

## Configuration

### Environment Variables

| Variable          | Type    | Default                | Description                              |
|-------------------|---------|------------------------|------------------------------------------|
| `PORT`            | number  | `3000`                 | HTTP server port                         |
| `NODE_ENV`        | string  | `development`          | Environment mode (development/production)|
| `LOG_LEVEL`       | string  | `info`                 | Logging level (debug/info/warn/error)    |
| `MCP_SERVER_NAME` | string  | `pr-review-bot`        | MCP server identifier                    |

---

## Docker Usage

### Building the Image

```bash
docker build -t pr-review-bot:latest .
```

### Running the Container

```bash
docker run -d \
  --name pr-review-bot \
  -p 3000:3000 \
  -e NODE_ENV=production \
  -e LOG_LEVEL=info \
  pr-review-bot:latest
```

### Docker Compose

```yaml
version: "3.8"
services:
  app:
    build: .
    ports:
      - "3000:3000"
    environment:
      - NODE_ENV=production
      - LOG_LEVEL=info
    healthcheck:
      test: ["CMD", "node", "-e", "require('http').get('http://localhost:3000/health', (r) => {process.exit(r.statusCode === 200 ? 0 : 1)}).on('error', () => process.exit(1))"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 5s
```

### Multi-Stage Build

The Dockerfile uses a multi-stage build strategy:

1. **Builder Stage** — Installs production dependencies using `npm ci`
2. **Runner Stage** — Creates a non-root user, copies only the necessary artifacts

This results in a smaller, more secure final image.

---

## Development Guide

### Prerequisites

- Node.js 18.x or 20.x
- npm 9+
- Git

### Setup

```bash
# Fork and clone the repository
git clone https://github.com/amanhammadK/pr-review-bot.git
cd pr-review-bot

# Install all dependencies (including dev)
npm install

# Copy environment file
cp .env.example .env
```

### Available Scripts

| Script      | Description                              |
|-------------|------------------------------------------|
| `npm start` | Start the MCP server                     |
| `npm test`  | Run the test suite with Jest             |
| `npm run lint` | Lint the codebase with ESLint         |
| `npm run format` | Format code with Prettier           |

### Code Style

- **ESLint** — Configured for ES2022+ with recommended rules
- **Prettier** — Consistent code formatting
- **ES Modules** — Uses `import`/`export` syntax (type: module in package.json)

### Branch Strategy

- `master` — Production-ready code
- Feature branches — `feat/description`
- Fix branches — `fix/description`

---

## Testing

The project uses Jest for unit and integration testing.

```bash
# Run all tests
npm test

# Run with coverage
npx jest --coverage

# Run in watch mode
npx jest --watch
```

---

## Linting and Formatting

```bash
# Run linter
npm run lint

# Format code
npm run format
```

---

## Project Structure

```
pr-review-bot/
├── .github/
│   └── workflows/
│       └── ci.yml                 # CI/CD pipeline
├── src/
│   ├── mcpServer.js               # MCP server setup
│   └── tools/
│       └── reviewPr.js            # PR review tool implementation
├── tests/
│   └── reviewPr.test.js           # Unit tests
├── .env.example                   # Environment variable template
├── .gitignore                     # Git ignore rules
├── .prettierrc                    # Prettier configuration
├── Dockerfile                     # Multi-stage Docker build
├── eslint.config.js               # ESLint configuration
├── index.js                       # Application entry point
├── jest.config.js                 # Jest configuration
├── nxm.yaml                       # nxm.ai agent definition
├── package.json                   # Node.js manifest
└── README.md                      # This file
```

---

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feat/amazing-feature`)
3. Commit your changes (`git commit -m 'feat: add amazing feature'`)
4. Push to the branch (`git push origin feat/amazing-feature`)
5. Open a Pull Request

Please ensure your code passes linting and all tests before submitting.

---

## License

```
MIT License

Copyright (c) 2026 Aman Hammad

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

<p align="center">
  Built with ❤️ for the nxm.ai ecosystem
</p>
