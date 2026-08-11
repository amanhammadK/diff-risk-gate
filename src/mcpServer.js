import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { CallToolRequestSchema, ListToolsRequestSchema } from "@modelcontextprotocol/sdk/types.js";
import { reviewPrSchema, listPrsSchema } from "./schemas.js";
import { fetchPrDiff, listRecentPrs, analyzeWithOpenAI, analyzeWithPatterns } from "./prReviewer.js";

export class PRReviewServer {
    constructor() {
        this.server = new Server(
            { name: "pr-review-bot", version: "1.0.0" },
            { capabilities: { tools: {} } }
        );
        this.setupHandlers();
    }

    setupHandlers() {
        this.server.setRequestHandler(ListToolsRequestSchema, async () => ({
            tools: [
                {
                    name: "review_pr",
                    description: "Fetch a GitHub PR, analyze its diff with AI (or pattern-based fallback), and return structured review findings.",
                    inputSchema: {
                        type: "object",
                        properties: {
                            prId: { type: "string", description: "PR number" },
                            repository: { type: "string", description: "owner/repo or GitHub URL" }
                        },
                        required: ["prId", "repository"]
                    }
                },
                {
                    name: "list_recent_prs",
                    description: "List recent pull requests for a repository.",
                    inputSchema: {
                        type: "object",
                        properties: {
                            repository: { type: "string", description: "owner/repo or GitHub URL" },
                            state: { type: "string", enum: ["open", "closed", "all"], description: "Filter by state" },
                            perPage: { type: "number", description: "Number of results (1-100)" }
                        },
                        required: ["repository"]
                    }
                }
            ]
        }));

        this.server.setRequestHandler(CallToolRequestSchema, async (request) => {
            try {
                if (request.params.name === "review_pr") {
                    const args = reviewPrSchema.parse(request.params.arguments);
                    const owner = args.repository.includes("/")
                        ? args.repository.split("/").slice(0, -1).join("/")
                        : args.repository;
                    const repo = args.repository.includes("/")
                        ? args.repository.split("/").slice(-1)[0]
                        : args.repository;
                    const prNumber = parseInt(args.prId, 10);

                    if (!prNumber || isNaN(prNumber)) {
                        throw new Error("prId must be a valid PR number");
                    }

                    const diffSummary = await fetchPrDiff(owner, repo, prNumber);
                    const aiResult = await analyzeWithOpenAI(diffSummary);
                    const analysis = aiResult || analyzeWithPatterns(diffSummary);

                    return {
                        content: [{
                            type: "text",
                            text: JSON.stringify({
                                prId: args.prId,
                                repository: args.repository,
                                title: diffSummary.title,
                                author: diffSummary.author,
                                stats: {
                                    additions: diffSummary.totalAdditions,
                                    deletions: diffSummary.totalDeletions,
                                    changedFiles: diffSummary.changedFiles
                                },
                                review: analysis,
                                analyzedWith: aiResult ? "openai" : "pattern-based",
                                timestamp: new Date().toISOString()
                            }, null, 2)
                        }]
                    };
                }

                if (request.params.name === "list_recent_prs") {
                    const args = listPrsSchema.parse(request.params.arguments);
                    const prs = await listRecentPrs(args.repository, args.state, args.perPage);

                    return {
                        content: [{
                            type: "text",
                            text: JSON.stringify({
                                repository: args.repository,
                                count: prs.length,
                                prs
                            }, null, 2)
                        }]
                    };
                }

                throw new Error(`Unknown tool: ${request.params.name}`);
            } catch (error) {
                if (error.name === "ZodError") {
                    throw new Error(`Validation Error: ${error.message}`, { cause: error });
                }
                throw error;
            }
        });
    }

    getServer() {
        return this.server;
    }
}
