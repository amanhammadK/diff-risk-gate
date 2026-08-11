import { z } from "zod";

export const reviewPrSchema = z.object({
    prId: z.string().describe("The ID or number of the Pull Request"),
    repository: z.string().describe("The URL or full name (owner/repo) of the repository")
});

export const listPrsSchema = z.object({
    repository: z.string().describe("The URL or full name (owner/repo) of the repository"),
    state: z.enum(["open", "closed", "all"]).optional().default("open").describe("Filter by PR state"),
    perPage: z.number().min(1).max(100).optional().default(10).describe("Number of results")
});
