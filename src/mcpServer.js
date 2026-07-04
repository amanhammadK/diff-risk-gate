import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { prReviewSchema } from "./schemas.js";
import { reviewPR } from "./prReviewer.js";

/**
 * Sets up and returns the MCP Server instance
 * @returns {McpServer}
 */
export function setupServer() {
    const server = new McpServer({
        name: "pr-review-bot",
        version: "1.0.0"
    });

    server.tool(
        "review_pr",
        "Perform an automated PR review on a git diff",
        prReviewSchema.shape,
        async (args) => {
            try {
                const result = reviewPR(args);
                return {
                    content: [
                        {
                            type: "text",
                            text: JSON.stringify(result, null, 2)
                        }
                    ]
                };
            } catch (err) {
                return {
                    content: [
                        {
                            type: "text",
                            text: `PR review failed: ${err.message}`
                        }
                    ],
                    isError: true
                };
            }
        }
    );

    return server;
}
