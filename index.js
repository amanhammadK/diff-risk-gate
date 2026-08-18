import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { PRReviewServer } from "./src/mcpServer.js";

async function main() {
    const prReview = new PRReviewServer();
    const server = prReview.getServer();
    const transport = new StdioServerTransport();

    try {
        await server.connect(transport);
        console.error("PR Review Bot MCP Server running on stdio");
    } catch (err) {
        console.error("Fatal error starting server:", err);
        process.exit(1);
    }
}

main().catch((err) => {
    console.error("Unhandled error:", err);
    process.exit(1);
});
