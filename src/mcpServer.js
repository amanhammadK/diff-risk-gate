import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { CallToolRequestSchema, ListToolsRequestSchema } from "@modelcontextprotocol/sdk/types.js";
import { reviewPrSchema } from "./schemas.js";

export class PRReviewServer {
    constructor() {
        this.server = new Server(
            {
                name: "pr-review-bot",
                version: "1.0.0"
            },
            {
                capabilities: {
                    tools: {}
                }
            }
        );

        this.setupHandlers();
    }

    setupHandlers() {
        this.server.setRequestHandler(ListToolsRequestSchema, async () => {
            return {
                tools: [
                    {
                        name: "review_pr",
                        description: "Simulate reviewing a pull request.",
                        inputSchema: {
                            type: "object",
                            properties: {
                                prId: { type: "string" },
                                repository: { type: "string" }
                            },
                            required: ["prId", "repository"]
                        }
                    }
                ]
            };
        });

        this.server.setRequestHandler(CallToolRequestSchema, async (request) => {
            try {
                if (request.params.name === "review_pr") {
                    const args = reviewPrSchema.parse(request.params.arguments);

                    const approved = Math.random() > 0.3; // 70% approval rate

                    const comments = approved
                        ? []
                        : [
                              "Missing unit tests for the new endpoint.",
                              "Please rebase onto the main branch to resolve conflicts."
                          ];

                    const mockData = {
                        prId: args.prId,
                        repository: args.repository,
                        decision: approved ? "APPROVED" : "REQUEST_CHANGES",
                        summary: approved ? "Looks good to me." : "Needs some work before merging.",
                        comments
                    };

                    return {
                        content: [{ type: "text", text: JSON.stringify(mockData, null, 2) }]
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
