import { reviewPR } from "../src/prReviewer.js";

describe("PR Reviewer Logic", () => {
    it("should flag hardcoded secrets", () => {
        const result = reviewPR({
            diff: "+ const password = 'supersecret';"
        });
        expect(result.status).toBe("Changes Requested");
        expect(result.comments[0]).toContain("SECURITY WARNING");
    });
});
