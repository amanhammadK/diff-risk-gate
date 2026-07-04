import { z } from "zod";

export const prReviewSchema = z.object({
    diff: z.string().min(1).describe("The git diff or PR changes to review"),
    prTitle: z.string().optional().describe("The title of the PR")
});
