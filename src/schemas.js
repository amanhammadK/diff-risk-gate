import { z } from "zod";

export const reviewPrSchema = z.object({
    prId: z.string().describe("The ID or number of the Pull Request"),
    repository: z.string().describe("The URL or name of the repository")
});
