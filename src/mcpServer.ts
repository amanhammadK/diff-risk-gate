import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { analyze, getStatus } from "./agent.js";
const server = new Server({ name: "pr-review-bot", version: "1.0.0" }, { capabilities: { tools: { } } });
server.setRequestHandler("tools/list", async () => ({
  tools: [
    { name: "analyze", description: "Run analysis: Automated pull request review bot", inputSchema: { type: "object", properties: { input: { type: "string" }, context: { type: "object" } }, required: ["input"] } },
    { name: "status", description: "Get agent status", inputSchema: { type: "object", properties: {} } },
  ]
}));
server.setRequestHandler("tools/call", async (req) => {
  const { name, arguments: args } = req.params;
  if (name === "analyze") return { content: [{ type: "text", text: JSON.stringify(await analyze(args.input, args.context)) }] };
  if (name === "status") return { content: [{ type: "text", text: JSON.stringify(await getStatus()) }] };
  throw new Error("Unknown tool: " + name);
});
export { server };
